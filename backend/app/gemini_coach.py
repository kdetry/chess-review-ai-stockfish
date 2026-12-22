from __future__ import annotations

import json
import logging
from typing import Optional

from google import genai
from pydantic import BaseModel, Field

from .config import Settings
from .models import GameMetadata, LocalizedText, MoveAnalysis, SideSummary

logger = logging.getLogger(__name__)


class MoveCommentItem(BaseModel):
    ply: int
    tr: str = Field(description="Concise, insightful Turkish explanation grounded ONLY in the engine data.")
    en: str = Field(description="Concise, insightful English explanation grounded ONLY in the engine data.")


class BatchCoachOutput(BaseModel):
    overview_tr: str = Field(description="2-3 sentence Turkish game summary mentioning key turning points.")
    overview_en: str = Field(description="2-3 sentence English game summary mentioning key turning points.")
    comments: list[MoveCommentItem] = Field(default_factory=list)


class SingleMoveCoachOutput(BaseModel):
    tr: str = Field(description="Clear, teaching Turkish explanation (2-4 sentences).")
    en: str = Field(description="Clear, teaching English explanation (2-4 sentences).")


_SYSTEM_INSTRUCTION = """You are an elite, friendly bilingual (Turkish & English) chess coach.
CRITICAL RULES:
1. NEVER invent tactics, mates, moves, or piece captures that are NOT supported by the provided Stockfish data and tactical facts.
2. Always ground your explanation in the exact move played, best move, evaluation change, PV continuation, and detected tactic tags.
3. Explain WHY a mistake/blunder is bad (or why a brilliant/great move works) in clear, natural language that an improving club player can understand.
4. Return BOTH Turkish ('tr') and English ('en') texts concisely (2-3 sentences per move).
5. Use proper Turkish chess terminology: piyon, at, fil, kale, vezir, şah, çatal (fork), açmaz (pin), şiş (skewer), şah mat, rok, feda, asılı/korumasız taş."""


def _move_payload(m: MoveAnalysis) -> dict:
    return {
        "ply": m.ply,
        "move": f"{m.move_number}.{'...' if m.side == 'black' else ''} {m.san}",
        "side": m.side,
        "piece": m.piece,
        "captured": m.captured,
        "classification": m.classification,
        "eval_before_white_cp": m.eval_before_cp,
        "mate_before_white": m.mate_before,
        "eval_after_white_cp": m.eval_after_cp,
        "mate_after_white": m.mate_after,
        "win_pct_loss": m.win_pct_loss,
        "best_move_san": m.best_move_san,
        "pv_best_san": m.pv_best_san[:4],
        "pv_after_san": m.pv_after_san[:4],
        "tactics": [t.model_dump(exclude_none=True) for t in m.tactics],
        "fen_before": m.fen_before,
    }


def _select_moves_for_batch(moves: list[MoveAnalysis], max_moves: int = 16) -> list[MoveAnalysis]:
    priority = {
        "blunder": 0,
        "brilliant": 1,
        "miss": 2,
        "great": 3,
        "mistake": 4,
        "inaccuracy": 5,
    }
    candidates = [m for m in moves if m.classification in priority]
    candidates.sort(key=lambda m: (priority[m.classification], -m.win_pct_loss, m.ply))
    selected = candidates[:max_moves]
    selected.sort(key=lambda m: m.ply)
    return selected


def _build_generation_config(model: str, level: str) -> dict[str, str]:
    # Gemini 4 models do not support "minimal"; fallback safely to "low".
    if model.startswith("gemini-4-") and level == "minimal":
        level = "low"
    return {"thinking_level": level}


def _candidate_models(settings: Settings) -> list[str]:
    models = [settings.gemini_model]
    if settings.gemini_fallback_model and settings.gemini_fallback_model not in models:
        models.append(settings.gemini_fallback_model)
    return models


def _call_interactions(
    *,
    settings: Settings,
    prompt: str,
    schema: dict,
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Call Gemini Interactions API with fast timeout and automatic fallback model.

    Returns (output_text, used_model, last_error).
    """
    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options={
            "timeout": 20_000,
            "retry_options": {"attempts": 1},
        },
    )
    last_error: Optional[str] = None
    for model in _candidate_models(settings):
        try:
            interaction = client.interactions.create(
                model=model,
                input=prompt,
                system_instruction=_SYSTEM_INSTRUCTION,
                generation_config=_build_generation_config(
                    model, settings.gemini_thinking_level
                ),
                store=False,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
            )
            if interaction.output_text:
                return interaction.output_text, model, None
            last_error = f"Empty response from {model}."
        except Exception as exc:
            last_error = f"{model}: {exc}"
            logger.warning("Gemini call failed on %s: %s", model, exc)
    return None, None, last_error


def enrich_review_with_gemini(
    *,
    settings: Settings,
    metadata: GameMetadata,
    summary_white: SideSummary,
    summary_black: SideSummary,
    moves: list[MoveAnalysis],
) -> tuple[Optional[LocalizedText], bool, Optional[str]]:
    """Use Gemini Interactions API with structured JSON output to enrich key moves and game overview."""
    if not settings.gemini_enabled:
        return None, False, None

    selected = _select_moves_for_batch(moves)
    prompt_data = {
        "game": {
            "white": metadata.white,
            "black": metadata.black,
            "white_elo": metadata.white_elo,
            "black_elo": metadata.black_elo,
            "result": metadata.result,
            "opening": metadata.opening_name,
            "white_accuracy": summary_white.accuracy,
            "black_accuracy": summary_black.accuracy,
            "white_counts": summary_white.counts,
            "black_counts": summary_black.counts,
        },
        "key_moves": [_move_payload(m) for m in selected],
    }

    prompt = (
        "Analyze this completed chess game using ONLY the verified Stockfish facts below.\n"
        "Provide a short overview and bilingual explanations for each ply listed in key_moves.\n\n"
        f"{json.dumps(prompt_data, ensure_ascii=False)}"
    )

    try:
        raw_text, used_model, err = _call_interactions(
            settings=settings,
            prompt=prompt,
            schema=BatchCoachOutput.model_json_schema(),
        )
        if not raw_text:
            logger.warning("Gemini batch coach enrichment failed: %s", err)
            return None, False, None
        parsed = BatchCoachOutput.model_validate_json(raw_text)
        by_ply = {m.ply: m for m in moves}
        for item in parsed.comments:
            target = by_ply.get(item.ply)
            if target and item.tr.strip() and item.en.strip():
                target.explanation = LocalizedText(
                    tr=item.tr.strip(),
                    en=item.en.strip(),
                )
                target.coach_source = "gemini"
        overview = LocalizedText(
            tr=parsed.overview_tr.strip(),
            en=parsed.overview_en.strip(),
        )
        return overview, True, used_model
    except Exception as exc:
        logger.warning("Gemini batch coach enrichment failed: %s", exc)
        return None, False, None


def explain_single_move_with_gemini(
    *,
    settings: Settings,
    metadata: GameMetadata,
    move: MoveAnalysis,
    question: Optional[str] = None,
) -> tuple[Optional[LocalizedText], Optional[str], Optional[str]]:
    if not settings.gemini_enabled:
        return None, None, "GEMINI_API_KEY is not configured on backend."

    payload = {
        "opening": metadata.opening_name,
        "white": metadata.white,
        "black": metadata.black,
        "move_data": _move_payload(move),
        "user_question": question or "",
    }
    prompt = (
        "Explain this exact move based ONLY on the verified Stockfish data below. "
        "If user_question is provided, answer it directly while staying strictly faithful to the engine lines.\n\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )

    try:
        raw_text, used_model, err = _call_interactions(
            settings=settings,
            prompt=prompt,
            schema=SingleMoveCoachOutput.model_json_schema(),
        )
        if not raw_text:
            return None, None, err or "Empty response from Gemini."
        parsed = SingleMoveCoachOutput.model_validate_json(raw_text)
        return (
            LocalizedText(tr=parsed.tr.strip(), en=parsed.en.strip()),
            used_model,
            None,
        )
    except Exception as exc:
        logger.warning("Gemini single move explanation failed: %s", exc)
        return None, None, str(exc)

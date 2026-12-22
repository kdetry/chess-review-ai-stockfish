from __future__ import annotations

import re
from typing import Optional
from urllib.parse import unquote

import httpx

from .models import ChessComGameSummary

USER_AGENT = "ChessReviewStudio/1.0 (https://localhost; contact: local-dev@example.com)"


def _opening_from_eco_url(eco_url: Optional[str]) -> Optional[str]:
    if not eco_url:
        return None
    slug = eco_url.rstrip("/").split("/")[-1]
    slug = unquote(slug)
    # Remove trailing move notation like -1.e4-e5...
    slug = re.sub(r"-\d+\..*$", "", slug)
    cleaned = slug.replace("-", " ").strip()
    return cleaned or None


def _count_moves_in_pgn(pgn: str) -> int:
    # Fast count of move numbers in PGN text
    body = re.sub(r"\[[^\]]*\]", "", pgn)
    body = re.sub(r"\{[^}]*\}", "", body)
    nums = re.findall(r"\b(\d+)\.\s", body)
    return int(nums[-1]) if nums else 0


async def fetch_recent_games(
    username: str,
    limit: int = 20,
) -> list[ChessComGameSummary]:
    uname = username.strip().lower()
    if not uname:
        raise ValueError("Username is required.")

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
        arch_resp = await client.get(
            f"https://api.chess.com/pub/player/{uname}/games/archives"
        )
        if arch_resp.status_code == 404:
            raise LookupError(f"Chess.com user '{username}' not found.")
        arch_resp.raise_for_status()
        archives: list[str] = arch_resp.json().get("archives", [])
        if not archives:
            return []

        collected: list[ChessComGameSummary] = []
        # Walk backwards from newest monthly archive until we hit limit
        for archive_url in reversed(archives[-4:]):
            if len(collected) >= limit:
                break
            games_resp = await client.get(archive_url)
            if games_resp.status_code != 200:
                continue
            raw_games = games_resp.json().get("games", [])
            for g in reversed(raw_games):
                pgn = g.get("pgn") or ""
                if not pgn or g.get("rules", "chess") != "chess":
                    continue
                white = g.get("white", {})
                black = g.get("black", {})
                w_name = white.get("username", "White")
                b_name = black.get("username", "Black")
                w_res = white.get("result", "")
                b_res = black.get("result", "")

                user_is_white = w_name.lower() == uname
                user_res = w_res if user_is_white else b_res
                if user_res == "win":
                    outcome = "win"
                elif user_res in (
                    "checkmated",
                    "timeout",
                    "resigned",
                    "lose",
                    "abandoned",
                    "kingofthehill",
                    "threecheck",
                    "bughousepartnerlose",
                ):
                    outcome = "loss"
                else:
                    outcome = "draw"

                eco_url = g.get("eco")
                collected.append(
                    ChessComGameSummary(
                        url=g.get("url", ""),
                        pgn=pgn,
                        end_time=int(g.get("end_time", 0)),
                        time_class=g.get("time_class", "standard"),
                        time_control=str(g.get("time_control", "")),
                        rules=g.get("rules", "chess"),
                        rated=bool(g.get("rated", False)),
                        white_username=w_name,
                        white_rating=int(white.get("rating", 0)),
                        white_result=w_res,
                        black_username=b_name,
                        black_rating=int(black.get("rating", 0)),
                        black_result=b_res,
                        user_color="white" if user_is_white else "black",
                        user_outcome=outcome,
                        opening_name=_opening_from_eco_url(eco_url),
                        eco_url=eco_url,
                        move_count=_count_moves_in_pgn(pgn),
                    )
                )
                if len(collected) >= limit:
                    break
        return collected

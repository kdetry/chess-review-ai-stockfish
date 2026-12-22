from __future__ import annotations

from typing import Optional

from .models import Classification, LocalizedText, TacticFact

PIECE_NAMES_TR: dict[str, str] = {
    "P": "piyon",
    "N": "at",
    "B": "fil",
    "R": "kale",
    "Q": "vezir",
    "K": "şah",
}

PIECE_NAMES_EN: dict[str, str] = {
    "P": "pawn",
    "N": "knight",
    "B": "bishop",
    "R": "rook",
    "Q": "queen",
    "K": "king",
}


def _piece_tr(code: Optional[str]) -> str:
    return PIECE_NAMES_TR.get(code or "", "taş")


def _piece_en(code: Optional[str]) -> str:
    return PIECE_NAMES_EN.get(code or "", "piece")


def _format_targets(targets: list[str], lang: str) -> str:
    names = []
    for t in targets:
        if "@" in t:
            p, sq = t.split("@", 1)
            pname = _piece_tr(p) if lang == "tr" else _piece_en(p)
            names.append(f"{sq}'deki {pname}" if lang == "tr" else f"{pname} on {sq}")
        else:
            names.append(t)
    return ", ".join(names)


def build_rule_explanation(
    *,
    classification: Classification,
    san: str,
    best_move_san: Optional[str],
    pv_after_san: list[str],
    win_pct_loss: float,
    opening_name: Optional[str],
    tactics: list[TacticFact],
) -> LocalizedText:
    tags = {t.tag: t for t in tactics}
    pv_hint = " ".join(pv_after_san[:3])

    if classification == "book":
        if opening_name:
            return LocalizedText(
                tr=f"Kitap hamlesi ({opening_name}). Teoride bilinen sağlam bir devam yolu.",
                en=f"Book move ({opening_name}). A known theoretical continuation.",
            )
        return LocalizedText(
            tr="Kitap hamlesi. Açılış teorisine uygun bir hamle.",
            en="Book move following established opening theory.",
        )

    if "checkmate" in tags:
        return LocalizedText(
            tr=f"{san} ile şah mat! Oyunu mükemmel bitirdin.",
            en=f"Checkmate with {san}! A decisive finish to the game.",
        )

    if classification == "brilliant":
        sac = tags.get("sacrifice")
        tr = f"Mükemmel bir feda! {san}"
        en = f"A brilliant sacrifice! {san}"
        if sac and sac.piece:
            tr += f" ile {_piece_tr(sac.piece)} feda ederek oyunu lehinize çeviriyorsunuz."
            en += f" sacrifices the {_piece_en(sac.piece)} to seize a decisive initiative."
        else:
            tr += " derin bir taktik hesapla rakibi zor duruma düşürüyor."
            en += " creates strong tactical pressure through concrete calculation."
        if "fork" in tags:
            tr += f" Aynı anda {_format_targets(tags['fork'].targets, 'tr')} hedef alınıyor."
            en += f" It simultaneously attacks {_format_targets(tags['fork'].targets, 'en')}."
        return LocalizedText(tr=tr, en=en)

    if classification == "great":
        tr = f"Harika hamle! {san} bu konumdaki tek güçlü devam yolu."
        en = f"Great move! {san} is the only strong continuation here."
        if "forcing_mate" in tags:
            n = tags["forcing_mate"].value_diff
            tr += f" {n} hamlede zorunlu mat yolu açılıyor."
            en += f" It keeps a forced mate in {n}."
        elif "fork" in tags:
            tr += f" {_format_targets(tags['fork'].targets, 'tr')} üzerine çatal kuruyor."
            en += f" It sets up a fork against {_format_targets(tags['fork'].targets, 'en')}."
        return LocalizedText(tr=tr, en=en)

    if classification == "best":
        tr = f"En iyi hamle! {san} motorun bu konumdaki birinci tercihi."
        en = f"Best move! {san} is the engine's top choice in this position."
        if "forcing_mate" in tags and tags["forcing_mate"].value_diff:
            n = tags["forcing_mate"].value_diff
            tr = f"En iyi hamle! {san} ile {n} hamlede zorunlu mat mevcut."
            en = f"Best move! {san} leads to forced mate in {n}."
        elif "castling" in tags:
            tr = f"En iyi hamle! {san} şahı güvene alır ve kaleyi oyuna katar."
            en = f"Best move! {san} secures the king and activates the rook."
        elif "fork" in tags:
            tr = f"En iyi hamle! {san} ile {_format_targets(tags['fork'].targets, 'tr')} çatallanıyor."
            en = f"Best move! {san} forks {_format_targets(tags['fork'].targets, 'en')}."
        elif "pin" in tags:
            tr += f" Rakip {_piece_tr(tags['pin'].piece)} açmaza alındı."
            en += f" It pins the opponent's {_piece_en(tags['pin'].piece)}."
        return LocalizedText(tr=tr, en=en)

    if classification == "excellent":
        if best_move_san and best_move_san != san:
            return LocalizedText(
                tr=f"Çok iyi bir hamle. {best_move_san} biraz daha keskin olsa da avantaj korunuyor.",
                en=f"An excellent move. {best_move_san} was slightly sharper, though the evaluation barely changes.",
            )
        return LocalizedText(
            tr="Çok iyi bir hamle. Konumdaki gücünü koruyorsun.",
            en="An excellent move maintaining full control of the position.",
        )

    if classification == "good":
        tr = f"İyi bir hamle. Küçük bir hassasiyet kaybı var"
        en = "A solid good move."
        if best_move_san and best_move_san != san:
            tr += f"; {best_move_san} biraz daha iyiydi."
            en += f" {best_move_san} was a bit more accurate."
        else:
            tr += "."
        return LocalizedText(tr=tr, en=en)

    # Inaccuracy / Mistake / Miss / Blunder
    header_tr = {
        "inaccuracy": "Küçük hata.",
        "mistake": "Basit hata.",
        "miss": "Kaçırılan fırsat!",
        "blunder": "Kritik hata!",
    }[classification]
    header_en = {
        "inaccuracy": "Inaccuracy.",
        "mistake": "Mistake.",
        "miss": "Missed opportunity!",
        "blunder": "Blunder!",
    }[classification]

    reason_tr: list[str] = []
    reason_en: list[str] = []

    if "allows_mate" in tags and tags["allows_mate"].value_diff:
        n = tags["allows_mate"].value_diff
        reason_tr.append(f"Bu hamle rakibe {n} hamlede zorunlu mat şansı veriyor.")
        reason_en.append(f"This allows a forced mate in {n}.")
    elif "missed_mate" in tags and tags["missed_mate"].value_diff:
        n = tags["missed_mate"].value_diff
        reason_tr.append(f"Konumda {n} hamlede zorunlu mat vardı ve kaçırıldı.")
        reason_en.append(f"There was a forced mate in {n} available here.")

    if "hangs_moved_piece" in tags:
        f = tags["hangs_moved_piece"]
        reason_tr.append(f"{f.square} karesindeki {_piece_tr(f.piece)} korumasız/saldırıya açık kaldı.")
        reason_en.append(f"The {_piece_en(f.piece)} on {f.square} is left hanging.")
    elif "hangs_other_piece" in tags:
        f = tags["hangs_other_piece"]
        reason_tr.append(f"{f.square} karesindeki {_piece_tr(f.piece)} savunmasız kaldı.")
        reason_en.append(f"This leaves the {_piece_en(f.piece)} on {f.square} undefended.")

    if "allows_fork" in tags:
        f = tags["allows_fork"]
        reason_tr.append(
            f"Rakip {f.square} üzerinden çatal atarak {_format_targets(f.targets, 'tr')} hedefleyebiliyor."
        )
        reason_en.append(
            f"It allows a fork from {f.square} hitting {_format_targets(f.targets, 'en')}."
        )

    if "missed_fork" in tags:
        f = tags["missed_fork"]
        reason_tr.append(
            f"{best_move_san or 'Daha iyi hamle'} ile {_format_targets(f.targets, 'tr')} üzerine çatal atabilirdin."
        )
        reason_en.append(
            f"You missed a fork against {_format_targets(f.targets, 'en')}."
        )
    elif "missed_free_piece" in tags:
        f = tags["missed_free_piece"]
        reason_tr.append(f"{f.square}'deki boşta kalan {_piece_tr(f.piece)} alınabilirdi.")
        reason_en.append(f"The free {_piece_en(f.piece)} on {f.square} could have been captured.")

    if "loses_material" in tags and tags["loses_material"].value_diff:
        diff = tags["loses_material"].value_diff
        reason_tr.append(f"Devamında yaklaşık {diff} piyon değerinde materyal kaybediliyor.")
        reason_en.append(f"This loses roughly {diff} pawns of material in the best reply.")

    if not reason_tr:
        reason_tr.append(f"Kazanma şansın yaklaşık %{win_pct_loss:.0f} düştü.")
        reason_en.append(f"This drops your winning chances by roughly {win_pct_loss:.0f}%.")

    if best_move_san and best_move_san != san:
        reason_tr.append(f"Daha iyi hamle: {best_move_san}.")
        reason_en.append(f"Better was {best_move_san}.")

    if pv_hint and classification in ("mistake", "blunder"):
        reason_tr.append(f"Örnek devam: {pv_hint}.")
        reason_en.append(f"Engine reply: {pv_hint}.")

    return LocalizedText(
        tr=f"{header_tr} {' '.join(reason_tr)}",
        en=f"{header_en} {' '.join(reason_en)}",
    )


def build_rule_overview(
    white_name: str,
    black_name: str,
    white_acc: float,
    black_acc: float,
    white_counts: dict[str, int],
    black_counts: dict[str, int],
    opening_name: Optional[str],
    result: str,
) -> LocalizedText:
    op_tr = f" {opening_name} açılışıyla başlayan maçta" if opening_name else " Bu maçta"
    op_en = f" Starting with the {opening_name}," if opening_name else " In this game,"

    tr = (
        f"{op_tr} {white_name} %{white_acc:.1f} doğrulukla "
        f"({white_counts.get('brilliant', 0)} mükemmel, {white_counts.get('mistake', 0)} basit hata, "
        f"{white_counts.get('blunder', 0)} kritik hata), "
        f"{black_name} %{black_acc:.1f} doğrulukla "
        f"({black_counts.get('brilliant', 0)} mükemmel, {black_counts.get('mistake', 0)} basit hata, "
        f"{black_counts.get('blunder', 0)} kritik hata) oynadı. Sonuç: {result}."
    )
    en = (
        f"{op_en} {white_name} played at {white_acc:.1f}% accuracy "
        f"({white_counts.get('brilliant', 0)} brilliant, {white_counts.get('mistake', 0)} mistakes, "
        f"{white_counts.get('blunder', 0)} blunders) vs {black_name} at {black_acc:.1f}% "
        f"({black_counts.get('brilliant', 0)} brilliant, {black_counts.get('mistake', 0)} mistakes, "
        f"{black_counts.get('blunder', 0)} blunders). Result: {result}."
    )
    return LocalizedText(tr=tr.strip(), en=en.strip())

"""Découpage d'une séance en blocs aux pauses (ADR 0001, §5 « Réalisé »).

Samsung ne note pas les pauses dans les longueurs (`resting_time` = 0). Elles n'apparaissent que dans
`live_data_internal.json` : chaque point porte l'heure réelle (`start_time`) et le temps d'exercice
(`elapsed_time`) ; pendant une pause, le temps d'exercice s'arrête, donc l'écart entre les deux fait un saut.

Pour placer une pause entre deux longueurs, on cumule les durées des longueurs sur le temps d'exercice. Mais la
somme des durées Samsung dépasse légèrement le temps d'exercice (~1,2 % sur la séance du 2026-12-07), ce qui fait
dériver les frontières de plus d'une demi-longueur en fin de séance : les durées sont donc d'abord ramenées à
l'échelle du temps d'exercice. Validé sur la séance du 2026-12-07 (500 m + 10 × 100 m + 650 m) : écart
pause ↔ fin de longueur ≤ 3,5 s, blocs [20, 4 × 10, 26] retrouvés exactement.
"""

import numpy as np

MIN_PAUSE_MS = 3000  # saut d'horloge en dessous duquel on ne parle pas de pause
MIN_BLOCK_REST = 15.0  # s : un arrêt plus court (lunettes, souffle au mur) est un repos mais ne coupe pas le bloc
MAX_SCALE_GAP = 0.1  # échelle hors de [0,9 ; 1,1] : données incohérentes, on ne corrige pas


def pauses_from_live(points: list[dict]) -> list[tuple[float, float]]:
    """Pauses (temps d'exercice au début de la pause en s, durée en s) tirées de `live_data_internal`."""
    pts = sorted(
        (p for p in points if p.get("elapsed_time") is not None and p.get("start_time") is not None),
        key=lambda p: p["start_time"],
    )
    out = []
    for a, b in zip(pts, pts[1:], strict=False):
        jump = (b["start_time"] - b["elapsed_time"]) - (a["start_time"] - a["elapsed_time"])
        if jump > MIN_PAUSE_MS:
            out.append((a["elapsed_time"] / 1000, jump / 1000))
    return out


def exercise_end(points: list[dict]) -> float | None:
    """Dernier temps d'exercice connu (s), pour l'échelle des durées."""
    el = [p["elapsed_time"] for p in points if p.get("elapsed_time") is not None]
    return max(el) / 1000 if el else None


def rests_after_lengths(
    durations: list[float], pauses: list[tuple[float, float]], end: float | None = None
) -> list[float]:
    """Repos (s) après chaque longueur : chaque pause est rattachée à la fin de longueur la plus proche.

    Une pause qui tombe avant la fin de la 1re longueur (montre lancée puis attente) ou au niveau de la dernière
    (montre arrêtée après la fin) ne coupe rien et est ignorée.
    """
    n = len(durations)
    rests = [0.0] * n
    if not n or not pauses:
        return rests
    ends = np.cumsum(durations)
    # pause finale suivie d'une reprise sans longueur (moins d'une longueur médiane avant l'arrêt) : la nage
    # s'est arrêtée à cette pause ; le temps d'exercice d'après fausserait l'échelle
    last_at = max(at for at, _ in pauses)
    if end and end - last_at < float(np.median(durations)):
        end = last_at
    if end and abs(end / ends[-1] - 1) <= MAX_SCALE_GAP:
        ends = ends * (end / ends[-1])
    bounds = np.concatenate([[0.0], ends])  # 0 = début de séance, k = fin de la longueur k
    for at, length in pauses:
        k = int(np.argmin(np.abs(bounds - at)))
        if 1 <= k < n:
            rests[k - 1] += length
    return rests


def block_numbers(rests: list[float]) -> list[int]:
    """Numéro de bloc (1, 2, …) de chaque longueur : un nouveau bloc commence après chaque repos d'au moins
    `MIN_BLOCK_REST` secondes."""
    out, b = [], 1
    for r in rests:
        out.append(b)
        if r >= MIN_BLOCK_REST:
            b += 1
    return out

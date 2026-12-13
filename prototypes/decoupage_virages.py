"""Prototype : découpage du temps autour du mur, entre le dernier et le premier mouvement du bras gauche.

Quatre phases, bornées par des événements visibles au poignet :
  1. last_pull  : dernier retour aérien -> fin de la dernière traction (la main se calme)
  2. wall       : main calme -> bras tendu devant (arrivée, rotation, poussée : le contact du mur n'est pas visible)
  3. glide      : bras gauche tendu et immobile (coulée, ou bras droit qui tire) -> début de la 1re traction
  4. first_pull : début de la traction -> premier retour aérien

La posture de coulée (direction de la gravité dans le repère de la montre) est presque identique à chaque virage :
elle est apprise sur la séance, puis recherchée avant chaque première traction.
Seul l'accéléromètre est utilisé ; le gyroscope sert de contrôle indépendant (`gyro_glide`).
"""

import numpy as np
import pandas as pd

PHASES = ["last_pull", "wall", "glide", "first_pull"]
ACTIVE = 2.5  # m/s² : écart-type de |acc| sur 0,3 s au-dessus duquel la main tire dans l'eau
POSTURE = 35  # degrés : écart maximal à la posture de coulée
MAX_GAP = 15  # s : au-delà, c'est une pause et non un virage
MIN_GLIDE = 0.3  # s
BRIDGE = 0.3  # s : interruption plus courte = même coulée
MAX_FIRST_PULL = 2.5  # s entre la fin de la coulée et le premier retour aérien


def angle(v, ref):
    c = v @ ref / (np.linalg.norm(v, axis=1) * np.linalg.norm(ref) + 1e-9)
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def runs(mask, t, bridge=BRIDGE):
    """Plages (début, fin) où `mask` est vrai, interruptions < `bridge` s ignorées."""
    on = np.flatnonzero(mask)
    if not len(on):
        return []
    parts = np.split(on, np.flatnonzero(np.diff(t[on]) > bridge) + 1)
    return [(t[p[0]], t[p[-1]]) for p in parts]


def glide_posture(posture, t, turns):
    """Posture médiane de la séance juste avant les premières tractions, affinée sur les points qui s'en approchent."""
    v = np.concatenate([posture[(t > b - 2.5) & (t < b - 1.2)] for _, b in turns])
    ref = np.median(v, axis=0)
    for _ in range(5):
        ref = np.median(v[angle(v, ref) < POSTURE], axis=0)
    return ref


def break_down(acc, t, lengths, gyro=None):
    """Une ligne par virage : durée des phases en s (NaN si la coulée n'est pas trouvée ou si c'est une pause)."""
    act = pd.Series(np.linalg.norm(acc, axis=1)).rolling(30, center=True, min_periods=1).std().to_numpy()
    posture = pd.DataFrame(acc).rolling(20, center=True, min_periods=1).mean().to_numpy()
    all_turns = [(a[-1], b[0]) for a, b in zip(lengths, lengths[1:], strict=False)]
    turns = [(a, b) for a, b in all_turns if b - a <= MAX_GAP]
    ref = glide_posture(posture, t, turns)
    still = None if gyro is None else pd.Series(np.linalg.norm(gyro, axis=1)).rolling(20, center=True).mean().to_numpy()
    rows = []
    for n, (t0, t4) in enumerate(all_turns, 1):
        row = dict(turn=n, start=t0, gap=t4 - t0)
        rows.append(row)
        if t4 - t0 > MAX_GAP:
            continue
        i = np.flatnonzero((t > t0 + 0.5) & (t < t4))
        good = (angle(posture[i], ref) < POSTURE) & (act[i] < ACTIVE)
        found = [(a, b) for a, b in runs(good, t[i]) if b - a >= MIN_GLIDE and t4 - b <= MAX_FIRST_PULL]
        if not found:
            continue
        t2, t3 = max(found, key=lambda r: r[1] - r[0])
        # fin de la dernière traction : dernière activité forte dans les 2,5 premières secondes
        pull = np.flatnonzero((act[i] > ACTIVE) & (t[i] < min(t0 + 2.5, t2)))
        t1 = t[i[pull[-1]]] if len(pull) else t0 + 0.5
        row.update(last_pull=t1 - t0, wall=t2 - t1, glide=t3 - t2, first_pull=t4 - t3)
        if still is not None:
            calm = [(a, b) for a, b in runs(still[i] < 2.0, t[i]) if b > t2 and a < t3]
            row["gyro_glide"] = sum(b - a for a, b in calm)
    return pd.DataFrame(rows), ref


def page(rec, r, lengths, out):
    """Barres empilées par longueur (nage, mur, coulée) et évolution du mur et de la coulée."""
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    w = r[r.glide.notna()].copy()
    span = {n: s[-1] - s[0] for n, s in enumerate(lengths, 1)}
    w["swim"] = w.turn.map(span) + w.last_pull + w.first_pull
    k = len(lengths) // 3
    thirds = [("First third", w[w.turn <= k]), ("Middle third", w[(w.turn > k) & (w.turn <= len(lengths) - k)])]
    thirds.append(("Last third", w[w.turn > len(lengths) - k]))
    series = [
        ("swim", "Swimming", "#257de0"),
        ("wall", "Arrival, turn and push", "#f47230"),
        ("glide", "Left arm extended", "#00b894"),
    ]
    fig = make_subplots(
        rows=3,
        cols=1,
        row_heights=[0.42, 0.38, 0.2],
        vertical_spacing=0.09,
        specs=[[{}], [{}], [{"type": "table"}]],
        subplot_titles=(
            "Time per length (each length with the turn that follows it)",
            "Around the wall: each turn and 9-turn average",
            "Average seconds per length",
        ),
    )
    for col, name, color in series:
        tip = name + ": %{y:.1f} s<extra>Length %{x}</extra>"
        bar = dict(color=color, line=dict(color="#ffffff", width=1))
        fig.add_bar(x=w.turn, y=w[col], name=name, marker=bar, hovertemplate=tip, row=1, col=1)
        if col != "swim":
            dots = dict(color=color, size=8, opacity=0.35)
            roll = w[col].rolling(9, center=True, min_periods=3).mean()
            opt = dict(x=w.turn, showlegend=False)
            fig.add_scatter(y=w[col], mode="markers", marker=dots, hovertemplate=tip, **opt, row=2, col=1)
            line = dict(color=color, width=2)
            fig.add_scatter(y=roll, mode="lines", line=line, hoverinfo="skip", **opt, row=2, col=1)
    cells = [[n for n, _ in thirds]] + [[f"{g[c].mean():.1f}" for _, g in thirds] for c, _, _ in series]
    fig.add_trace(
        go.Table(
            header=dict(values=[""] + [n for _, n, _ in series], align="left"), cells=dict(values=cells, align="left")
        ),
        row=3,
        col=1,
    )
    fig.update_yaxes(title="Seconds", gridcolor="#e8e8e8", zeroline=False)
    fig.update_yaxes(rangemode="tozero", row=2, col=1)
    fig.update_xaxes(title="Length", showgrid=False, zeroline=False)
    missing = len(r) - len(w)
    fig.update_layout(
        barmode="stack",
        bargap=0.1,
        template="plotly_white",
        height=1150,
        width=1000,
        font=dict(family="system-ui, sans-serif", color="#191919"),
        title=f"Length breakdown, {rec[6:8]}/{rec[4:6]}/{rec[:4]}<br><sup>Left wrist only; prototype, not checked on "
        f"video. {missing} turn(s) left out (pause or glide not found).</sup>",
        legend=dict(orientation="h", y=1.06, x=0),
        margin=dict(t=150),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(out, include_plotlyjs=True)
    for name, g in thirds:
        print(f"  {name:12} n={len(g):3}", {c: round(g[c].mean(), 2) for c in ["swim", *PHASES]})


def main(recs):
    from rythme_longueurs import DATA, find_lengths, find_strokes

    for rec in recs:
        d = pd.read_parquet(DATA / "parquet" / f"{rec}.parquet")
        t = (d.t_epoch_ns - d.t_epoch_ns.iloc[0]).to_numpy() / 1e9
        lengths = find_lengths(find_strokes(d.gy.ffill().bfill().to_numpy(float), t))
        r, _ = break_down(d[["ax", "ay", "az"]].ffill().bfill().to_numpy(float), t, lengths)
        out = DATA / "swim" / "prototypes" / f"virages_{rec}.html"
        print(f"\n{rec} : {r.glide.notna().sum()} virages découpés sur {(r.gap <= MAX_GAP).sum()} -> {out}")
        page(rec, r, lengths, out)


if __name__ == "__main__":
    import sys

    main(sys.argv[1:] or ["20261207_171912", "20261209_125445", "20261212_095643"])

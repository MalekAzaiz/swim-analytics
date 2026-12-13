"""Prototype : retour aérien du bras gauche, mouvement par mouvement (baromètre + gyroscope, format >= 2).

- air     : temps hors de l'eau (s) ; la pression revient au niveau de l'air quand la montre sort
- share   : part du cycle hors de l'eau (%)
- spread  : irrégularité du geste dans la longueur (%) : écart de la rotation du poignet à la moyenne de la longueur
- peak    : vitesse de rotation maximale du poignet (rad/s)

C'est la montre qui est vue, pas la main : sortie et entrée sont celles du poignet.
Le premier et le dernier mouvement de chaque longueur sont exclus (poussée, arrivée au mur).
"""

import sys

import numpy as np
import pandas as pd
from plotly.subplots import make_subplots
from rythme_longueurs import BLUE, DATA, INK, ORANGE, find_lengths, find_strokes

OUT_OF_WATER = 5.0  # hPa au-dessus du niveau de l'air (~5 cm d'eau)
HALF = 1.1  # s de part et d'autre du pic de rotation
GRID = np.linspace(0, 1, 50)  # retour aérien ramené à une durée commune
KPIS = [
    ("air", "Time above water (s)", ".2f"),
    ("share", "Share of the cycle above water (%)", ".1f"),
    ("spread", "Stroke-to-stroke irregularity (%)", ".1f"),
    ("peak", "Peak wrist rotation (rad/s)", ".1f"),
]


def air_level(p):
    """Niveau de l'air : bas de la pression sur une minute (suit la météo et la dérive du capteur)."""
    return pd.Series(p).rolling(600, center=True, min_periods=50).quantile(0.1).to_numpy()


def above_water(tb, over, at, limit=OUT_OF_WATER):
    """(sortie, entrée) autour de l'instant `at`, interpolées entre deux mesures ; None si introuvable."""
    m = np.flatnonzero(np.abs(tb - at) < HALF)
    if len(m) < 5:
        return None
    x, q = tb[m], over[m]
    lo = hi = int(np.argmin(np.abs(x - at)))
    if q[lo] > limit:
        return None
    while lo > 0 and q[lo - 1] <= limit:
        lo -= 1
    while hi < len(q) - 1 and q[hi + 1] <= limit:
        hi += 1
    if lo == 0 or hi == len(q) - 1:
        return None
    return np.interp(limit, [q[lo], q[lo - 1]], [x[lo], x[lo - 1]]), np.interp(
        limit, [q[hi], q[hi + 1]], [x[hi], x[hi + 1]]
    )


def recoveries(lengths, t, gyro, tb, p, limit=OUT_OF_WATER):
    """Une ligne par mouvement."""
    over = p - air_level(p)
    speed = np.linalg.norm(gyro, axis=1)
    rows, shapes = [], []
    for n, s in enumerate(lengths, 1):
        for j in range(1, len(s) - 1):
            row = dict(length=n, stroke=j + 1, cycle=(s[j + 1] - s[j - 1]) / 2)
            w = above_water(tb, over, s[j], limit)
            shape = np.full((len(GRID), 3), np.nan)
            if w:
                i = np.flatnonzero((t >= w[0]) & (t <= w[1]))
                at = w[0] + GRID * (w[1] - w[0])
                shape = np.c_[tuple(np.interp(at, t[i], gyro[i, k]) for k in range(3))]
                row.update(air=w[1] - w[0], peak=speed[i].max())
            rows.append(row)
            shapes.append(shape)
    r, shapes = pd.DataFrame(rows), np.array(shapes)
    r["share"] = 100 * r.air / r.cycle
    r["spread"] = np.nan
    for _, g in r[r.air.notna()].groupby("length"):
        if len(g) >= 5:
            v = shapes[g.index]
            mean = v.mean(axis=0)
            r.loc[g.index, "spread"] = 100 * np.sqrt(((v - mean) ** 2).sum(axis=(1, 2)) / (mean**2).sum())
    return r


def page(rec, per, n, out):
    k = n // 3
    first, last = per[per.index <= k], per[per.index > n - k]
    fig = make_subplots(
        rows=5,
        cols=1,
        row_heights=[0.16, 0.21, 0.21, 0.21, 0.21],
        vertical_spacing=0.06,
        subplot_titles=["Average stroke cycle: above and below water (s)"] + [name for _, name, _ in KPIS],
    )
    names = [f"Lengths {n - k + 1}–{n}", f"Lengths 1–{k}"]
    air = [last.air.mean(), first.air.mean()]
    water = [g.cycle.mean() - g.air.mean() for g in (last, first)]
    for val, name, color in ((air, "Above water", BLUE), (water, "Below water", ORANGE)):
        fig.add_bar(
            x=val,
            y=names,
            orientation="h",
            name=name,
            text=[f"{v:.2f} s" for v in val],
            marker=dict(color=color, line=dict(color="#ffffff", width=2)),
            hovertemplate=name + ": %{x:.2f} s<extra>%{y}</extra>",
            row=1,
            col=1,
        )
    for i, (c, _, f) in enumerate(KPIS, 2):
        tip = "Length %{x}: %{y:" + f + "}<extra></extra>"
        dots, line = dict(color=BLUE, size=8, opacity=0.35), dict(color=BLUE, width=2)
        fig.add_scatter(
            x=per.index, y=per[c], mode="markers", marker=dots, showlegend=False, hovertemplate=tip, row=i, col=1
        )
        roll = per[c].rolling(9, center=True, min_periods=3).mean()
        fig.add_scatter(x=per.index, y=roll, mode="lines", line=line, showlegend=False, hoverinfo="skip", row=i, col=1)
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_xaxes(title="Length", row=5, col=1)
    fig.update_yaxes(gridcolor="#e8e8e8", zeroline=False)
    fig.update_layout(
        barmode="stack",
        template="plotly_white",
        height=1500,
        width=1000,
        font=dict(family="system-ui, sans-serif", color=INK),
        title=f"Arm recovery, {rec[6:8]}/{rec[4:6]}/{rec[:4]}<br><sup>Left wrist (the watch, not the hand). Dots: one "
        "length; line: 9-length average. Prototype, not checked on video.</sup>",
        legend=dict(orientation="h", y=1.05, x=0, traceorder="normal"),
        margin=dict(t=150, l=110),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(out, include_plotlyjs=True)


def load(rec):
    d = pd.read_parquet(DATA / "parquet" / f"{rec}.parquet")
    b = pd.read_parquet(DATA / "parquet" / f"{rec}_baro.parquet")
    t0 = d.t_epoch_ns.iloc[0]
    t, tb = (d.t_epoch_ns - t0).to_numpy() / 1e9, (b.t_epoch_ns - t0).to_numpy() / 1e9
    gyro = d[["gx", "gy", "gz"]].ffill().bfill().to_numpy(float)
    return find_lengths(find_strokes(gyro[:, 1], t)), t, gyro, tb, b.hpa.to_numpy(float)


def main(recs):
    for rec in recs:
        if not (DATA / "parquet" / f"{rec}_baro.parquet").exists():
            print(f"\n{rec} : pas de baromètre (format 1), séance ignorée")
            continue
        data = load(rec)
        r, n = recoveries(*data), len(data[0])
        per = r.groupby("length")[["cycle", "air", "share", "spread", "peak"]].mean()
        out = DATA / "swim" / "prototypes" / f"retour_aerien_{rec}.html"
        page(rec, per, n, out)
        print(f"\n{rec} : {r.air.notna().mean():.1%} des {len(r)} mouvements mesurés -> {out}")
        k, rng = n // 3, np.random.default_rng(0)
        for c in per:
            a, b = (per[c][per.index <= k].dropna().to_numpy(), per[c][per.index > n - k].dropna().to_numpy())
            boot = [rng.choice(b, len(b)).mean() - rng.choice(a, len(a)).mean() for _ in range(4000)]
            lo, hi = np.percentile(boot, [2.5, 97.5])
            print(
                f"  {c:7} {a.mean():6.2f} -> {b.mean():6.2f}  écart {b.mean() - a.mean():+.2f} [{lo:+.2f} ; {hi:+.2f}]"
            )


if __name__ == "__main__":
    main(sys.argv[1:] or ["20261207_171912", "20261209_125445", "20261212_095643"])

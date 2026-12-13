"""Prototype (hors dashboard) : longueurs et mouvements détectés dans le gyroscope, puis rythme mouvement par mouvement.

Usage : uv run python prototypes/rythme_longueurs.py [<séance> …]
Lit `$TRAINING_DATA_DIR/processed/parquet/`, écrit une page HTML par séance dans `processed/swim/prototypes/`.
Samsung (`processed/trimmed/`) ne sert qu'à la comparaison et à borner la recherche.
"""

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.subplots import make_subplots

DATA = Path(os.environ.get("TRAINING_DATA_DIR", Path.home() / "TrainingData")) / "processed"
MIN_PEAK = 5.0  # rad/s : rotation du poignet au retour aérien du bras
MIN_CYCLE = 1.0  # s entre deux mouvements
GAP = 1.5  # × cycle local : au-delà, coupure candidate (virage)
BLUE, ORANGE, INK, MUTED = "#257de0", "#f47230", "#191919", "#666666"


def lowpass(y, t, fc=3.0):
    f = np.fft.rfft(y)
    f[np.fft.rfftfreq(len(y), np.median(np.diff(t))) > fc] = 0
    return np.fft.irfft(f, len(y))


def find_strokes(gy, t):
    z = -lowpass(gy, t)
    keep = []
    for j in np.flatnonzero((z[1:-1] > z[:-2]) & (z[1:-1] >= z[2:]) & (z[1:-1] > MIN_PEAK)) + 1:
        if keep and t[j] - t[keep[-1]] < MIN_CYCLE:
            if z[j] > z[keep[-1]]:
                keep[-1] = j
        else:
            keep.append(j)
    return t[keep]


def find_lengths(ts):
    """Groupes de mouvements, un par longueur : coupe aux trous, puis recolle les morceaux et recoupe les doubles."""
    gaps = np.diff(ts)
    cycle = pd.Series(gaps).rolling(31, center=True, min_periods=1).median().to_numpy()
    segs = [list(s) for s in np.split(ts, np.flatnonzero(gaps > GAP * cycle) + 1)]
    typical = np.median([len(s) for s in segs if len(s) > 5])
    # morceaux : recollés au voisin le plus proche si le total reste celui d'une longueur, sinon gestes parasites
    i = 0
    while i < len(segs):
        if len(segs[i]) < 0.75 * typical:
            near = [
                (segs[max(i, j)][0] - segs[min(i, j)][-1], j)
                for j in (i - 1, i + 1)
                if 0 <= j < len(segs) and len(segs[i]) + len(segs[j]) <= 1.25 * typical
            ]
            near = [(g, j) for g, j in near if g < 10 and len(segs[i]) + len(segs[j]) >= 0.75 * typical]
            # un geste isolé à côté d'une longueur déjà complète est un parasite
            near = [(g, j) for g, j in near if len(segs[j]) < 0.9 * typical]
            if near:
                a, b = sorted((i, min(near)[1]))
                segs[a : b + 1] = [segs[a] + segs[b]]
                i = max(a - 1, 0)
            else:
                del segs[i]
            continue
        i += 1
    out = []
    for s in segs:
        if len(s) > 1.6 * typical:  # virage trop rapide pour le seuil : plus grand trou au milieu
            g = np.diff(s)
            mid = np.arange(int(0.3 * len(s)), int(0.7 * len(s)))
            k = mid[np.argmax(g[mid])] + 1
            out += [s[:k], s[k:]]
        else:
            out.append(s)
    return [np.array(s) for s in out]


def heading_flips(d, t, lengths):
    """Contrôle indépendant : part des virages où l'axe de l'avant-bras change de sens (vecteur de rotation)."""
    if "qx" not in d or d.qx.isna().all():
        return None
    x, y, z, w = d[["qx", "qy", "qz", "qw"]].ffill().bfill().to_numpy().T
    v = np.c_[2 * (x * y - z * w), 1 - 2 * (x * x + z * z)]
    ok = []
    for a, b in zip(lengths, lengths[1:], strict=False):
        before = v[(t > a[-1] - 8) & (t < a[-1])].mean(axis=0)
        after = v[(t > b[0]) & (t < b[0] + 8)].mean(axis=0)
        ok.append(before @ after < 0)
    return np.mean(ok)


def page(rec, lengths, out):
    n, width = len(lengths), max(map(len, lengths)) - 1
    cyc = np.full((n, width), np.nan)
    for i, s in enumerate(lengths):
        cyc[i, : len(s) - 1] = np.diff(s)
    med = np.nanmedian(cyc)
    dev = (cyc / med - 1) * 100
    num = np.arange(1, n + 1)
    rate = 60 / np.nanmean(cyc, axis=1)
    cv = np.nanstd(cyc, axis=1, ddof=1) / np.nanmean(cyc, axis=1) * 100
    third = n // 3
    fig = make_subplots(
        rows=3,
        cols=1,
        row_heights=[0.6, 0.2, 0.2],
        vertical_spacing=0.07,
        subplot_titles=(
            f"Each stroke vs the session median ({med:.2f} s per cycle)",
            "Stroke rate per length (cycles/min)",
            "Average stroke by position in the length: first third vs last third",
        ),
    )
    fig.add_heatmap(
        z=dev,
        x=np.arange(1, width + 1),
        y=num,
        customdata=cyc,
        zmid=0,
        zmin=-20,
        zmax=20,
        colorscale=[[0, "#dc3c3d"], [0.5, "#efefef"], [1, "#1b64be"]],
        xgap=1,
        ygap=1,
        colorbar=dict(title="Cycle time", ticksuffix=" %", len=0.5, y=0.76),
        hovertemplate="Length %{y}, stroke %{x}<br>%{customdata:.2f} s (%{z:+.0f} %)<extra></extra>",
        row=1,
        col=1,
    )
    roll = pd.Series(rate).rolling(5, center=True, min_periods=1).mean()
    fig.add_scatter(x=num, y=rate, mode="markers", marker=dict(color=BLUE, size=8, opacity=0.35), name="Length",
                    customdata=cv,
                    hovertemplate="Length %{x}: %{y:.1f}/min, variation %{customdata:.1f} %<extra></extra>",
                    showlegend=False, row=2, col=1)  # fmt: skip
    fig.add_scatter(x=num, y=roll, mode="lines", line=dict(color=BLUE, width=2), showlegend=False,
                    hoverinfo="skip", row=2, col=1)  # fmt: skip
    for part, color, name in (
        (cyc[:third], BLUE, f"Lengths 1–{third}"),
        (cyc[-third:], ORANGE, f"Lengths {n - third + 1}–{n}"),
    ):
        pos = np.flatnonzero((~np.isnan(part)).sum(axis=0) >= 0.5 * third)
        fig.add_scatter(x=pos + 1, y=np.nanmean(part[:, pos], axis=0), mode="lines+markers", name=name,
                        line=dict(color=color, width=2), marker_size=8,
                        hovertemplate="Stroke %{x}: %{y:.2f} s<extra>" + name + "</extra>", row=3, col=1)  # fmt: skip
    fig.update_yaxes(autorange="reversed", title="Length", row=1, col=1)
    fig.update_yaxes(title="Seconds per cycle", row=3, col=1)
    fig.update_xaxes(title="Stroke number in the length", row=1, col=1)
    fig.update_xaxes(title="Length", row=2, col=1)
    fig.update_xaxes(title="Stroke number in the length", row=3, col=1)
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#e8e8e8", zeroline=False)
    fig.update_layout(
        template="plotly_white",
        height=1500,
        width=1000,
        font=dict(family="system-ui, sans-serif", color=INK),
        title=f"Stroke rhythm, {rec[6:8]}/{rec[4:6]}/{rec[:4]}: {n} lengths, {sum(map(len, lengths))} strokes"
        "<br><sup>Red = quicker stroke, blue = slower. Left-arm cycles; prototype.</sup>",
        legend=dict(orientation="h", y=-0.05),
        margin=dict(t=110),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(out, include_plotlyjs=True)
    return fig, cyc, rate, cv


def main(recs):
    for rec in recs:
        d = pd.read_parquet(DATA / "parquet" / f"{rec}.parquet")
        ref = pd.read_csv(DATA / "trimmed" / f"{rec}_lengths.csv")
        t = (d.t_epoch_ns - d.t_epoch_ns.iloc[0]).to_numpy() / 1e9
        lengths = find_lengths(find_strokes(d.gy.ffill().bfill().to_numpy(float), t))
        counts = [len(s) for s in lengths]
        flips = heading_flips(d, t, lengths)
        print(f"\n{rec} : {len(lengths)} longueurs (Samsung {len(ref)})")
        print(f"  {sum(counts)} mouvements (Samsung {ref.strokes.sum()})")
        if len(lengths) == len(ref):
            e = np.abs(np.array(counts) - ref.strokes.to_numpy())
            print(f"  même longueur à ±1 mouvement : {(e <= 1).mean():.0%}, à ±2 : {(e <= 2).mean():.0%}")
        if flips is not None:
            print(f"  virages avec changement de sens : {flips:.0%}")
        out = DATA / "swim" / "prototypes" / f"rythme_{rec}.html"
        _, cyc, rate, cv = page(rec, lengths, out)
        k = len(lengths) // 3
        for name, sl in (("1er tiers", slice(0, k)), ("2e tiers", slice(k, -k)), ("3e tiers", slice(-k, None))):
            c = cyc[sl]
            first = np.nanmean(c[:, :3])
            last = np.mean([r[~np.isnan(r)][-3:].mean() for r in c])
            pairs = zip(lengths[sl], lengths[sl][1:], strict=False)
            turn = np.median([b[0] - a[-1] for a, b in pairs])
            print(
                f"  {name} : {rate[sl].mean():.1f}/min, variation {np.median(cv[sl]):.1f} %, "
                f"mvts {np.mean(counts[sl]):.1f}, cycle 3 premiers {first:.2f} s, 3 derniers {last:.2f} s, "
                f"trou au virage {turn:.1f} s"
            )
        print("  ", counts, "\n  ", out)


if __name__ == "__main__":
    main(sys.argv[1:] or ["20261207_171912", "20261209_125445", "20261212_095643"])

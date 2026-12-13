"""Prototype : comparer les séances sur 4 KPIs. 1 KPI = courbe dans le temps, 2 KPIs = nuage de points.

Usage : uv run streamlit run prototypes/comparaison.py
Lit le dernier export de `$TRAINING_DATA_DIR/raw/samsung/` et les enregistrements de `processed/parquet/`.
Rien n'est saisi ni stocké : tout est recalculé depuis les données.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from rythme_longueurs import BLUE, DATA, ORANGE, find_lengths, find_strokes  # noqa: E402

from swim_analytics.sources import samsung  # noqa: E402

DIST = 1500  # m : toutes les séances sont comparées sur la même distance
MAX_TURN = 15  # s : au-delà, c'est une pause et non un virage
KPIS = {
    "Allure (s /100 m)": ("allure", "1500 premiers mètres. Plus bas = plus rapide."),
    "Ralentissement (%)": (
        "ralentissement",
        "Dernier tiers vs premier, séance entière. Proche de 0 = régulier.",
    ),
    "Mouvements par longueur": ("mouvements", "1500 premiers mètres, bras de la montre. Cible du plan : 15 maximum."),
    "Temps au mur (s)": (
        "mur",
        "1500 premiers mètres, du dernier au premier mouvement du bras gauche (capteurs).",
    ),
}


def mmss(s):
    s = round(s)
    return f"{s // 60}:{s % 60:02d}"


def samsung_rows(data, export):
    """Une ligne par séance d'au moins 1500 m valides."""
    rows = []
    for s in data.sessions.itertuples():
        g = data.lengths[data.lengths.session == s.session]
        pace = g.duration * 100 / s.pool
        v = g[pace.between(80, 240) & (g.stroke_type == "freestyle")]  # mêmes bornes que le dashboard
        n = int(DIST / s.pool)
        if len(v) < n:
            continue
        head, k = v.head(n), len(v) // 3
        start = pd.Timestamp(s.session, tz="UTC")  # l'export Samsung est en UTC
        rows.append(
            dict(
                debut=start,
                fin=start + pd.Timedelta(seconds=float(g.duration.sum() + g.rest.sum())),
                date=start.tz_convert("Europe/Paris").tz_localize(None),
                distance=len(g) * s.pool,
                type="Continu" if g.block.max() == 1 else "Avec pauses",
                allure=head.duration.mean() * 100 / s.pool,
                ralentissement=100 * (v.duration.tail(k).mean() / v.duration.head(k).mean() - 1),
                mouvements=head.strokes.mean(),
                pool=s.pool,
                export=export,
            )
        )
    return pd.DataFrame(rows)


def wall_time(path, pool):
    """Temps moyen au mur sur les 1500 premiers mètres d'un enregistrement (NaN s'il est trop court)."""
    d = pd.read_parquet(path, columns=["t_epoch_ns", "gy"])
    t = (d.t_epoch_ns - d.t_epoch_ns.iloc[0]).to_numpy() / 1e9
    strokes = find_strokes(d.gy.ffill().bfill().to_numpy(float), t)
    n = int(DIST / pool)
    if len(strokes) < 5 * n:
        return np.nan
    lengths = find_lengths(strokes)
    if len(lengths) < n:
        return np.nan
    gaps = np.array([b[0] - a[-1] for a, b in zip(lengths[: n - 1], lengths[1:n], strict=True)])
    return gaps[gaps <= MAX_TURN].mean()


def recordings(folder):
    """Enregistrements de la montre avec leurs horaires."""
    out = []
    for f in sorted(folder.glob("*.parquet")):
        if f.stem.endswith(("_hr", "_baro")):
            continue
        e = pd.read_parquet(f, columns=["t_epoch_ns"]).t_epoch_ns
        out.append((f, pd.Timestamp(e.iloc[0], tz="UTC"), pd.Timestamp(e.iloc[-1], tz="UTC")))
    return out


def match(row, recs):
    """Enregistrement qui recouvre le plus la séance (au moins la moitié), sinon None."""
    best, share = None, 0.5
    for f, a, b in recs:
        s = (min(b, row.fin) - max(a, row.debut)) / (row.fin - row.debut)
        if s > share:
            best, share = f, s
    return best


@st.cache_data(show_spinner="Lecture des données…")
def load(export, stamp):
    df = samsung_rows(samsung.read(Path(export)), Path(export).name)
    recs = recordings(DATA / "parquet")
    files = [match(r, recs) for r in df.itertuples()]
    df["mur"] = [wall_time(f, p) if f else np.nan for f, p in zip(files, df.pool, strict=True)]
    df["enregistrement"] = [f.stem if f else "" for f in files]
    return df


def latest_export():
    found = [p for p in (DATA.parent / "raw" / "samsung").glob("*") if samsung.detect(p)]
    return max(found, key=lambda p: next(p.glob(samsung.EXERCISE_CSV)).name) if found else None


def fmt(values, col):
    return [mmss(v) if col == "allure" else f"{v:.1f}".replace(".", ",") for v in values]


def chart(df, names):
    cols = [KPIS[n][0] for n in names]
    one = len(cols) == 1
    fig = go.Figure()
    # une couleur et une ligne par type : on ne relie jamais un fractionné à une séance continue
    for kind, color in (("Continu", BLUE), ("Avec pauses", ORANGE)):
        g = df[df.type == kind]
        if g.empty:
            continue
        day = g.date.dt.strftime("%d/%m")
        tip = day + " · " + g.distance.astype(int).astype(str) + " m"
        for n, c in zip(names, cols, strict=True):
            tip = tip + "<br>" + n.split(" (")[0] + " : " + fmt(g[c], c)
        fig.add_scatter(
            x=g.date if one else g[cols[0]],
            y=g[cols[-1]],
            customdata=tip,
            hovertemplate="%{customdata}<extra></extra>",
            name=kind,
            mode="lines+markers" if one else "markers+text",
            text=None if one else day,
            textposition="top center",
            line=dict(color=color, width=2),
            marker=dict(color=color, size=10),
        )
    axes = [fig.update_yaxes] if one else [fig.update_xaxes, fig.update_yaxes]
    for axis, n, c in zip(axes, names, cols, strict=True):
        axis(title=n.replace("s /100 m", "min:s /100 m"), gridcolor="#e8e8e8", zeroline=False)
        if c == "allure" and len(df):
            ticks = np.arange(np.floor(df[c].min() / 5) * 5, df[c].max() + 5, 5)
            axis(tickvals=ticks, ticktext=[mmss(x) for x in ticks])
    if one:
        fig.update_xaxes(tickformat="%d/%m", showgrid=False)
    legend = dict(orientation="h", y=1.08, x=0)
    fig.update_layout(height=480, margin=dict(t=30, l=10, r=10, b=10), showlegend=df.type.nunique() > 1, legend=legend)
    return fig


def app():
    st.set_page_config(page_title="Comparer mes séances", layout="wide")
    st.title("Comparer mes séances")
    export = latest_export()
    if export is None:
        st.error(f"Aucun export Samsung dans {DATA.parent / 'raw' / 'samsung'}")
        return
    stamp = tuple(sorted((f.name, f.stat().st_mtime) for f in (DATA / "parquet").glob("*.parquet")))
    df = load(str(export), stamp)
    a, b = st.columns([3, 1])
    names = a.multiselect("KPI : 1 = courbe, 2 = nuage de points", list(KPIS), [next(iter(KPIS))], max_selections=2)
    kind = b.selectbox("Séances", ["Continu", "Avec pauses", "Toutes"])
    if not names:
        st.info("Choisis un ou deux KPIs.")
        return
    cols = [KPIS[n][0] for n in names]
    kept = df if kind == "Toutes" else df[df.type == kind]
    shown = kept.dropna(subset=cols)
    for n in names:
        st.caption(f"**{n}** : {KPIS[n][1]}")
    if len(shown) < len(kept):
        st.caption(f"{len(kept) - len(shown)} séance(s) sans cette mesure (pas d'enregistrement de la montre).")
    st.plotly_chart(chart(shown, names), width="stretch")
    with st.expander("Données et provenance"):
        table = kept.sort_values("date", ascending=False).assign(allure=lambda x: x.allure.map(mmss))
        show = ["date", "distance", "type", "allure", "ralentissement", "mouvements", "mur", "enregistrement", "export"]
        st.dataframe(table[show].round(dict(ralentissement=1, mouvements=1, mur=1)), hide_index=True)


if __name__ == "__main__":
    app()

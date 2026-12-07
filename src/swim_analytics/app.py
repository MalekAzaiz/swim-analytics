"""Dashboard natation piscine — lancer : uv run streamlit run src/swim_analytics/app.py"""

from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from swim_analytics import sources
from swim_analytics.kpis import MAX_PACE_S, MIN_PACE_S, SPLITS, compute, fmt_pace, hr_decoupling, hr_zones

DATA_DIR = Path(__file__).resolve().parents[2] / "data"  # racine du projet

st.set_page_config(page_title="Natation — analyse", page_icon="🏊", layout="wide")
BLUE, ORANGE, GREY = "#2563eb", "#ea580c", "#9ca3af"
HR_NOTE = "⚠️ FC mesurée au poignet dans l'eau : **indicative**, souvent peu fiable."


@st.cache_data
def get_data(path: str, mtime: float):
    return compute(sources.read(Path(path)))


export = sources.latest_export(DATA_DIR)
S, L, HR = get_data(str(export), export.stat().st_mtime)
st.sidebar.caption(f"Source : {sources.detect(export).NAME} · export `{export.name}`")
st.sidebar.caption(f"{len(S)} séances · longueurs hors {fmt_pace(MIN_PACE_S)}–{fmt_pace(MAX_PACE_S)} /100 m exclues")


def pace_axis(fig, row=None):
    vals = range(60, 300, 5)
    kw = dict(tickvals=list(vals), ticktext=[fmt_pace(v) for v in vals], autorange="reversed")
    fig.update_yaxes(**kw, row=row, col=1) if row else fig.update_yaxes(**kw)
    return fig


def trend(df, y, title, fmt=None, pace=False):
    fig = px.line(df, x="date", y=y, markers=True, title=title)
    fig.update_traces(
        line=dict(color=BLUE, width=2),
        marker=dict(size=9, line=dict(color="white", width=2)),
        customdata=df[["session"]].assign(v=df[y].map(fmt) if fmt else df[y].round(2)),
        hovertemplate="%{customdata[0]}<br>%{customdata[1]}<extra></extra>",
    )
    fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title=None, yaxis_title=None)
    return pace_axis(fig) if pace else fig


tab_gen, tab_det = st.tabs(["📊 Général", "🔍 Détail séance"])

# ---------------- Onglet général ----------------
with tab_gen:
    first, last = S.iloc[0], S.iloc[-1]
    c = st.columns(6)
    c[0].metric("Séances", len(S))
    c[1].metric("Distance totale", f"{S.distance.sum() / 1000:.1f} km")
    c[2].metric(
        "Allure dernière séance",
        fmt_pace(last.pace_100) + " /100m",
        f"{last.pace_100 - first.pace_100:+.0f} s vs 1re",
        delta_color="inverse",
    )
    c[3].metric("SWOLF dernière séance", f"{last.swolf:.1f}", f"{last.swolf - first.swolf:+.1f}", delta_color="inverse")
    c[4].metric("Distance / mouvement", f"{last.dps:.2f} m", f"{last.dps - first.dps:+.2f}")
    c[5].metric("Meilleur 1000 m", fmt_pace(S.best_1000.min()))

    a, b = st.columns(2)
    a.plotly_chart(
        trend(S, "pace_100", "Allure moyenne (/100 m) — plus haut = plus rapide", fmt_pace, pace=True),
        width="stretch",
        key="chart1",
    )
    b.plotly_chart(
        trend(S, "swolf", "SWOLF moyen (temps + mouvements par longueur) — plus bas = mieux"),
        width="stretch",
        key="chart2",
    )
    a, b = st.columns(2)
    a.plotly_chart(trend(S, "dps", "Distance par mouvement (m) — glisse"), width="stretch", key="chart3")
    b.plotly_chart(trend(S, "stroke_rate", "Fréquence de nage (mouvements / min)"), width="stretch", key="chart4")

    a, b = st.columns(2)
    w = S.groupby("week").agg(distance=("distance", "sum"), seances=("session", "count")).reset_index()
    fig = px.bar(w, x="week", y="distance", title="Volume hebdomadaire (m)", text="seances")
    fig.update_traces(marker_color=BLUE, texttemplate="%{text} séance(s)", textposition="outside")
    fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title=None, yaxis_title=None)
    a.plotly_chart(fig, width="stretch", key="chart5")
    b.plotly_chart(
        trend(S, "fade", "Perte d'allure : dernier quart vs premier quart (+ = ralentit)", lambda v: f"{v:+.1%}"),
        width="stretch",
        key="chart6",
    )

    st.subheader("Records (meilleurs enchaînements de longueurs)")
    rec = {
        f"{d} m": fmt_pace(S[f"best_{d}"].min()) + f"  ({S.loc[S[f'best_{d}'].idxmin(), 'session'][:10]})"
        if S[f"best_{d}"].notna().any()
        else "–"
        for d in SPLITS
    }
    for col, (k, v) in zip(st.columns(len(rec)), rec.items(), strict=True):
        col.metric(k, v.split("  ")[0], v.split("  ")[1] if "  " in v else None, delta_color="off")
    st.caption("Temps total des longueurs consécutives (virages inclus), pas des efforts maximaux.")

    with st.expander("Fréquence cardiaque (indicatif)"):
        st.markdown(HR_NOTE)
        a, b = st.columns(2)
        a.plotly_chart(trend(S, "hr_mean", "FC moyenne (bpm)"), width="stretch", key="chart7")
        fig = px.scatter(S, x="hr_mean", y="pace_100", text=S.session.str[5:10], title="FC moyenne vs allure")
        fig.update_traces(marker=dict(color=BLUE, size=10), textposition="top center")
        fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title="FC moy.", yaxis_title=None)
        b.plotly_chart(pace_axis(fig), width="stretch", key="chart8")

    st.subheader("Tableau des séances")
    t = S[
        [
            "session",
            "distance",
            "swim_min",
            "pace_100",
            "best_100",
            "swolf",
            "strokes",
            "dps",
            "stroke_rate",
            "cv",
            "fade",
            "hr_mean",
            "rejected",
        ]
    ].copy()
    for col in ("pace_100", "best_100"):
        t[col] = t[col].map(fmt_pace)
    st.dataframe(
        t.rename(
            columns={
                "session": "Séance",
                "distance": "Distance (m)",
                "swim_min": "Nage (min)",
                "pace_100": "Allure /100",
                "best_100": "Meilleur 100",
                "swolf": "SWOLF",
                "strokes": "Mvts/lg",
                "dps": "m/mvt",
                "stroke_rate": "Mvts/min",
                "cv": "Irrégularité",
                "fade": "Perte fin",
                "hr_mean": "FC moy*",
                "rejected": "Lg exclues",
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={
            "Irrégularité": st.column_config.NumberColumn(format="percent"),
            "Perte fin": st.column_config.NumberColumn(format="percent"),
            "Nage (min)": st.column_config.NumberColumn(format="%.1f"),
            "SWOLF": st.column_config.NumberColumn(format="%.1f"),
            "Mvts/lg": st.column_config.NumberColumn(format="%.1f"),
            "m/mvt": st.column_config.NumberColumn(format="%.2f"),
            "Mvts/min": st.column_config.NumberColumn(format="%.1f"),
        },
    )

# ---------------- Onglet détail ----------------
with tab_det:
    sid = st.selectbox("Séance", S.session[::-1].tolist())
    s = S[S.session == sid].iloc[0]
    lg = L[L.session == sid]
    v = lg[lg.valid]
    h = HR[HR.session == sid]
    avg = S[S.session != sid]

    c = st.columns(6)
    c[0].metric("Distance", f"{s.distance:.0f} m")
    c[1].metric("Temps de nage", f"{s.swim_min:.0f} min", f"repos {s.rest_min:.1f} min", delta_color="off")
    c[2].metric(
        "Allure moy.", fmt_pace(s.pace_100), f"{s.pace_100 - avg.pace_100.mean():+.0f} s vs moy.", delta_color="inverse"
    )
    c[3].metric("Meilleur 100 m", fmt_pace(s.best_100))
    c[4].metric("SWOLF", f"{s.swolf:.1f}", f"{s.swolf - avg.swolf.mean():+.1f} vs moy.", delta_color="inverse")
    c[5].metric("Distance / mvt", f"{s.dps:.2f} m", f"{s.dps - avg.dps.mean():+.2f} vs moy.")
    c = st.columns(6)
    c[0].metric("Mouvements / longueur", f"{s.strokes:.1f}")
    c[1].metric("Fréquence", f"{s.stroke_rate:.1f} mvt/min")
    c[2].metric("Irrégularité", f"{s.cv:.1%}", help="Écart-type / moyenne des temps par longueur")
    c[3].metric("Perte fin de séance", f"{s.fade:+.1%}", help="Dernier quart vs premier quart (+ = ralentit)")
    c[4].metric("2e moitié / 1re", f"{s.split_ratio:.3f}", help="< 1 : negative split (finit plus vite)")
    c[5].metric("Longueurs exclues", int(s.rejected))

    # allure par longueur
    fig = go.Figure()
    fig.add_bar(
        x=v.n,
        y=v.pace_100,
        marker_color=BLUE,
        name="Allure",
        customdata=v[["strokes", "swolf"]].assign(p=v.pace_100.map(fmt_pace)),
        hovertemplate=(
            "Longueur %{x}<br>%{customdata[2]} /100m<br>"
            "%{customdata[0]} mvts · SWOLF %{customdata[1]:.0f}<extra></extra>"
        ),
    )
    roll = v.pace_100.rolling(4, center=True).mean()
    fig.add_scatter(
        x=v.n, y=roll, mode="lines", line=dict(color=GREY, width=2), name="Moyenne glissante 100 m", hoverinfo="skip"
    )
    bad = lg[~lg.valid]
    if len(bad):
        fig.add_scatter(
            x=bad.n,
            y=[v.pace_100.max()] * len(bad),
            mode="markers",
            name="Exclue (mauvaise détection)",
            marker=dict(symbol="x", color=ORANGE, size=10),
        )
    fig.update_layout(
        title="Allure par longueur (/100 m)",
        height=340,
        margin=dict(t=40, b=10, l=10, r=10),
        xaxis_title="Longueur",
        legend=dict(orientation="h", y=1.12, x=1, xanchor="right"),
    )
    fig.update_yaxes(
        range=[v.pace_100.max() + 5, v.pace_100.min() - 10],
        tickvals=list(range(60, 300, 10)),
        ticktext=[fmt_pace(x) for x in range(60, 300, 10)],
    )
    st.plotly_chart(fig, width="stretch", key="chart9")

    a, b = st.columns(2)
    fig = px.bar(v, x="n", y="strokes", title="Mouvements par longueur")
    fig.update_traces(marker_color=BLUE)
    fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title="Longueur", yaxis_title=None)
    fig.update_yaxes(range=[v.strokes.min() - 2, v.strokes.max() + 1])
    a.plotly_chart(fig, width="stretch", key="chart10")

    per100 = max(int(100 // s.pool), 1)  # longueurs par 100 m
    sp = v.assign(bloc=(v.n - 1) // per100 + 1).groupby("bloc").agg(t=("duration", "sum"), k=("n", "size"))
    sp = sp[sp.k == per100]
    fig = px.bar(sp.reset_index(), x="bloc", y="t", title="Temps par 100 m (splits)")
    fig.update_traces(
        marker_color=BLUE,
        customdata=sp.t.map(fmt_pace).values,
        hovertemplate="100 m n°%{x} : %{customdata}<extra></extra>",
    )
    fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title="100 m n°", yaxis_title=None)
    fig.update_yaxes(
        range=[sp.t.min() - 5, sp.t.max() + 3],
        tickvals=list(range(60, 300, 5)),
        ticktext=[fmt_pace(x) for x in range(60, 300, 5)],
    )
    b.plotly_chart(fig, width="stretch", key="chart11")

    st.subheader("Fréquence cardiaque (indicatif)")
    st.markdown(HR_NOTE)
    if h.empty:
        st.info("Pas de FC pour cette séance.")
    else:
        a, b = st.columns([2, 1])
        fig = px.line(h, x=h.t / 60, y="heart_rate", title="FC au fil de la séance (bpm)")
        fig.update_traces(line_color=ORANGE)
        fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title="Temps (min)", yaxis_title=None)
        a.plotly_chart(fig, width="stretch", key="chart12")
        z = hr_zones(h, s.hr_max_user).reset_index()
        z.columns = ["Zone", "Minutes"]
        fig = px.bar(z, x="Minutes", y="Zone", orientation="h", title=f"Temps par zone (FC max {s.hr_max_user:.0f})")
        fig.update_traces(marker_color=ORANGE, texttemplate="%{x:.0f} min", textposition="outside")
        fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), yaxis_title=None, xaxis_title=None)
        b.plotly_chart(fig, width="stretch", key="chart13")
        c = st.columns(3)
        c[0].metric("FC moyenne", f"{s.hr_mean:.0f} bpm")
        c[1].metric("FC max", f"{s.hr_max:.0f} bpm")
        c[2].metric(
            "Dérive allure/FC",
            f"{hr_decoupling(lg, h):+.1%}",
            help="Baisse du rapport vitesse/FC entre 1re et 2e moitié. > 5 % : fatigue ou mesure douteuse.",
        )

    with st.expander("Données brutes des longueurs"):
        st.dataframe(
            lg.assign(allure=lg.pace_100.map(fmt_pace))[
                ["n", "duration", "allure", "strokes", "swolf", "stroke_rate", "rest", "stroke_type", "valid"]
            ],
            hide_index=True,
            width="stretch",
        )

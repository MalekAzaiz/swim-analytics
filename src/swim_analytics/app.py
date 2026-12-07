"""Pool swimming dashboard — run: uv run streamlit run src/swim_analytics/app.py"""

import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from swim_analytics import sources
from swim_analytics.kpis import (
    MAX_PACE_S,
    MIN_DISTANCE,
    MIN_PACE_S,
    PROGRESS_KPIS,
    ROLLING,
    SPLITS,
    acwr_daily,
    analysed,
    compute,
    fmt_pace,
    hr_decoupling,
    hr_zones,
    normalize_kpis,
    recent_mean,
)

# dossier des exports : data/ à la racine du projet, ou la variable d'environnement SWIM_DATA_DIR
DATA_DIR = Path(os.environ.get("SWIM_DATA_DIR", Path(__file__).resolve().parents[2] / "data"))

st.set_page_config(page_title="Swim Analytics", page_icon="🏊", layout="wide")
BLUE, ORANGE, TEAL, PURPLE, GREY = "#2563eb", "#ea580c", "#0d9488", "#7c3aed", "#9ca3af"
LAYOUT = dict(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title=None, yaxis_title=None)
HR_NOTE = "⚠️ Wrist heart rate in water is **indicative only**: often unreliable."


@st.cache_data
def get_data(path: str, mtime: float):
    return compute(sources.read(Path(path)))


export, IS_DEMO = sources.export_or_demo(DATA_DIR)
ALL, L, HR = get_data(str(export), export.stat().st_mtime)  # toutes les séances : volume et charge
min_dist = st.sidebar.number_input(
    "Minimum analysed distance (m)",
    min_value=0,
    value=MIN_DISTANCE,
    step=100,
    help="Shorter sessions are excluded from comparisons and records, but count towards volume and workload.",
)
S = analysed(ALL, min_dist)
if S.empty:
    st.warning(f"No session of at least {min_dist} m.")
    st.stop()
if IS_DEMO:
    st.sidebar.info("🧪 **Demo data** — synthetic sessions. Put a Samsung Health export in `data/` to see your own.")
else:
    st.sidebar.caption(f"Source: {sources.detect(export).NAME} · export `{export.name}`")
st.sidebar.caption(
    f"{len(S)} / {len(ALL)} sessions analysed · lengths outside "
    f"{fmt_pace(MIN_PACE_S)}–{fmt_pace(MAX_PACE_S)} /100 m excluded"
)


def pace_axis(fig, row=None):
    vals = range(60, 300, 5)
    kw = dict(tickvals=list(vals), ticktext=[fmt_pace(v) for v in vals], autorange="reversed")
    # pas d'expression nue ici : la « magie » Streamlit afficherait la figure une 2e fois
    if row:
        kw |= dict(row=row, col=1)
    fig.update_yaxes(**kw)
    return fig


def trend(df, y, title, fmt=None, pace=False):
    fig = px.line(df, x="label", y=y, markers=True, title=title)
    fig.update_traces(
        line=dict(color=BLUE, width=2),
        marker=dict(size=9, line=dict(color="white", width=2)),
        customdata=df[["session"]].assign(v=df[y].map(fmt) if fmt else df[y].round(2)),
        hovertemplate="%{customdata[0]}<br>%{customdata[1]}<extra></extra>",
    )
    fig.update_layout(**LAYOUT)
    return pace_axis(fig) if pace else fig


KPI_FMT = {
    "pace_100": lambda v: fmt_pace(v) + " /100m",
    "swolf": lambda v: f"{v:.1f}",
    "dps": lambda v: f"{v:.2f} m",
    "fade": lambda v: f"{v:+.1%}",
    "stroke_fade": lambda v: f"{v:+.1%}",
}
KPI_COLORS = dict(zip(PROGRESS_KPIS, (BLUE, ORANGE, TEAL, PURPLE, "#db2777"), strict=True))
S["label"] = [f"#{i} {d:%d %b}" for i, d in enumerate(S.date, 1)]  # axe x : une séance = un cran

tab_key, tab_gen, tab_det = st.tabs(["🎯 Key metrics", "📊 Overview", "🔍 Session detail"])


def spark(col, fmt, lower_is_better, key, pace=False, tickformat=None):
    """Petite courbe d'un KPI par séance + tendance (moyenne glissante) en pointillé."""
    fig = go.Figure()
    fig.add_scatter(
        x=S.label,
        y=S[col],
        mode="lines+markers",
        line=dict(color=BLUE, width=2),
        marker=dict(size=6),
        customdata=S[col].map(fmt),
        hovertemplate="%{x} : %{customdata}<extra></extra>",
        showlegend=False,
    )
    fig.add_scatter(
        x=S.label,
        y=S[col].rolling(ROLLING, min_periods=1).mean(),
        mode="lines",
        line=dict(color=GREY, width=1.5, dash="dot"),
        hoverinfo="skip",
        showlegend=False,
    )
    fig.update_layout(**{**LAYOUT, "height": 200, "margin": dict(t=10, b=10, l=10, r=10)})
    fig.update_xaxes(showticklabels=False)
    if tickformat:
        fig.update_yaxes(tickformat=tickformat)
    if pace:
        pace_axis(fig)
    elif lower_is_better:
        fig.update_yaxes(autorange="reversed")  # haut = mieux
    st.plotly_chart(fig, width="stretch", key=key)


def recent_vs_start(col):
    """Moyenne des dernières séances vs des premières (même calcul que la commande swim-bilan)."""
    return recent_mean(S, col), recent_mean(S, col, first=True)


# ---------------- Onglet essentiel ----------------
with tab_key:
    st.caption(
        f"Goal: Olympic-distance triathlon swim (1500 m). Sessions ≥ {min_dist} m. "
        "Comparisons: mean of the last 3 sessions vs the first 3."
    )

    st.subheader("① Key metrics")
    c = st.columns(3)
    with c[0]:
        now, start = recent_vs_start("pace_100")
        st.metric(
            "Average pace /100 m",
            fmt_pace(now),
            f"{now - start:+.0f} s vs start",
            delta_color="inverse",
            help="What decides your race time. Top of the chart = faster.",
        )
        st.caption(f"Best 1500 m: **{fmt_pace(S.best_1500.min())}** (swim time, rest excluded)")
        spark("pace_100", fmt_pace, True, "k_pace", pace=True)
    with c[1]:
        now, start = recent_vs_start("dps")
        st.metric(
            "Distance per stroke",
            f"{now:.2f} m",
            f"{now - start:+.2f} m vs start",
            help="The best-established technique marker: more glide per stroke.",
        )
        st.caption("Your technique progress, the most reliable metric.")
        spark("dps", lambda v: f"{v:.2f} m", False, "k_dps")
    with c[2]:
        now, start = recent_vs_start("fade")
        st.metric(
            "End-of-session pace drop",
            f"{now:+.1%}",
            f"{(now - start) * 100:+.1f} pts vs start",
            delta_color="inverse",
            help="Last quarter vs first quarter. Close to 0 = pace held; + = slowing down.",
        )
        st.caption("Even pacing and endurance: get out of the water fresh for the bike.")
        spark("fade", lambda v: f"{v:+.1%}", True, "k_fade", tickformat="+.0%")

    st.subheader("② Context")
    c = st.columns(4)
    g = S.iloc[-1]
    c[0].metric(
        "Speed vs first session",
        f"{g.gain_speed * 100:+.1f} pts",
        f"stroke length {g.gain_dps * 100:+.1f} · stroke rate {g.gain_sr * 100:+.1f}",
        delta_color="off",
        help="Speed = stroke length × stroke rate; the points add up.",
    )
    now, start = recent_vs_start("stroke_fade")
    c[1].metric(
        "Technique fatigue",
        f"{now:+.1%}",
        f"{(now - start) * 100:+.1f} pts vs start",
        delta_color="inverse",
        help="Strokes per length: last quarter vs first. + = technique breaking down.",
    )
    c[2].metric(
        "Stroke rate (/min)",
        f"{S.stroke_rate.tail(3).mean():.1f}",
        f"{S.stroke_rate.tail(3).mean() - S.stroke_rate.head(3).mean():+.1f} vs start",
        delta_color="off",
        help="No better direction: read it together with distance per stroke.",
    )
    ac = acwr_daily(ALL)
    cur = ac.dropna(subset=["acwr"]).iloc[-1] if ac.acwr.notna().any() else None
    if cur is None:
        c[3].metric("Acute:chronic workload", "–", "after 28 days of history", delta_color="off")
    else:
        ok = 0.8 <= cur.acwr <= 1.3
        c[3].metric(
            "Acute:chronic workload",
            f"{cur.acwr:.2f}",
            "✅ safe zone" if ok else ("⚠️ sharp increase" if cur.acwr > 1.5 else "watch it"),
            delta_color="off",
            help="7-day volume ÷ 28-day weekly average. Safe zone 0.8–1.3.",
        )
    lever = g.gain_dps > 0 and g.gain_sr < 0
    if lever:
        st.info(
            "💡 Your speed comes from stroke length, but your stroke rate is dropping. Likely lever: keep that "
            "glide while raising the stroke rate a little (faster interval sets)."
        )

    st.subheader("③ Secondary")
    c = st.columns(4)
    now, start = recent_vs_start("swolf")
    c[0].metric(
        "SWOLF",
        f"{now:.1f}",
        f"{now - start:+.1f} vs start",
        delta_color="inverse",
        help="Partly overlaps pace and distance per stroke; its value as an efficiency measure is debated.",
    )
    c[1].metric("Record 100 m", fmt_pace(S.best_100.min()), help="Of little weight for a 1500 m.")
    c[2].metric("Record 400 m", fmt_pace(S.best_400.min()))
    c[3].metric(
        "Average HR (indicative)",
        f"{S.hr_mean.tail(3).mean():.0f} bpm",
        "unreliable wrist measurement",
        delta_color="off",
    )
    st.caption(
        "Going further: a CSS test (400 m + 200 m all-out) would give a target race pace; "
        "expect slightly slower times in open water than in the pool."
    )


# ---------------- Onglet général ----------------
with tab_gen:
    first, last = S.iloc[0], S.iloc[-1]
    c = st.columns(6)
    c[0].metric("Sessions", len(S))
    c[1].metric("Total distance", f"{ALL.distance.sum() / 1000:.1f} km", help="All sessions, short ones included")
    c[2].metric(
        "Last session pace /100 m",
        fmt_pace(last.pace_100),
        f"{last.pace_100 - first.pace_100:+.0f} s vs first",
        delta_color="inverse",
    )
    c[3].metric("Last session SWOLF", f"{last.swolf:.1f}", f"{last.swolf - first.swolf:+.1f}", delta_color="inverse")
    c[4].metric("Distance / stroke", f"{last.dps:.2f} m", f"{last.dps - first.dps:+.2f}")
    c[5].metric(
        "Best 1500 m",
        fmt_pace(S.best_1500.min()),
        help="Swim time over 1500 m of consecutive lengths, rest excluded (not a race time).",
    )

    # --- 1. Progression : KPIs au choix, superposés sur une échelle commune « mieux en haut » + cadence à côté
    st.subheader("Progression")
    k1, k2 = st.columns([4, 1])
    chosen = k1.multiselect(
        "Metrics",
        list(PROGRESS_KPIS),
        default=["pace_100", "swolf", "dps"],
        format_func=lambda c: PROGRESS_KPIS[c][0],
    )
    smooth = k2.checkbox(
        "Moving average",
        help=f"Trend: mean of the last {ROLLING} sessions, as a thin dotted line of the same colour.",
    )

    def add_trend(fig, x, y, color, group):
        if smooth:
            fig.add_scatter(
                x=x,
                y=y.rolling(ROLLING, min_periods=1).mean(),
                mode="lines",
                line=dict(color=color, width=1.5, dash="dot"),
                legendgroup=group,
                showlegend=False,
                hoverinfo="skip",
            )

    a, b = st.columns([3, 1])
    with a:
        if chosen:
            N = normalize_kpis(S, chosen)
            fig = go.Figure()
            for col in chosen:
                name = PROGRESS_KPIS[col][0]
                fig.add_scatter(
                    x=S.label,
                    y=N[col],
                    name=name,
                    legendgroup=col,
                    mode="lines+markers",
                    line=dict(color=KPI_COLORS[col], width=2),
                    marker=dict(size=8, line=dict(color="white", width=2)),
                    customdata=S[col].map(KPI_FMT[col]),
                    hovertemplate=name + " : %{customdata}<extra></extra>",
                )
                add_trend(fig, S.label, N[col], KPI_COLORS[col], col)
            fig.update_layout(
                **{**LAYOUT, "height": 400},
                hovermode="x unified",
                legend=dict(orientation="h", y=1.1, x=0),
            )
            fig.update_yaxes(
                range=[-0.08, 1.08],
                tickvals=[0, 1],
                ticktext=["worse", "best session"],
                zeroline=False,
            )
            st.plotly_chart(fig, width="stretch", key="chart_progress")
            st.caption(
                "Each metric is rescaled on its own: top = its best session, bottom = its worst "
                "(pace, SWOLF and fatigue metrics inverted). Actual values on hover."
            )
        else:
            st.info("Pick at least one metric.")
    with b:
        fig = go.Figure()
        fig.add_scatter(
            x=S.label,
            y=S.stroke_rate,
            mode="lines+markers",
            line=dict(color=GREY, width=2),
            marker=dict(size=7, line=dict(color="white", width=2)),
            hovertemplate="%{x}: %{y:.1f} strokes/min<extra></extra>",
            showlegend=False,
        )
        add_trend(fig, S.label, S.stroke_rate, GREY, "sr")
        fig.update_layout(**{**LAYOUT, "height": 400}, title="Stroke rate (strokes/min)")
        fig.update_xaxes(showticklabels=False)
        st.plotly_chart(fig, width="stretch", key="chart_sr")
        st.caption('No "better" direction: read it with distance per stroke (speed = stroke rate × stroke length).')

    # --- 2. Records et vitesse
    st.subheader("Records and speed")
    rec = {
        f"{d} m": (fmt_pace(S[f"best_{d}"].min()), S.loc[S[f"best_{d}"].idxmin(), "label"])
        for d in SPLITS
        if S[f"best_{d}"].notna().any()
    }
    for col, (k, (v, when)) in zip(st.columns(len(SPLITS)), rec.items(), strict=False):
        col.metric(k, v, when, delta_color="off")
    a, b = st.columns(2)
    fig = go.Figure()
    for d, color in zip(SPLITS, (BLUE, ORANGE, TEAL, PURPLE, GREY), strict=True):
        if S[f"best_{d}"].isna().all():
            continue
        pace = S[f"pr_{d}"] * 100 / d
        fig.add_scatter(
            x=S.label,
            y=pace,
            name=f"{d} m",
            mode="lines",
            line=dict(color=color, width=2, shape="hv"),
            customdata=pace.map(fmt_pace),
            hovertemplate=f"Best {d} m: %{{customdata}} /100m<extra></extra>",
        )
        new = S[S[f"is_pr_{d}"]]
        fig.add_scatter(
            x=new.label,
            y=new[f"best_{d}"] * 100 / d,
            mode="markers",
            showlegend=False,
            marker=dict(symbol="star", size=11, color=color, line=dict(color="white", width=1)),
            hoverinfo="skip",
        )
    fig.update_layout(
        **{**LAYOUT, "height": 360, "margin": dict(t=80, b=10, l=10, r=10)},
        title="Best times to date (pace /100 m) — ★ new record",
        legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0),
    )
    a.plotly_chart(pace_axis(fig), width="stretch", key="chart_pr")

    g = S.iloc[-1]
    fig = go.Figure()
    for col, name, color in (
        ("gain_speed", "Speed", GREY),
        ("gain_dps", "Stroke length", BLUE),
        ("gain_sr", "Stroke rate", ORANGE),
    ):
        fig.add_scatter(
            x=S.label,
            y=S[col] * 100,
            name=f"{name} ({g[col] * 100:+.1f})",
            mode="lines+markers",
            line=dict(color=color, width=2, dash="dot" if col == "gain_speed" else "solid"),
            marker=dict(size=8, line=dict(color="white", width=2)),
            hovertemplate=name + " %{y:+.1f} pts<extra></extra>",
        )
    fig.add_hline(y=0, line_color=GREY, line_width=1)
    fig.update_layout(
        **{**LAYOUT, "height": 360, "margin": dict(t=80, b=10, l=10, r=10)},
        title="Where does speed come from? (pts ≈ % vs first session)",
        legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0),
    )
    fig.update_yaxes(ticksuffix=" pts")
    b.plotly_chart(fig, width="stretch", key="chart_dec")
    st.caption(
        "Records: swim time over consecutive lengths (turns included, rest excluded, no rejected length in "
        "between), not maximal efforts. "
        "Speed = stroke length (distance per stroke) + stroke rate (strokes/min), in points that add up; "
        "a gain from stroke length is the best-established marker of technical progress."
    )

    # --- 3. Charge : volume hebdo et ratio aigu/chronique, même axe de dates
    st.subheader("Training load")
    ac = acwr_daily(ALL)
    cur = ac.dropna(subset=["acwr"]).iloc[-1] if ac.acwr.notna().any() else None
    a, b = st.columns([1, 3])
    with a:
        if cur is None:
            st.info("Ratio available after 28 days of history.")
        else:
            if 0.8 <= cur.acwr <= 1.3:
                zone = "✅ safe zone"
            elif cur.acwr > 1.5:
                zone = "⚠️ sharp increase"
            elif cur.acwr > 1.3:
                zone = "↗️ marked increase"
            else:
                zone = "↘️ load decreasing"
            st.metric(f"Acute:chronic workload ({cur.date:%d %b})", f"{cur.acwr:.2f}", zone, delta_color="off")
            st.metric("Last 7 days", f"{cur.acute_m:,.0f} m")
            st.metric("Weekly average (28 days)", f"{cur.chronic_m:,.0f} m")
        st.caption(
            "7-day volume ÷ 28-day weekly average, all sessions included. "
            "Guide: 0.8–1.3 safe zone; > 1.5 sharp increase."
        )
    w = ALL.groupby("week").agg(distance=("distance", "sum"), sessions=("session", "count")).reset_index()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.5, 0.5])
    fig.add_bar(
        x=w.week + pd.Timedelta(days=3),  # barre centrée sur la semaine
        y=w.distance,
        width=6 * 86_400_000,
        marker_color=BLUE,
        customdata=w.sessions,
        hovertemplate="Week of %{x|%d %b}: %{y:,.0f} m (%{customdata} sessions)<extra></extra>",
        row=1,
        col=1,
    )
    fig.add_hrect(y0=0.8, y1=1.3, fillcolor=TEAL, opacity=0.1, line_width=0, row=2, col=1)
    fig.add_hline(y=1.5, line_color=ORANGE, line_dash="dash", line_width=1, row=2, col=1)
    fig.add_scatter(
        x=ac.date,
        y=ac.acwr,
        mode="lines",
        line=dict(color=BLUE, width=2),
        hovertemplate="%{x|%d %b}: %{y:.2f}<extra></extra>",
        row=2,
        col=1,
    )
    fig.update_layout(**{**LAYOUT, "height": 420}, showlegend=False)
    fig.update_yaxes(title_text="Volume / week (m)", row=1, col=1)
    fig.update_yaxes(title_text="Acute:chronic", row=2, col=1)
    b.plotly_chart(fig, width="stretch", key="chart_load")

    with st.expander("Heart rate (indicative)"):
        st.markdown(HR_NOTE)
        st.plotly_chart(trend(S, "hr_mean", "Average heart rate (bpm)"), width="stretch", key="chart7")

        # FC vs allure : quadrants autour des médianes, couleur = ancienneté (sombre = ancienne, lumineux = récente)
        H = S.dropna(subset=["hr_mean", "pace_100"]).reset_index(drop=True)
        hr_mid, pace_mid = H.hr_mean.median(), H.pace_100.median()
        x0, x1 = H.hr_mean.min() - 4, H.hr_mean.max() + 4
        y_fast, y_slow = H.pace_100.min() - 2, H.pace_100.max() + 2
        fig = go.Figure()
        for xa, xb, ya, yb, color in (
            (x0, hr_mid, y_fast, pace_mid, TEAL),  # rapide + FC basse : la bonne case
            (hr_mid, x1, pace_mid, y_slow, ORANGE),  # lent + FC haute : à surveiller
        ):
            fig.add_shape(type="rect", x0=xa, x1=xb, y0=ya, y1=yb, fillcolor=color, opacity=0.07, line_width=0)
        fig.add_vline(x=hr_mid, line_color=GREY, line_width=1, line_dash="dot")
        fig.add_hline(y=pace_mid, line_color=GREY, line_width=1, line_dash="dot")
        for x, y, text, xanchor, yanchor in (
            (x0, y_fast, "↖ Efficient<br>fast, low HR", "left", "top"),
            (x1, y_fast, "↗ Fast but costly<br>fast, high HR", "right", "top"),
            (x0, y_slow, "↙ Easy / recovery<br>slow, low HR", "left", "bottom"),
            (x1, y_slow, "↘ Hard for little speed<br>fatigue or dubious HR", "right", "bottom"),
        ):
            fig.add_annotation(
                x=x,
                y=y,
                text=text,
                showarrow=False,
                xanchor=xanchor,
                yanchor=yanchor,
                font=dict(size=11, color=GREY),
                align=xanchor,
            )
        recent = H.index >= len(H) - 5  # étiquettes sur les 5 dernières séances
        fig.add_scatter(
            x=H.hr_mean,
            y=H.pace_100,
            mode="markers+text",
            text=[lb if r else "" for lb, r in zip(H.label, recent, strict=True)],
            textposition="top center",
            textfont=dict(size=10),
            marker=dict(
                size=13,
                color=H.index,
                colorscale=[[0, "#1e3a8a"], [1, "#dbeafe"]],  # sombre = ancienne, lumineux = récente
                line=dict(color="#60a5fa", width=1),  # contour : points anciens visibles sur fond sombre
                colorbar=dict(
                    title="",
                    tickvals=[0, len(H) - 1],
                    ticktext=["older", "recent"],
                    thickness=10,
                    len=0.6,
                ),
            ),
            customdata=H[["label"]].assign(p=H.pace_100.map(fmt_pace)),
            hovertemplate="%{customdata[0]}<br>HR %{x:.0f} bpm · %{customdata[1]} /100m<extra></extra>",
            showlegend=False,
        )
        fig.update_layout(**{**LAYOUT, "height": 460}, title="Average heart rate vs pace (per session)")
        fig.update_xaxes(title_text="Average heart rate (bpm)", range=[x0, x1])
        pace_axis(fig)
        fig.update_yaxes(title_text="Pace /100 m (top = faster)", range=[y_slow, y_fast], autorange=False)
        st.plotly_chart(fig, width="stretch", key="chart8")
        st.caption(
            "Dotted lines = medians of your sessions. Sessions drifting towards ↖ over time = same speed for a "
            "lower heart rate (or more speed for the same heart rate): a sign of fitness. Treat with caution, "
            "as wrist heart rate in water is unreliable."
        )

    with st.expander("Session table"):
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
                    "session": "Session",
                    "distance": "Distance (m)",
                    "swim_min": "Swim (min)",
                    "pace_100": "Pace /100",
                    "best_100": "Best 100",
                    "swolf": "SWOLF",
                    "strokes": "Strokes/len",
                    "dps": "m/stroke",
                    "stroke_rate": "Strokes/min",
                    "cv": "Variability",
                    "fade": "Pace drop",
                    "hr_mean": "Avg HR*",
                    "rejected": "Rejected len",
                }
            ),
            hide_index=True,
            width="stretch",
            column_config={
                "Variability": st.column_config.NumberColumn(format="percent"),
                "Pace drop": st.column_config.NumberColumn(format="percent"),
                "Swim (min)": st.column_config.NumberColumn(format="%.1f"),
                "SWOLF": st.column_config.NumberColumn(format="%.1f"),
                "Strokes/len": st.column_config.NumberColumn(format="%.1f"),
                "m/stroke": st.column_config.NumberColumn(format="%.2f"),
                "Strokes/min": st.column_config.NumberColumn(format="%.1f"),
            },
        )

# ---------------- Onglet détail ----------------
with tab_det:
    sid = st.selectbox(
        "Session",
        ALL.session[::-1].tolist(),
        format_func=lambda x: x if x in set(S.session) else f"{x}  (< {min_dist} m, not analysed)",
    )
    in_analysis = sid in set(S.session)
    s = (S if in_analysis else ALL).set_index("session").loc[sid]
    lg = L[L.session == sid]
    v = lg[lg.valid]
    h = HR[HR.session == sid]
    avg = S[S.session != sid]

    c = st.columns(6)
    c[0].metric("Distance", f"{s.distance:.0f} m")
    c[1].metric("Swim time", f"{s.swim_min:.0f} min", f"rest {s.rest_min:.1f} min", delta_color="off")
    c[2].metric(
        "Avg pace", fmt_pace(s.pace_100), f"{s.pace_100 - avg.pace_100.mean():+.0f} s vs avg", delta_color="inverse"
    )
    c[3].metric("Best 100 m", fmt_pace(s.best_100))
    c[4].metric("SWOLF", f"{s.swolf:.1f}", f"{s.swolf - avg.swolf.mean():+.1f} vs avg", delta_color="inverse")
    c[5].metric("Distance / stroke", f"{s.dps:.2f} m", f"{s.dps - avg.dps.mean():+.2f} vs avg")
    c = st.columns(6)
    c[0].metric("Strokes / length", f"{s.strokes:.1f}")
    c[1].metric("Stroke rate (/min)", f"{s.stroke_rate:.1f}")
    c[2].metric("Variability", f"{s.cv:.1%}", help="Standard deviation / mean of length times")
    c[3].metric("End-of-session pace drop", f"{s.fade:+.1%}", help="Last quarter vs first quarter (+ = slowing down)")
    c[4].metric("2nd half / 1st half", f"{s.split_ratio:.3f}", help="< 1: negative split (finishing faster)")
    c[5].metric(
        "Technique fatigue",
        f"{s.stroke_fade:+.1%}",
        help="Strokes per length: last quarter vs first quarter (+ = technique breaking down)",
    )
    prs = [f"{d} m" for d in SPLITS if in_analysis and s.get(f"is_pr_{d}", False)]
    if not in_analysis:
        st.info(f"Session under {min_dist} m: shown for reference, excluded from comparisons and records.")
    if prs:
        st.success("★ New record in this session: " + ", ".join(prs))
    st.caption(f"{int(s.rejected)} length(s) excluded (misdetected).")

    # allure par longueur
    fig = go.Figure()
    fig.add_bar(
        x=v.n,
        y=v.pace_100,
        marker_color=BLUE,
        name="Pace",
        customdata=v[["strokes", "swolf"]].assign(p=v.pace_100.map(fmt_pace)),
        hovertemplate=(
            "Length %{x}<br>%{customdata[2]} /100m<br>"
            "%{customdata[0]} strokes · SWOLF %{customdata[1]:.0f}<extra></extra>"
        ),
    )
    roll = v.pace_100.rolling(4, center=True).mean()
    fig.add_scatter(
        x=v.n, y=roll, mode="lines", line=dict(color=GREY, width=2), name="100 m moving average", hoverinfo="skip"
    )
    bad = lg[~lg.valid]
    if len(bad):
        fig.add_scatter(
            x=bad.n,
            y=[v.pace_100.max()] * len(bad),
            mode="markers",
            name="Excluded (misdetected)",
            marker=dict(symbol="x", color=ORANGE, size=10),
        )
    fig.update_layout(
        title="Pace per length (/100 m)",
        height=340,
        margin=dict(t=40, b=10, l=10, r=10),
        xaxis_title="Length",
        legend=dict(orientation="h", y=1.12, x=1, xanchor="right"),
    )
    fig.update_yaxes(
        range=[v.pace_100.max() + 5, v.pace_100.min() - 10],
        tickvals=list(range(60, 300, 10)),
        ticktext=[fmt_pace(x) for x in range(60, 300, 10)],
    )
    st.plotly_chart(fig, width="stretch", key="chart9")

    a, b = st.columns(2)
    fig = px.bar(v, x="n", y="strokes", title="Strokes per length")
    fig.update_traces(marker_color=BLUE)
    fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title="Length", yaxis_title=None)
    fig.update_yaxes(range=[v.strokes.min() - 2, v.strokes.max() + 1])
    a.plotly_chart(fig, width="stretch", key="chart10")

    per100 = max(int(100 // s.pool), 1)  # longueurs par 100 m
    sp = v.assign(bloc=(v.n - 1) // per100 + 1).groupby("bloc").agg(t=("duration", "sum"), k=("n", "size"))
    sp = sp[sp.k == per100]
    fig = px.bar(sp.reset_index(), x="bloc", y="t", title="Time per 100 m (splits)")
    fig.update_traces(
        marker_color=BLUE,
        customdata=sp.t.map(fmt_pace).values,
        hovertemplate="100 m #%{x}: %{customdata}<extra></extra>",
    )
    fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title="100 m #", yaxis_title=None)
    fig.update_yaxes(
        range=[sp.t.min() - 5, sp.t.max() + 3],
        tickvals=list(range(60, 300, 5)),
        ticktext=[fmt_pace(x) for x in range(60, 300, 5)],
    )
    b.plotly_chart(fig, width="stretch", key="chart11")

    st.subheader("Heart rate (indicative)")
    st.markdown(HR_NOTE)
    if h.empty:
        st.info("No heart rate for this session.")
    else:
        a, b = st.columns([2, 1])
        fig = px.line(h, x=h.t / 60, y="heart_rate", title="Heart rate during the session (bpm)")
        fig.update_traces(line_color=ORANGE)
        fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title="Time (min)", yaxis_title=None)
        a.plotly_chart(fig, width="stretch", key="chart12")
        z = hr_zones(h, s.hr_max_user).reset_index()
        z.columns = ["Zone", "Minutes"]
        fig = px.bar(z, x="Minutes", y="Zone", orientation="h", title=f"Time per zone (max HR {s.hr_max_user:.0f})")
        fig.update_traces(marker_color=ORANGE, texttemplate="%{x:.0f} min", textposition="outside", cliponaxis=False)
        fig.update_xaxes(range=[0, z.Minutes.max() * 1.25])
        fig.update_layout(height=300, margin=dict(t=40, b=10, l=10, r=10), yaxis_title=None, xaxis_title=None)
        b.plotly_chart(fig, width="stretch", key="chart13")
        c = st.columns(3)
        c[0].metric("Average HR", f"{s.hr_mean:.0f} bpm")
        c[1].metric("Max HR", f"{s.hr_max:.0f} bpm")
        c[2].metric(
            "Pace/HR decoupling",
            f"{hr_decoupling(lg, h):+.1%}",
            help="Drop in the speed/HR ratio between the 1st and 2nd half. > 5%: fatigue or dubious measurement.",
        )

    with st.expander("Raw length data"):
        st.dataframe(
            lg.assign(pace=lg.pace_100.map(fmt_pace))[
                ["n", "duration", "pace", "strokes", "swolf", "stroke_rate", "rest", "stroke_type", "valid"]
            ],
            hide_index=True,
            width="stretch",
        )

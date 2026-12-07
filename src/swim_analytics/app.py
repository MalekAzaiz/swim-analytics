"""Dashboard natation piscine — lancer : uv run streamlit run src/swim_analytics/app.py"""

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

DATA_DIR = Path(__file__).resolve().parents[2] / "data"  # racine du projet

st.set_page_config(page_title="Natation — analyse", page_icon="🏊", layout="wide")
BLUE, ORANGE, TEAL, PURPLE, GREY = "#2563eb", "#ea580c", "#0d9488", "#7c3aed", "#9ca3af"
LAYOUT = dict(height=300, margin=dict(t=40, b=10, l=10, r=10), xaxis_title=None, yaxis_title=None)
HR_NOTE = "⚠️ FC mesurée au poignet dans l'eau : **indicative**, souvent peu fiable."


@st.cache_data
def get_data(path: str, mtime: float):
    return compute(sources.read(Path(path)))


export = sources.latest_export(DATA_DIR)
ALL, L, HR = get_data(str(export), export.stat().st_mtime)  # toutes les séances : volume et charge
min_dist = st.sidebar.number_input(
    "Distance minimale analysée (m)",
    min_value=0,
    value=MIN_DISTANCE,
    step=100,
    help="Séances plus courtes exclues des comparaisons et records ; elles comptent dans le volume et la charge.",
)
S = analysed(ALL, min_dist)
if S.empty:
    st.warning(f"Aucune séance d'au moins {min_dist} m.")
    st.stop()
st.sidebar.caption(f"Source : {sources.detect(export).NAME} · export `{export.name}`")
st.sidebar.caption(
    f"{len(S)} / {len(ALL)} séances analysées · longueurs hors "
    f"{fmt_pace(MIN_PACE_S)}–{fmt_pace(MAX_PACE_S)} /100 m exclues"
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
S["label"] = [f"#{i} {d:%d/%m}" for i, d in enumerate(S.date, 1)]  # axe x : une séance = un cran

tab_key, tab_gen, tab_det = st.tabs(["🎯 Essentiel", "📊 Général", "🔍 Détail séance"])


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
        f"Objectif : natation du triathlon M (1500 m). Séances ≥ {min_dist} m. "
        "Comparaisons : moyenne des 3 dernières séances vs des 3 premières."
    )

    st.subheader("① Essentiels")
    c = st.columns(3)
    with c[0]:
        now, start = recent_vs_start("pace_100")
        st.metric(
            "Allure moyenne /100 m",
            fmt_pace(now),
            f"{now - start:+.0f} s vs début",
            delta_color="inverse",
            help="Ce qui décide ton temps de course. Haut du graphe = plus rapide.",
        )
        st.caption(f"Meilleur 1500 m : **{fmt_pace(S.best_1500.min())}** (temps nagé, hors repos)")
        spark("pace_100", fmt_pace, True, "k_pace", pace=True)
    with c[1]:
        now, start = recent_vs_start("dps")
        st.metric(
            "Distance par mouvement",
            f"{now:.2f} m",
            f"{now - start:+.2f} m vs début",
            help="Marqueur de technique le mieux établi : plus de glisse par mouvement.",
        )
        st.caption("Ta progression technique, la plus fiable.")
        spark("dps", lambda v: f"{v:.2f} m", False, "k_dps")
    with c[2]:
        now, start = recent_vs_start("fade")
        st.metric(
            "Perte d'allure fin de séance",
            f"{now:+.1%}",
            f"{(now - start) * 100:+.1f} pts vs début",
            delta_color="inverse",
            help="Dernier quart vs premier quart. Proche de 0 = allure tenue ; + = tu ralentis.",
        )
        st.caption("Régularité et endurance : sortir de l'eau frais pour le vélo.")
        spark("fade", lambda v: f"{v:+.1%}", True, "k_fade", tickformat="+.0%")

    st.subheader("② Utiles pour comprendre")
    c = st.columns(4)
    g = S.iloc[-1]
    c[0].metric(
        "Vitesse vs 1re séance",
        f"{g.gain_speed * 100:+.1f} pts",
        f"amplitude {g.gain_dps * 100:+.1f} · cadence {g.gain_sr * 100:+.1f}",
        delta_color="off",
        help="Vitesse = amplitude × cadence ; les points s'additionnent.",
    )
    now, start = recent_vs_start("stroke_fade")
    c[1].metric(
        "Fatigue technique",
        f"{now:+.1%}",
        f"{(now - start) * 100:+.1f} pts vs début",
        delta_color="inverse",
        help="Mouvements par longueur : dernier quart vs premier. + = la technique se dégrade.",
    )
    c[2].metric(
        "Fréquence de nage",
        f"{S.stroke_rate.tail(3).mean():.1f} mvt/min",
        f"{S.stroke_rate.tail(3).mean() - S.stroke_rate.head(3).mean():+.1f} vs début",
        delta_color="off",
        help="Pas de meilleur sens : à lire avec la distance par mouvement.",
    )
    ac = acwr_daily(ALL)
    cur = ac.dropna(subset=["acwr"]).iloc[-1] if ac.acwr.notna().any() else None
    if cur is None:
        c[3].metric("Charge aiguë / chronique", "–", "après 28 j d'historique", delta_color="off")
    else:
        ok = 0.8 <= cur.acwr <= 1.3
        c[3].metric(
            "Charge aiguë / chronique",
            f"{cur.acwr:.2f}",
            "✅ zone sûre" if ok else ("⚠️ hausse brutale" if cur.acwr > 1.5 else "à surveiller"),
            delta_color="off",
            help="Volume 7 j ÷ moyenne hebdo 28 j. Zone sûre 0,8–1,3.",
        )
    lever = g.gain_dps > 0 and g.gain_sr < 0
    if lever:
        st.info(
            "💡 Ta vitesse vient de l'amplitude, mais ta cadence baisse. Levier probable : garder cette glisse "
            "en remontant un peu la cadence (séries plus rapides)."
        )

    st.subheader("③ Secondaires")
    c = st.columns(4)
    now, start = recent_vs_start("swolf")
    c[0].metric(
        "SWOLF",
        f"{now:.1f}",
        f"{now - start:+.1f} vs début",
        delta_color="inverse",
        help="Doublon partiel de l'allure et de la distance par mouvement ; efficacité discutée.",
    )
    c[1].metric("Record 100 m", fmt_pace(S.best_100.min()), help="Peu déterminant pour un 1500 m.")
    c[2].metric("Record 400 m", fmt_pace(S.best_400.min()))
    c[3].metric(
        "FC moyenne (indicatif)",
        f"{S.hr_mean.tail(3).mean():.0f} bpm",
        "mesure au poignet peu fiable",
        delta_color="off",
    )
    st.caption(
        "Pour aller plus loin : un test CSS (400 m + 200 m à fond) donnerait une allure cible de course ; "
        "en eau libre, prévoir des temps un peu plus lents qu'en piscine."
    )


# ---------------- Onglet général ----------------
with tab_gen:
    first, last = S.iloc[0], S.iloc[-1]
    c = st.columns(6)
    c[0].metric("Séances", len(S))
    c[1].metric("Distance totale", f"{ALL.distance.sum() / 1000:.1f} km", help="Toutes les séances, y compris courtes")
    c[2].metric(
        "Allure dernière séance",
        fmt_pace(last.pace_100) + " /100m",
        f"{last.pace_100 - first.pace_100:+.0f} s vs 1re",
        delta_color="inverse",
    )
    c[3].metric("SWOLF dernière séance", f"{last.swolf:.1f}", f"{last.swolf - first.swolf:+.1f}", delta_color="inverse")
    c[4].metric("Distance / mouvement", f"{last.dps:.2f} m", f"{last.dps - first.dps:+.2f}")
    c[5].metric(
        "Meilleur 1500 m",
        fmt_pace(S.best_1500.min()),
        help="Temps nagé sur 1500 m de longueurs consécutives, hors repos (pas un temps de course).",
    )

    # --- 1. Progression : KPIs au choix, superposés sur une échelle commune « mieux en haut » + cadence à côté
    st.subheader("Progression")
    k1, k2 = st.columns([4, 1])
    chosen = k1.multiselect(
        "Indicateurs",
        list(PROGRESS_KPIS),
        default=["pace_100", "swolf", "dps"],
        format_func=lambda c: PROGRESS_KPIS[c][0],
    )
    smooth = k2.checkbox(
        "Moyenne glissante",
        help=f"Tendance : moyenne des {ROLLING} dernières séances, en pointillé fin de la même couleur.",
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
                ticktext=["moins bien", "meilleure séance"],
                zeroline=False,
            )
            st.plotly_chart(fig, width="stretch", key="chart_progress")
            st.caption(
                "Chaque indicateur est remis à sa propre échelle : en haut = sa meilleure séance, en bas = sa moins "
                "bonne (allure, SWOLF et fatigues inversés). Vraies valeurs au survol."
            )
        else:
            st.info("Choisis au moins un indicateur.")
    with b:
        fig = go.Figure()
        fig.add_scatter(
            x=S.label,
            y=S.stroke_rate,
            mode="lines+markers",
            line=dict(color=GREY, width=2),
            marker=dict(size=7, line=dict(color="white", width=2)),
            hovertemplate="%{x} : %{y:.1f} mvt/min<extra></extra>",
            showlegend=False,
        )
        add_trend(fig, S.label, S.stroke_rate, GREY, "sr")
        fig.update_layout(**{**LAYOUT, "height": 400}, title="Fréquence de nage (mvt/min)")
        fig.update_xaxes(showticklabels=False)
        st.plotly_chart(fig, width="stretch", key="chart_sr")
        st.caption("Pas de « meilleur » sens : à lire avec la distance par mouvement (vitesse = cadence × amplitude).")

    # --- 2. Records et vitesse
    st.subheader("Records et vitesse")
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
            hovertemplate=f"Record {d} m : %{{customdata}} /100m<extra></extra>",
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
        **{**LAYOUT, "height": 360},
        title="Records à date (allure /100 m) — ★ nouveau record",
        legend=dict(orientation="h", y=1.15, x=1, xanchor="right"),
    )
    a.plotly_chart(pace_axis(fig), width="stretch", key="chart_pr")

    g = S.iloc[-1]
    fig = go.Figure()
    for col, name, color in (
        ("gain_speed", "Vitesse", GREY),
        ("gain_dps", "Amplitude", BLUE),
        ("gain_sr", "Cadence", ORANGE),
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
        **{**LAYOUT, "height": 360},
        title="D'où vient la vitesse ? (pts ≈ % vs 1re séance)",
        legend=dict(orientation="h", y=1.15, x=1, xanchor="right"),
    )
    fig.update_yaxes(ticksuffix=" pts")
    b.plotly_chart(fig, width="stretch", key="chart_dec")
    st.caption(
        "Records : temps nagé sur des longueurs consécutives (virages inclus, repos exclus, sans longueur "
        "rejetée au milieu), pas des efforts maximaux. "
        "Vitesse = amplitude (distance par mouvement) + cadence (mouvements/min), en points qui s'additionnent ; "
        "un gain par l'amplitude est le marqueur de progrès technique le mieux établi."
    )

    # --- 3. Charge : volume hebdo et ratio aigu/chronique, même axe de dates
    st.subheader("Charge d'entraînement")
    ac = acwr_daily(ALL)
    cur = ac.dropna(subset=["acwr"]).iloc[-1] if ac.acwr.notna().any() else None
    a, b = st.columns([1, 3])
    with a:
        if cur is None:
            st.info("Ratio disponible après 28 jours d'historique.")
        else:
            if 0.8 <= cur.acwr <= 1.3:
                zone = "✅ zone sûre"
            elif cur.acwr > 1.5:
                zone = "⚠️ hausse brutale"
            elif cur.acwr > 1.3:
                zone = "↗️ hausse marquée"
            else:
                zone = "↘️ charge en baisse"
            st.metric(f"Charge aiguë / chronique ({cur.date:%d/%m})", f"{cur.acwr:.2f}", zone, delta_color="off")
            st.metric("7 derniers jours", f"{cur.acute_m:,.0f} m".replace(",", " "))
            st.metric("Moyenne hebdo (28 j)", f"{cur.chronic_m:,.0f} m".replace(",", " "))
        st.caption(
            "Volume 7 j ÷ moyenne hebdo 28 j, toutes séances comprises. "
            "Repères : 0,8–1,3 zone sûre ; > 1,5 hausse brutale."
        )
    w = ALL.groupby("week").agg(distance=("distance", "sum"), seances=("session", "count")).reset_index()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.5, 0.5])
    fig.add_bar(
        x=w.week + pd.Timedelta(days=3),  # barre centrée sur la semaine
        y=w.distance,
        width=6 * 86_400_000,
        marker_color=BLUE,
        customdata=w.seances,
        hovertemplate="Semaine du %{x|%d/%m} : %{y:.0f} m (%{customdata} séances)<extra></extra>",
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
        hovertemplate="%{x|%d/%m} : %{y:.2f}<extra></extra>",
        row=2,
        col=1,
    )
    fig.update_layout(**{**LAYOUT, "height": 420}, showlegend=False)
    fig.update_yaxes(title_text="Volume / semaine (m)", row=1, col=1)
    fig.update_yaxes(title_text="Aiguë / chronique", row=2, col=1)
    b.plotly_chart(fig, width="stretch", key="chart_load")

    with st.expander("Fréquence cardiaque (indicatif)"):
        st.markdown(HR_NOTE)
        st.plotly_chart(trend(S, "hr_mean", "FC moyenne (bpm)"), width="stretch", key="chart7")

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
            (x0, y_fast, "↖ Efficace<br>rapide, FC basse", "left", "top"),
            (x1, y_fast, "↗ Rapide mais coûteux<br>rapide, FC haute", "right", "top"),
            (x0, y_slow, "↙ Tranquille / récup<br>lent, FC basse", "left", "bottom"),
            (x1, y_slow, "↘ Dur pour peu de vitesse<br>fatigue ou FC douteuse", "right", "bottom"),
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
                    ticktext=["ancienne", "récente"],
                    thickness=10,
                    len=0.6,
                ),
            ),
            customdata=H[["label"]].assign(p=H.pace_100.map(fmt_pace)),
            hovertemplate="%{customdata[0]}<br>FC %{x:.0f} bpm · %{customdata[1]} /100m<extra></extra>",
            showlegend=False,
        )
        fig.update_layout(**{**LAYOUT, "height": 460}, title="FC moyenne vs allure (par séance)")
        fig.update_xaxes(title_text="FC moyenne (bpm)", range=[x0, x1])
        pace_axis(fig)
        fig.update_yaxes(title_text="Allure /100 m (haut = rapide)", range=[y_slow, y_fast], autorange=False)
        st.plotly_chart(fig, width="stretch", key="chart8")
        st.caption(
            "Lignes pointillées = médianes de tes séances. Une séance qui glisse vers ↖ au fil du temps = même "
            "vitesse pour moins de FC (ou plus de vitesse pour la même FC) : signe de forme. À prendre avec "
            "précaution, la FC au poignet dans l'eau étant peu fiable."
        )

    with st.expander("Tableau des séances"):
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
    sid = st.selectbox(
        "Séance",
        ALL.session[::-1].tolist(),
        format_func=lambda x: x if x in set(S.session) else f"{x}  (< {min_dist} m, hors analyses)",
    )
    in_analysis = sid in set(S.session)
    s = (S if in_analysis else ALL).set_index("session").loc[sid]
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
    c[5].metric(
        "Fatigue technique",
        f"{s.stroke_fade:+.1%}",
        help="Mouvements par longueur : dernier quart vs premier quart (+ = technique qui se dégrade)",
    )
    prs = [f"{d} m" for d in SPLITS if in_analysis and s.get(f"is_pr_{d}", False)]
    if not in_analysis:
        st.info(f"Séance de moins de {min_dist} m : affichée pour info, exclue des comparaisons et des records.")
    if prs:
        st.success("★ Nouveau record sur cette séance : " + ", ".join(prs))
    st.caption(f"{int(s.rejected)} longueur(s) exclue(s) (mauvaise détection).")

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

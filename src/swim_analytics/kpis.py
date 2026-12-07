"""Calcul des KPIs à partir du format commun (`SwimData`), indépendamment de la source."""

import numpy as np
import pandas as pd

from swim_analytics.schema import SwimData

MIN_PACE_S, MAX_PACE_S = 80, 240  # allure /100 m plausible ; au-delà : longueur mal détectée
DEFAULT_HR_MAX = 190
SPLITS = [100, 200, 400, 1000]


def fmt_pace(sec) -> str:
    if sec is None or pd.isna(sec):
        return "–"
    sec = round(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def best_split(durations: pd.Series, dist: int, pool: float = 25) -> float:
    k = int(dist // pool)
    return durations.rolling(k).sum().min() if len(durations) >= k else np.nan


def compute(data: SwimData) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Retourne (sessions, lengths, hr) enrichis des KPIs."""
    S = data.sessions.copy()
    S["hr_max_user"] = S.hr_max_user.fillna(DEFAULT_HR_MAX)
    L = data.lengths.merge(S[["session", "pool"]], on="session")
    L["pace_100"] = L.duration * 100 / L.pool
    L["valid"] = L.pace_100.between(MIN_PACE_S, MAX_PACE_S) & (L.stroke_type == "freestyle")
    L["swolf"] = L.duration + L.strokes
    L["stroke_rate"] = L.strokes / L.duration * 60  # mouvements / min
    L["dps"] = L.pool / L.strokes.replace(0, np.nan)

    def per_session(g):
        v = g[g.valid]
        pool = g.pool.iloc[0]
        q = max(len(v) // 4, 1)
        half = len(v) // 2
        out = dict(
            lengths=len(g),
            rejected=int((~g.valid).sum()),
            distance=len(g) * pool,
            swim_min=g.duration.sum() / 60,
            rest_min=g.rest.sum() / 60,
            pace_100=v.pace_100.mean(),
            swolf=v.swolf.mean(),
            strokes=v.strokes.mean(),
            stroke_rate=v.stroke_rate.mean(),
            dps=v.dps.mean(),
            cv=v.duration.std() / v.duration.mean(),
            fade=v.duration.iloc[-q:].mean() / v.duration.iloc[:q].mean() - 1,
            split_ratio=v.duration.iloc[half:].sum() / v.duration.iloc[:half].sum(),
        )
        for d in SPLITS:
            out[f"best_{d}"] = best_split(v.duration.reset_index(drop=True), d, pool)
        return pd.Series(out)

    with np.errstate(invalid="ignore", divide="ignore"):  # séance sans longueur valide → NaN
        K = L.groupby("session").apply(per_session, include_groups=False).reset_index()
    S = S.merge(K, on="session")
    S["speed_m_min"] = S.distance / S.swim_min
    S["week"] = S.date.dt.to_period("W").dt.start_time
    # efficacité aérobie indicative : m/min par battement (plus haut = mieux)
    S["efficiency"] = S.speed_m_min / S.hr_mean
    return S, L, data.hr


def hr_decoupling(lengths: pd.DataFrame, hr: pd.DataFrame) -> float:
    """Dérive allure/FC (indicatif) : variation du ratio vitesse/FC entre 1re et 2e moitié. >5 % = dérive notable."""
    v = lengths[lengths.valid]
    if hr.empty or len(v) < 4:
        return np.nan
    half_t = v.t_start.iloc[len(v) // 2]
    ratios = []
    for part, h in ((v[v.t_start < half_t], hr[hr.t < half_t]), (v[v.t_start >= half_t], hr[hr.t >= half_t])):
        ratios.append((part.pool.sum() / part.duration.sum()) / h.heart_rate.mean())
    return 1 - ratios[1] / ratios[0]


def hr_zones(hr: pd.DataFrame, hr_max: float) -> pd.Series:
    bins = [0, 0.6, 0.7, 0.8, 0.9, 10]
    labels = ["Z1 <60%", "Z2 60-70%", "Z3 70-80%", "Z4 80-90%", "Z5 >90%"]
    z = pd.cut(hr.heart_rate / hr_max, bins=bins, labels=labels)
    dt = hr.t.diff().fillna(0).clip(upper=10)  # secondes, trous plafonnés
    return dt.groupby(z, observed=False).sum() / 60

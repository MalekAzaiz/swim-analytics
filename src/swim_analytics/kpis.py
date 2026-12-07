"""Calcul des KPIs à partir du format commun (`SwimData`), indépendamment de la source."""

import numpy as np
import pandas as pd

from swim_analytics.schema import SwimData

MIN_PACE_S, MAX_PACE_S = 80, 240  # allure /100 m plausible ; au-delà : longueur mal détectée
DEFAULT_HR_MAX = 190
SPLITS = [100, 200, 400, 1000, 1500]
MIN_DISTANCE = 1500  # m : séances plus courtes exclues des analyses (distance triathlon M)


def fmt_pace(sec) -> str:
    if sec is None or pd.isna(sec):
        return "–"
    sec = round(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def best_split(durations: pd.Series, dist: int, pool: float = 25) -> float:
    """Meilleur temps nagé (hors repos) sur `dist` mètres de longueurs **consécutives**.

    `durations` suit l'ordre des longueurs ; une longueur rejetée doit valoir NaN : aucune fenêtre ne la
    traverse, pour ne pas recoller des longueurs non consécutives.
    """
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
        swim_s, n_strokes = v.duration.sum(), v.strokes.sum()
        out = dict(
            # vitesse = cadence × amplitude, exactement (totaux des longueurs valides)
            speed_v=len(v) * pool / swim_s * 60,  # m/min
            sr_v=n_strokes / swim_s * 60,  # mouvements/min
            dpm_v=len(v) * pool / n_strokes,  # m/mouvement
            stroke_fade=v.strokes.iloc[-q:].mean() / v.strokes.iloc[:q].mean() - 1,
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
            out[f"best_{d}"] = best_split(g.duration.where(g.valid).reset_index(drop=True), d, pool)
        return pd.Series(out)

    with np.errstate(invalid="ignore", divide="ignore"):  # séance sans longueur valide → NaN
        K = L.groupby("session").apply(per_session, include_groups=False).reset_index()
    S = S.merge(K, on="session").sort_values("date").reset_index(drop=True)
    S = speed_decomposition(S)
    S = pr_progression(S)
    S = acwr(S)
    S["speed_m_min"] = S.distance / S.swim_min
    S["week"] = S.date.dt.to_period("W").dt.start_time
    # efficacité aérobie indicative : m/min par battement (plus haut = mieux)
    S["efficiency"] = S.speed_m_min / S.hr_mean
    return S, L, data.hr


# Indicateurs de progression : colonne -> (libellé, sens du « mieux » : "low" = plus bas est meilleur, sinon "high").
# La fréquence de nage n'y est pas : elle n'a pas de meilleur sens.
PROGRESS_KPIS = {
    "pace_100": ("Allure /100 m", "low"),
    "swolf": ("SWOLF", "low"),
    "dps": ("Distance par mouvement", "high"),
    "fade": ("Perte d'allure fin de séance", "low"),
    "stroke_fade": ("Fatigue technique", "low"),
}


ROLLING = 3  # séances, pour la moyenne glissante de tendance


def normalize_kpis(S: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Met chaque KPI sur une échelle 0–1 (min–max) orientée pour que 1 = meilleure séance.

    Permet de superposer des KPIs d'unités différentes sur un même axe ; les vraies valeurs restent dans S.
    Un KPI constant est placé à 0,5.
    """
    out = pd.DataFrame(index=S.index)
    for c in cols:
        x = S[c].astype(float)
        span = x.max() - x.min()
        z = (x - x.min()) / span if span > 0 else pd.Series(0.5, index=S.index)
        out[c] = 1 - z if PROGRESS_KPIS[c][1] == "low" else z
    return out


RECENT_N = 3  # séances : « valeur actuelle » = moyenne des N dernières (moins sensible qu'une séance isolée)


def recent_mean(S: pd.DataFrame, col: str, n: int = RECENT_N, first: bool = False) -> float:
    """Moyenne des n dernières séances (ou des n premières si first=True)."""
    return (S[col].head(n) if first else S[col].tail(n)).mean()


def analysed(S: pd.DataFrame, min_distance: float = MIN_DISTANCE) -> pd.DataFrame:
    """Séances retenues pour les analyses (distance ≥ seuil).

    La référence de la décomposition de vitesse et les records à date sont recalculés sur ce sous-ensemble.
    La charge (ACWR) n'est pas recalculée : elle reste basée sur tout le volume nagé.
    """
    A = S[S.distance >= min_distance].reset_index(drop=True)
    return pr_progression(speed_decomposition(A)) if len(A) else A


def speed_decomposition(S: pd.DataFrame, ref: int = 0) -> pd.DataFrame:
    """Part du gain de vitesse (vs séance `ref`) due à l'amplitude et à la cadence.

    vitesse = cadence × amplitude, donc ln(v/v0) = ln(c/c0) + ln(a/a0) : les deux parts s'additionnent.
    Exprimées en % de vitesse : gain_dps + gain_sr ≈ gain_speed.
    """
    S = S.copy()
    r = S.iloc[ref]
    S["gain_speed"] = np.log(S.speed_v / r.speed_v)
    S["gain_dps"] = np.log(S.dpm_v / r.dpm_v)
    S["gain_sr"] = np.log(S.sr_v / r.sr_v)
    return S


def pr_progression(S: pd.DataFrame) -> pd.DataFrame:
    """Record personnel à date (meilleur temps jusqu'à chaque séance) et indicateur de nouveau record."""
    S = S.copy()
    for d in SPLITS:
        col = f"best_{d}"
        S[f"pr_{d}"] = S[col].cummin()
        prev = S[f"pr_{d}"].shift()
        S[f"is_pr_{d}"] = S[col].notna() & (prev.isna() | (S[col] < prev))
    return S


ACUTE_DAYS, CHRONIC_DAYS = 7, 28


def acwr(S: pd.DataFrame) -> pd.DataFrame:
    """Charge aiguë / chronique sur le volume (m) : 7 derniers jours vs moyenne hebdo des 28 derniers jours.

    NaN tant qu'on n'a pas 28 jours d'historique. Repères usuels : 0,8–1,3 zone sûre, > 1,5 hausse brutale.
    """
    d = acwr_daily(S).set_index("date")
    day = S.date.dt.normalize()
    return S.assign(**{c: d[c].reindex(day).values for c in ("acute_m", "chronic_m", "acwr")})


def acwr_daily(S: pd.DataFrame, end: pd.Timestamp | None = None) -> pd.DataFrame:
    """Série quotidienne de la charge aiguë/chronique, jusqu'à `end` (défaut : dernière séance).

    Ne pas prolonger au-delà des données : les jours après l'export compteraient à tort comme 0 m nagé.
    """
    daily = S.set_index(S.date.dt.normalize()).distance.groupby(level=0).sum()
    end = daily.index.max() if end is None else max(pd.Timestamp(end).normalize(), daily.index.max())
    daily = daily.reindex(pd.date_range(daily.index.min(), end, freq="D"), fill_value=0)
    acute = daily.rolling(ACUTE_DAYS, min_periods=1).sum()
    chronic = daily.rolling(CHRONIC_DAYS, min_periods=1).sum() / (CHRONIC_DAYS / ACUTE_DAYS)
    out = pd.DataFrame({"acute_m": acute, "chronic_m": chronic, "acwr": acute / chronic})
    out.loc[out.index < daily.index[0] + pd.Timedelta(days=CHRONIC_DAYS - 1), "acwr"] = np.nan
    return out.rename_axis("date").reset_index()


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

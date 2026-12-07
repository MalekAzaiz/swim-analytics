"""Chargement et calcul des KPIs natation piscine depuis un export Samsung Health."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data"  # racine du projet
P = "com.samsung.health.exercise."
POOL_SWIM = 14001
MIN_LEN_S, MAX_LEN_S = 20, 60  # au-delà : longueur mal détectée par la montre
MIN_LENGTHS = 10  # en dessous : séance test / vide
DEFAULT_HR_MAX = 192
SPLITS = [100, 200, 400, 1000]


def latest_export(data_dir: Path = DATA_DIR) -> Path:
    """Répertoire d'export le plus récent contenant un fichier exercise."""
    cands = [d for d in data_dir.iterdir() if d.is_dir() and any(d.glob("com.samsung.shealth.exercise.2*.csv"))]
    if not cands:
        raise FileNotFoundError(f"Aucun export Samsung Health avec données d'exercice dans {data_dir}")
    return max(cands, key=lambda d: d.stat().st_mtime)


def fmt_pace(sec) -> str:
    if sec is None or pd.isna(sec):
        return "–"
    sec = round(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def _json(export: Path, uid: str, name: str):
    f = next((export / "jsons" / "com.samsung.shealth.exercise").glob(f"*/{uid}.{name}.json"), None)
    return json.load(open(f, encoding="utf-8")) if f else None


def best_split(durations: pd.Series, dist: int) -> float:
    k = dist // 25
    return durations.rolling(k).sum().min() if len(durations) >= k else np.nan


def load(export: Path):
    """Retourne (sessions, lengths, hr) : un DataFrame par séance, par longueur, et la FC seconde par seconde."""
    csv = next(export.glob("com.samsung.shealth.exercise.2*.csv"))
    df = pd.read_csv(csv, skiprows=1, index_col=False)
    df = df[df[P + "exercise_type"] == POOL_SWIM].sort_values(P + "start_time")
    sessions, lengths, hrs = [], [], []
    for _, r in df.iterrows():
        uid = r[P + "datauuid"]
        add = _json(export, uid, P + "additional") or {}
        L = add.get("lengths", [])
        if len(L) < MIN_LENGTHS:
            continue
        sid = pd.to_datetime(r[P + "start_time"]).strftime("%Y-%m-%d %H:%M")
        t = 0.0
        for i, ln in enumerate(L, 1):
            d, rest = ln["duration"] / 1000, ln.get("resting_time", 0) / 1000
            lengths.append(
                dict(
                    session=sid,
                    n=i,
                    dist=i * add.get("pool_length", 25),
                    t_start=t,
                    duration=d,
                    strokes=ln["stroke_count"],
                    stroke_type=ln["stroke_type"],
                    rest=rest,
                )
            )
            t += d + rest
        live = _json(export, uid, P + "live_data") or []
        hr = pd.DataFrame([x for x in live if "heart_rate" in x])
        if len(hr):
            hr["t"] = (hr.start_time - hr.start_time.min()) / 1000
            hr["session"] = sid
            hrs.append(hr[["session", "t", "heart_rate"]])
        sensing = _json(export, uid, "sensing_status") or {}
        sessions.append(
            dict(
                session=sid,
                date=pd.to_datetime(sid),
                pool=add.get("pool_length", 25),
                duration_min=r[P + "duration"] / 60000,
                calories=r[P + "calorie"],
                hr_mean=r[P + "mean_heart_rate"],
                hr_max=r[P + "max_heart_rate"],
                hr_max_user=sensing.get("heart_rate", {}).get("max_hr_custom", DEFAULT_HR_MAX),
            )
        )
    S, Lg = pd.DataFrame(sessions), pd.DataFrame(lengths)
    HR = pd.concat(hrs, ignore_index=True) if hrs else pd.DataFrame(columns=["session", "t", "heart_rate"])

    Lg["valid"] = Lg.duration.between(MIN_LEN_S, MAX_LEN_S) & (Lg.stroke_type == "Freestyle")
    Lg["pace_100"] = Lg.duration * 100 / 25
    Lg["swolf"] = Lg.duration + Lg.strokes
    Lg["stroke_rate"] = Lg.strokes / Lg.duration * 60  # mouvements / min
    Lg["dps"] = 25 / Lg.strokes.replace(0, np.nan)

    def per_session(g):
        v = g[g.valid]
        q = max(len(v) // 4, 1)
        half = len(v) // 2
        out = dict(
            lengths=len(g),
            rejected=int((~g.valid).sum()),
            distance=len(g) * 25,
            swim_min=g.duration.sum() / 60,
            rest_min=g.rest.sum() / 60,
            pace_100=v.duration.mean() * 4,
            swolf=v.swolf.mean(),
            strokes=v.strokes.mean(),
            stroke_rate=v.stroke_rate.mean(),
            dps=v.dps.mean(),
            cv=v.duration.std() / v.duration.mean(),
            fade=v.duration.iloc[-q:].mean() / v.duration.iloc[:q].mean() - 1,
            split_ratio=v.duration.iloc[half:].sum() / v.duration.iloc[:half].sum(),
        )
        for d in SPLITS:
            out[f"best_{d}"] = best_split(v.duration.reset_index(drop=True), d)
        return pd.Series(out)

    K = Lg.groupby("session").apply(per_session, include_groups=False).reset_index()
    S = S.merge(K, on="session")
    S["speed_m_min"] = S.distance / S.swim_min
    S["week"] = S.date.dt.to_period("W").dt.start_time
    # efficacité aérobie indicative : m/min par battement (plus haut = mieux)
    S["efficiency"] = S.speed_m_min / S.hr_mean
    return S, Lg, HR


def hr_decoupling(lengths: pd.DataFrame, hr: pd.DataFrame) -> float:
    """Dérive allure/FC (indicatif) : variation du ratio vitesse/FC entre 1re et 2e moitié. >5 % = dérive notable."""
    v = lengths[lengths.valid]
    if hr.empty or len(v) < 4:
        return np.nan
    half_t = v.t_start.iloc[len(v) // 2]
    ratios = []
    for part, h in ((v[v.t_start < half_t], hr[hr.t < half_t]), (v[v.t_start >= half_t], hr[hr.t >= half_t])):
        ratios.append((len(part) * 25 / part.duration.sum()) / h.heart_rate.mean())
    return 1 - ratios[1] / ratios[0]


def hr_zones(hr: pd.DataFrame, hr_max: float) -> pd.Series:
    bins = [0, 0.6, 0.7, 0.8, 0.9, 10]
    labels = ["Z1 <60%", "Z2 60-70%", "Z3 70-80%", "Z4 80-90%", "Z5 >90%"]
    z = pd.cut(hr.heart_rate / hr_max, bins=bins, labels=labels)
    dt = hr.t.diff().fillna(0).clip(upper=10)  # secondes, trous plafonnés
    return dt.groupby(z, observed=False).sum() / 60

"""Source Samsung Health (Galaxy Watch) : export « Télécharger les données personnelles » décompressé."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from swim_analytics.blocks import block_numbers, exercise_end, pauses_from_live, rests_after_lengths
from swim_analytics.schema import SwimData, empty_hr

NAME = "Samsung Health"
P = "com.samsung.health.exercise."
POOL_SWIM = 14001
MIN_LENGTHS = 10  # en dessous : séance test / vide
EXERCISE_CSV = "com.samsung.shealth.exercise.2*.csv"
STROKES = {
    "Freestyle": "freestyle",
    "Backstroke": "backstroke",
    "Breaststroke": "breaststroke",
    "Butterfly": "butterfly",
    "Kickboard": "kick",
    "Drill": "drill",
    "Mixed": "mixed",
}


def detect(path: Path) -> bool:
    return path.is_dir() and any(path.glob(EXERCISE_CSV))


def _json(export: Path, uid: str, name: str):
    f = next((export / "jsons" / "com.samsung.shealth.exercise").glob(f"*/{uid}.{name}.json"), None)
    return json.loads(f.read_text(encoding="utf-8")) if f else None


def read(export: Path) -> SwimData:
    df = pd.read_csv(next(export.glob(EXERCISE_CSV)), skiprows=1, index_col=False)
    df = df[df[P + "exercise_type"] == POOL_SWIM].sort_values(P + "start_time")
    sessions, lengths, hrs = [], [], []
    for _, r in df.iterrows():
        uid = r[P + "datauuid"]
        add = _json(export, uid, P + "additional") or {}
        raw = add.get("lengths", [])
        if len(raw) < MIN_LENGTHS:
            continue
        sid = pd.to_datetime(r[P + "start_time"]).strftime("%Y-%m-%d %H:%M")
        # pauses absentes des longueurs (resting_time = 0) : on les lit dans live_data_internal
        internal = _json(export, uid, "live_data_internal") or []
        found = rests_after_lengths(
            [x["duration"] / 1000 for x in raw], pauses_from_live(internal), exercise_end(internal)
        )
        all_rests = [x.get("resting_time", 0) / 1000 + f for x, f in zip(raw, found, strict=True)]
        blocks = block_numbers(all_rests)
        t = 0.0
        for i, ln in enumerate(raw, 1):
            d, rest = ln["duration"] / 1000, all_rests[i - 1]
            lengths.append(
                dict(
                    session=sid,
                    n=i,
                    t_start=t,
                    duration=d,
                    strokes=ln.get("stroke_count", np.nan),
                    stroke_type=STROKES.get(ln.get("stroke_type"), "unknown"),
                    rest=rest,
                    block=blocks[i - 1],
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
                calories=r.get(P + "calorie", np.nan),
                hr_mean=r.get(P + "mean_heart_rate", np.nan),
                hr_max=r.get(P + "max_heart_rate", np.nan),
                hr_max_user=sensing.get("heart_rate", {}).get("max_hr_custom", np.nan),
            )
        )
    return SwimData(
        sessions=pd.DataFrame(sessions),
        lengths=pd.DataFrame(lengths),
        hr=pd.concat(hrs, ignore_index=True) if hrs else empty_hr(),
    )

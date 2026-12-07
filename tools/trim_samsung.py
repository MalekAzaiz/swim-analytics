"""Trim Motion Logger sessions to the matching Samsung Health workout.

Usage:
    python tools/trim_samsung.py                       # latest export in raw/samsung/
    python tools/trim_samsung.py <samsung_export_dir> --margin-s 10

For each processed/parquet/<session>.parquet, finds the Samsung workout of the same activity
(meta.json "activity": swim -> pool swim 14001, run -> 1002, bike -> 11007; sessions without
it are swims) that overlaps it in time (Samsung start/end are UTC, like t_epoch_ns) and writes:
    processed/trimmed/<session>.parquet         IMU rows within [start - margin, end + margin]
    processed/trimmed/<session>_lengths.csv     swims only: Samsung lengths, estimated epoch start/end

Caveat: Samsung only gives each length's duration and resting time, not its clock time.
Length times are estimated by accumulating them from the workout start; if the workout
was paused (end - start > total duration), the estimates drift after the pause.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

P = "com.samsung.health.exercise."
SAMSUNG_TYPE = {"swim": 14001, "run": 1002, "bike": 11007}
DATA = Path(os.environ.get("TRAINING_DATA_DIR", Path.home() / "TrainingData"))
SAMSUNG = DATA / "raw" / "samsung"
SRC = DATA / "processed" / "parquet"
OUT = DATA / "processed" / "trimmed"


def workouts(export: Path) -> pd.DataFrame:
    csv = glob.glob(str(export / "com.samsung.shealth.exercise.2*.csv"))[0]
    df = pd.read_csv(csv, skiprows=1, index_col=False)
    df = df[df[P + "exercise_type"].isin(SAMSUNG_TYPE.values())].copy()
    df["start_ns"] = pd.to_datetime(df[P + "start_time"]).astype("int64")  # UTC, naive
    df["end_ns"] = pd.to_datetime(df[P + "end_time"]).astype("int64")
    return df


def lengths(export: Path, w: pd.Series) -> pd.DataFrame:
    uid = w[P + "datauuid"]
    f = glob.glob(str(export / "jsons" / "com.samsung.shealth.exercise" / "*" / f"{uid}.{P}additional.json"))
    if not f:
        return pd.DataFrame()
    add = json.loads(Path(f[0]).read_text(encoding="utf-8"))
    rows, t = [], int(w["start_ns"])
    for i, ln in enumerate(add.get("lengths", []), 1):
        d = int(ln["duration"]) * 1_000_000
        rest = int(ln.get("resting_time", 0)) * 1_000_000
        rows.append(dict(n=i, start_epoch_ns=t, end_epoch_ns=t + d, duration_s=d / 1e9, rest_s=rest / 1e9,
                         strokes=ln.get("stroke_count"), stroke_type=ln.get("stroke_type"),
                         pool_length_m=add.get("pool_length")))
        t += d + rest
    df = pd.DataFrame(rows)
    span = (w["end_ns"] - w["start_ns"]) / 1e9
    active = (t - w["start_ns"]) / 1e9
    if span - active > 30:
        print(f"  attention : séance Samsung en pause ~{(span - active) / 60:.0f} min ; "
              "les heures des longueurs après la pause sont approximatives")
    return df


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("export", type=Path, nargs="?", help="default: latest folder in raw/samsung/")
    p.add_argument("--margin-s", type=float, default=10.0)
    a = p.parse_args()

    if a.export is None:
        exports = sorted(SAMSUNG.glob("samsunghealth_*"))
        if not exports:
            raise SystemExit(f"aucun export Samsung dans {SAMSUNG}")
        a.export = exports[-1]
    print(f"export Samsung : {a.export.name}")
    W = workouts(a.export)
    OUT.mkdir(parents=True, exist_ok=True)
    for f in sorted(SRC.glob("*.parquet")):
        if f.stem.endswith(("_hr", "_baro")):
            continue
        table = pq.read_table(f)
        t = table.column("t_epoch_ns").to_pandas()
        lo, hi = t.iloc[0], t.iloc[-1]
        meta = json.loads((table.schema.metadata or {}).get(b"swimlogger_meta", b"{}"))
        activity = meta.get("activity", "swim")
        if activity not in SAMSUNG_TYPE:
            print(f"{f.stem}: activité « {activity} » sans équivalent Samsung, ignorée")
            continue
        hit = W[(W[P + "exercise_type"] == SAMSUNG_TYPE[activity]) & (W.start_ns < hi) & (W.end_ns > lo)]
        if hit.empty:
            print(f"{f.stem}: aucune séance Samsung ({activity}) ne chevauche cet enregistrement")
            continue
        w = hit.iloc[0]
        m = int(a.margin_s * 1e9)
        mask = (t >= w.start_ns - m) & (t <= w.end_ns + m)
        trimmed = table.filter(pa_mask(mask))
        meta = dict(table.schema.metadata or {})
        meta[b"samsung_workout"] = json.dumps({"datauuid": w[P + "datauuid"], "start_epoch_ns": int(w.start_ns),
                                               "end_epoch_ns": int(w.end_ns)}).encode()
        pq.write_table(trimmed.replace_schema_metadata(meta), OUT / f.name, compression="zstd")
        L = lengths(a.export, w) if activity == "swim" else pd.DataFrame()
        if len(L):
            L.to_csv(OUT / f"{f.stem}_lengths.csv", index=False)
        cover = (min(hi, w.end_ns) - max(lo, w.start_ns)) / (w.end_ns - w.start_ns)
        print(f"{f.stem}: séance Samsung {w[P + 'start_time']} UTC, {trimmed.num_rows}/{table.num_rows} lignes gardées, "
              f"{len(L)} longueurs, enregistrement couvre {cover:.0%} de la séance Samsung")


def pa_mask(mask: pd.Series):
    import pyarrow as pa
    return pa.array(mask.to_numpy())


if __name__ == "__main__":
    main()

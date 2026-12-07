"""Pull Swim Logger sessions from the watch (ADB) and convert them to Parquet.

Usage:
    python tools/pull_sessions.py                 # pull new sessions + convert
    python tools/pull_sessions.py --no-pull       # only convert what is already in data/raw
    python tools/pull_sessions.py --serial 192.168.1.20:41234

Output per session (data/parquet/<session>.parquet):
    imu table at the accelerometer timestamps:
        t_ns, t_epoch_ns, ax, ay, az, gx, gy, gz, mx, my, mz
    gyro/mag are matched to the nearest accelerometer timestamp (no resampling),
    within --tolerance-ms (default 15 ms); otherwise NaN.
    The session meta.json is stored in the Parquet file metadata (key b"swimlogger_meta").
Heart rate goes to data/parquet/<session>_hr.parquet (t_ns, t_epoch_ns, bpm, accuracy).
Raw CSVs stay in data/raw/<session>/.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

PKG = "io.swimlogger"
REMOTE = f"/sdcard/Android/data/{PKG}/files/sessions"
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "parquet"


def find_adb() -> str:
    adb = shutil.which("adb")
    if adb:
        return adb
    sdk = os.environ.get("ANDROID_HOME") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk")
    cand = Path(sdk) / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
    if cand.exists():
        return str(cand)
    sys.exit("adb introuvable : installe platform-tools ou ajoute-le au PATH")


def adb(args: list[str], serial: str | None) -> str:
    cmd = [find_adb()] + (["-s", serial] if serial else []) + args
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"adb a échoué : {' '.join(cmd)}\n{res.stderr.strip()}")
    return res.stdout


def pull(serial: str | None) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    remote = adb(["shell", "ls", REMOTE], serial).split()
    new = [s for s in remote if not (RAW / s / "meta.json").exists() or not _completed(RAW / s)]
    if not new:
        print("Aucune nouvelle séance sur la montre.")
    for s in new:
        print(f"Récupération de {s} ...")
        adb(["pull", f"{REMOTE}/{s}", str(RAW)], serial)


def _completed(d: Path) -> bool:
    try:
        return json.loads((d / "meta.json").read_text())["completed"]
    except Exception:
        return False


def read_xyz(path: Path, prefix: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"t_ns": "int64"})
    return df.rename(columns={"x": f"{prefix}x", "y": f"{prefix}y", "z": f"{prefix}z"}).sort_values("t_ns")


def convert(session: Path, tol_ms: float) -> None:
    meta = json.loads((session / "meta.json").read_text())
    offset = meta["start_epoch_ms"] * 1_000_000 - meta["start_elapsed_ns"]
    tol = int(tol_ms * 1e6)

    imu = read_xyz(session / "acc.csv", "a")
    for name, prefix in (("gyro", "g"), ("mag", "m")):
        f = session / f"{name}.csv"
        if f.exists() and f.stat().st_size > 20:
            imu = pd.merge_asof(imu, read_xyz(f, prefix), on="t_ns", direction="nearest", tolerance=tol)
    imu.insert(1, "t_epoch_ns", imu["t_ns"] + offset)

    if not meta.get("completed"):
        print(f"  attention : {session.name} n'a pas été arrêtée proprement (données jusqu'au dernier flush)")

    OUT.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pandas(imu, preserve_index=False)
    table = table.replace_schema_metadata({**(table.schema.metadata or {}),
                                           b"swimlogger_meta": json.dumps(meta).encode()})
    pq.write_table(table, OUT / f"{session.name}.parquet", compression="zstd")

    hr_f = session / "hr.csv"
    if hr_f.exists() and hr_f.stat().st_size > 20:
        hr = pd.read_csv(hr_f, dtype={"t_ns": "int64"})
        hr.insert(1, "t_epoch_ns", hr["t_ns"] + offset)
        hr.to_parquet(OUT / f"{session.name}_hr.parquet", index=False)

    dur = (imu["t_ns"].iloc[-1] - imu["t_ns"].iloc[0]) / 1e9 if len(imu) > 1 else 0
    gaps = imu["t_ns"].diff().dropna() / 1e6
    print(f"  {session.name}: {len(imu)} lignes, {dur / 60:.1f} min, "
          f"{(len(imu) - 1) / dur if dur else 0:.1f} Hz, trous >50 ms : {(gaps > 50).sum()}, "
          f"plus grand trou : {gaps.max() if len(gaps) else 0:.0f} ms, gyro manquant : {imu['gx'].isna().mean():.1%}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--serial", help="adb serial (ex. 192.168.1.20:41234) si plusieurs appareils")
    p.add_argument("--no-pull", action="store_true")
    p.add_argument("--tolerance-ms", type=float, default=15.0)
    p.add_argument("--force", action="store_true", help="reconvertir même si le Parquet existe")
    a = p.parse_args()

    if not a.no_pull:
        pull(a.serial)
    for s in sorted(d for d in RAW.glob("*") if (d / "acc.csv").exists()):
        if a.force or not (OUT / f"{s.name}.parquet").exists() or not _completed(s):
            convert(s, a.tolerance_ms)


if __name__ == "__main__":
    main()

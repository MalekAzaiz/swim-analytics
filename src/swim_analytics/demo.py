"""Synthetic demo data, written in the Samsung Health export format.

Lets anyone run the dashboard without a Samsung watch. The data is fully synthetic and deterministic (fixed seed):
~10 weeks of pool sessions with a realistic progression (pace and distance per stroke improve), a fast start and
a fade within sessions, a few short sessions and a few misdetected lengths.

Usage: `uv run swim-demo [--out data/demo]`. The dashboard also generates it on the fly when `data/` has no export.
"""

import argparse
import json
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from swim_analytics.sources.samsung import POOL_SWIM, P

DEMO_NAME = "demo"
POOL = 25
START = pd.Timestamp("2026-09-07 07:30")
WEEKS = 10
WEEKDAYS = (0, 2, 5)  # Mon, Wed, Sat


def _sessions(rng: np.random.Generator) -> list[dict]:
    days = [START + pd.Timedelta(weeks=w, days=d) for w in range(WEEKS) for d in WEEKDAYS]
    days = [d for d in days if rng.random() > 0.12]  # a few skipped sessions
    n = len(days)
    out = []
    for i, day in enumerate(days):
        progress = i / max(n - 1, 1)
        short = rng.random() < 0.12
        lengths = int(rng.integers(30, 42)) if short else int(rng.choice([60, 64, 72, 80, 80, 84, 92]))
        out.append(
            dict(
                start=day + pd.Timedelta(minutes=int(rng.integers(0, 600))),
                lengths=lengths,
                pace_100=145 - 13 * progress + rng.normal(0, 2),  # s / 100 m
                dps=1.55 + 0.25 * progress + rng.normal(0, 0.03),  # m / stroke
                fade=0.02 + 0.04 * rng.random(),  # slowdown at the end of the session
                hr_base=rng.normal(140, 6),
                misdetected=rng.random() < 0.25,
            )
        )
    return out


def _lengths(s: dict, rng: np.random.Generator) -> list[dict]:
    n = s["lengths"]
    x = np.linspace(0, 1, n)
    profile = 1 - 0.03 * np.exp(-x * 12) + s["fade"] * x**1.5  # fast start, then a gradual fade
    durations = s["pace_100"] / 4 * profile * (1 + rng.normal(0, 0.025, n))
    strokes = np.clip(np.round(POOL / s["dps"] * profile + rng.normal(0, 0.7, n)), 8, 30)
    out = [
        dict(duration=int(d * 1000), interval=1, stroke_count=int(k), stroke_type="Freestyle", resting_time=0)
        for d, k in zip(durations, strokes, strict=True)
    ]
    if s["misdetected"]:
        out[int(rng.integers(5, n - 5))].update(duration=int(rng.uniform(10, 15) * 1000))
    if rng.random() < 0.1:
        out[0].update(stroke_type="Kickboard", duration=int(rng.uniform(32, 40) * 1000))
    return out


def _heart_rate(s: dict, lengths: list[dict], t0_ms: int, rng: np.random.Generator) -> list[dict]:
    total = int(sum(ln["duration"] for ln in lengths) / 1000)
    t = np.arange(0, total, 1)
    hr = s["hr_base"] + 30 * (1 - np.exp(-t / 300)) + 8 * t / total + rng.normal(0, 2, len(t))
    return [{"heart_rate": round(float(h)), "start_time": t0_ms + int(ti * 1000)} for ti, h in zip(t, hr, strict=True)]


def generate(out: Path, seed: int = 42) -> Path:
    """Write a synthetic Samsung Health export to `out` (overwrites the generated files). Returns `out`."""
    rng = np.random.default_rng(seed)
    js = out / "jsons" / "com.samsung.shealth.exercise"
    rows = []
    for s in _sessions(rng):
        uid = str(uuid.UUID(int=int(rng.integers(0, 2**63)) << 64 | int(rng.integers(0, 2**63))))
        lengths = _lengths(s, rng)
        swim_ms = sum(ln["duration"] + ln["resting_time"] for ln in lengths)
        t0_ms = int(s["start"].timestamp() * 1000)
        hr = _heart_rate(s, lengths, t0_ms, rng)
        folder = js / uid[0]
        folder.mkdir(parents=True, exist_ok=True)
        files = {
            f"{P}additional": {
                "exercise_type": POOL_SWIM,
                "pool_length": POOL,
                "pool_length_unit": "meter",
                "total_distance": float(len(lengths) * POOL),
                "total_duration": swim_ms,
                "lengths": lengths,
            },
            f"{P}live_data": hr,
            "sensing_status": {"heart_rate": {"is_valid": True, "max_hr_custom": 190}},
        }
        for name, content in files.items():
            (folder / f"{uid}.{name}.json").write_text(json.dumps(content), encoding="utf-8")
        hrs = [h["heart_rate"] for h in hr]
        rows.append(
            {
                P + "exercise_type": POOL_SWIM,
                P + "start_time": s["start"].strftime("%Y-%m-%d %H:%M:%S.000"),
                P + "datauuid": uid,
                P + "duration": swim_ms + 60_000,
                P + "distance": float(len(lengths) * POOL),
                P + "calorie": round(swim_ms / 60_000 * 16, 2),
                P + "mean_heart_rate": float(np.mean(hrs)),
                P + "max_heart_rate": float(np.max(hrs)),
            }
        )
    csv = out / "com.samsung.shealth.exercise.20260101000000.csv"
    header = "com.samsung.shealth.exercise,demo,1\n"  # Samsung exports start with a metadata line
    csv.write_text(header + pd.DataFrame(rows).to_csv(index=False), encoding="utf-8")
    (out / "README.txt").write_text("Synthetic demo data generated by swim_analytics.demo — not real data.\n")
    return out


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parents[2]
    p = argparse.ArgumentParser(prog="swim-demo", description="Generate synthetic demo data (Samsung format).")
    p.add_argument("--out", type=Path, default=root / "data" / DEMO_NAME, help="output folder (default: data/demo)")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args(argv)
    print(f"Demo data written to {generate(args.out, args.seed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

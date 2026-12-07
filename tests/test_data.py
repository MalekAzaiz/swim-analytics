"""Tests des calculs sur un mini-export Samsung Health synthétique."""

import json
import os
import time

import pandas as pd
import pytest

from swim_analytics.data import best_split, fmt_pace, hr_zones, latest_export, load

P = "com.samsung.health.exercise."
UID = "abc-123"


def make_export(root, name="export", durations=None, strokes=14):
    durations = durations or [30.0] * 40
    d = root / name
    js = d / "jsons" / "com.samsung.shealth.exercise" / "a"
    js.mkdir(parents=True)
    row = {
        P + "exercise_type": 14001,
        P + "start_time": "2026-12-01 10:00:00.000",
        P + "datauuid": UID,
        P + "duration": int(sum(durations) * 1000),
        P + "calorie": 300.0,
        P + "mean_heart_rate": 150.0,
        P + "max_heart_rate": 180.0,
    }
    csv = d / "com.samsung.shealth.exercise.20261201000000.csv"
    csv.write_text("com.samsung.shealth.exercise,1,1\n" + pd.DataFrame([row]).to_csv(index=False), encoding="utf-8")
    lengths = [
        {
            "duration": int(x * 1000),
            "interval": 1,
            "stroke_count": strokes,
            "stroke_type": "Freestyle",
            "resting_time": 0,
        }
        for x in durations
    ]
    (js / f"{UID}.{P}additional.json").write_text(json.dumps({"pool_length": 25, "lengths": lengths}))
    hr = [{"heart_rate": 150.0, "start_time": 1_000_000 + i * 1000} for i in range(int(sum(durations)))]
    (js / f"{UID}.{P}live_data.json").write_text(json.dumps(hr))
    (js / f"{UID}.sensing_status.json").write_text(json.dumps({"heart_rate": {"max_hr_custom": 200}}))
    return d


def test_fmt_pace():
    assert fmt_pace(135) == "2:15"
    assert fmt_pace(59.6) == "1:00"
    assert fmt_pace(None) == "–"


def test_best_split():
    s = pd.Series([30, 30, 20, 20, 20, 20, 30])
    assert best_split(s, 100) == 80
    assert pd.isna(best_split(s, 400))


def test_load_kpis(tmp_path):
    S, L, HR = load(make_export(tmp_path))
    s = S.iloc[0]
    assert s.distance == 1000
    assert s.pace_100 == pytest.approx(120)
    assert s.swolf == pytest.approx(44)
    assert s.dps == pytest.approx(25 / 14)
    assert s.stroke_rate == pytest.approx(28)
    assert s.hr_max_user == 200
    assert len(HR) == 1200


def test_bad_lengths_excluded(tmp_path):
    S, L, _ = load(make_export(tmp_path, durations=[30.0] * 38 + [12.0, 90.0]))
    assert S.iloc[0].rejected == 2
    assert S.iloc[0].pace_100 == pytest.approx(120)


def test_fade_positive_when_slowing(tmp_path):
    S, _, _ = load(make_export(tmp_path, durations=[30.0] * 20 + [33.0] * 20))
    assert S.iloc[0].fade == pytest.approx(0.1)


def test_latest_export(tmp_path):
    old = make_export(tmp_path, "old")
    new = make_export(tmp_path, "new")
    (tmp_path / "no_exercise").mkdir()
    now = time.time()
    os.utime(old, (now - 100, now - 100))
    os.utime(new, (now, now))
    assert latest_export(tmp_path) == new


def test_hr_zones_sum(tmp_path):
    hr = pd.DataFrame({"t": range(0, 600), "heart_rate": [170] * 600})
    z = hr_zones(hr, 200)
    assert z.sum() == pytest.approx(599 / 60)
    assert z["Z4 80-90%"] == pytest.approx(599 / 60)

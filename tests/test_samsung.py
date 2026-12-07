"""Tests de la source Samsung Health sur un mini-export synthétique."""

import json
import os
import time

import pandas as pd
import pytest

from swim_analytics import sources
from swim_analytics.sources import samsung

P = "com.samsung.health.exercise."
UID = "abc-123"


def make_export(root, name="export", durations=None, strokes=14, stroke_type="Freestyle"):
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
            "stroke_type": stroke_type,
            "resting_time": 0,
        }
        for x in durations
    ]
    (js / f"{UID}.{P}additional.json").write_text(json.dumps({"pool_length": 25, "lengths": lengths}))
    hr = [{"heart_rate": 150.0, "start_time": 1_000_000 + i * 1000} for i in range(int(sum(durations)))]
    (js / f"{UID}.{P}live_data.json").write_text(json.dumps(hr))
    (js / f"{UID}.sensing_status.json").write_text(json.dumps({"heart_rate": {"max_hr_custom": 200}}))
    return d


def test_read_produces_common_format(tmp_path):
    data = sources.read(make_export(tmp_path))  # read() valide le schéma
    s = data.sessions.iloc[0]
    assert s.session == "2026-12-01 10:00"
    assert s.pool == 25
    assert s.hr_max_user == 200
    assert len(data.lengths) == 40
    assert data.lengths.t_start.iloc[1] == pytest.approx(30)
    assert set(data.lengths.stroke_type) == {"freestyle"}
    assert len(data.hr) == 1200


def test_stroke_types_normalized(tmp_path):
    data = sources.read(make_export(tmp_path, stroke_type="Kickboard"))
    assert set(data.lengths.stroke_type) == {"kick"}


def test_short_sessions_skipped(tmp_path):
    data = samsung.read(make_export(tmp_path, durations=[30.0] * 5))
    assert data.sessions.empty


def test_detect(tmp_path):
    (tmp_path / "other").mkdir()
    assert sources.detect(make_export(tmp_path)) is samsung
    assert sources.detect(tmp_path / "other") is None


def test_latest_export(tmp_path):
    old = make_export(tmp_path, "old")
    new = make_export(tmp_path, "new")
    (tmp_path / "no_exercise").mkdir()
    now = time.time()
    os.utime(old, (now - 100, now - 100))
    os.utime(new, (now, now))
    assert sources.latest_export(tmp_path) == new


def test_latest_export_none(tmp_path):
    with pytest.raises(FileNotFoundError):
        sources.latest_export(tmp_path)

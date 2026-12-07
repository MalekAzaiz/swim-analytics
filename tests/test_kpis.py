"""Tests des KPIs à partir du format commun, sans aucune source réelle."""

import numpy as np
import pandas as pd
import pytest

from swim_analytics.kpis import best_split, compute, fmt_pace, hr_zones
from swim_analytics.schema import SwimData, empty_hr


def swim(durations, strokes=14, pool=25, stroke_type="freestyle", hr_max_user=200.0):
    sid = "2026-12-01 10:00"
    t = np.concatenate([[0], np.cumsum(durations)[:-1]])
    sessions = pd.DataFrame(
        [
            dict(
                session=sid,
                date=pd.Timestamp(sid),
                pool=pool,
                duration_min=sum(durations) / 60,
                calories=np.nan,
                hr_mean=150.0,
                hr_max=np.nan,
                hr_max_user=hr_max_user,
            )
        ]
    )
    lengths = pd.DataFrame(
        dict(
            session=sid,
            n=range(1, len(durations) + 1),
            t_start=t,
            duration=durations,
            strokes=strokes,
            stroke_type=stroke_type,
            rest=0.0,
        )
    )
    return SwimData(sessions, lengths, empty_hr()).validate()


def test_fmt_pace():
    assert fmt_pace(135) == "2:15"
    assert fmt_pace(59.6) == "1:00"
    assert fmt_pace(None) == "–"


def test_best_split():
    s = pd.Series([30, 30, 20, 20, 20, 20, 30])
    assert best_split(s, 100) == 80
    assert pd.isna(best_split(s, 400))
    assert best_split(pd.Series([60, 50, 55]), 100, pool=50) == 105


def test_session_kpis():
    S, _, _ = compute(swim([30.0] * 40))
    s = S.iloc[0]
    assert s.distance == 1000
    assert s.pace_100 == pytest.approx(120)
    assert s.swolf == pytest.approx(44)
    assert s.dps == pytest.approx(25 / 14)
    assert s.stroke_rate == pytest.approx(28)
    assert s.best_100 == pytest.approx(120)


def test_pool_50m():
    S, _, _ = compute(swim([60.0] * 20, strokes=30, pool=50))
    s = S.iloc[0]
    assert s.distance == 1000
    assert s.pace_100 == pytest.approx(120)
    assert s.dps == pytest.approx(50 / 30)


def test_bad_lengths_excluded():
    S, _, _ = compute(swim([30.0] * 38 + [12.0, 90.0]))
    assert S.iloc[0].rejected == 2
    assert S.iloc[0].pace_100 == pytest.approx(120)


def test_non_freestyle_excluded():
    S, _, _ = compute(swim([30.0] * 40, stroke_type="kick"))
    assert S.iloc[0].rejected == 40


def test_fade_positive_when_slowing():
    S, _, _ = compute(swim([30.0] * 20 + [33.0] * 20))
    assert S.iloc[0].fade == pytest.approx(0.1)


def test_default_hr_max_when_unknown():
    S, _, _ = compute(swim([30.0] * 40, hr_max_user=np.nan))
    assert S.iloc[0].hr_max_user == 190


def test_hr_zones_sum():
    hr = pd.DataFrame({"t": range(0, 600), "heart_rate": [170] * 600})
    z = hr_zones(hr, 200)
    assert z.sum() == pytest.approx(599 / 60)
    assert z["Z4 80-90%"] == pytest.approx(599 / 60)


def test_schema_rejects_missing_columns():
    data = swim([30.0] * 40)
    with pytest.raises(ValueError, match="colonnes manquantes"):
        SwimData(data.sessions.drop(columns="pool"), data.lengths, data.hr).validate()


def test_schema_rejects_unknown_stroke():
    with pytest.raises(ValueError, match="non normalisés"):
        swim([30.0] * 40, stroke_type="Freestyle")

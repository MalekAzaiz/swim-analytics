"""Tests des KPIs à partir du format commun, sans aucune source réelle."""

import numpy as np
import pandas as pd
import pytest

from swim_analytics.kpis import (
    SPLITS,
    acwr,
    acwr_daily,
    analysed,
    best_split,
    compute,
    fmt_pace,
    hr_zones,
    normalize_kpis,
    pr_progression,
    speed_decomposition,
)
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
            block=1,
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


def test_stroke_fade():
    data = swim([30.0] * 40)
    data.lengths.loc[30:, "strokes"] = 16  # dernier quart : 16 au lieu de 14
    S, _, _ = compute(data)
    assert S.iloc[0].stroke_fade == pytest.approx(16 / 14 - 1)


def test_speed_is_rate_times_amplitude():
    S, _, _ = compute(swim([30.0] * 40))
    s = S.iloc[0]
    assert s.speed_v == pytest.approx(s.sr_v * s.dpm_v)
    assert s.speed_v == pytest.approx(50)


def test_speed_decomposition_sums():
    S = pd.DataFrame({"speed_v": [50.0, 50.0, 55.0], "sr_v": [28.0, 24.0, 28.0], "dpm_v": [50 / 28, 50 / 24, 55 / 28]})
    D = speed_decomposition(S)
    assert D.gain_speed.iloc[1] == pytest.approx(0)
    assert D.gain_dps.iloc[1] == pytest.approx(np.log(28 / 24))  # même vitesse, plus d'amplitude
    assert D.gain_sr.iloc[1] == pytest.approx(-np.log(28 / 24))
    assert (D.gain_dps + D.gain_sr).iloc[2] == pytest.approx(D.gain_speed.iloc[2])


def test_pr_progression():
    S = pd.DataFrame({f"best_{d}": [np.nan] * 4 for d in SPLITS})
    S["best_100"] = [120.0, 125.0, 118.0, np.nan]
    P = pr_progression(S)
    assert P.pr_100.tolist()[:3] == [120, 120, 118]
    assert P.is_pr_100.tolist() == [True, False, True, False]


def sessions_on(days, dist=2000):
    return pd.DataFrame({"date": pd.to_datetime(days), "distance": dist})


def test_acwr_needs_28_days():
    S = acwr(sessions_on(["2026-11-01", "2026-11-10"]))
    assert S.acwr.isna().all()


def test_acwr_steady_load_is_one():
    days = pd.date_range("2026-10-01", periods=10, freq="7D")  # 1 séance / semaine
    S = acwr(sessions_on(days))
    assert S.acwr.iloc[-1] == pytest.approx(1)
    assert S.acute_m.iloc[-1] == 2000


def test_acwr_spike():
    days = list(pd.date_range("2026-10-01", periods=5, freq="7D")) + list(pd.date_range("2026-11-02", periods=3))
    S = acwr(sessions_on(days))
    # au 04/11 — 7 derniers jours : 29/10 + 02, 03, 04/11 = 8000 m
    # 28 derniers jours : 08, 15, 22, 29/10 + 3 séances = 14000 m → 3500 m/semaine
    assert S.acute_m.iloc[-1] == 8000
    assert S.acwr.iloc[-1] == pytest.approx(8000 / 3500)


def test_analysed_filters_and_rebases():
    S = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-01", "2026-11-02", "2026-11-03"]),
            "distance": [850, 2000, 2000],
            "speed_v": [60.0, 50.0, 55.0],
            "sr_v": [30.0, 28.0, 28.0],
            "dpm_v": [2.0, 50 / 28, 55 / 28],
            **{f"best_{d}": [100.0, 120.0, 118.0] for d in SPLITS},
        }
    )
    A = analysed(S, 1500)
    assert A.distance.tolist() == [2000, 2000]
    assert A.gain_speed.iloc[0] == 0  # référence = 1re séance retenue, pas la courte
    assert A.is_pr_100.tolist() == [True, True]  # le 100 m rapide de la séance courte ne compte pas
    assert analysed(S, 5000).empty


def test_normalize_kpis_better_is_up():
    S = pd.DataFrame({"pace_100": [140.0, 130.0, 135.0], "dps": [1.6, 1.8, 1.7], "swolf": [48.0, 48.0, 48.0]})
    N = normalize_kpis(S, ["pace_100", "dps", "swolf"])
    assert N.pace_100.tolist() == [0, 1, 0.5]  # allure la plus rapide (130) en haut
    assert N.dps.tolist() == pytest.approx([0, 1, 0.5])
    assert N.swolf.tolist() == [0.5] * 3  # constant


def test_best_split_skips_windows_with_rejected_length():
    s = pd.Series([30, 30, np.nan, 20, 20, 20, 20, 30])  # longueur rejetée en 3e position
    assert best_split(s, 100) == 80  # seule fenêtre valide de 4 : les 4 × 20
    assert pd.isna(best_split(pd.Series([20, np.nan, 20, 20, 20]), 100))


def test_records_do_not_stitch_across_rejected_length():
    d = [30.0] * 10 + [12.0] + [30.0] * 10  # 12 s = mal détectée, au milieu
    S, _, _ = compute(swim(d))
    assert pd.isna(S.iloc[0].best_400)  # 16 longueurs consécutives impossibles : 10 avant, 10 après
    assert S.iloc[0].best_200 == pytest.approx(8 * 30)


def test_acwr_daily_stops_at_last_session():
    S = pd.DataFrame({"date": pd.to_datetime(["2026-11-01", "2026-12-01"]), "distance": 2000})
    d = acwr_daily(S)
    assert d.date.max() == pd.Timestamp("2026-12-01")
    assert acwr_daily(S, end=pd.Timestamp("2026-12-05")).date.max() == pd.Timestamp("2026-12-05")

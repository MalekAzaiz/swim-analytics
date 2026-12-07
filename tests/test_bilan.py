"""Tests de la commande swim-bilan sur des séances synthétiques (format après compute)."""

import numpy as np
import pandas as pd
import pytest

from swim_analytics.bilan import previous_bilan, report, snapshot
from swim_analytics.kpis import SPLITS


def sessions(days, pace=(130.0,), dist=2000):
    n = len(days)
    pace = list(pace) * n if len(pace) == 1 else list(pace)
    S = pd.DataFrame(
        {
            "session": [f"{d} 10:00" for d in days],
            "date": pd.to_datetime(days),
            "distance": dist,
            "pace_100": pace,
            "dps": 1.8,
            "fade": 0.02,
            "stroke_fade": 0.03,
            "stroke_rate": 25.0,
            "swolf": 48.0,
            "speed_v": [6000 / p for p in pace],
            "sr_v": 25.0,
            "dpm_v": [6000 / p / 25 for p in pace],
        }
    )
    for d in SPLITS:
        S[f"best_{d}"] = np.array(pace) * d / 100
    return S


DAYS = ["2026-11-01", "2026-11-03", "2026-11-05", "2026-11-20", "2026-11-22", "2026-11-24"]


def test_snapshot_uses_last_three():
    S = sessions(DAYS, pace=[140, 140, 140, 130, 132, 134])
    snap = snapshot(S, None, 1500)
    assert snap["Allure moyenne /100 m"] == pytest.approx(132)
    assert snap["Meilleur 1500 m"] == pytest.approx(130 * 15)
    assert snap["_sessions"] == 6


def test_snapshot_as_of_previous_bilan():
    S = sessions(DAYS, pace=[140, 138, 136, 130, 130, 130])
    snap = snapshot(S, pd.Timestamp("2026-11-10"), 1500)
    assert snap["_sessions"] == 3
    assert snap["Allure moyenne /100 m"] == pytest.approx(138)


def test_snapshot_excludes_short_sessions():
    S = sessions(DAYS, pace=[140] * 5 + [120])
    S.loc[5, "distance"] = 800
    snap = snapshot(S, None, 1500)
    assert snap["Allure moyenne /100 m"] == pytest.approx(140)
    assert snap["_sessions"] == 6 and snap["_analysed"] == 5


def test_previous_bilan(tmp_path):
    b = tmp_path / "bilans"
    b.mkdir()
    assert previous_bilan(tmp_path) is None
    for name in ("2026-11-01.md", "2026-12-07.md", "_MODELE.md", "notes.md"):
        (b / name).write_text("x")
    assert previous_bilan(tmp_path) == pd.Timestamp("2026-12-07")


def test_report_compares_and_lists_new_sessions():
    S = sessions(DAYS, pace=[140, 138, 136, 130, 130, 130])
    out = report(S, pd.Timestamp("2026-11-10"), 1500, "export")
    assert "| Allure moyenne /100 m | **2:10** | -8 s (était 2:18) |" in out
    assert "Séances depuis le bilan précédent (3)" in out
    assert "Nouveaux records" in out and "1500 m : 32:30 (20/11)" in out


def test_report_without_previous_bilan():
    out = report(sessions(DAYS), None, 1500, "export")
    assert "aucun bilan précédent" in out


def test_best_1500_diff_in_minutes():
    S = sessions(DAYS, pace=[140, 138, 136, 130, 130, 130])
    out = report(S, pd.Timestamp("2026-11-10"), 1500, "export")
    assert "| Meilleur 1500 m | **32:30** | -1:30 (était 34:00) |" in out

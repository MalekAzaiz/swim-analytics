"""Tests of the synthetic demo data and of the real-export / demo selection."""

import pandas as pd
import pytest

from swim_analytics import sources
from swim_analytics.demo import generate
from swim_analytics.kpis import analysed, compute


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    return generate(tmp_path_factory.mktemp("data") / "demo")


def test_demo_is_a_valid_samsung_export(demo):
    assert sources.detect(demo).NAME == "Samsung Health"
    data = sources.read(demo)  # validates the common schema
    assert 20 <= len(data.sessions) <= 30
    assert not data.hr.empty


def test_demo_is_deterministic(tmp_path, demo):
    other = sources.read(generate(tmp_path / "demo"))
    pd.testing.assert_frame_equal(other.lengths, sources.read(demo).lengths)


def test_demo_shows_realistic_progression(demo):
    S, L, _ = compute(sources.read(demo))
    A = analysed(S, 1500)
    assert A.pace_100.tail(3).mean() < A.pace_100.head(3).mean() - 5  # faster
    assert A.dps.tail(3).mean() > A.dps.head(3).mean() + 0.1  # more glide
    assert 125 < A.pace_100.min() and A.pace_100.max() < 155  # plausible paces (2:05–2:35)
    assert (S.distance < 1500).any()  # some short sessions
    assert (~L.valid).any()  # some misdetected lengths
    assert A.fade.mean() > 0  # fade within sessions


def test_real_export_preferred_over_demo(tmp_path):
    generate(tmp_path / "demo")
    export, is_demo = sources.export_or_demo(tmp_path)
    assert is_demo and export.name == "demo"
    generate(tmp_path / "my_export")  # any real export (here: same format)
    export, is_demo = sources.export_or_demo(tmp_path)
    assert not is_demo and export.name == "my_export"


def test_demo_generated_when_data_dir_missing(tmp_path):
    export, is_demo = sources.export_or_demo(tmp_path / "data")
    assert is_demo and sources.detect(export)

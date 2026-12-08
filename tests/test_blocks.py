import json

import numpy as np
from test_samsung import UID, make_export

from swim_analytics.blocks import block_numbers, exercise_end, pauses_from_live, rests_after_lengths
from swim_analytics.sources import samsung

STRUCTURE = [20] + [4] * 10 + [26]  # séance du 2026-12-07 : 500 m + 10 × 100 m + 650 m


def live_internal(durations, pauses_after, drift=0.0, pause_s=50.0, before=0.0, after=0.0, t0=1_000_000_000):
    """Simule live_data_internal : un point toutes les 10 s de temps d'exercice, l'horloge réelle avançant
    pendant les pauses. `drift` : le temps d'exercice réel est (1 - drift) × la somme des durées Samsung."""
    exo = np.cumsum(durations) * (1 - drift)
    total = exo[-1]
    stops = [(0.0, before)] + [(exo[k - 1], pause_s) for k in pauses_after] + [(total, after)]
    pts, el = [], 0.0
    while el <= total:
        wall = el + sum(p for at, p in stops if at <= el and p and (at < el or at == 0.0))
        pts.append({"start_time": int(t0 + wall * 1000), "elapsed_time": int(el * 1000)})
        el += 10.0
    if after:
        pts.append(
            {"start_time": int(t0 + (total + sum(p for _, p in stops)) * 1000), "elapsed_time": int(total * 1000)}
        )
    return pts


def lengths_for(structure, seed=0):
    rng = np.random.default_rng(seed)
    return list(rng.normal(31, 2, sum(structure)))


def test_pauses_from_live_detects_jumps():
    pts = [
        {"start_time": 0, "elapsed_time": 0},
        {"start_time": 10_000, "elapsed_time": 10_000},
        {"start_time": 70_000, "elapsed_time": 20_000},
        {"start_time": 80_000, "elapsed_time": 30_000},
    ]
    assert pauses_from_live(pts) == [(10.0, 50.0)]
    assert exercise_end(pts) == 30.0


def test_interval_session_with_drift_is_split_exactly():
    durations = lengths_for(STRUCTURE)
    cuts = list(np.cumsum(STRUCTURE)[:-1])
    pts = live_internal(durations, cuts, drift=0.012, before=96, after=57)
    rests = rests_after_lengths(durations, pauses_from_live(pts), exercise_end(pts))
    blocks = block_numbers(rests)
    assert [blocks.count(b) for b in sorted(set(blocks))] == STRUCTURE


def test_without_scale_correction_drift_breaks_the_split():
    durations = lengths_for(STRUCTURE)
    pts = live_internal(durations, list(np.cumsum(STRUCTURE)[:-1]), drift=0.012)
    blocks = block_numbers(rests_after_lengths(durations, pauses_from_live(pts), end=None))
    assert [blocks.count(b) for b in sorted(set(blocks))] != STRUCTURE


def test_edge_pauses_are_ignored():
    durations = [30.0] * 10
    rests = rests_after_lengths(durations, [(0.5, 90.0), (300.0, 40.0)], end=300.0)
    assert rests == [0.0] * 10


def test_no_pauses_one_block():
    assert block_numbers(rests_after_lengths([30.0] * 5, [])) == [1] * 5


def test_samsung_reader_fills_rest_and_block(tmp_path):
    durations = [30.0] * 40
    export = make_export(tmp_path, durations=durations)
    pts = live_internal(durations, [20], pause_s=60)
    (export / "jsons" / "com.samsung.shealth.exercise" / "a" / f"{UID}.live_data_internal.json").write_text(
        json.dumps(pts)
    )
    ln = samsung.read(export).validate().lengths
    assert ln.loc[ln.n == 20, "rest"].item() == 60.0
    assert ln.block.tolist() == [1] * 20 + [2] * 20
    assert ln.loc[ln.n == 21, "t_start"].item() == 20 * 30.0 + 60.0


def test_samsung_reader_without_live_internal_is_one_block(tmp_path):
    ln = samsung.read(make_export(tmp_path)).lengths
    assert set(ln.block) == {1} and ln.rest.sum() == 0


def test_short_stop_is_a_rest_but_not_a_new_block():
    assert block_numbers([0.0, 8.0, 0.0, 20.0, 0.0]) == [1, 1, 1, 1, 2]


def test_pause_resume_then_stop_after_last_length():
    # 26/10 : pause après la 80e longueur, montre relancée ~27 s sans nager, puis arrêtée
    durations = [35.0] * 80
    total = sum(durations)
    rests = rests_after_lengths(durations, [(total - 1.5, 1830.0)], end=total + 26.0)
    assert block_numbers(rests) == [1] * 80

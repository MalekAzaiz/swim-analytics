# Swim Analytics — pool swimming dashboard

**English** · [Français](README.fr.md)

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://swim-analytics.streamlit.app)

A Streamlit dashboard to track pool swimming performance (25 m or 50 m pools) from a Samsung Health export (Galaxy Watch), built around a concrete goal: the swim leg of an Olympic-distance triathlon (1500 m).

![Key metrics tab](docs/screenshots/key-metrics.png)

<details><summary>More screenshots</summary>

![Overview tab](docs/screenshots/overview.png)
![Session detail tab](docs/screenshots/session-detail.png)

</details>

*Screenshots use the synthetic demo data.*

## Try it without a watch

```
uv run streamlit run src/swim_analytics/app.py
```

With no export in `data/`, the dashboard generates and shows **synthetic demo data** (~10 weeks of sessions in the Samsung format, with a realistic progression); a "Demo data" banner says so. Real exports always take priority. To regenerate the demo explicitly: `uv run swim-demo`.

### Online demo (Streamlit Community Cloud)

On [share.streamlit.io](https://share.streamlit.io): *Create app* → repository `MalekAzaiz/swim-analytics`, branch `main`, main file `src/swim_analytics/app.py`, **Python 3.13** (advanced settings). `requirements.txt` installs the project; with no `data/` folder online, the app runs on the demo data.

Live at **https://swim-analytics.streamlit.app/**. How updates work:

- every push to `main` redeploys the app automatically: about a minute for a code change, 2–3 minutes when dependencies change (full reinstall); other branches and local commits do not affect it;
- the CI does **not** gate the deployment: both run in parallel, so broken code pushed to `main` goes live even if the tests fail. Run `uv run pytest` and the app locally before pushing, and use a separate branch for larger changes;
- online, the app always shows the demo data (`data/` is not in the repository); changing the demo generator changes what visitors see;
- *Manage app* (bottom right of the app, when signed in) shows the server logs and can restart the app; a free app sleeps after a few days without visits and takes ~30 s to wake up.

## Getting started

1. In the Samsung Health app: *Settings → Download personal data*.
2. Unzip the full export (CSV files **and** the `jsons/` folder) into `data/`.
3. Install [uv](https://docs.astral.sh/uv/) if needed: `winget install astral-sh.uv`.
4. Double-click `lancer_dashboard.bat` (Windows).
   On first launch, uv installs Python and the dependencies pinned in `uv.lock`.

Manual launch:

```
uv run streamlit run src/swim_analytics/app.py
```

The dashboard automatically reads **the most recent sub-folder of `data/`** that contains workout data (the `demo` folder is only used when there is no real export). Set the `SWIM_DATA_DIR` environment variable to read exports from another folder.

## Development

```
uv sync                 # set up the environment (including pytest and ruff)
uv run pytest           # tests
uv run ruff check .     # lint
uv run ruff format .    # format
uv add <package>        # add a dependency
```

Continuous integration (GitHub Actions) runs ruff and pytest on every push and pull request.

## Dashboard

**Key metrics tab** — what matters for the 1500 m goal (mean of the last 3 sessions vs the first 3):
- key metrics: average pace per 100 m (and best 1500 m), distance per stroke, pace drop at the end of the session;
- useful context: speed breakdown, technique fatigue, stroke rate, acute:chronic workload ratio;
- secondary: SWOLF, 100 m and 400 m records, average heart rate (indicative only).

**Overview tab** — comparison across sessions:
- progress chart: pick any metrics (pace, SWOLF, distance per stroke, pace drop, technique fatigue); each is rescaled so that *up = better*, with optional moving average;
- stroke rate on its own chart (it has no "better" direction);
- speed breakdown: share of the speed change due to stroke length vs stroke rate (log-additive points);
- best times over 100 / 200 / 400 / 1000 / 1500 m of consecutive lengths, and how they evolve;
- weekly volume and acute:chronic workload ratio (7-day volume ÷ 28-day weekly average, safe zone 0.8–1.3);
- heart rate vs pace by quadrant (indicative), session table.

**Session detail tab** — one session:
- metrics vs the average of the other sessions: variability, pace drop, second half / first half ratio, technique fatigue;
- pace and strokes per length, 100 m splits;
- heart rate: curve, zones, pace/HR decoupling.

## Training review

Two separate pieces:

| | What | Role |
|---|---|---|
| `swim-bilan` | Python command (tested) | computes the key metrics (same as the Key metrics tab) and compares them with the previous review |
| `bilan-natation` | Claude Code skill (`.claude/skills/bilan-natation/`) | review procedure: metrics, how the swimmer feels, check against the plan, proposed adjustments, writing the training log |

**Running a review:**
1. put the new export in `data/`;
2. in Claude Code, at the project root: `/bilan-natation`;
3. Claude runs `swim-bilan`, asks how training felt, checks each priority of the plan against its metric and proposes adjustments based on explicit rules (workload, interval targets held, pace drop…);
4. only after the swimmer approves does it write `journal/bilans/YYYY-MM-DD.md` and, if the plan changes, a new version of `journal/PLAN.md`.

**Metrics only**, without Claude:

```
uv run swim-bilan                         # compare with the latest file in journal/bilans/
uv run swim-bilan --depuis 2026-11-01     # compare with another date
uv run swim-bilan --min-distance 1000     # different minimum session distance
```

To compare, the command recomputes the metrics as of the previous review's date from the same export: nothing is parsed back from the markdown files.

The adjustment rules are generic training principles, weighted by how the swimmer feels; they are no substitute for a coach or medical advice.

## Data notes

- Minimum analysed distance, adjustable in the sidebar (1500 m by default): shorter sessions are excluded from comparisons and records, but still count towards volume and workload.
- Only pool swimming sessions (`exercise_type = 14001`) with at least 10 lengths are used.
- Lengths with a pace outside 1:20–4:00 per 100 m (20–60 s in a 25 m pool), or not freestyle, are treated as misdetected and excluded.
- Records are swim time over strictly consecutive lengths (turns included, rest excluded, no rejected length in between): not race times.
- Wrist heart rate in water is **indicative only**: often unreliable.
- The export contains no raw accelerometer or gyroscope data.

## Adding a data source (Apple, Garmin/FIT…)

```
sources/samsung.py ─┐
sources/<other>.py ─┼─► SwimData (schema.py) ─► kpis.py ─► app.py
                    ┘
```

1. Create `src/swim_analytics/sources/<platform>.py` with:
   - `NAME`: display name;
   - `detect(path) -> bool`: recognises an export from this platform;
   - `read(path) -> SwimData`: returns the three tables described in `schema.py`, with normalised stroke types (`freestyle`, `kick`…).
2. Add it to `SOURCES` in `sources/__init__.py`.
3. Add a test `tests/test_<platform>.py` on a small synthetic export.

Metrics and dashboard need no change.

## Project structure

| Path | Role |
|---|---|
| `src/swim_analytics/schema.py` | common data format (sessions, lengths, heart rate) |
| `src/swim_analytics/sources/` | one reader per platform (`samsung.py`) + automatic detection |
| `src/swim_analytics/kpis.py` | metric computation, source-independent |
| `src/swim_analytics/app.py` | Streamlit UI |
| `src/swim_analytics/bilan.py` | `swim-bilan` command |
| `src/swim_analytics/demo.py` | synthetic demo data generator (`swim-demo`) |
| `.claude/skills/bilan-natation/` | Claude Code skill for the training review |
| `tests/` | tests for metrics (common format), the Samsung source (synthetic export), `swim-bilan` and the demo data |
| `pyproject.toml` / `uv.lock` | dependencies and configuration (ruff, pytest) |
| `lancer_dashboard.bat` | double-click launcher |
| `data/` | Samsung Health exports and generated demo data (git-ignored) |
| `docs/` | roadmap (`ROADMAP.md`) and decision log (`DECISIONS.md`), in French |
| `journal/` | training plan and dated reviews: only templates are versioned, personal content is git-ignored (see `journal/README.md`) |

# Stellarium dataset generator

Turns [Stellarium](https://stellarium.org) into a data source. The notebook connects to a running Stellarium through its Remote Control plugin and logs the live state of any celestial object at the interval you choose, for as long as you like. That covers planets, moons, stars, satellites, comets, asteroids and deep-sky objects. Each sample records altitude/azimuth (apparent and geometric), RA/Dec (current epoch and J2000), magnitude, distance, constellation, and every other field Stellarium exposes.

## What it handles

- **Name lookup.** Object names are resolved through Stellarium's search, so `"M42"`, `"HIP 32349"`, `"(1) Ceres"` and `"ISS (ZARYA)"` all work. Unknown names are skipped with a message.
- **Interval guidance.** A pre-flight table warns when an interval is too fine for the object type, and estimates the number of rows.
- **Stellarium closing.** If Stellarium closes mid-run, the logger waits and resumes, then fills the missed intervals with `gap` rows (logged in `gaps.json`).
- **Sleep and failures.** System sleep is detected and flagged. Failed queries are retried, then recorded as `failed` rows.
- **Safe saving.** Each object's CSV is checkpointed every 100 rows. Ctrl+C saves cleanly, and an optional merged CSV is written at the end.

## Run it

1. In Stellarium: **F2 → Plugins → Remote Control**. Tick *Load at startup*, then in *Configure* enable Remote Control and CORS on port 8090. Restart Stellarium.
2. Then:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt jupyter
.venv/bin/jupyter notebook stellarium_pipeline.ipynb
```

Edit only the configuration cell: your location, the objects, the interval and an optional end time. Then run the cells top to bottom. Output goes to `stellarium_data/`.

To run headless, override any configuration key with JSON in `STELLARIUM_CONFIG`:

```bash
STELLARIUM_CONFIG='{"objects": ["Moon", "Jupiter"], "interval_seconds": 300, "end_time": "2026-12-31 23:00:00"}' \
  .venv/bin/jupyter nbconvert --to notebook --execute --ExecutePreprocessor.timeout=-1 stellarium_pipeline.ipynb
```

## Test

```bash
.venv/bin/pip install pytest nbconvert ipykernel
.venv/bin/python -m pytest -q tests
```

The test runs the whole notebook against a small fake of Stellarium's Remote Control API (status, location, find, info). It checks that known objects are logged until the end time, that an unknown object is skipped, and that every row is a fresh `ok` reading. No Stellarium install is needed.

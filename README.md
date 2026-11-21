# BrownIn: Brown-ins, not blackouts

Software-only, simulation-first prototype. Pools enrolled households' inverter batteries to keep a stressed feeder energised for neighbours.

## Honest stage
Functional software prototype with a simulation-validated control loop. No field validation, no real devices.

## Run commands
```
make demo        # run API (uvicorn) on :8000
make results     # regenerate v2_results.json + scenarios/results.json + sensitivity.json
make test        # run pytest
# frontend:
cd web && npm install && npm run dev
```

## Reproduce results
```
python brownin_v2.py          # writes v2_results.json
python brownin_v2.py selfcheck
python scenarios/run.py
python scenarios/sensitivity.py
python scenarios/forecast_benchmark.py
```

## Demo access

`POST /auth/demo` returns a signed **read-only** demo credential when `DEMO_MODE=1`.
It can be used for dashboard reads; using it on a write endpoint returns `403`.
The API remains intentionally open for local, seeded demonstrations—this is not
production authentication. `GET /forecast/benchmark` exposes the reproducible
synthetic-history, chronological hold-out comparison between persistence and a
small gradient-boosting model.

## Architecture
See docs/architecture.mmd.

## Limitations
Synthetic data only; no rebound modelling in v2; no field validation. See docs/limits.md.

## Licence
TBD.

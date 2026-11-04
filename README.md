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
```

## Architecture
See docs/architecture.mmd.

## Limitations
Synthetic data only; no rebound modelling in v2; no field validation. See docs/limits.md.

## Licence
TBD.

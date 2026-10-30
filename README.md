# BrownIn: Brown-ins, not blackouts

Software-only, simulation-first prototype. Pools enrolled households' inverter batteries to keep a stressed feeder energised for neighbours.

## Honest stage
Functional software prototype with a simulation-validated control loop. No field validation, no real devices.

## Quickstart
```
make demo    # run API + frontend
make results # regenerate v2_results.json
make test    # run tests
```

## Reproduce results
```
python brownin_v2.py          # writes v2_results.json
python brownin_v2.py selfcheck
python scenarios/run.py
```

## Architecture
See docs/architecture.mmd and docs/architecture.svg.

## Limitations
Synthetic data only; no rebound modelling; no field validation. See docs/limits.md.

## Licence
TBD.

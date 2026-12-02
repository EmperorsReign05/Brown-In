# BrownIn

A deterministic [SIM] demonstration of pooling inverter-backed load to protect unbacked neighbours on a constrained feeder. The dashboard controls a real SQLite-backed FastAPI simulation; it is not connected to physical hardware.

## Local setup

Requires Python 3.12+, Node 20+, and npm. Install dependencies once from the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix web
```

## Run locally — two commands

Run these in two terminals, both from the repository root:

```sh
.venv/bin/python -m uvicorn api.main:app --reload
npm run dev --prefix web
```

Open [the dashboard](http://localhost:5173) and [API docs](http://localhost:8000/docs). Override the frontend API with `VITE_API_URL` if needed. The first API startup seeds three 500-home feeders into `brownin-live.db` (base seed 42, deterministic feeder offsets). F-12 demonstrates dispatch, F-08 demonstrates unsafe refusal, and F-21 has a smaller deficit.

## Demonstration path

1. In Operations, select F-12 and Create / Propose Event. Inspect exclusions and the projected unbacked beneficiary count, then Approve Event.
2. Step +15 min. Expand Failure Theatre and inject gateway loss. Confirm relief drops immediately, and inspect fail-safe CLOSED tickets in Field Work.
3. Step again to recruit another wave. In Households, filter Dispatched, select a home, switch English/हिन्दी and Skip Tonight. Its relay closes immediately.
4. Test Medical Override: the API rejects it with `403 MEDICAL_PROTECTED_IMMUTABLE` and persists the audit attempt.
5. Close Event to simulate four reconnection waves. Audit & Limits shows rebound, downloadable safety/replay evidence, earned credits and receipt verification.

All operational times are simulated. Stepping advances 15 minutes, and four control steps complete the one-hour event. Closing also simulates up to 45 minutes of staggered reconnection; battery energy while waiting is accounted for. Reserve-constrained homes reconnect immediately. Emergency Abort immediately restores relays; its recharge staggering is modelled separately. Only contact-confirmed open relays deliver relief; only measured simulated energy earns receipts. SOC, skips, failed gateways and turns persist across events; restarting does not reset them. Use `BROWNIN_DB=/absolute/path/fresh-demo.db` to run a separate fresh demonstration.

## Verification

```sh
.venv/bin/python scripts/verify.py
```

This runs the four requested checks: `python -m pytest tests/ -q`, `python brownin_v2.py selfcheck`, `make results`, and `cd web && npm run build` using the virtual environment. It writes `verification.json` with command results and a source fingerprint. The live readiness scorecard shows GREEN only when all checks passed and the current source fingerprint matches. Physical/lab and field/shadow-mode evidence always remain RED / UNTESTED.

`make results PYTHON=.venv/bin/python` regenerates monthly Monte Carlo, sensitivity, forecast benchmark and the **Multi-Day SOC Stress** results. The stress case carries SOC without recharge through three evenings and refuses Day 3. Monthly comparisons retain their independent-event SOC reset assumption.

## Controller and audit contract

- `/feeders`, `/homes`, `/events/{eid}/proposal`, `/events/{eid}/state`: live feeder, envelope and time series.
- `/events/{eid}/approve`, `/step`, `/close`, `/abort`: transactional controller actions; duplicate approval is idempotent.
- `/events/{eid}/inject-fault`, `/homes/{hid}/skip`, `/homes/{hid}/commissioning`, `/faults`: consent, faults and persisted commissioning.
- `/events/{eid}/safety-case`, `/receipts`, `/credits`, `/receipts/verify`, `/evidence`: pseudonymous evidence and SHA-256 receipt chain.

Receipt exports use a fixed allowlist and pseudonymous home IDs. SQLite triggers reject receipt updates/deletes; verification independently detects row tampering if these protections are bypassed. No data is staged automatically. Generated databases, bytecode, logs and node_modules are ignored.

`POST /auth/demo` returns a signed read-only demo credential when `DEMO_MODE=1`; write endpoints reject this token. The local demo permits unauthenticated controller actions. Production identity, physical contacts, SMS delivery and autonomous wall-clock operation are outside this demonstration.

See [Honest Limits](docs/limits.md) for modelling assumptions and validation gaps.

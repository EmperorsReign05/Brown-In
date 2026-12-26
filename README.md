# BrownIn

A deterministic [SIM] demonstration of pooling inverter-backed load to protect unbacked neighbours on a constrained feeder. The dashboard controls a real SQLite-backed FastAPI simulation; it is not connected to physical hardware.

## Local setup

Requires Python 3.12+, Node 20.19+ or 22.12+, and npm. Install dependencies once from the repository root:

macOS / Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix web
```

Windows PowerShell (with a standard Windows Python installation):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix web
```

Use an installed Python version of 3.12 or newer if `py -3.12` is unavailable. MSYS2 Python may create `.venv/bin/python.exe` instead; install its compatible dependencies with the MSYS2 toolchain.

## Run locally — two commands

Run these in two terminals, both from the repository root:

```sh
.venv/bin/python -m uvicorn api.main:app --reload
npm run dev --prefix web
```

On Windows PowerShell, use these commands in two terminals instead:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --reload
npm.cmd run dev --prefix web
```

Open [the dashboard](http://localhost:5173) and [API docs](http://localhost:8000/docs). Override the frontend API with `VITE_API_URL` if needed. The first API startup seeds three 500-home feeders into `brownin-live.db` (base seed 42, deterministic feeder offsets). F-12 demonstrates dispatch, F-08 demonstrates unsafe refusal, and F-21 has a smaller deficit.

## Demonstration path

For a plain-language explanation of the event, graphs, battery calculations and reviewer questions, see the [walkthrough guide](docs/walkthrough-guide.md).

1. In Operations, select F-12 and Create / Propose Event. Inspect exclusions and the projected unbacked beneficiary count, then Approve Event.
2. Step +15 min. Expand Failure Theatre and inject gateway loss. Confirm relief drops immediately, and inspect fail-safe CLOSED tickets in Field Work.
3. Step again to recruit another wave. In Households, filter Dispatched, select a home, switch English/हिन्दी and Skip Tonight. Its relay closes immediately.
4. Test Medical Override: the API rejects it with `403 MEDICAL_PROTECTED_IMMUTABLE` and persists the audit attempt.
5. Close Event to simulate four reconnection waves. In Operations, compare immediate, staggered and feeder-aware charging for the same battery energy debt. The table shows projected feeder peak, overload minutes, grid energy drawn and battery energy still owed after four hours. Audit & Limits shows rebound, downloadable safety/replay evidence, earned credits and receipt verification.

All operational times are simulated. Stepping advances 15 minutes, and four control steps complete the one-hour event. Closing also simulates up to 45 minutes of staggered reconnection; battery energy while waiting is accounted for. Reserve-constrained homes reconnect immediately. Emergency Abort immediately restores relays; its recharge staggering is modelled separately. Only contact-confirmed open relays deliver relief; only measured simulated energy earns receipts. SOC, skips, failed gateways and turns persist across events; restarting does not reset them. Use `BROWNIN_DB=/absolute/path/fresh-demo.db` to run a separate fresh demonstration.

## Verification

```sh
.venv/bin/python scripts/verify.py
```

On Windows PowerShell, with GNU `make` on `PATH`:

```powershell
.\.venv\Scripts\python.exe scripts\verify.py
```

To run the Python tests and frontend build individually without `make`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
.\.venv\Scripts\python.exe brownin_v2.py selfcheck
npm.cmd run build --prefix web
npm.cmd run typecheck --prefix web
```

This runs pytest, the controller selfcheck, `make results`, the frontend TypeScript check and the frontend production build. It writes `verification.json` with command results and a source fingerprint. The live readiness scorecard shows GREEN only when all checks passed and the current source fingerprint matches. Physical/lab and field/shadow-mode evidence always remain RED / UNTESTED.

`make results PYTHON=.venv/bin/python` regenerates monthly Monte Carlo, sensitivity, forecast benchmark and the **Multi-Day SOC Stress** results. The stress case carries SOC without recharge through three evenings and refuses Day 3. Monthly comparisons retain their independent-event SOC reset assumption.

## Controller and audit contract

- `/feeders`, `/homes`, `/events/{eid}/proposal`, `/events/{eid}/state`: live feeder, envelope and time series.
- `/events/{eid}/approve`, `/step`, `/close`, `/abort`: transactional controller actions; duplicate approval is idempotent.
- `/events/{eid}/inject-fault`, `/homes/{hid}/skip`, `/homes/{hid}/commissioning`, `/faults`: consent, faults and persisted commissioning.
- `/events/{eid}/safety-case`, `/receipts`, `/credits`, `/receipts/verify`, `/evidence`: pseudonymous evidence and SHA-256 receipt chain.

Receipt exports use a fixed allowlist and pseudonymous home IDs. SQLite triggers reject receipt updates/deletes; verification independently detects row tampering if these protections are bypassed. No data is staged automatically. Generated databases, bytecode, logs and node_modules are ignored.

`POST /auth/demo` returns a signed read-only demo credential when `DEMO_MODE=1`; write endpoints reject this token. The local demo permits unauthenticated controller actions. Production identity, physical contacts, SMS delivery and autonomous wall-clock operation are outside this demonstration.

See [Honest Limits](docs/limits.md) for modelling assumptions and validation gaps.

### Verify an event replay

After closing or aborting a new simulated event, open **Audit & Limits** and click **Verify replay**. Compare the recorded and replayed results. **Download replay file** saves the synthetic starting conditions, model version, operator actions and expected outcomes. From the repository root, with the project environment active, rerun that file independently:

```sh
python -m api.replay E-001-replay.json
```

Use the downloaded filename. The command uses a temporary in-memory ledger and exits with status 1 on a mismatch. Receipt comparisons cover household amounts, energy, minutes, turns and battery levels. Database-wide receipt numbering and chain integrity have their own **Verify Hash Chain** check. Older events created before starting conditions were recorded require a fresh demonstration.

After closing an event, use **If the power fails again** in Operations. Choose a charging policy and advance recovery by 15 minutes to four hours. Inspect a participating home's backup at its stated load and compare it with ordinary backup at the same 30% reserve. The next event on this feeder uses the saved charge levels. Replay also checks each recovery action and its household results.

The Operations scenario selector defaults to a 10:00 IST shortage. Sunny and cloudy cases share load, batteries and policy assumptions. Only the assumed grid surplus signal changes. Sunny uses noon to 14:00 IST, while cloudy has no window. After recovery, inspect grid kWh inside and outside the window and battery kWh still owed. Choose **Continue at feeder clock** for back-to-back events. Moving to the next morning preserves the saved battery levels and simulates no additional charging during the gap.


The Render configuration enables `BROWNIN_PUBLIC_READ_ONLY=1` as a public demo fallback. It blocks state-changing API requests and labels the interface read-only; use a freshly seeded sample database. Local mode remains interactive when this variable is unset. The public fallback does not create isolated interactive sessions or provide production authentication.


To independently recompute a downloaded matched monthly comparison, use the same project source and run `python -m scenarios.matched_evidence path/to/matched-reference.json`. The command checks the source fingerprint and recomputes the published scenario, seeds, inputs and results. It exits nonzero if they differ. The companion CSV is for inspection; it is not a replay package. This synthetic monthly comparison resets SOC per event.

To recompute a downloaded second-shortage comparison with the same source, run `python -m api.second_shortage path/to/comparison.json`. This checks the source fingerprint and recomputes anonymous simulated inputs; it does not authenticate the file or validate its assumptions.


`BROWNIN_ISOLATED_DEMO=1` enables temporary single-process per-visitor simulation databases, with a one-hour idle expiry and bounded capacity. Render configuration enables it alongside the shared read-only fallback. Sessions do not survive process restarts and are not production authentication or multi-worker infrastructure. When capacity is reached the interface falls back to read-only.

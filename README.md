# BrownIn

**Can a neighbourhood reduce demand on an overloaded line while preserving backup power for participating homes?**

BrownIn is an interactive distribution grid simulator. When a local line is short of capacity, an operator can ask consenting households to run selected appliances from their own inverter batteries for a short time. The homes draw less power from the line. Electricity stays inside each home.

[Open BrownIn](https://brown-in.netlify.app/) · [Quick walkthrough](https://brown-in.netlify.app/?view=review) · [Full walkthrough](https://brown-in.netlify.app/?view=tour) · [Failure walkthrough](https://brown-in.netlify.app/?view=failure) · [Operations](https://brown-in.netlify.app/?view=console)

The homepage includes a 4-minute 35-second animated explanation with English captions. The simulation uses synthetic households, emulated relays and a SQLite event history. The proposed hardware needs independent testing. No live utility equipment, customer accounts or payments are connected.

![BrownIn Operations console showing the selected feeder, power estimates and event controls](docs/images/operations-console.png)

## Start here

| Route | What to try | What to look for |
| --- | --- | --- |
| Quick walkthrough | Follow seven guided actions and review the F-12 Phase A summary | A refused request, a smaller trial, a device failure, recharge and the business case |
| Full walkthrough | Follow 31 cards across the console | Household choices, operator controls, field records and audit evidence |
| Failure walkthrough | Pick one fault and repeat with a fresh trial | Which home leaves, how much relief remains and whether the event can be replayed |
| Operations | Set up your own event | Compare the request, the proposal and simulated delivery |
| [Division business case](https://brown-in.netlify.app/?view=division) | Compare charging policies and adjust illustrative costs | See when a utility software contract could cover its costs |
| [Help & Concepts](https://brown-in.netlify.app/?view=concepts) | Search the glossary | Look up grid, battery, audit and pricing terms |

Quick and Failure each start a separate temporary experiment. Full uses your console state. Choose **Start a fresh demo** in the hosted console before repeating the Full walkthrough from its original conditions.

## Why location matters

A substation supplies a neighbourhood through a feeder. Distribution transformers step the voltage down for homes. Each transformer has phases A, B and C. A household can have multiple phases, and its backed appliances may use only some of them. Reducing demand on B does little for a constraint on A. BrownIn counts only the mapped backed load relevant to the request. Missing or uncertain mappings cannot establish confirmed phase relief.

The distribution company (DISCOM) sets the need. An operator reviews the proposal and approves or stops the event. A proposed home gateway receives requests, and a compatible switching interface allows the inverter to take over backed circuits. Households can decline participation or protect critical backup. The simulation checks charge, equipment assumptions, consent and participation history.

| Seeded feeder | Modelled homes | Initial feeder request | Try this |
| --- | ---: | ---: | --- |
| F-08 | 500 | 65 kW | Inspect a shortage too large for the available homes |
| F-12 | 500 | 30 kW | Run a dispatch and compare recovery |
| F-21 | 500 | 15 kW | Explore a smaller request |

The feeder-wide requests differ from the single-phase example below. The base seed is 42 with deterministic feeder offsets. Saved household changes can affect later proposals.

## Follow the Quick walkthrough

1. **Check the request.** Phase A needs 11.6 kW. The 33 eligible homes offer 6.46 kW, leaving 5.14 kW uncovered. BrownIn refuses the full request. The operator still needs another response.
2. **Propose 3 kW.** This is a separate trial with 17 selected homes. It leaves the original shortage unresolved.
3. **Approve and run 15 minutes.** Confirmed reduction reaches 3.05 kW in the first interval.
4. **Simulate gateway loss.** One home returns to grid supply. The next interval delivers 2.91 kW, leaving 0.09 kW unmet. Only 15 of the 30 minutes were fully covered.
5. **Close the event.** Immediate charging would peak at 47.90 kW on Phase A. With charging constrained by available capacity, the peak falls to 44.56 kW. Both exceed the 33.01 kW limit because other demand already exceeds it.
6. **Compare recovery strategies.** Check sunny and cloudy projections for homes with and without panels. Inspect the gap if another shortage arrives after an hour.
7. **Verify replay.** Repeat the recorded actions from the same starting conditions.
8. **Review the trial.** Read the safety, reliability and recovery findings, then open the Division business case for the separate portfolio benchmark and pricing model.

These rounded values describe a fresh seeded run. The [animation](web/public/brownin.mp4) includes an illustration of this trial and a separate discussion of division-level charging. The [English captions](web/public/brownin.en.vtt) contain its narration.

## Run the Full walkthrough

| Page | What to do |
| --- | --- |
| Operations | Select F-12, inspect the network, propose and approve an event, then advance the simulated clock. Compare the result with ordinary backup and delayed appliances. |
| Operations, recovery | Inject gateway loss during the active event. Compare a hypothetical additional utility response, close the event and inspect the recharge curves. Run the solar and second-shortage comparisons before applying a recovery policy. |
| Households | Open a home, inspect eligibility and credit, switch between English and Hindi, and review battery preferences. Saving critical backup excludes that home and ends active participation. Battery type informs future equipment checks. |
| Field Work | Select a home, change the commissioning ticks and press **Save checklist** once. Review the fault tickets from the earlier injection. These records represent simulated checks. |
| Audit & Limits | Verify the receipt chain, replay the event, explore the business case and inspect the evidence and limitations. |

Use the sidebar sections to revisit a particular result. Skipping a card skips its action. If a later comparison needs a completed event, return to Operations and finish one first.

## Test a failure

Choose gateway loss, stale telemetry, invalid battery capacity or consent withdrawal. Start the 30 kW F-12 event, inject the fault and advance 15 minutes. Check the released home and the remaining shortfall. **Reconnect and read event state** compares the stored event with the previous response. **Abort simulated event** should leave zero relays open. Verify replay and repeat with a fresh trial.

Invalid capacity makes the recharge projection unavailable. A successful readback checks the stored simulation state. A real restart would require independent reconciliation with devices and meters.

## Read the numbers

| Metric | Interpretation |
| --- | --- |
| kW | Power at a given time. A 3 kW reduction sustained for 15 minutes shifts 0.75 kWh. |
| kWh shifted | Sum of confirmed interval power multiplied by interval duration in hours. |
| Fully covered minutes | Time in completed intervals where confirmed relief met the entire request. |
| Remaining shortfall | Requested reduction minus confirmed reduction, floored at zero. This measures the missed target. |
| State of charge (SOC) | Battery charge as a percentage of capacity. The default model protects a 30% reserve and accounts for uncertainty in the estimate. |
| Recharge peak | Highest combined demand from other loads and charging. Compare it with the relevant feeder or phase limit. |
| Battery debt | Energy still needed to restore the battery after use. Grid energy required includes charging losses. |

A proposal estimates what eligible homes could deliver. The controller counts relief only after an emulated relay confirms the switch. A peak reading alone cannot establish sustained coverage.

**Step +15 min** advances the model by one interval. Four steps cover an hour. Closing can add up to 45 minutes for staggered reconnection, with battery use during the wait included in recovery. Emergency abort releases all relays immediately.

## Recharge and renewables

Immediate charging starts all chargers together. Staggered charging starts four groups 15 minutes apart. Feeder-aware charging uses spare capacity and can take longer. Compare the peak, time above the limit and energy still owed after four hours.

Under the default efficiencies, delivering 1 kWh to appliances uses about 1.18 kWh from the battery. Restoring that energy from the grid takes about 1.31 kWh at 85% discharge and 90% charge efficiency. Optional battery profiles use their own illustrative assumptions.

The solar-aware comparison models rooftop surplus for equipped homes and assumed grid solar availability for both groups. Cloud cover reduces those inputs. A household without panels can still charge during a modelled grid surplus window. The separate renewable overlap comparison measures timing against fixed schedules. Neither establishes the actual energy source or emissions avoided.

**Apply recharge** saves the selected recovery interval. The solar and second-shortage comparisons are projections. The second-shortage exercise carries charge forward and tests another request. The household backup estimate assumes a constant backed load.

## Charging benchmark

The [Division business case](https://brown-in.netlify.app/?view=division) compares BrownIn charge-only scheduling with tuned staggering over 24 matched synthetic windows for a 120-home portfolio. Each comparison uses the same equipment, inputs and household recovery deadlines.

| Charger configuration | Utility relief needed with staggering | Utility relief needed with BrownIn | Deadline misses per policy |
| --- | ---: | ---: | ---: |
| Existing chargers | 858.95 kWh | 828.70 kWh | 112 each |
| Same eight modelled charger upgrades | 863.12 kWh | 831.61 kWh | 0 each |

With the same upgrades, BrownIn reduces the simulated relief requirement by **31.51 kWh (3.65%)**. The 45-minute surge benchmark showed a 2.71% reduction overall. In the separate three-hour sustained-congestion benchmark, scheduling produced no additional reduction over staggering. The relief requirement includes the initial shortage as well as overload during recharge. These totals cover the simulated windows. [Machine-readable benchmark](scenarios/portfolio-evidence.json)

![Division benchmark showing utility relief and missed deadlines for both charging policies](docs/images/division-replay.png)

## Business case

BrownIn’s proposed customer is a distribution utility or its integration partner. The software coordinates charging on compatible equipment. The commercial model separates a one-time implementation from recurring licence and support costs. It accounts for equipment, verification, household compensation and independent utility fallback. A utility would compare these costs with verified incremental value over the best feasible alternative.

| Reference pricing assumption | Illustrative value |
| --- | ---: |
| Six-month pilot across 100 hypothetical sites | ₹50.55 lakh |
| Annual licence floor | ₹9.30 lakh |
| Annual utility value required for the pilot plus five renewals, with no aid | ₹28.59 lakh |
| Annual utility value required with maximum illustrative aid | ₹20.05 lakh |

The default no-aid scenario assumes ₹22.50 lakh of annual utility value and falls ₹6.09 lakh per year short of its hurdle. Change the assumptions in the Division screen to see the resulting fee ceiling and funding gap. The prototype cost ₹0 in direct spending using free tiers and simulated hardware. The pilot estimates still require supplier quotes, feeder data and a measured comparison against simple staggering. [Pricing model](scenarios/division_business.py)

Audit & Limits includes a separate **dispatch cost stress test** for repeated battery discharge. Its event payment assumptions and simulated receipt credits are separate from the Division licence.

## System architecture

The React console sends requests to FastAPI. The controller checks eligibility and advances approved events using in-process gateway and relay emulation. The scheduler projects charging under feeder and phase constraints. SQLite stores the demo state, operator actions, and receipt chain used for verification and replay. The dashboard can show bundled, read-only evidence while the live API starts. [Architecture diagram](docs/architecture.mmd)

## Local setup

Requires Python 3.12+, Node 20.19+ on the 20.x line or Node 22.12+, and npm. Install dependencies once from the repository root:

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

Open [the local site](http://localhost:5173) and [API documentation](http://localhost:8000/docs). The API starts on port 8000. For a different address, set `VITE_API_BASE_URL` before starting Vite. The frontend also accepts `VITE_API_URL` as a fallback.

### Enable all three walkthroughs locally

Quick and Failure require isolated sessions. Set these variables in the API terminal before starting Uvicorn.

```sh
export BROWNIN_ISOLATED_DEMO=1
export BROWNIN_PUBLIC_READ_ONLY=1
.venv/bin/python -m uvicorn api.main:app --port 8000
```

```powershell
$env:BROWNIN_ISOLATED_DEMO = "1"
$env:BROWNIN_PUBLIC_READ_ONLY = "1"
.\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
```

With both flags unset, Operations uses a shared local SQLite database at `brownin-live.db`. The first startup seeds the feeders. To start clean, set `BROWNIN_DB` to a new absolute database path before startup. Keep this mode on localhost.

## Sessions and deployment

The [hosted frontend](https://brown-in.netlify.app/) uses Netlify and the [API](https://brown-in.onrender.com/healthz) uses Render. The landing page checks API readiness while visitors read. A cold start can delay the first action. Saved benchmark and pricing examples can remain available while the API starts. Live simulation actions require an active session. Use **Retry connection** if the console reports a connection problem.

- **Private demo** — The API creates a temporary SQLite database and returns a token. The console stores it in session storage and sends it in `X-BrownIn-Session`. Reloading the same tab can resume the event. A fresh demo starts from the seed.
- **Expiry** — Sessions expire after an hour without requests. A process restart also clears them. The console replaces an expired session with a fresh simulation. Quick and Failure offer a fresh trial when their session is lost.
- **Public sample** — Without a session, the public API permits reads and selected comparisons. Shared event writes return HTTP 403. Unknown session tokens return HTTP 410. At the 64-session limit, session creation returns HTTP 503.
- **Hosting** — Use one Uvicorn worker and one instance for the temporary session registry. Set both demo flags to `1`, set `ALLOWED_ORIGINS` to the exact frontend origin and configure the frontend API URL at build time. Replace the example origin in [render.yaml](render.yaml). [netlify.toml](netlify.toml) defines the frontend build.

The session token isolates simulator state. Production identity, device authorization and durable multi-worker sessions would require additional infrastructure.

## Repository map

| Path | Responsibility |
| --- | --- |
| [web/src](web/src) | React and TypeScript landing page, console and walkthroughs |
| [web/public](web/public) | Web video, poster, captions and favicon |
| [api](api) | FastAPI routes, controller, phase model, recovery, replay and economics |
| [ledger](ledger) | SQLite schema, seeded households and persisted records |
| [emulator](emulator), [envelope](envelope), [policy](policy) | Simulated devices, eligibility and selection |
| [scenarios](scenarios) | Matched comparisons, two-event experiments, sensitivity and forecasting |
| [tests](tests) | Backend regression tests |
| [scripts/verify.py](scripts/verify.py) | Full checks and source fingerprint |
| [docs/limits.md](docs/limits.md) | Assumptions and validation gaps |

## Verification

Run from the repository root. The full verifier requires GNU Make on PATH and writes `verification.json`.

```sh
.venv/bin/python scripts/verify.py
```

```powershell
.\.venv\Scripts\python.exe scripts\verify.py
```

The verifier runs pytest, the controller selfcheck, `make results`, TypeScript and the production build. The [CI workflow](.github/workflows/ci.yml) runs the backend tests, selfcheck, typecheck and build on pushes and pull requests.

To run individual checks with the environment activated, use these commands. On Windows PowerShell use `npm.cmd` if script execution is restricted.

```sh
python -m pytest tests/ -q
python brownin_v2.py selfcheck
npm run typecheck --prefix web
npm run build --prefix web
```

The [live evidence endpoint](https://brown-in.onrender.com/evidence) reports verification status, source match and deployment identifier. Compare its fingerprint with [verification.json](verification.json). The fingerprint covers selected source files and build inputs. Review the published media and walkthroughs in a browser too.

### Release checks

1. Open the homepage in separate desktop and mobile sessions. Play the video, enable captions and check the walkthrough link.
2. Complete Quick and open Operations. Run Full with actions enabled and confirm the response panel appears once. Check that the solar comparison opens and the economics button is visible.
3. Exercise all four failure types. Check release, readback, abort and replay.
4. Propose an event in one private demo. Confirm the second visitor still has a clean feeder. Reload both, reset one and confirm the other retains its event.
5. In a disposable browser session, replace the saved console token with an invalid value and reload. Check for a fresh private simulation. Confirm the public sample remains clean.

## Evidence and replay

`GET /feeders` and `GET /homes?feeder_id=F-12` expose the simulation inputs. Create an event with `POST /events`, read its proposal and use the event-specific approval, step, close or abort routes. Inspect `/events/{eid}/state` and `/events/{eid}/safety-case` for the resulting state and decisions.

The receipt chain records simulated credits. **Verify Hash Chain** checks record integrity. SQLite triggers restrict receipt updates and deletion. The chain has no external trust anchor.

### Verify an event replay

After closing or aborting a new simulated event, open **Audit & Limits** and click **Verify replay**. Compare the recorded and replayed results. **Download replay file** saves the synthetic starting conditions, model version, operator actions and expected outcomes. From the repository root, with the project environment active, rerun that file independently:

```sh
python -m api.replay E-001-replay.json
```

Use the downloaded filename. The command uses a temporary in-memory ledger and exits with status 1 on a mismatch. Receipt comparisons cover household amounts, energy, minutes, turns and battery levels. Database-wide receipt numbering and chain integrity have their own **Verify Hash Chain** check. Older events created before starting conditions were recorded require a fresh demonstration.

### Reproduce comparisons

Use the same project source and the downloaded JSON package. The CSV export is for inspection.

```sh
python -m scenarios.matched_evidence path/to/matched-reference.json
python -m api.second_shortage path/to/comparison.json
```

The monthly comparison resets charge for each event. The two-event experiment carries charge through recovery. The three-day stress case models no recharge and refuses the third day. These experiments answer different questions.

## Scope and validation

The results describe synthetic inputs and emulated devices. Real deployment would require verified topology, equipment compatibility, household consent, independent lab testing, measured baselines and utility approval. See the [model assumptions and limitations](docs/limits.md) before interpreting the results.

## Licence

BrownIn is licensed under the [MIT License](LICENSE).

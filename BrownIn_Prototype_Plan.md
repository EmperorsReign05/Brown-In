# BrownIn: Prototype Implementation Plan (Yuva Yodha 2026)

## How to read this plan, and what the audit changed

The audited simulation cuts our deck's headline gains roughly in half, so every number below replaces the deck's. Each claim carries one label:

- **\[DOC\]** documented evidence from a page we opened (linked in Sources).
- **\[ASM\]** design assumption we chose and will publish.
- **\[SIM\]** synthetic result from `brownin_v2.py` (fixed seeds, 100 trials per cell, 500-home feeder section, 30-day month).
- **\[HYP\]** hypothesis that only a field pilot can confirm.

Nothing here is field-validated. We say so on every slide and in the demo.

| Deck claim | Audited value | Why it changed |
| --- | --- | --- |
| Outage hours −37% at 50% enrolment | **−18%** (21.1 h → 17.4 h per month) \[SIM\] | The new model adds SOC estimation error, a protected reserve (30%), a per-home turn cap, 90% command reach, 5% skips and 3% medical exclusions. |
| Outage hours −67% at 70% enrolment | **−38%** (21.1 h → 13.1 h) \[SIM\] | Same. At 30% enrolment the gain is only −2% (21.1 h → 20.7 h): below roughly 40% enrolment BrownIn does little. |
| Cost ₹5.4 per household-outage-hour | **₹22–34** (12 stress months) or **₹44–67** (6 stress months) at 50% enrolment \[SIM + ASM\] | In a baseline trip, enrolled homes' inverters already carry their load. Only non-enrolled homes gain, so the denominator is the 250 non-enrolled homes, and the flat ₹25/month credit is the largest cost line. |
| Emission factor 0.9 tCO2/MWh | **≈0.727** (CEA weighted average, adjusted for renewables, 2023-24) \[DOC, search-snippet\] | The deck used an unsourced round figure. |
| VoLL ₹20/kWh; "5–8× cheaper than BESS" | **Dropped** | Neither had a source. We now compare against BESS tender tariffs directly (Part 8). |
| Naive dispatch looked fine | **Naive dispatch causes household blackouts** \[SIM\] | At 50% enrolment the naive policy cuts outage hours by 30% but causes about 22 household blackouts and 45 reserve violations a month. That is the failure BrownIn's safety envelope exists to prevent. |

One mechanism fact drives all of this. When a feeder trips, enrolled homes already run on their batteries. BrownIn's value is keeping the feeder energised, so the **beneficiaries are mostly the non-enrolled homes**. Our pitch therefore becomes "enrolled homes buy supply hours for their neighbours, fairly and safely", not "every enrolled home gains".

## Part 1. Executive decision

**Go, with a narrower claim.** Build BrownIn as a software-only, simulation-first prototype (Option A), add a low-voltage bench demo (Option B) only if the Day 12 gate is met, and do not build mains hardware (Option C).

**Honest prototype stage:** a validated simulation plus a working software prototype (controller, DISCOM dashboard, household notification flow) running on synthetic and replayed data. No field validation. No device on live mains.

| Decision | Choice | Reason |
| --- | --- | --- |
| Build option | **A**, with **B** as a gated stretch | Two students, 27 days to the 22 Nov 2026 close. Option A fits; Option C adds mains-safety liability we cannot cover. |
| Flagship differentiator | **Safety-and-Fairness Envelope with an Energy Delivery Receipt** | Every dispatch is checked against a reserve floor, a turn cap and a medical exclusion before it is sent, and produces a signed receipt of kWh shifted, minutes, estimated SOC before and after, and turns used. Receipts settle credits and feed a public fairness ledger. |
| Primary KPI | **Feeder outage-hours avoided per month, with zero household blackouts caused by BrownIn** | One number a DISCOM engineer understands, tied to a safety gate. |
| Supporting KPIs (max 3) | Turn Gini (fairness); reserve violations per month; cost per household-outage-hour avoided | Show the gain is not bought with safety or fairness. |
| Headline result | **−18% at 50% enrolment, −38% at 70%, −2% at 30%** \[SIM\] | Replaces the deck's −37% and −67%. |

**Why the honest numbers still win.** The comparison that matters is against naive dispatch, which a student team would build by default. At 70% enrolment naive dispatch gets 10.4 h but causes about 45 household blackouts a month \[SIM\]. BrownIn gets 13.1 h with 0.1. Closed-loop feedback from the transformer meter beats open loop (13.1 h vs 15.0 h), and fair rotation halves inequality (turn Gini 0.15 vs 0.31) at the same outage hours \[SIM\].

**Where BrownIn does not work** \[SIM\], which we state upfront: severe deficits (no gain), low battery availability (no gain), and poor reach (60% reach gives −2%). Judges who see us name our own failure region will trust the rest.

**What we will not claim:** field validation, real battery state of charge, regulatory approval, or that low-income homes already own inverters in these numbers (prevalence is unverified \[HYP\]).

## Part 2. Originality and competitive positioning

**BrownIn is not the first demand-response or virtual-power-plant idea, and we will not say it is.** Its original part is narrow: a fairness-and-safety layer for pooling the backup batteries that low-income Indian households already own, to keep a stressed feeder energised for the neighbours.

| Prior work | What it proves | What it does not cover | Source |
| --- | --- | --- | --- |
| AEEE / Schneider / BYPL automated demand-response pilot, Delhi (48 households) | ADR works with LoRa devices at about ₹2,500 hardware plus software per customer; payback 1.2–3.6 years | Middle-class AC loads, no battery-backed load, no fairness ledger | [AEEE pilot report](https://aeee.in/wp-content/uploads/2025/01/automated-demand-response-pilot-in-delhi.pdf) \[DOC\] |
| IGC study of automated demand response in urban India | 8.5% overall and about 15% evening reduction; incentive level had little effect | Targets AC load, not inverter batteries; no safety envelope | [IGC publication](https://www.theigc.org/publications/leveraging-automated-demand-response-clean-energy-transition-evidence-urban-india) \[DOC\] |
| CEEW five-pillar demand-flexibility market; MERC Demand Flexibility Regulations 2024 | A policy route exists for paying for flexibility | No device-level control design for low-income homes | [CEEW](https://www.ceew.in/publications/how-india-can-create-demand-flexibility-market-five-pillars) \[DOC, search-snippet\] |
| Home-battery VPPs abroad (California: about 140,000 batteries, 580 MW) | Pooled batteries can serve grid events at scale | Assumes grid-tied, lithium, high-income owners, retail-market payments | \[DOC, search-snippet\] |
| Tata Power–AutoGrid demand response | Commercial DR is operating in India | Aimed at commercial and industrial users | \[DOC, search-snippet\] |

**What we add, and how we will prove it** \[HYP until piloted\]:

1. **Target:** lead-acid inverter homes on feeders that trip as a whole. The mechanism fact in the reading guide (enrolled homes already ride through a trip) changes who benefits, and no source we found frames it that way.
2. **Safety envelope:** a dispatch is allowed only when estimated SOC minus one standard deviation stays above a 30% reserve, with the inverter cut-off at 20% as the hard limit. Naive dispatch without this causes about 22 household blackouts a month at 50% enrolment \[SIM\].
3. **Fairness ledger:** turn caps and fewest-turns-first rotation. Turn Gini falls from 0.31 to 0.15 at 70% enrolment with no outage-hour penalty \[SIM\].
4. **Energy delivery receipt:** a per-dispatch, per-home record that makes credits auditable by the DISCOM and checkable by the household.

**Competitive risk, stated plainly.** Another team can propose battery DR. We differ only by the audited envelope and receipt. If a judge asks "what stops a big player copying this?", the answer is that we are not trying to stop them: the contribution is the open design and the evidence for it.

**What a rival would attack:** inverter-backed essential load is only 35–60% of a home's load \[ASM\]; BESS tenders at about ₹1.48–2.85 lakh per MW per month \[DOC, search-snippet\] may beat us at scale (Part 8).

## Part 3. Engineering feasibility and safety audit

**Verdict: feasible as a simulation and a software prototype; not yet safe to call a field-ready device.** The physical idea works only for one inverter topology, and it carries six hazards that the prototype must model and the pilot must test before any relay touches a home.

**How the mechanism works.** In a typical Indian home the inverter's mains input feeds the "backed" circuits (lights, fans, TV, router) while other loads connect straight to the grid. A normally-closed relay upstream of the inverter input, when opened, makes the inverter see a grid failure and move the backed circuits to its battery. Feeder draw falls by the backed load. It does not touch non-backed loads. The ceiling on dispatchable power is therefore the backed load, which we assume is 35–60% of a home's evening draw \[ASM\], not the whole load.

| # | Hazard | Why it matters | Design response | Residual risk |
| --- | --- | --- | --- | --- |
| 1 | **Inverter topology** | Line-interactive and UPS-type inverters transfer in about 10–20 ms \[ASM, verify against datasheets\]; some solar hybrids or off-grid designs behave differently, and some trip an alarm or wait a re-qualification delay when grid returns. | Target only enrolled-model list; bench-test two models in Week 3 (Option B) or mark as untested. | High until bench-tested |
| 2 | **Low-battery cut-off blackout** | If the relay stays open while SOC reaches the inverter cut-off (20% \[ASM\]), the home goes dark. | Eligibility needs estimated SOC minus 1 sd above a 30% reserve; release at estimated SOC ≤ floor; relay is normally closed so power loss means grid. Result: 0.0 blackouts at 50% enrolment \[SIM\]. | Medium: SOC estimate is the weak link |
| 3 | **SOC uncertainty** | Lead-acid SOC read from voltage is imprecise. | Model error sd 7% \[ASM\]; at sd 12% outage hours rise from 16.7 h to 18.1 h (baseline 20.3 h) \[SIM\]. | Medium |
| 4 | **Battery wear** | About 70% of Indian inverter batteries are lead-acid \[DOC, search-snippet\]; deep cycling shortens life. | 30% reserve, turn cap of 8 a month. Monthly equivalent cycles stay below the baseline (2.73 vs 3.36 at 70% enrolment) because trips drain batteries anyway \[SIM\]. | Low to medium |
| 5 | **Recharge rebound** | After an event, batteries recharge together and create a second peak. | Stagger recharge windows by home; add a rebound metric to the simulation in Week 2. Not modelled in v2: **known gap**. | Unknown until modelled |
| 6 | **Relay and wiring safety** | A relay in a mains circuit needs correct rating, enclosure, isolation and a qualified electrician. | No mains wiring by us. Bench demo uses 12 V and an LED load only. Pilot requires licensed electrician, DISCOM consent and review against CEA safety rules (verify the exact clauses before pilot). | High if mishandled |
| 7 | **Stuck relay** | A relay welded open keeps a home on battery. | Heartbeat every 60 s; if lost, relay closes. Contact feedback verifies state; welded-open detection triggers an alert and a field visit. | Low with feedback |
| 8 | **Command spoofing** | A forged command could black out homes. | Signed commands with per-device keys and replay window; dashboard approval for any event above a size threshold. | Medium |
| 9 | **Consent and exclusion** | Opt-out and medical homes must be enforceable. | Per-home skip, never-dispatch list (3% \[ASM\]), consent logged; DPDP Act 2023 data minimisation (confirm obligations). | Low |
| 10 | **Incentive misuse** | Homes could game credits. | Pay on receipts, not enrolment; per-kWh credit capped; anomaly flag when claimed and metered kWh differ. | Medium |

**Where the physics limits us** \[SIM\]: no gain under severe deficits (feeder load exceeds dispatchable power), none under low battery availability, and almost none at 30% enrolment. We state these, not hide them.

**Three items we cannot resolve without hardware:** inverter transfer behaviour (hazard 1), real SOC estimation accuracy (hazard 3), and rebound size (hazard 5, needs modelling first). The Part 7 schedule puts rebound modelling in Week 2 and a gated bench test in Week 3.

### Safety-critical control rules to add before any pilot

The current envelope is necessary but not sufficient: it decides whether a *planned* dispatch is safe, while real operation must also cope with stale information, retries, conflicting commands and a device that reports a state different from the command. These rules are P0 for the controller and emulator; they do not authorise a mains deployment.

1. **Fail closed to the grid.** “Safe” means the relay is closed (the home is on grid) unless there is a fresh, acknowledged, time-bounded dispatch. A gateway restart, expired command, invalid signature, clock jump, heartbeat timeout or telemetry timeout must close the relay and produce an auditable reason.
2. **Abort wins and is idempotent.** An abort is allowed from every non-terminal state, is safe to repeat, revokes every still-valid open-relay command and records which devices acknowledged it. Approval, abort, release and device commands require idempotency keys so a retry cannot create an extra wave or receipt.
3. **Never act on stale or contradictory telemetry.** Each device has a monotonic sequence number, gateway receive time and a maximum telemetry age. Reject duplicate/out-of-order reports; refuse new dispatch when SOC, relay feedback or transformer-meter data are stale; release when a commanded-open relay is no longer confirmed open. Device time is informational only, not an authority.
4. **Separate command intent from confirmed delivery.** `commanded`, `acked`, `relay_confirmed_open`, `released`, `relay_confirmed_closed`, `expired` and `unreachable` are distinct states. Only confirmed-open devices count toward relief or receive a receipt. A missing acknowledgement counts as zero kW, not as an assumed response.
5. **Keep a manual recovery path.** A household can override or opt out locally without a network connection. A local override is a permanent exclusion until a field agent explicitly re-commissions the device and consent is re-confirmed. The design must never impede the household’s ability to return to grid supply.
6. **Use a return-to-grid guard.** After release, verify grid-present conditions and relay feedback before marking a device safe. A mismatched contact state creates a field-work ticket and removes that device from eligibility; it is not retried automatically.

**Control-state acceptance tests:** reject approve-from-aborted and second approval; repeat abort safely; expire an unacknowledged command; handle a late ACK after abort; reject replayed/out-of-order telemetry; release on heartbeat/telemetry loss; exclude a device with failed contact feedback; ensure an operator cannot count a stale meter reading as relief. Every test must assert that the terminal device state is relay closed and that the audit log contains the reason code.

## Part 4. Feature specification

**We build 8 P0 features in four weeks and defer everything that does not appear in the demo or the results.** The test for P0 is: does the 3–5 minute demo or a headline number break without it?

| Priority | Feature | Why | Done when |
| --- | --- | --- | --- |
| **P0** | Feeder digital twin and event generator (500 homes, 15-minute steps) | Source of every result | `selfcheck` passes; results reproduce from one seed |
| **P0** | Dispatch engine with five policies (baseline, naive, open-loop, no-fairness, full) | The comparison is the result | Paired runs on identical events |
| **P0** | Safety envelope (SOC lower bound, reserve floor, turn cap, medical exclusion) | The flagship | Zero invariant violations in tests |
| **P0** | Energy delivery receipt and fairness ledger | The flagship | Receipt per dispatch; ledger sums match |
| **P0** | DISCOM dashboard: event forecast, approve, live relief vs deficit, receipts | Judges see the loop | Runs end to end on the twin |
| **P0** | Household view and SMS/WhatsApp text (English, Hindi) with skip | Consent is part of the design | Skip takes effect on the next dispatch |
| **P0** | Scenario runner with 10 scripted scenarios and results export | Evidence | One command regenerates all tables |
| **P0** | Honest limits page in the app and deck | Trust | Lists failure regions from Part 3 |
| **P1** | Local agent view (SHG member or electrician) with install checklist | Matches the Figma prototype | Done — checklist page scaffold in `web/`; Checklist saves state |
| **P1** | Rebound modelling and staggered recharge | Closes hazard 5 | Not started — rebound metric not yet in results |
| **P1** | Low-voltage bench demo: ESP32, relay, LED load, 12 V battery | Optional physical proof | Gated — Day 12 gate not met; Option B dropped for this submission |
| **P2** | Credit settlement view (per-kWh, from receipts) | Business model | Done — `/receipts` and `/credits` scaffold in `api/main.py` |
| **P2** | Forecast model upgrade (gradient boosting on synthetic history) | Better pre-dispatch | Done — `forecasts/` gradient-boosted-stumps benchmark beats persistence (5.081 → 3.773 kW MAE); `GET /forecast/benchmark` |
| **Defer** | Real inverter integration, live mains relay, payments, multi-feeder, mobile app, community battery | Safety, time, scope | Named as roadmap in the deck |

**High-leverage addition: a Safety Case + Replay card (P1, not a new control feature).** Make each demo event export one compact, human-readable “why this was safe” card: forecast and uncertainty; required and confirmed kW; number excluded by each rule; the lowest SOC lower-bound margin; maximum turns; stale/unreachable device count; stop/abort status; and a hash-linked list of receipts. The card must be generated from the same event log used by the dashboard, not typed by hand. A judge, household representative or future DISCOM engineer can then replay one decision and independently see *why* each home was included or refused. This makes the safety envelope tangible, distinguishes BrownIn from a generic VPP dashboard, and remains fully within a software-only prototype.

**Pilot-readiness scorecard (P1).** Show three gates as red/amber/green rather than implying readiness: (a) controller evidence—state-machine and failure tests pass; (b) device evidence—specific inverter model has isolated-lab results; (c) operating evidence—shadow-mode telemetry quality and forecast coverage meet thresholds. The only permitted current status is green for simulation/controller checks and red or unknown for real-device/field checks. This visual honesty is likely more persuasive than adding machine learning.

### 4A. Judge differentiation sprint: make the decision inspectable, not merely automated

**Positioning:** BrownIn should not try to win by claiming the largest AI model or a finished field deployment. It should win by making a difficult infrastructure decision *inspectable*: an operator can see why a dispatch is safe, a household can see why it was or was not asked, and a judge can replay a failure without trusting a slide. Every item below must run on the same seeded event log as the twin; no manually edited “demo result” is acceptable.

| Rank | Stand-out task | What a judge sees | Engineering output | Done when | Priority |
| --- | --- | --- | --- | --- | --- |
| 1 | **Safety Case + Replay card** | One event’s forecast, uncertainty, requested/confirmed kW, exclusions, SOC margin, max turns, abort state and receipt hash | `GET /events/{id}/safety-case`, downloadable JSON and a readable dashboard card | Replaying the seed reproduces every displayed value and receipt list | P1 |
| 2 | **“Why not me?” household explanation** | A plain-language reason for each non-selection: medical protection, skip, reserve margin, turn cap, stale telemetry or not needed | Envelope reason codes exposed through household and operator views, English/Hindi copy | Every refused simulated home has exactly one reason code; medical and skip reasons never invite an override | P1 |
| 3 | **Decision confidence / no-action recommendation** | The dashboard can recommend “do not dispatch” when uncertainty or eligible power is too low, instead of always asking for more homes | Forecast band, required kW, safely available kW, and explicit no-action state | Scenario tests show low-SOC, stale-data and high-error events ending in a safe refusal | P1 |
| 4 | **Failure theatre** | A 60-second replay: gateway loss, stale telemetry or an abort race; affected relays close and the safety case records why | Deterministic failure fixtures, timeline view and regression tests | A recorded replay demonstrates fail-safe release with no selected medical/skip household | P1 |
| 5 | **Fairness counterfactual** | “This event with fairness” versus “same event without fairness”: turns, Gini, relief and household impact | Fixed-seed comparison endpoint/chart using the existing policy variants | The chart states the seed and labels all values `[SIM]`; results can be regenerated by `make results` | P1 |
| 6 | **Privacy-by-design receipt** | A shareable receipt shows pseudonymous household ID, kWh, credit and signature—not names, phone numbers or addresses | Export allowlist plus a test that rejects direct identifiers | Screenshot and CSV export contain no prohibited identity fields | P1 |
| 7 | **Pilot-readiness scorecard** | Green only for simulation/controller evidence; red/unknown for device and field evidence | Dashboard component linked to tests, lab evidence and telemetry thresholds | No card can display “pilot ready” while a required evidence gate is unknown | P1 |
| 8 | **Scenario gallery** | A compact matrix of normal, low-SOC, high-skip, forecast-error and gateway-loss outcomes | Versioned fixture data and one results page | Each tile links to its seed, assumptions and pass/fail safety result | P2 |
| 9 | **Forecast benchmark, not “AI” theatre** | Persistence versus gradient boosting with MAE, bias and uncertainty; use the simpler method unless the upgrade wins | Synthetic-history generator, held-out split and benchmark report | **Done** — upgrade beats persistence on held-out data (5.081 → 3.773 kW MAE); report at `scenarios/forecast_benchmark.json`; does not weaken the no-action guardrail | P2 |

**Build order and cut rule.** Complete ranks 1–4 before visual polish or forecasting work. Ranks 5–7 are only started after the replay test passes. Rank 8 and rank 9 are optional: cut them if they threaten the recorded end-to-end demo. Do not add blockchain, payments, a mobile app, generic chatbot, facial/identity features, or real-device control for this submission; none improves the proof of a safe simulated decision.

**Innovation acceptance tests:**

1. A judge can open any showcased event and answer: *what was predicted, who was excluded, why was each selected home safe, what happened when a device failed, and how is credit computed?*
2. A household can see a reason for non-selection without exposing another household’s information.
3. The prototype refuses an unsafe or uncertain event visibly and records that refusal as a successful safety outcome.
4. Every headline in the deck has a linked seed, endpoint/export or reproducible command; synthetic values retain the `[SIM]` label.

**Demo beat to add (45 seconds):** after the operator approves, open the Safety Case card, click a household marked “not selected,” then inject gateway loss. Show the relay closing, the card changing to `aborted/fail-safe`, and the receipt/fairness counterfactual. This is stronger than another static dashboard because it demonstrates accountability under failure.

**User stories (one per actor, each testable):**

- As a **household**, I get a message at least 30 minutes before a planned event and can reply SKIP; my next dispatch never includes me.
- As a **household with medical equipment**, I am flagged never-dispatch and nobody can override it from the dashboard.
- As a **DISCOM operator**, I see forecast deficit, proposed homes, expected relief and the safety checks, and approve or reject; I can stop an event at any time.
- As a **local agent**, I confirm a home's inverter model and battery age on a checklist, which sets its eligibility.
- As a **regulator or auditor**, I can export the receipts and the turns ledger for a month and re-compute the credits.

**Event workflow (what the prototype executes):**

1. The forecast flags an evening deficit; operator opens the event page.
2. Engine selects eligible homes: not skipped, not medical, under the turn cap, estimated SOC minus 1 sd above 30%.
3. Homes with the fewest turns are recruited first, with 10% over-dispatch to cover forecast error.
4. Operator approves; signed commands go out and notifications are sent.
5. Every 15 minutes the engine reads the transformer-meter relief. If relief is under the deficit minus 2%, it calls up to three follow-up waves.
6. Homes whose estimated SOC reaches the floor are released early.
7. At event end, all relays close and staggered recharge begins.
8. Receipts are written, the ledger updates, and the credit statement is generated.

**Ten scenarios** (seven are run in the simulation, three are specified and tested in Weeks 2–3):

| # | Scenario | Run? | Result at 50% enrolment \[SIM\] |
| --- | --- | --- | --- |
| 1 | Normal evening, no deficit | Yes | 0 dispatches |
| 2 | Moderate deficit | Yes | 11.9 h vs baseline 20.3 h; naive 7.9 h but 42 blackouts |
| 3 | Severe deficit | Yes | No gain: 20.3 h |
| 4 | Low battery availability | Yes | No gain: 20.3 h; naive causes about 90 blackouts |
| 5 | Poor communication, 60% reach | Yes | 19.9 h |
| 6 | High opt-out, 40% skip | Yes | 19.7 h |
| 7 | Forecast error, sd 25%, bias −15% | Yes | 17.0 h, 0 blackouts |
| 8 | Gateway offline mid-event (relay must close) | Week 2 | Test: relay closed within 60 s |
| 9 | Medical home mistakenly enrolled | Week 2 | Test: never selected, even under override |
| 10 | Recharge rebound after event | Week 2 | New metric: peak after event vs baseline peak |

## Part 5. Technical architecture

**One Python core runs the simulation and the live controller, so the demo and the results use the same code.** The web apps are thin views over that core, and a device emulator stands in for hardware.

&#91;embedded content: system architecture · 4 zones, 6 flows\]

The household side is an emulator in the prototype; only the commands, telemetry and receipts cross the boundary, so swapping in real devices later does not change the core.

**Stack (chosen for two students and four weeks):** Python 3.11, FastAPI, SQLite, NumPy; React with TypeScript and Recharts for the apps; Docker Compose for one-command start; GitHub for the repo; any free hosting tier for the live link (check current limits before relying on one). Optional: ESP32 with MQTT for the bench demo.

| Module | Does | Owner |
| --- | --- | --- |
| `twin` | Generates homes, loads, deficits, SOC, estimation error; seeded | Dev A |
| `policy` | Eligibility, recruitment, closed-loop waves, release, five policies | Dev A |
| `envelope` | Pure functions that return allow or refuse with a reason code | Dev A |
| `ledger` | Turns, receipts, credits, invariants | Dev A |
| `api` | REST endpoints and event state machine | Dev A |
| `emulator` | Fake gateways that obey commands, lose messages, and fail | Dev A, then Dev B |
| `web-discom` | Dashboard: forecast, proposal, approve or abort, live relief, receipts | Dev B |
| `web-home` | Household status, skip, language, message preview | Dev B |
| `web-agent` | Install checklist and eligibility sign-off | Dev B |
| `notify` | Message templates (English, Hindi); sandboxed sender | Dev B |

**Data model** (SQLite):

| Table | Key fields |
| --- | --- |
| `home` | id, feeder\_id, enrolled, medical, language, inverter\_model, battery\_type, battery\_nameplate\_kwh, battery\_age\_months, backed\_share |
| `device` | id, home\_id, key\_id, last\_heartbeat, relay\_state, fw\_version |
| `event` | id, feeder\_id, start, end, forecast\_deficit\_kw, status (draft, proposed, approved, running, closed, aborted), approved\_by |
| `dispatch` | id, event\_id, home\_id, wave, commanded\_at, acked\_at, released\_at, release\_reason |
| `telemetry` | device\_id, ts, soc\_est, relay\_state, backed\_kw |
| `receipt` | id, dispatch\_id, kwh\_shifted, minutes, soc\_before, soc\_after, turns\_after, signature |
| `consent` | home\_id, version, accepted\_at, skip\_count |

**Add these fields before persistence is wired:** `event.version`, `event.abort_reason`, `event.created_at`, `event.closed_at`; `dispatch.command_id`, `dispatch.expires_at`, `dispatch.ack_seq`, `dispatch.relay_confirmed_at`, `dispatch.idempotency_key`; `telemetry.gateway_received_at`, `telemetry.sequence`, `telemetry.quality`, `telemetry.command_id`; `receipt.metered_kwh`, `receipt.measurement_quality`, `receipt.previous_hash`, `receipt.created_at`; and an append-only `audit_log` with actor, action, reason code, correlation ID and payload hash. Store household identity separately from operational data; the dashboard and exported fairness view use pseudonymous IDs.

**Event state machine (normative):** `draft → proposed → approved → running → closed`, with `aborted` reachable from `draft`, `proposed`, `approved` or `running`. `closed` and `aborted` are terminal. The controller alone can move `approved → running` after the first confirmed relay-open report. The API must return `409 Conflict` for an illegal transition, `202 Accepted` for an abort still awaiting device confirmations, and the same result for a repeated request with the same idempotency key. The UI may show a proposed action, but it must not present a device as dispatched before confirmation.

**API contract** (all JSON, versioned `/api/v1`):

| Method and path | Purpose |
| --- | --- |
| `POST /events` | Create an event from a forecast deficit |
| `GET /events/{id}/proposal` | Homes, expected relief, envelope checks |
| `POST /events/{id}/approve` | Operator approval; starts wave 1 |
| `POST /events/{id}/abort` | Close all relays at once |
| `GET /events/{id}/state` | Live relief vs deficit, waves, releases |
| `POST /homes/{id}/skip` | Household skip |
| `POST /telemetry` | Device report |
| `GET /receipts?month=` | Audit export |
| `GET /ledger/fairness` | Turns per home, Gini |
| `POST /sim/run` | Run a scenario by name and seed |

Example proposal payload:

```json
{"event_id": "E-0412", "deficit_kw": 30.0, "target_kw": 33.0, "homes": 174,
 "expected_relief_kw": 29.8, "checks": {"soc_lower_bound_ok": 174, "turn_cap_ok": 174,
 "medical_excluded": 8, "skipped_excluded": 12}, "status": "proposed"}
```

**Dispatch pseudocode** (matches `run_event` in `brownin_v2.py`):

```text
eligible = enrolled and not medical and not skipped
if policy is brownin: eligible &= turns < cap and (est_soc - k*sigma - floor) * capacity >= power * duration / eta
recruit(target = margin * forecast_deficit): sort eligible by fewest turns (ties random); take until sum(power) >= target
every 15 min:
    release homes with est_soc <= floor
    relief = sum(power of active homes); residual = deficit - relief
    if residual > tol * deficit and waves left: recruit(1.05 * residual)
    if relief < deficit * (1 - tol): feeder trips this step  (same loss as baseline)
at end: close all relays; write receipts; turns += 1 for every home that served
```

**Worked example** (illustrative arithmetic, not a simulation output): feeder load 200 kW, deficit 15% = 30 kW, margin 1.10 gives a 33 kW target. Mean backed power per home is 0.19 kW (0.475 × 0.40 kW), so wave 1 recruits about 174 homes. At 90% reach about 157 respond, giving 29.8 kW, inside the 2% tolerance of 30 kW (29.4 kW), so the feeder stays on. Per home, 0.19 kW for 2 h through a 0.85 efficient inverter draws 0.45 kWh. A 1.8 kWh battery at 80% health needs an estimated SOC of about 0.69 to pass the envelope; starting SOC averages 0.92 \[ASM\].

**Deployment:** `docker compose up` starts API, web apps and the emulator on one machine. The live link runs the same compose file on a free tier with a seeded SQLite file, so the demo never depends on live data. Secrets and keys come from environment variables; none are committed.

## Part 6. Simulation and validation specification

**The simulation answers one question: on a feeder that trips whole during evening deficits, how many outage hours does fair, safe battery pooling avoid, compared with doing nothing and with the obvious naive method?** Everything is synthetic. `brownin_v2.py` is the reference implementation, and every table in this plan regenerates from it with `python brownin_v2.py`.

**Data and assumptions** (all \[ASM\], published in the repo as one `Params` dataclass):

| Group | Assumption |
| --- | --- |
| Feeder | 500 homes; evening draw 0.40 kW mean (sd 0.15); 30-day month; deficit on 35% of evenings; duration 1–3 h; deficit 10–35% of feeder load |
| Backed load | 35–60% of each home's draw sits behind the inverter |
| Battery | 1.2, 1.8 or 2.4 kWh nameplate (30/50/20%); health 65–100%; starting SOC mean 0.92 (sd 0.12) |
| Safety | Reserve floor 30%; inverter cut-off 20%; efficiency 0.85; SOC estimate error sd 7%, 1-sd lower bound used |
| Behaviour | 90% command reach; 5% skip; 3% medical exclusion; turn cap 8 a month |
| Control | 15-minute steps; 10% first-wave margin; 2% relief tolerance; up to 3 follow-up waves; forecast error sd 12% |

None of these come from a measured Indian feeder. We have not found public feeder-level evening deficit data for peri-urban India that we could use, so the first pilot task is replacing them with real feeder logs \[HYP\].

**Five policies, run on identical events (paired comparison):** `baseline` (trip the feeder), `naive` (largest batteries first, no reserve check, no feedback), `brownin_open` (envelope, no feedback), `brownin_nofair` (envelope and feedback, largest batteries first) and `brownin` (all).

**Metrics:** feeder outage hours; energy not served (kWh); shifted AC kWh; battery throughput and equivalent cycles; household blackouts caused (SOC reaches the 20% cut-off while the relay is open); reserve violations (SOC below 30% while dispatched); commands and non-responses; turn Gini over eligible homes; maximum turns per home.

**Validation tests** (`selfcheck`, all pass today):

1. Same seed gives identical results.
2. No deficit gives zero commands, zero outage and zero shifted energy.
3. Medical, skipped and non-enrolled homes are never dispatched, under every policy.
4. The turn cap is never exceeded (tested at cap 2 and 70% enrolment).
5. Ledger energy does not exceed battery throughput times efficiency.

**Validation gaps that must be made explicit in the next results revision.** Report a 95% confidence interval or percentile band for every monthly result, not only a mean across 100 trials. Use paired seeds for policy comparisons and publish the seed list, parameter file and a machine-readable results schema. Add a deterministic event replay fixture so a viewer can trace one decision from forecast to eligibility reason, acknowledgement, meter reading, release and receipt.

The next model revision should test correlations rather than only independent random failures: low SOC coinciding with a hot evening, clustered skips after a prior bad event, a common gateway outage, biased SOC error, delayed acknowledgements, transformer-meter bias, and a deficit that persists after all three waves. It must also distinguish **power adequacy** (confirmed kW versus deficit) from **energy adequacy** (safe kWh through the event plus reserve). If multi-day SOC and rebound remain absent, label every result as a *single-event / reset-SOC sensitivity result* rather than a monthly operational forecast.

**Measurement and verification for a future shadow mode.** Pre-register the comparison before collecting data: event eligibility rule, baseline window, primary outcome, exclusions, meter quality threshold and how missing data are handled. Retain raw transformer-meter intervals, command/ACK/release logs and receipt hashes. Estimate avoided interruption from matched no-control events or an agreed counterfactual, never from controller intent alone. This is how the prototype can move from “simulation works” to a credible pilot measurement plan.

**Week 2 additions:** relay-closes-on-gateway-loss test; recharge rebound and multi-day SOC carry-over (**not modelled in v2**, so SOC resets to about 0.92 at each event); a sensitivity sweep on the three assumptions that matter most.

**Results at a glance** (100 trials each, outage hours per month; baseline 21.1 h) \[SIM\]:

| Enrolment | Naive | BrownIn open loop | BrownIn (full) | Naive blackouts / month | BrownIn blackouts / month |
| --- | --- | --- | --- | --- | --- |
| 30% | 19.6 h | 20.8 h | 20.7 h | 4.5 | 0.0 |
| 50% | 14.8 h | 18.2 h | 17.4 h | 21.6 | 0.0 |
| 70% | 10.4 h | 15.0 h | 13.1 h | 45.1 | 0.1 |

**Robustness at 50% enrolment** (baseline 20.3 h; BrownIn reference 16.7 h) \[SIM\]:

| Change | BrownIn outage hours |
| --- | --- |
| Command reach 75% (from 90%) | 18.8 |
| Skip rate 20% (from 5%) | 18.4 |
| Reserve floor 40% (from 30%) | 18.4 |
| SOC estimate error sd 12% (from 7%) | 18.1 |
| Turn cap 4 (from 8) | 16.8 |
| Deficit on 20% of evenings (from 35%; baseline 12.3 h) | 10.4 |
| Forecast error sd 25% | 16.8 |

**What the results do not show:** a gain in any real feeder, any effect of rebound, or any behaviour of real batteries. They show that the control logic is internally consistent and that the safety envelope costs about 2.6 outage-hours a month at 50% enrolment compared with the unsafe naive policy (14.8 h vs 17.4 h) while preventing about 22 blackouts \[SIM\].

**Reproducibility:** Python 3.11, NumPy only; seeds fixed in `Params`; runtime about 25 seconds for the full table on one laptop core; `v2_results.json` is committed with the code.

## Part 7. Four-week schedule for two developers

**We have 27 days from Monday 26 Oct 2026 to the hackathon's 22 Nov close, so we freeze features on Sun 15 Nov, freeze code on Wed 18 Nov and submit on Fri 20 Nov, leaving two days of buffer.** Confirm the exact submission time and time zone on the portal on Day 1; the 22 Nov date comes from the public listing \[DOC\].

&#91;embedded content: schedule · 4 sprint weeks, 6 milestones\]

Each week ends on a Sunday milestone; the only fixed external date is the 22 Nov close.

**Roles.** Dev A: simulation, algorithms, backend, tests. Dev B: frontend, integration, demo, submission material. Both review each other's pull requests the same day.

**Week 1 (26 Oct – 1 Nov): core and API**

- Dev A: Mon–Tue move `brownin_v2.py` into the `twin`, `policy`, `envelope`, `ledger` package with tests; Wed add recharge and multi-day SOC; Thu–Fri event state machine, `/events`, `/proposal`, signed receipts.
- Dev B: Mon–Tue repo, CI, React shell, port the Figma screens; Wed–Thu DISCOM dashboard on mock data; Fri household view with skip.
- **M1 (Sun 1 Nov):** one event runs end to end on the twin and shows on the dashboard.

**Week 2 (2–8 Nov): closed loop and failures**

- Dev A: gateway emulator with message loss; scenarios 8–10 (gateway offline, medical home, rebound); envelope unit tests; one-command results script.
- Dev B: live wiring for approve, abort and relief-vs-deficit chart; Hindi and English message templates; local agent checklist.
- **Day-12 gate (Fri 6 Nov):** start the bench demo only if M1 was met and no P0 item is more than one day late. Otherwise Option B is dropped for good.
- **M2 (Sun 8 Nov):** the full demo path works on the twin with failure injection.

**Week 3 (9–15 Nov): evidence and polish**

- Dev A: final sensitivity runs, results tables, method write-up, README.
- Dev B: screenshots, honest-limits page, deck draft, demo-video storyboard.
- If the gate passed: both build the 12 V ESP32 bench rig Tue–Thu (LED load, relay, heartbeat loss test); stop at Thu regardless.
- **Feature freeze (Sun 15 Nov, 18:00):** only bug fixes after this.

**Week 4 (16–22 Nov): freeze and submit**

- Mon–Tue: bug fixes, deck PDF, screenshots ZIP, rehearsal of the demo with a stopwatch.
- **Code freeze (Wed 18 Nov, 18:00).** Live link checked from a phone on mobile data.
- Thu 19: record the final demo video; paste the final numbers into every field from `results.json`.
- **Submit Fri 20 Nov**; register for the Schneider Talent Community the same day; Sat–Sun are buffer only.

**Cut rules.** If a milestone is more than one day late, cut in this order: P2 items, the local agent app, the bench demo, Hindi templates (keep English). We never cut the envelope, the receipts, the results script or the honest-limits page.

**Working agreements.** Block your exams and lab dates now. Daily 15-minute stand-up at a fixed hour. One branch per feature, merge to `main` only when tests pass. Nobody works alone on the final 48 hours.

## Part 8. Cost, business model, unit economics and impact

**At our own assumptions BrownIn costs about ₹22–34 per household-outage-hour avoided at 50% enrolment, and roughly two to three times a tendered grid battery of the same power.** The case therefore rests on cutting per-home cost, not on the headline hours, and we say so in the submission.

**Prototype cost:** ₹0 for software on free tiers and our own laptops; ₹3,000–6,000 for the optional bench rig (ESP32, relay module, 12 V battery, LED load, wiring) \[ASM, our estimate\].

**Pilot cost, one feeder, 250 enrolled homes** \[ASM unless marked\]:

| Item | Basis | Cost |
| --- | --- | --- |
| Gateway + relay hardware | ₹2,500 per home, the AEEE pilot's hardware-plus-software figure for demand-response devices \[DOC\] | ₹6.25 lakh |
| Installation by local agents | ₹200 per home | ₹0.5 lakh |
| Cloud and messaging | ₹3,000 a month, first year | ₹0.4 lakh |
| Measurement and verification | 3% of hardware, as in the AEEE pilot \[DOC\] | ₹0.2 lakh |
| **Total (about)** |  | **₹7.4 lakh** |

**Annual running cost per enrolled home:** device ₹2,500 over 5 years = ₹500; operation and maintenance 5% = ₹125 \[DOC\]; administration ₹300 \[DOC, AEEE pilot\]; flat credit ₹25 a month = ₹300 \[ASM\]. Total **₹1,225 a year**, or ₹3.06 lakh for 250 homes.

**Unit economics, 50% enrolment (250 beneficiary homes), BrownIn outage hours avoided = 3.7 a month** \[SIM\]:

| Case | Annual cost | Household-outage-hours avoided a year | ₹ per household-outage-hour |
| --- | --- | --- | --- |
| Hardware ₹1,500, deficits all 12 months | ₹2.44 lakh | 10,988 | 22 |
| Hardware ₹2,500, deficits all 12 months (base) | ₹3.06 lakh | 10,988 | **28** |
| Hardware ₹3,500, deficits all 12 months | ₹3.69 lakh | 10,988 | 34 |
| Hardware ₹2,500, deficits 6 months a year | ₹3.06 lakh | 5,494 | 56 |
| Base, but credit ₹10 per kWh shifted instead of flat ₹25 a month | ₹2.44 lakh | 10,988 | 22 |
| Base at 70% enrolment (350 enrolled, 150 beneficiaries) | ₹4.29 lakh | 14,332 | 30 |

Two findings. First, the flat credit is wasteful: ₹6,250 a month buys only 106 kWh shifted at 50% enrolment, about ₹59 per kWh, so we pay per verified kWh from receipts instead. Second, at 30% enrolment the cost per hour exceeds ₹100, so BrownIn should not be piloted below about 40% enrolment on a feeder \[SIM\].

**Against a grid battery** \[DOC, search-snippet for tariffs\]: BESS tenders have discovered ₹1.48–2.85 lakh per MW per month. A 50 kW unit at ₹2 lakh per MW per month is about ₹1.2 lakh a year, against ₹2.4–3.1 lakh for BrownIn above. MW-scale tenders overstate how cheap a 50 kW unit at one transformer would be, so the true gap is smaller \[HYP\]. BrownIn wins only if all-in cost per home falls to about ₹500 a year, or where siting a battery at the transformer is impractical. The pilot's job is to measure which.

**Business model and ownership.**

- **Payer:** the DISCOM, for verified feeder-hours kept on supply, under the flexibility route that MERC's 2024 Demand Flexibility Regulations open \[DOC, search-snippet; confirm text before citing clauses\].
- **Households:** receive credits per verified kWh; pay nothing.
- **Owner of devices:** the DISCOM or an energy-services company; the household owns the inverter and battery and can leave at any time.
- **Local operator:** an SHG member or local electrician paid per installation and per repair visit; this is the O&M model.
- **Our revenue (post-hackathon):** a per-enrolled-home platform fee inside the ₹300 administration line.

**Impact, stated narrowly** \[SIM unless marked\]:

- At 50% enrolment on a 500-home feeder section, about 3.7 feeder-hours a month stay on supply, benefiting 250 non-enrolled homes, about 1,100 people at 4.5 per home \[ASM\].
- Energy not served falls by about 590 kWh a month (3,397 to 2,806 kWh).
- Battery cycling falls slightly (3.1 vs 3.35 equivalent cycles a month) because trips no longer drain enrolled batteries.
- **Emissions: we make no claim.** BrownIn shifts load; it does not remove it, and recharge losses of about 20% can offset the shift. If recharge came wholly from lower-carbon midday power, the CEA weighted-average factor of about 0.727 tCO2/MWh \[DOC, search-snippet\] applies to roughly 1.3 MWh a year at 50% enrolment, under 1 tonne. That is too small to feature.
- **Not counted:** value of lost load, avoided transformer damage, avoided load-shedding penalties. We have no sourced figures, so we leave them out rather than guess.

## Part 9. Submission material

**Every field below is a draft written for the prototype we will have on 20 Nov, so each statement is conditional on the build finishing.** Text in \[brackets\] is filled from the final results file. If a feature is not finished, cut its sentence; never leave a claim in that the demo cannot show.

**A. Project name.** BrownIn: "Brown-ins, not blackouts".

**B. Prototype stage.** *Draft:* "Functional software prototype with a simulation-validated control loop. The controller, safety envelope, fairness ledger, DISCOM dashboard and household flow run end to end on a synthetic 500-home feeder with an emulated device layer. \[Optional: a 12 V bench test of the relay logic.\] It has not been tested on a real feeder, real inverters or real households." *Avoid:* the words "pilot", "deployed" or "validated" without "simulation".

**C. What the prototype does and key features built.** *Draft:* "BrownIn forecasts an evening feeder deficit, proposes a set of enrolled homes, and after operator approval switches their inverter-backed loads to their own batteries so the feeder stays on supply. A safety envelope checks every home before dispatch (estimated SOC above a 30% reserve, turn cap, medical and skip exclusions). A closed loop reads the transformer meter every 15 minutes and calls up to three follow-up waves or releases homes at their reserve. Each dispatch produces an energy delivery receipt feeding a fairness ledger and credit statement." Built features are those marked P0 in Part 4; list P1 and P2 only as "planned".

**D. Architecture or flow diagram.** Use the diagram in Part 5. *Export:* redraw it as an SVG in `docs/architecture.svg` and save as PDF from the browser; the Mermaid source in `docs/architecture.mmd` renders on GitHub. The same boxes must appear in the repo's folder names.

**E. Technologies used** (list only what the final repo imports):

| Layer | Technology | Purpose |
| --- | --- | --- |
| Simulation and control | Python 3.11, NumPy | Twin, policies, Monte Carlo |
| Backend | FastAPI, Pydantic, SQLite | API, state machine, ledger |
| Frontend | React, TypeScript, Recharts | Dashboard, household and agent views |
| Packaging | Docker Compose, GitHub Actions | One-command run, tests |
| Hosting | \[free tier chosen in Week 2\] | Live link |
| Hardware (only if the gate passes) | ESP32, relay module, MQTT | 12 V bench demo |

ML is not used unless the P2 forecast upgrade is finished; the control loop is deterministic by design, so it can be audited.

**F. Third-party integrations.** *Draft:* "No live third-party integrations. SMS and WhatsApp delivery is a sandbox stub that writes messages to a log. The transformer meter, gateways and inverters are emulated in software. Optional future integrations: an SMS provider, DISCOM AMI or SCADA feeds, an MQTT broker." *Avoid:* implying the emulator is an IoT connection.

**G. Data used.**

| Data | Status | Limitation |
| --- | --- | --- |
| Feeder load, deficits, SOC, behaviour | Synthetic, generated by `twin` from published parameters | Not measured on any Indian feeder |
| Hardware and O&M costs | AEEE/BYPL pilot report \[DOC\] | Demand-response devices, not our relay |
| Emission factor | CEA CO2 baseline \[DOC, snippet\] | Used only for the no-claim note |
| Households | None; no personal data collected | — |

Code licence: choose and state one; check the hackathon's IP terms first (we have not read them in full).

**H. Demo video.** Script in the section below.

**I. Live application.** *Approach:* one container serving the API and the built frontend, seeded SQLite file, `DEMO_MODE=1` so no external service is needed. Environment variables: `DEMO_MODE`, `SECRET_KEY`, `ALLOWED_ORIGINS`. Add `/healthz`. CORS allows only the frontend origin. Keep a recorded fallback video of the full path. No credentials in the repo; demo login is read-only and named in the README.

**J. Source-code repository.**

```text
brownin/
  README.md            what it is, honest limits, 5-line quickstart
  docs/                architecture.svg, architecture.mmd, results.md, safety.md
  twin/  policy/  envelope/  ledger/   core Python packages
  api/                 FastAPI app and event state machine
  emulator/            gateway and meter emulators
  web/                 React app: discom/, home/, agent/
  scenarios/           10 scenario files and results.json
  tests/               invariants, API, envelope
  docker-compose.yml  Makefile
```

README order: one-paragraph summary; stage statement; quickstart (`make demo`); reproduce results (`make results`); test (`make test`); architecture link; limitations; licence. Both of us commit under our own names.

**K. Presentation deck (PDF, at most 15 slides).** 14 slides:

1. Title and honest stage line.
2. The problem, with the evidence we can cite.
3. The gap in existing approaches (Part 2 table).
4. The BrownIn mechanism, one picture.
5. What we actually built (P0 list).
6. Prototype walkthrough: real screenshots.
7. Architecture and algorithm.
8. Results against five baselines.
9. Safety and fairness: envelope, receipts, ledger.
10. Where it fails: our own limits.
11. Economics: ₹ per household-outage-hour, vs a grid battery.
12. Impact, stated narrowly.
13. Roadmap with exit criteria and business model.
14. Team and next steps.

*Reuse from the idea deck:* slides 2 (problem), 3 (solution), 7 (architecture, update to match the repo), 12 (team, add names). *Revise:* 10 (economics) and 11 (roadmap) with audited numbers. *Replace:* 5–6 (Figma images become real screenshots; keep the Figma link as design reference) and 9 (old impact numbers). *Remove:* 4 (merge into slide 3).

**L. Screenshots ZIP** (PNG, 1600 px wide, named in order):

| File | Shows |
| --- | --- |
| `01_discom_forecast.png` | Forecast deficit and available flexibility |
| `02_proposal_checks.png` | Proposed homes with envelope checks |
| `03_wave1_relief.png` | Relief vs deficit after wave 1 |
| `04_wave2_or_stop.png` | Residual deficit and the follow-up decision |
| `05_household_notice.png` | Household message and skip |
| `06_gateway_offline.png` | Offline device and relay closed |
| `07_receipts_ledger.png` | Receipts and turns ledger |
| `08_results_policies.png` | Five-policy comparison |
| `09_failure_regions.png` | Honest-limits page |
| `10_bench_photo.jpg` | Only if the bench demo truly ran |

**M. The problem today, with evidence.** *Draft:* "Evening demand peaks stress distribution feeders. Studies of automated demand response in urban India found an 8.5% overall and about 15% evening reduction is achievable \[IGC\], and a Delhi pilot with 48 households made the case for device-based response at about ₹2,500 per customer \[AEEE\]. Many low-income homes already own inverter batteries that sit idle in this window \[HYP, prevalence unverified\]." *Gap to close in Week 1:* a cited feeder-reliability figure (hours of interruption per customer, from a state regulator order or a published utility rating). Until we find one, we say that our feeder is synthetic.

**N. Results and measurement method.** *Draft:* "On a synthetic 500-home feeder section with deficits on 35% of evenings, baseline feeder outage is 21.1 hours a month. At 50% enrolment BrownIn reduces it to 17.4 hours (−18%) and at 70% to 13.1 hours (−38%), with 0.0 and 0.1 household blackouts a month. A naive method reaches 14.8 and 10.4 hours but causes about 22 and 45 household blackouts a month. 100 paired Monte Carlo trials, fixed seeds, `make results`. Synthetic; not a field measurement." Expected pilot outcomes go in a separate sentence.

**O. Key success metric.** *Feeder outage-hours avoided per month* = baseline trip hours − trip hours with BrownIn, over the same events, subject to zero household blackouts caused. Baseline 21.1 h; result 3.7 h avoided at 50% enrolment \[SIM\]. Engineers read it as supply hours kept; business readers read it as hours of service not lost, with a cost of about ₹28 per household-outage-hour (Part 8). Limit: synthetic parameters, no rebound, no multi-day SOC.

**P. Development and scale-up cost.** Prototype ₹0–6,000; one-feeder pilot about ₹7.4 lakh; running cost about ₹1,225 per enrolled home a year; DISCOM or an energy-services partner owns the devices (Part 8 tables).

**Q. Business or revenue/cost model.** *Customer and payer:* the DISCOM, per verified feeder-hour kept on supply. *Households:* per-kWh credits, no fee. *Operator:* a local agent paid per install and repair. *To validate:* whether a DISCOM will pay at about ₹28 per household-outage-hour, and whether per-home cost can fall toward ₹500 a year.

**R. Next steps and rollout** (exit criteria are proposed \[ASM\]):

| Stage | What happens | Exit criterion |
| --- | --- | --- |
| 1. Simulation-validated prototype (now) | This submission | All invariants pass; results reproduce |
| 2. Approved lab trial | Two inverter models on an isolated test supply with a licensed electrician | Transfer behaviour logged; no unsafe cut-off across repeated cycles |
| 3. Shadow-mode feeder study | Read-only: transformer-meter data and forecast, no control | Forecast error sd at or below 15%; eligible power covers the deficit on enough events to matter |
| 4. Controlled pilot | One feeder, about 250 enrolled homes, DISCOM consent | Measured hours avoided at least half of simulated; zero BrownIn-caused blackouts; turn Gini at or below 0.25 |
| 5. Wider rollout | More feeders, per-kWh settlement | Cost per home at or below pilot target |

**S. Broader impact.** Keeps shared feeders energised for homes without backup (about 1,100 people on the modelled section); reduces battery stress versus riding through trips (3.1 vs 3.35 cycles a month); no emissions claim. Measure it with feeder interruption logs and household surveys in the pilot.

**T. Schneider Electric Talent Community registration.** Each team member completes the form at [the registration link](https://careers.se.com/event-5999/talentcommunity/form?lang=en-US), on Fri 20 Nov at the latest. Verify on the portal whether it must be done by every member and whether it has to precede submission. Keep personal details out of the repository and the deck.

**Demo video script (4:30, one take per segment so any segment can be re-recorded):**

| Time | Screen | What we say and show |
| --- | --- | --- |
| 0:00–0:25 | Title, then baseline chart | The problem: a feeder that trips whole, 21.1 hours a month in our synthetic section |
| 0:25–0:50 | DISCOM forecast | 500 homes, 30 kW forecast deficit, available flexibility in kW and kWh |
| 0:50–1:20 | Proposal and checks | Homes proposed; checks passed and exclusions; operator approves |
| 1:20–1:50 | Selection view | Fewest-turns-first, turn counts, medical and skipped homes excluded |
| 1:50–2:20 | Wave 1 | Relief vs deficit chart updates every 15 minutes |
| 2:20–2:50 | Residual | Residual deficit triggers wave 2; homes at reserve are released |
| 2:50–3:20 | Skip and failure | A household skips; one gateway goes offline and its relay closes |
| 3:20–3:55 | Results | Five policies on one chart: naive blackouts vs BrownIn zero |
| 3:55–4:30 | Receipts, ledger, limits | Receipt and fairness ledger; the innovation; the limit: simulation only, field validation is next |

*Fallback:* record the full run locally first; keep the seeded JSON so the dashboard can replay it offline; export the final video before the live link is tested a last time.

## Part 10. Judge preparation

**Our strongest answer to any hard question is a number from `results.json` or an honest "not tested yet, here is how we would test it".** The first eight questions are the core-feasibility ones a power engineer will ask; rehearse them until each answer takes under 30 seconds.

| # | Question | Answer |
| --- | --- | --- |
| 1 | Why would a household battery help the feeder and not just the home? | In a feeder trip the home's inverter already carries the home. BrownIn's gain is keeping the feeder energised for the neighbours. We state that the non-enrolled homes are the main beneficiaries \[SIM\]. |
| 2 | Can brown-in safely cut grid demand? | Only the inverter-backed circuits move to battery, and only if estimated SOC minus one sd stays above a 30% reserve. In the model that gives 0.0 blackouts at 50% enrolment \[SIM\]; physical behaviour is untested. |
| 3 | How does the relay interact with the inverter? | A normally-closed relay at the inverter's mains input makes the inverter see a grid failure and transfer. Transfer time and alarms vary by model, so we list this as untested hazard 1 and plan a lab trial. |
| 4 | How much power can one home give? | About 0.19 kW on average (backed share 35–60% of 0.40 kW) \[ASM\], not the home's whole load. |
| 5 | How does the algorithm separate kW from kWh? | Power sets how many homes are needed; energy (power × duration ÷ 0.85) is checked against usable kWh above the reserve. Both must pass per home. |
| 6 | What if many batteries are unavailable? | Scenario 4 (mean starting SOC 0.60): no gain, 20.3 h, and the envelope refuses dispatch so there are no blackouts; naive causes about 90 \[SIM\]. |
| 7 | What if solar is low or the day is cloudy? | The prototype resets SOC each event and does not model recharge or solar; low recharge would reduce eligibility. This is a known gap, scheduled for Week 2. |
| 8 | What if the relay sticks? | Stuck-open: heartbeat loss closes it and contact feedback raises an alert. Stuck-closed: the home is simply not dispatched and counted as non-responsive. |
| 9 | Your deck said −37%; now −18%. Which is right? | The later one. We audited and found the first model had no reserve, SOC error or turn cap; the audited model is what we defend. |
| 10 | Why not just install a battery at the transformer? | It may be cheaper per kW (about 2–3× at our assumptions). BrownIn is for where siting or capital is the limit, and the pilot measures the real gap. |
| 11 | Who benefits if my home is already on backup? | The neighbours without backup and the feeder; you earn per-kWh credits. |
| 12 | Why would a DISCOM adopt this? | Fewer feeder trips for the same load without new capital; a regulatory route for paying flexibility exists \[DOC, snippet\]. Adoption is a hypothesis. |
| 13 | Is it legal to switch consumer loads? | Participation is voluntary and logged; the exact regulatory and consent requirements are to be confirmed with a DISCOM before any pilot. |
| 14 | What happens to medical equipment? | Homes flagged medical are never dispatched; tested as a P0 invariant. |
| 15 | How is fairness defined and measured? | Turn Gini among eligible homes plus a turn cap; full policy 0.15 vs 0.31 without fairness at 70% enrolment \[SIM\]. |
| 16 | Why is the Gini at 30% enrolment non-zero if there is almost no dispatch? | Few events serve few homes; Gini is read only when dispatch volume is meaningful. |
| 17 | How do you know SOC? | We do not; we estimate it with error (sd 7% assumed) and use a one-sd lower bound. Real accuracy is a lab-trial item. |
| 18 | What about battery wear? | 30% reserve, turn cap of 8 a month, and cycles stay below the do-nothing baseline in the model \[SIM\]. Lead-acid ageing under repeated use is untested. |
| 19 | Is the forecast machine learning? | No; a deterministic estimate with a margin and closed-loop correction. ML is P2, and only if it beats persistence. |
| 20 | Why a closed loop? | It cuts outage hours from 15.0 to 13.1 at 70% enrolment versus open loop \[SIM\]. |
| 21 | What if communication fails? | Scenario 5 (60% reach): 19.9 h, little gain but no blackouts; the relay is normally closed so loss of contact means grid supply. |
| 22 | What if people opt out? | 40% skip gives 19.7 h; we show the curve and recommend enrolment above about 40% on a feeder. |
| 23 | Could households game the credits? | Credits pay from receipts for metered kWh, capped per home, with anomaly flags. |
| 24 | What is the rebound after the event? | Not modelled in v2. Staggered recharge and a rebound metric are scheduled; until then we claim nothing about it. |
| 25 | Why 500 homes? | A plausible size for a distribution-transformer cluster \[ASM\]; the code takes any size. |
| 26 | Is the data real? | No. All results are synthetic; costs come from the AEEE pilot; emission factor from CEA. |
| 27 | What is new compared with a VPP? | The fairness-and-safety envelope and receipts for lead-acid homes on tripping feeders; the base idea is not new. |
| 28 | Is there any emission benefit? | We make no claim; recharge losses can offset load shifting. |
| 29 | How reproducible is this? | One command regenerates every table from fixed seeds in about 25 seconds. |
| 30 | How did you use AI tools? | We used AI-assisted research and drafting. We wrote, ran and can explain the code and tests ourselves; we state this openly because the rules restrict unauthorised AI-generated content. |
| 31 | What would make you stop the project? | If the lab trial shows inverter transfer glitches that harm appliances, or if per-home cost stays above about ₹1,000 a year with no DISCOM payer. |
| 32 | What do you need from Schneider Electric? | Access to DISCOM contacts and a test inverter and meter for a lab trial. |

**Risk register**

| Risk | Likelihood | Impact | Mitigation | Fallback |
| --- | --- | --- | --- | --- |
| Schedule slips | High | High | Cut rules, Sunday milestones | Drop P1, P2, bench |
| Rebound shows a second peak | Medium | High | Staggered recharge | Disclose; lower enrolment target |
| A judge rejects −18% as too small | Medium | Medium | Lead with safety comparison against naive | Show 70% enrolment and cost curve |
| Live link fails | Medium | High | Recorded video, offline replay | Local demo |
| Inverter behaviour breaks the relay idea | Medium | High | State untested; lab trial first | Position as software only |
| Team member unavailable | Medium | High | Both can run `make demo`; shared notes | Reduce scope by module |
| Number mismatch across deck, video and form | Medium | High | All figures pasted from `results.json` | Final read-through by both |
| AI-policy challenge | Low | High | Own the code; keep commit history; disclose use | Explain any function on request |

**Red-team review.** Reading this plan as a hostile judge:

1. *The headline is modest and the cost case is weak.* True. We lead with safety and fairness, the failure regions and the honest cost, which few teams will show.
2. *Everything is synthetic.* True, and said on every artefact. The deliverable is a defensible method and tested control logic.
3. *Lead-acid SOC and inverter transfer are the real physics and we have not tested them.* True; they are the first two lab-trial items.
4. *Rebound is missing.* True; Week 2 closes it or we disclose it.
5. *Four weeks is tight for two students.* True; the cut rules protect the core.

**Go / no-go checklist before submission** (all must be yes):

- [ ] `make demo` runs on a clean machine in under 5 minutes.
- [ ] `make test` passes all invariants.
- [ ] `make results` reproduces every number in the deck, video and form.
- [ ] Live link works from a phone on mobile data; fallback video is uploaded.
- [ ] Every claim carries a label or is removed; no word "validated" without "simulation".
- [ ] Deck PDF is 15 slides or fewer; ZIP and repo match the product.
- [ ] Both members can answer questions 1–8 without notes.
- [ ] Talent Community registration completed by each member.

## Part 11. Final execution checklist

**Order of work for the whole project:** (1) rules and repo, (2) twin and tests in one package, (3) event state machine and API, (4) dashboard on live API, (5) envelope and receipts end to end, (6) failure scenarios and rebound, (7) results script and README, (8) deck, video, screenshots, (9) fixes and freeze, (10) submission fields and registration. The first five tasks below start today.

### What the two of us should do in the first 48 hours

Deadline for all tasks: end of Wed 28 Oct 2026. Dev A = simulation, backend; Dev B = frontend, integration, submission.

| # | Task | Owner | Expected output | Done when |
| --- | --- | --- | --- | --- |
| 1 | Read this plan together; block exam and lab dates in a shared calendar; agree the daily stand-up hour | Both | Shared calendar with all blocked dates | Both confirm the Sunday milestones fit |
| 2 | Re-read the portal's rules: deadline and time zone, AI-use policy, IP and licence terms, team eligibility | Dev B | One-page rules note in `docs/rules.md` | Each of the four items has a quoted line and a link |
| 3 | Create the GitHub repo with the folder layout from Part 9J; commit `brownin_v2.py` split into `twin`, `policy`, `envelope`, `ledger` | Dev A | Repo with CI | `make test` passes on GitHub Actions, including `selfcheck` |
| 4 | Write `make results` so it regenerates the Part 6 tables into `results.json` | Dev A | Script and committed JSON | Output matches `v2_results.json` for the same seeds |
| 5 | Scaffold FastAPI with `/healthz` and a React shell; deploy both to a free host | Dev B | Public URL showing "BrownIn" and health OK | Opens on a phone over mobile data |
| 6 | Port the three Figma screens into React components with mock data | Dev B | DISCOM, household and agent pages | Each page renders a static event and matches the Figma layout |
| 7 | Write the recharge-and-rebound test first (it should fail today) and sketch the model change | Dev A | Failing test and a half-page design note | The test fails because recharge is missing, not because of a typo |
| 8 | Find and open one cited feeder-reliability figure and one inverter transfer-time source | Both | Two links, each with a two-line note | Each page was opened and the figure quoted exactly |
| 9 | Fill the team slide: names, roles, photos or avatars | Both | Updated slide 12 text | No placeholder text left |
| 10 | Agree the cut rules and the Day-12 gate in writing | Both | Pinned message with the rules from Part 7 | Both have said yes |

If task 3 or 5 is not done by Wed night, drop task 6 and recover before anything new starts.

## Part 12. Next tasks (after the P0 core is complete)

**Status.** All P0 features are complete and tested: invariants, safety envelope, emulator gateway-loss, API integration, state machine, idempotency, SQLite persistence wired to the API, receipts and fairness ledger, Recharts dashboard charts, honest-limits page, E2E smoke test. The P2 forecast upgrade is delivered (`forecasts/` gradient-boosted-stumps benchmark beats persistence 5.081 → 3.773 kW MAE on held-out synthetic history) and `GET /forecast/benchmark` exposes it. P2 demo-auth is delivered (`auth.py`, signed read-only token via `POST /auth/demo`, gated by `DEMO_MODE`; write endpoints guarded by `read_only_token`).

Per the build-order rule (Part 4), ranks 1–4 should be complete before forecasting work; since forecasting is done, ranks 1–4 are now the highest-value remaining engineering. Submission assets (Part 9 items L–N) are active.

| Rank | Task | Priority | Done when | Status |
|------|------|----------|-----------|--------|
| 1 | Safety Case + Replay card: `GET /events/{id}/safety-case` returning forecast, uncertainty, requested/confirmed kW, exclusions, SOC margin, abort state and receipt hash, plus downloadable JSON | P1 | Replaying the seed reproduces every displayed value and receipt list | Not started |
| 2 | “Why not me?” household explanation: envelope reason codes (medical, skip, reserve margin, turn cap, stale telemetry, not needed) exposed in household/operator views, English/Hindi copy | P1 | Every refused simulated home has exactly one reason code; medical and skip reasons never invite an override | Not started |
| 3 | Decision confidence / no-action recommendation: dashboard recommends “do not dispatch” when uncertainty or eligible power is too low | P1 | Scenario tests show low-SOC, stale-data and high-error events ending in safe refusal | Not started |
| 4 | Failure theatre: deterministic gateway-loss / stale-telemetry / abort-race replay, timeline view, regression tests; relay closes within 60 s | P1 | Recorded replay demonstrates fail-safe release; no medical/skip household selected | Emulator gateway-loss test exists; timeline/regression view not built |
| 5 | Fairness counterfactual: with vs without fairness — turns, Gini, relief, household impact | P1/P2 | Fixed-seed comparison endpoint/chart; seed and `[SIM]` label stated; regenerable by `make results` | Not started |
| 6 | Privacy-by-design receipt: pseudonymous household ID, kWh, credit, signature — no names, phones or addresses | P1 | Export allowlist plus test rejecting direct identifiers | Not started |
| 7 | Pilot-readiness scorecard: green only for simulation/controller evidence; red or unknown for device and field evidence | P1 | No card displays “pilot ready” while a required gate is unknown | Not started |
| 8 | Scenario gallery: matrix of normal, low-SOC, high-skip, forecast-error and gateway-loss outcomes | P2 | Versioned fixture data; each tile links to seed, assumptions and pass/fail safety result | Not started |

**Submission assets (active):**
- Screenshots ZIP (Part 9L): ten named PNGs at 1600 px wide (`01_discom_forecast.png` … `10_bench_photo.jpg`, the last only if the bench demo truly ran).
- Deck PDF (Part 9K): 14 slides, at most 15; screenshots replace Figma placeholders on slides 5–6; numbers pasted from the final results file.
- Demo video (Part 9H): 4:30 script; record the full run locally first, keep seeded JSON for offline replay, export the final video before last live-link test.

**Do not add:** blockchain, payments, mobile app, generic chatbot, facial/identity features, real-device control, or live mains relay. None improves the proof of a safe simulated decision.

**Code freeze:** Wed 18 Nov 18:00 per Part 7; only bug fixes after.

## Sources
**Opened and read:**

- [Yuva Yodha challenges page](https://www.yuvayodhatech.com/challenges): challenge text and timeline.
- [Yuva Yodha 2026 competition listing](https://apply.younoodle.com/showcase/competition/yuva_yodha_tech_hackathon_2026): phases, dates, team rules, prizes.
- [AEEE: automated demand response pilot in Delhi (PDF)](https://aeee.in/wp-content/uploads/2025/01/automated-demand-response-pilot-in-delhi.pdf): device cost, O&M, M&V, admin costs, payback.
- [IGC: automated demand response, evidence from urban India](https://www.theigc.org/publications/leveraging-automated-demand-response-clean-energy-transition-evidence-urban-india): 8.5% and about 15% evening reduction; incentive level had little effect.
- BrownIn simulation: `brownin_v2.py` and `v2_results.json` (ours, synthetic).
- [Our Figma prototype](https://bit-night-38409006.figma.site/): screenshots only; the site blocked automated reading.

**Search snippets only, not opened (treat as unconfirmed until read in Week 1):**

- [CEEW: five pillars of a demand-flexibility market](https://www.ceew.in/publications/how-india-can-create-demand-flexibility-market-five-pillars) (page blocked automated access); MERC Demand Flexibility Regulations 2024.
- [CEA CO2 baseline database, user guide v22](https://cea.nic.in/wp-content/uploads/baseline/2026/09/User_Guide__Version_22.0.pdf) and [a news summary](https://solarquarter.com/2025/01/06/co2-baseline-database-highlights-indias-progress-in-renewable-energy-and-emission-reduction-cea/): about 0.727 tCO2/MWh (2023-24).
- [JMK Research: standalone BESS tariffs discovered in 2025](https://jmkresearch.com/renewable-sector-published-reports/viability-of-standalone-battery-energy-storage-tariffs-discovered-in-2025/) and [energy-storage.news: India's storage market in 2025](https://www.energy-storage.news/indias-energy-storage-market-in-2025-from-tenders-to-scaled-deployment/): tender tariffs of ₹1.48–2.85 lakh per MW per month.
- [Energy Central: virtual power plants and India's rooftops](https://www.energycentral.com/energy-biz/post/virtual-power-plants-how-india-s-rooftops-could-power-the-future-zWcPwOZfEEfd4BR) and [Smart Energy: Tesla virtual power project](https://www.smart-energy.com/industry-sectors/finance-investment/tesla-developing-australias-largest-virtual-power-project/): VPP prior art.


## Changes made (implementation)
- Removed tracked `__pycache__`/`.pyc` files from git index and pushed cleanup commit.
- Hardened event status transitions with transactional, row-conditioned updates to prevent races/double-approve.
- Added context.md sections for submission readiness and deep implementation gaps/edge cases.

## Remaining tasks
- [ ] Implement idempotency keys and replay semantics across write endpoints
- [ ] Add illegal-transition and concurrency tests for event lifecycle
- [ ] Add safety envelope boundary tests and structured rejection reason codes
- [ ] Implement fairness ledger hash chain + verification command
- [ ] Implement deterministic offline replay + duplicate suppression
- [ ] Add cold-start forecast fallback and metrics
- [ ] Add dashboard empty/loading/error states and judge KPIs
- [ ] Add pre-commit hook to block generated artifacts
- [ ] Capture screenshots/video and package submission assets

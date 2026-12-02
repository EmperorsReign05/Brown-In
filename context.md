# BrownIn execution status

## Phase 1 — implemented

SQLite migrations and deterministic three-feeder seeding; live envelope and fairness selection; reserve, medical, skip, stale telemetry and turn-cap refusals; unsafe no-action proposals; contact-confirmed Gateway commands; persisted event steps, SOC drain, reserve release and replacement waves; immediate consent/fault releases; four-wave reconnection with waiting energy; hash-chained append-only receipts, credits, safety cases and replay logs. Multi-Day SOC Stress carries SOC without recharge and refuses Day 3.

## Phase 2 — implemented

React routes for Operations, Households, Field Work and Audit & Limits. All operational metrics and chart data come from API/controller records or seeded policy simulations. Feeder switching, event actions, failure theatre, filterable 500-home list, bilingual household phone preview, skip, persisted commissioning, repair tickets, safety downloads, fairness comparison, verification, source-linked readiness and live honest limits are connected. No Figma reference was supplied; the phone preview follows the existing BrownIn visual identity.

Browser checked desktop Operations and mobile Households/Hindi. Approval, stepping and gateway-loss relief drop were exercised against FastAPI. Existing Fraunces/DM Sans identity retained; mechanical detector reports only its generic Fraunces-font warning.

## Phase 3 — verification

Completed `.venv/bin/python scripts/verify.py`: 34 tests passed, controller selfcheck passed, make results passed, and frontend production build passed. Current measured outputs and the source fingerprint live in verification.json. Tests use isolated SQLite databases; no generated DB/bytecode is tracked. The live browser confirmed GREEN for controller evidence and RED / UNTESTED for physical and field evidence. The scorecard validates both passing checks and a matching source fingerprint. No files are staged; the pre-existing tracked brownin.db is unchanged and the live controller uses ignored brownin-live.db.

## Remaining honest limits

Physical inverter/lab and shadow-mode feeder/field validation are RED / UNTESTED. SMS is preview-only. Local demo authorization is not production security. Recharge pulses and income classification are model assumptions. Monthly Monte Carlo still resets SOC per event; the separate stress scenario and live controller do not. See docs/limits.md for the complete list.

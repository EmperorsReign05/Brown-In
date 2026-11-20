# Honest limits

- All feeder, battery, household and behaviour data are synthetic; no measured Indian feeder or household data is used.
- Current monthly results reset SOC per event. Multi-day SOC, recharge rebound and solar/recharge behaviour are not implemented, so results are not a field-operational forecast.
- The API records demonstration event state in SQLite, but it is not a durable operational controller: command delivery, device acknowledgements and concurrent operator access remain out of scope.
- No real inverter, relay, transformer meter, SMS/WhatsApp provider or household has been connected. Physical inverter transfer behaviour is untested.
- The emulator has a gateway-loss unit test, but the full command lifecycle—idempotency, expiry, ACK/contact confirmation, stale telemetry and abort races—still needs end-to-end coverage.
- No field validation, pilot permission, regulatory approval, real-device security review or measurement-and-verification study has occurred.
- No emissions, cost-saving, reliability or adoption claim is made beyond the explicitly labelled synthetic model assumptions and results.
- Household identity must not appear in exported receipts, fairness views or screenshots; any future pilot needs a consent, data-minimisation and retention review.

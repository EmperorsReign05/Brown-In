PYTHON ?= python3

demo:
	$(PYTHON) -m uvicorn api.main:app --reload
results:
	$(PYTHON) brownin_v2.py
	$(PYTHON) scenarios/run.py
	$(PYTHON) scenarios/sensitivity.py
	$(PYTHON) scenarios/forecast_benchmark.py
test:
	$(PYTHON) -m pytest tests/ -q
verify:
	$(PYTHON) scripts/verify.py

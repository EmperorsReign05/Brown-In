demo:
	python -m uvicorn api.main:app --reload
results:
	python brownin_v2.py && python scenarios/run.py && python scenarios/sensitivity.py && python scenarios/forecast_benchmark.py
test:
	python -m pytest tests/ -q

demo:
	python -m uvicorn api.main:app --reload
results:
	python brownin_v2.py && python scenarios/run.py
test:
	python -m pytest tests/ -q

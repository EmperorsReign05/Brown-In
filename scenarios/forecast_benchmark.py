"""Write the reproducible held-out forecast comparison used by the demo."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forecasts import benchmark


if __name__ == '__main__':
    result = {**benchmark().as_dict(), 'label':'[SIM]'}
    Path('scenarios/forecast_benchmark.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))

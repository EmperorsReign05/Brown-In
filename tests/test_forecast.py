from fastapi.testclient import TestClient

from api.main import app
from forecasts import benchmark


def test_gradient_boosting_beats_persistence_on_held_out_synthetic_history():
    result = benchmark()
    assert result.gradient_boosting_mae_kw < result.persistence_mae_kw
    assert result.residual_p90_kw > 0


def test_benchmark_endpoint_discloses_synthetic_label_and_held_out_win():
    data = TestClient(app).get('/forecast/benchmark').json()
    assert data['label'] == '[SIM]'
    assert data['upgrade_wins'] is True
    assert data['held_out']['test_rows'] > 0

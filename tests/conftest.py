"""Each controller test gets an isolated, seeded SQLite database."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
import ledger
from fastapi.testclient import TestClient
from api.main import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(ledger,'DB',str(tmp_path/'test.db'))
    ledger.init_db()
    with TestClient(app) as client:
        yield client

@pytest.fixture
def proposed(client):
    eid=client.post('/events',json={'feeder_id':'F-12','forecast_deficit_kw':20}).json()['event_id']
    assert client.get(f'/events/{eid}/proposal').status_code==200
    return eid

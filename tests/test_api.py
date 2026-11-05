import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import sqlite3
from ledger import init_db, DB
from fastapi.testclient import TestClient
from api.main import app

def setup_module():
    if os.path.exists(DB): os.remove(DB)
    init_db(DB)

client = TestClient(app)

def test_healthz():
    r = client.get('/healthz'); assert r.status_code == 200

def test_create_event():
    r = client.post('/events', json={'feeder_id':'F1','forecast_deficit_kw':30.0})
    assert r.status_code == 200

def test_proposal():
    r = client.get('/events/E-001/proposal'); assert r.status_code == 200

def test_double_approve_idempotent():
    client.post('/events/E-001/approve')
    r2 = client.post('/events/E-001/approve')
    assert r2.status_code in (200, 409)

def test_abort():
    r = client.post('/events/E-001/abort'); assert r.status_code == 200

def test_skip():
    r = client.post('/homes/1/skip'); assert r.status_code == 200

def test_sim_run():
    r = client.post('/sim/run', json={'policy':'brownin'}); assert r.status_code == 200
    assert 'result' in r.json()

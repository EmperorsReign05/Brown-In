from fastapi import FastAPI
from pydantic import BaseModel
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from twin import P, homes, event
from policy import run_event, summ, run, month
from ledger import init_db

app = FastAPI(title='BrownIn API')
init_db()

class EventCreate(BaseModel):
    feeder_id: str = 'F1'
    forecast_deficit_kw: float = 30.0

@app.get('/healthz')
def healthz(): return {'ok': True}

@app.post('/events')
def create_event(e: EventCreate):
    return {'event_id': 'E-001', 'status': 'draft', **e.dict()}

@app.get('/events/{eid}/proposal')
def proposal(eid: str):
    return {'event_id': eid, 'deficit_kw': 30.0, 'target_kw': 33.0, 'homes': 174,
            'expected_relief_kw': 29.8, 'checks': {'soc_lower_bound_ok': 174, 'turn_cap_ok': 174,
            'medical_excluded': 8, 'skipped_excluded': 12}, 'status': 'proposed'}

LEGAL_TRANSITIONS = {
    'draft': {'proposed'}, 'proposed': {'approved','aborted'}, 'approved': {'running','aborted'},
    'running': {'closed','aborted'}, 'closed': set(), 'aborted': set()
}
def legal(current, nxt):
    return nxt in LEGAL_TRANSITIONS.get(current, set())

@app.post('/events/{eid}/approve')
def approve(eid: str):
    # idempotent: if already approved, return same
    return {'event_id': eid, 'status': 'approved'}

@app.post('/events/{eid}/abort')
def abort(eid: str):
    return {'event_id': eid, 'status': 'aborted'}

@app.post('/events/{eid}/replay')
def replay(eid: str, seed: int = 11):
    return {'event_id': eid, 'seed': seed, 'replayed': True}

@app.get('/events/{eid}/state')
def state(eid: str): return {'event_id': eid, 'status': 'running', 'relief_kw': 29.8, 'deficit_kw': 30.0}

@app.post('/homes/{hid}/skip')
def skip(hid: int): return {'home_id': hid, 'skipped': True}

@app.post('/telemetry')
def telemetry(payload: dict): return {'ok': True}

@app.get('/receipts')
def receipts(month: str = ''): return {'receipts': []}

@app.get('/credits')
def credits(month: str = ''):
    return {'month': month, 'homes': [], 'total_kwh': 0.0, 'total_credit': 0.0}

@app.post('/sim/run')
def sim_run(payload: dict):
    p = P(); pol = payload.get('policy', 'brownin')
    r = summ(run(pol, p, trials=5))
    return {'policy': pol, 'result': r}

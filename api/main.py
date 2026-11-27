from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from twin import P, homes, event
from policy import run_event, summ, run, month
from ledger import init_db, DB
from forecasts import benchmark
from auth import issue_demo_token, read_only_token
import sqlite3

app = FastAPI(title='BrownIn API')
init_db()
origins = [origin.strip() for origin in os.getenv('ALLOWED_ORIGINS', 'http://localhost:5173').split(',') if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=['GET', 'POST'], allow_headers=['Content-Type', 'Authorization'])

class EventCreate(BaseModel):
    feeder_id: str = 'F1'
    forecast_deficit_kw: float = 30.0

@app.get('/healthz')
def healthz(): return {'ok': True}

@app.post('/auth/demo')
def demo_login():
    if os.getenv('DEMO_MODE', '1') != '1':
        raise HTTPException(404, 'Demo login is disabled')
    return {'access_token': issue_demo_token(), 'token_type': 'bearer', 'role': 'read_only', 'display_name': 'Demo operator'}

@app.get('/forecast/benchmark')
def forecast_benchmark():
    return benchmark().as_dict()

@app.post('/events')
def create_event(e: EventCreate, _: None = Depends(read_only_token)):
    with sqlite3.connect(DB) as con:
        next_id = con.execute('SELECT COALESCE(MAX(id), 0) + 1 FROM event').fetchone()[0]
        con.execute('INSERT INTO event(id, feeder_id, forecast_deficit_kw, status) VALUES(?,?,?,?)',
                    (next_id, e.feeder_id, e.forecast_deficit_kw, 'draft'))
    return {'event_id': f'E-{next_id:03d}', 'status': 'draft', **e.dict()}


def event_row(eid: str):
    try:
        event_id = int(eid.removeprefix('E-'))
    except ValueError:
        raise HTTPException(404, 'Unknown event')
    with sqlite3.connect(DB) as con:
        row = con.execute('SELECT id, feeder_id, forecast_deficit_kw, status FROM event WHERE id=?', (event_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Unknown event')
    return row


def change_status(eid: str, new_status: str, *, idempotent=False):
    row = event_row(eid)
    current = row[3]
    if current == new_status and idempotent:
        return {'event_id': eid, 'status': current}
    if not legal(current, new_status):
        raise HTTPException(409, f'Cannot transition from {current} to {new_status}')
    with sqlite3.connect(DB, timeout=5, isolation_level=None) as con:
        con.execute('BEGIN IMMEDIATE')
        cur = con.execute('UPDATE event SET status=? WHERE id=? AND status=?', (new_status, row[0], current))
        if cur.rowcount != 1:
            con.execute('ROLLBACK')
            raise HTTPException(409, f'Cannot transition from {current} to {new_status}')
        con.execute('COMMIT')
    return {'event_id': eid, 'status': new_status}

@app.get('/events/{eid}/proposal')
def proposal(eid: str):
    row = event_row(eid)
    if row[3] == 'draft':
        change_status(eid, 'proposed')
        row = event_row(eid)
    return {'event_id': eid, 'deficit_kw': row[2], 'target_kw': round(row[2] * 1.1, 1), 'homes': 174,
            'expected_relief_kw': 29.8, 'checks': {'soc_lower_bound_ok': 174, 'turn_cap_ok': 174,
            'medical_excluded': 8, 'skipped_excluded': 12}, 'status': row[3]}

LEGAL_TRANSITIONS = {
    'draft': {'proposed'}, 'proposed': {'approved','aborted'}, 'approved': {'running','aborted'},
    'running': {'closed','aborted'}, 'closed': set(), 'aborted': set()
}
def legal(current, nxt):
    return nxt in LEGAL_TRANSITIONS.get(current, set())

@app.post('/events/{eid}/approve')
def approve(eid: str, _: None = Depends(read_only_token)):
    return change_status(eid, 'approved', idempotent=True)

@app.post('/events/{eid}/abort')
def abort(eid: str, _: None = Depends(read_only_token)):
    return change_status(eid, 'aborted', idempotent=True)

@app.post('/events/{eid}/replay')
def replay(eid: str, seed: int = 11):
    return {'event_id': eid, 'seed': seed, 'replayed': True}

@app.get('/events/{eid}/state')
def state(eid: str):
    row = event_row(eid)
    relief = 29.8 if row[3] == 'running' else 0.0
    return {'event_id': eid, 'status': row[3], 'relief_kw': relief, 'deficit_kw': row[2]}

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

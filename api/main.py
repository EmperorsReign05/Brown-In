"""BrownIn deterministic, synthetic operational API [SIM]."""
import json
import os
import sqlite3
from datetime import datetime
import numpy as np
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal
from fastapi import Depends, Header, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
import ledger
from ledger import init_db, SIM_EPOCH
from twin import P
from policy import summ, run, select_live
from forecasts import benchmark
from auth import issue_demo_token, read_only_token
from api import controller as c
from api import replay as evidence_replay
from api.battery_profiles import BatteryType
from api.division_screen import DivisionInputs, screen as division_screen

app=FastAPI(title='BrownIn [SIM] API')
init_db()

def public_read_only():
    return os.getenv('BROWNIN_PUBLIC_READ_ONLY','0') == '1' or os.getenv('BROWNIN_ISOLATED_DEMO','0') == '1'


@app.middleware('http')
async def public_demo_guard(request, call_next):
    # This public mode is a read-only fallback, not authentication or isolation.
    safe_post_paths={'/battery/compare','/battery/rooftop-comparison','/sim/run','/auth/demo',
                     '/evidence/division-business'}
    path=request.url.path
    session_token=request.headers.get('X-BrownIn-Session')
    isolated=os.getenv('BROWNIN_ISOLATED_DEMO','0') == '1'
    if isolated and session_token:
        from api import demo_sessions
        db=demo_sessions.acquire(session_token)
        if not db:
            return JSONResponse(status_code=410,content={'detail':'Demo session expired. Restart the demo.'},
                                headers={'Cache-Control':'no-store','Vary':'X-BrownIn-Session'})
        marker=ledger.SESSION_DB.set(db)
        try:
            response = await call_next(request)
            response.headers['Cache-Control'] = 'no-store'
            response.headers.add_vary_header('X-BrownIn-Session')
            return response
        finally:
            ledger.SESSION_DB.reset(marker)
            demo_sessions.release(session_token)
    if isolated and path in ('/demo/session', '/healthz'):
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers.add_vary_header('X-BrownIn-Session')
        return response
    event_read_only=path.startswith('/events/') and path.rsplit('/',1)[-1] in (
        'replay','verify-replay','renewable-comparison','solar-schedule','utility-response','business-case','second-shortage')
    if public_read_only() and request.method not in ('GET','HEAD','OPTIONS'):
        if request.method != 'POST' or (path not in safe_post_paths and not event_read_only):
            return JSONResponse(status_code=403,content={'detail':'Public demo is read-only. Run the local simulation to change events.'})
    return await call_next(request)


app.add_middleware(CORSMiddleware,allow_origins=os.getenv('ALLOWED_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(','),allow_methods=['GET','POST'],allow_headers=['Content-Type','Authorization','Idempotency-Key','X-BrownIn-Session'])

@app.post('/demo/session')
def create_demo_session():
    if os.getenv('BROWNIN_ISOLATED_DEMO','0') != '1':
        raise HTTPException(404,'Isolated demo unavailable')
    from api.demo_sessions import create
    token=create()
    if not token: raise HTTPException(503,'Demo capacity reached. Try again later.')
    return {'session':token,'expires_after_idle_seconds':3600,'label':'[SIM]'}


@contextmanager
def transaction():
    with ledger.connect() as con:
        con.execute('BEGIN IMMEDIATE')
        yield con

class EventCreate(BaseModel):
    solar_scenario: Literal['sunny','cloudy'] | None = None
    target_phase: Literal['A','B','C'] | None = None
    target_transformer_id: str | None = Field(default=None, max_length=100)
    equipment_guard: bool = False
    profile_model: bool = False
    max_active_kw: float | None = Field(default=None, gt=0, le=10000, allow_inf_nan=False)
    max_wave_kw: float | None = Field(default=None, gt=0, le=10000, allow_inf_nan=False)
    age_capacity_factor: float = Field(default=1, ge=.01, le=1, allow_inf_nan=False)
    temperature_capacity_factor: float = Field(default=1, ge=.01, le=1, allow_inf_nan=False)
    feeder_id:str='F-12'
    forecast_deficit_kw:float|None=Field(default=None,ge=0,le=10000,allow_inf_nan=False)
    uncertainty:float=Field(default=.07,ge=0,le=1,allow_inf_nan=False)
class BatteryComparison(BaseModel):
    profile: BatteryType | Literal['unknown']
    capacity_kwh: float = Field(default=2, gt=0, le=100, allow_inf_nan=False)
    soc: float = Field(default=.8, ge=0, le=1, allow_inf_nan=False)
    reserve: float = Field(default=.3, ge=0, le=1, allow_inf_nan=False)
    uncertainty: float = Field(default=.07, ge=0, le=1, allow_inf_nan=False)
    backed_kw: float = Field(default=.2, gt=0, le=100, allow_inf_nan=False)
    usable_fraction: float = Field(default=.8, gt=0, le=1, allow_inf_nan=False)
    temperature_factor: float = Field(default=1, gt=0, le=1, allow_inf_nan=False)
    duration_hours: float = Field(default=1, gt=0, le=24, allow_inf_nan=False)
    wear_cost_per_kwh: float | None = Field(default=None, ge=0, le=10000, allow_inf_nan=False)

@app.post('/battery/compare')
def battery_comparison(payload: BatteryComparison):
    from api.battery_profiles import compare_profile
    return compare_profile(**payload.model_dump())

class EquipmentScenario(BaseModel):
    inverter_status: Literal['compatible','incompatible'] | None = None
    rooftop_solar: bool | None = None
    reserve_fraction: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    recovery_deadline_minutes: Literal[15,30,60,120,180,240] | None = None


def equipment_response(con, key):
    from api.battery_profiles import equipment_readiness
    home=con.execute('SELECT * FROM home WHERE id=?',(key,)).fetchone()
    if home is None:
        raise HTTPException(404,'Unknown home')
    row=con.execute('SELECT inverter_status,rooftop_solar,reserve_fraction,recovery_deadline_minutes FROM home_equipment WHERE home_id=?',(key,)).fetchone()
    equipment=dict(row) if row else {'inverter_status':None,'rooftop_solar':None,'reserve_fraction':None,'recovery_deadline_minutes':None}
    return {'home_id':c.public_id(key), 'equipment':equipment, **equipment_readiness(dict(home),equipment)}


@app.get('/homes/{hid}/equipment')
def get_equipment(hid: str):
    with ledger.connect() as con:
        return equipment_response(con,home_key(hid))


@app.post('/homes/{hid}/equipment', dependencies=[Depends(read_only_token)])
def save_equipment(hid: str, payload: EquipmentScenario):
    with transaction() as con:
        key=home_key(hid)
        if not con.execute('SELECT 1 FROM home WHERE id=?',(key,)).fetchone():
            raise HTTPException(404,'Unknown home')
        con.execute('''INSERT INTO home_equipment(home_id,inverter_status,rooftop_solar,reserve_fraction,recovery_deadline_minutes)
                    VALUES(?,?,?,?,?) ON CONFLICT(home_id) DO UPDATE SET
                    inverter_status=excluded.inverter_status,rooftop_solar=excluded.rooftop_solar,
                    reserve_fraction=excluded.reserve_fraction,recovery_deadline_minutes=excluded.recovery_deadline_minutes''',
                    (key,payload.inverter_status,payload.rooftop_solar,payload.reserve_fraction,payload.recovery_deadline_minutes))
        return equipment_response(con,key)

class Fault(BaseModel):
    type:Literal['gateway_loss','stale_telemetry','medical_override','missing_soc','consent_loss','medical_change','invalid_capacity']
    count:int=Field(default=15,ge=1,le=500)
    home_id:str|None=None
CommissionItem = Literal['consent','isolation','relay_test','battery_check','signoff']

class Commission(BaseModel):
    item:CommissionItem
    checked:bool

class CommissionBatch(BaseModel):
    checks:dict[CommissionItem, bool] = Field(min_length=1)
    ticket_id:int|None=Field(default=None,gt=0)

def home_key(hid):
    try: return int(str(hid).removeprefix('H-'))
    except ValueError: raise HTTPException(404,'Unknown home')

@app.get('/healthz')
def healthz(): return {'ok':True, 'public_read_only':public_read_only() and ledger.SESSION_DB.get() is None, 'isolated_demo':os.getenv('BROWNIN_ISOLATED_DEMO','0') == '1'}
@app.post('/auth/demo')
def demo_login():
    if os.getenv('DEMO_MODE','1')!='1': raise HTTPException(404,'Demo login disabled')
    return {'access_token':issue_demo_token(),'token_type':'bearer','role':'read_only','display_name':'Demo operator'}
@app.get('/forecast/benchmark')
def forecast_benchmark(): return {**benchmark().as_dict(), 'label':'[SIM]'}

@app.get('/feeders')
def feeders():
    with ledger.connect() as con:
        result=[]
        for r in con.execute('SELECT * FROM feeder ORDER BY id'):
            f=dict(r); hs=c.households(con,f['id'])
            e=con.execute('SELECT * FROM event WHERE feeder_id=? ORDER BY id DESC LIMIT 1',(f['id'],)).fetchone()
            clock=e['clock'] if e else SIM_EPOCH
            f['simulated_time']=c.iso(clock)
            _,eligible,_,_=select_live(hs,f['deficit_kw']*1.1,clock)
            f.update(enrolled_count=sum(h['enrolled'] for h in hs),home_count=len(hs),eligible_count=len(eligible),available_kw=sum(h['backed_kw'] for h in eligible),event_id=f"E-{e['id']:03d}" if e else None,event_status=e['status'] if e else None)
            # Anchor the seeded load shape to the same baseline as the request.
            from twin import homes as twin_homes, event as twin_event
            rng=np.random.default_rng(f['seed']); p=P(seed=f['seed'])
            ev=twin_event(rng,p,twin_homes(rng,p))
            loads=ev['load'].sum(axis=1)
            f['forecast']=[{'timestamp':c.iso(clock+i*900),
                            'forecast_net_load_kw':float(load/loads[0]*f['base_kw']),
                            'available_supply_kw':f['base_kw']-f['deficit_kw']} for i,load in enumerate(loads)]
            result.append(f)
        return {'label':'[SIM]','feeders':result}

@app.get('/events')
def recent_events(feeder_id: str = 'F-12'):
    with ledger.connect() as con:
        rows=con.execute("""SELECT e.*, EXISTS(SELECT 1 FROM replay_start r WHERE r.event_id=e.id) AS replay_saved,
                            (SELECT COUNT(DISTINCT d.home_id) FROM dispatch d
                             WHERE d.event_id=e.id AND d.confirmed_at IS NOT NULL) AS participating_homes
                            FROM event e WHERE feeder_id=? ORDER BY id DESC LIMIT 7""",(feeder_id,)).fetchall()
        events=[]
        for row in rows:
            event=dict(row)
            delivery=c.event_delivery(con,event)
            proposal=json.loads(event['proposal_json']) if event['proposal_json'] else {}
            network=json.loads(event['network_snapshot_json']) if event['network_snapshot_json'] else {}
            status=event['status']
            if status=='closed':
                outcome=('Delivery unknown' if delivery is None else
                         'Covered' if delivery['covered_minutes']==c.REQUEST_MINUTES else
                         'Partial' if sum(delivery['interval_kw'])>0 else 'Uncovered')
            elif status=='proposed' and proposal.get('recommended_action')=='refuse_unsafe':
                outcome='Declined'
            else:
                outcome={'draft':'Draft','proposed':'Proposed','approved':'Approved',
                         'running':'Running','aborted':'Aborted'}.get(status,status)
            start=event['start']
            events.append(dict(event_id=f"E-{event['id']:03d}", feeder_id=feeder_id,
                start=start, request_end=c.iso(datetime.fromisoformat(start).timestamp()+c.REQUEST_MINUTES*60) if start else None,
                target_phase=event['target_phase'], transformer_id=network.get('transformer_id') if event['target_phase'] else None,
                requested_kw=event['forecast_deficit_kw'],
                delivered_kwh=sum(delivery['interval_kw'])/4 if delivery and delivery['interval_kw'] else None,
                participating_homes=event['participating_homes'], outcome=outcome,
                replay_available=bool(event['replay_saved'] and status in ('closed','aborted'))))
        return {'events':events,'request_minutes':c.REQUEST_MINUTES,'label':'[SIM]'}

@app.post('/events',dependencies=[Depends(read_only_token)])
def create_event(payload:EventCreate):
    with transaction() as con:
        feeder=con.execute('SELECT * FROM feeder WHERE id=?',(payload.feeder_id,)).fetchone()
        if feeder is None: raise HTTPException(404,'Unknown feeder')
        last=con.execute('SELECT MAX(clock) FROM event WHERE feeder_id=?',(payload.feeder_id,)).fetchone()[0]
        clock=last or SIM_EPOCH
        if con.execute("SELECT 1 FROM event WHERE feeder_id=? AND status IN ('approved','running')",(payload.feeder_id,)).fetchone():
            raise HTTPException(409,'Feeder already has an active event')
        if payload.target_transformer_id and not payload.target_phase:
            raise HTTPException(422,'Transformer targeting requires a phase')
        if payload.target_phase:
            node=(con.execute('SELECT id FROM network_transformer WHERE feeder_id=? AND id=?',(payload.feeder_id,payload.target_transformer_id)).fetchone()
                  if payload.target_transformer_id else con.execute('SELECT id FROM network_transformer WHERE feeder_id=? ORDER BY id LIMIT 1',(payload.feeder_id,)).fetchone())
            if not node:
                raise HTTPException(409,'Transformer is not available on the selected feeder')
            row = con.execute('SELECT load_kw,limit_kw FROM network_phase WHERE transformer_id=? AND phase=?', (node['id'],payload.target_phase)).fetchone()
            if not row:
                raise HTTPException(409,'No phase scenario for this feeder')
            deficit = payload.forecast_deficit_kw if payload.forecast_deficit_kw is not None else max(0.0,row['load_kw']-row['limit_kw'])
            if deficit <= 0:
                raise HTTPException(409,'The selected phase has no shortage')
        else:
            deficit=payload.forecast_deficit_kw if payload.forecast_deficit_kw is not None else feeder['deficit_kw']
        cur=con.execute("INSERT INTO event(feeder_id,forecast_deficit_kw,status,seed,clock,start,uncertainty) VALUES(?,?,'draft',42,?,?,?)",(payload.feeder_id,deficit,clock,c.iso(clock),payload.uncertainty))
        if payload.max_wave_kw is not None:
            con.execute('UPDATE event SET max_wave_kw=? WHERE id=?',(payload.max_wave_kw,cur.lastrowid))
        if payload.max_active_kw is not None:
            con.execute('UPDATE event SET max_active_kw=? WHERE id=?',(payload.max_active_kw,cur.lastrowid))
        if payload.target_phase:
            con.execute('UPDATE event SET target_phase=? WHERE id=?', (payload.target_phase,cur.lastrowid))
        if not payload.profile_model and (payload.age_capacity_factor != 1 or payload.temperature_capacity_factor != 1):
            raise HTTPException(422,'Capacity factors require illustrative battery profiles')
        if payload.profile_model and not payload.equipment_guard:
            raise HTTPException(422,'Battery profiles require saved equipment checks')
        if payload.equipment_guard:
            rows=con.execute('''SELECT h.id,h.battery_type,h.cap_kwh,eq.inverter_status,eq.reserve_fraction
                FROM home h LEFT JOIN home_equipment eq ON eq.home_id=h.id WHERE h.feeder_id=?''',
                (payload.feeder_id,)).fetchall()
            saved={str(row['id']):{'battery_type':row['battery_type'],
                    'inverter_status':row['inverter_status'],'reserve_fraction':row['reserve_fraction']}
                   for row in rows}
            con.execute('UPDATE event SET equipment_guard=1,equipment_snapshot_json=? WHERE id=?',
                        (json.dumps(saved,sort_keys=True),cur.lastrowid))
            if payload.profile_model:
                from api.battery_profiles import PROFILES
                specs={}
                for row in rows:
                    profile=PROFILES.get(row['battery_type'])
                    capacity=row['cap_kwh']
                    if profile and isinstance(capacity,(float,int)) and np.isfinite(capacity) and capacity>0:
                        specs[str(row['id'])]={**profile, 'capacity_kwh':capacity * payload.age_capacity_factor * payload.temperature_capacity_factor,
                            'base_capacity_kwh':capacity, 'age_capacity_factor':payload.age_capacity_factor,
                            'temperature_capacity_factor':payload.temperature_capacity_factor}
                con.execute('UPDATE event SET profile_model=1,battery_snapshot_json=? WHERE id=?',
                            (json.dumps(specs,sort_keys=True),cur.lastrowid))
        if payload.solar_scenario:
            # Next 10:00 IST, including today if the feeder clock is already there.
            start = clock + (4.5 * 3600 - clock % 86400) % 86400
            con.execute('UPDATE event SET clock=?,start=?,solar_scenario=? WHERE id=?',
                        (start,c.iso(start),payload.solar_scenario,cur.lastrowid))
            con.execute("""UPDATE home SET last_telemetry_ts=? WHERE feeder_id=?
                        AND online=1 AND last_telemetry_ts BETWEEN ? AND ?""",(start,payload.feeder_id,clock-120,clock))
        deadline_rows=con.execute('''SELECT h.id,eq.recovery_deadline_minutes FROM home h
            LEFT JOIN home_equipment eq ON eq.home_id=h.id WHERE h.feeder_id=?''',
            (payload.feeder_id,)).fetchall()
        deadlines={str(row['id']):row['recovery_deadline_minutes'] for row in deadline_rows
                   if row['recovery_deadline_minutes'] in (15,30,60,120,180,240)}
        con.execute('UPDATE event SET deadline_snapshot_json=? WHERE id=?',
                    (json.dumps(deadlines,sort_keys=True),cur.lastrowid))
        from api.network import capture_event_network, valid_phase_inputs
        network = capture_event_network(con, payload.feeder_id, node['id'] if payload.target_phase else None)
        if payload.target_phase and (not network or not valid_phase_inputs(network['phase_inputs'])):
            raise HTTPException(409,'Complete valid phase inputs are required for this transformer')
        if network:
            con.execute('UPDATE event SET network_snapshot_json=? WHERE id=?',
                        (json.dumps(network, sort_keys=True), cur.lastrowid))
        evidence_replay.capture(con, c.row_event(con, cur.lastrowid))
        return {'label':'[SIM]','event_id':f'E-{cur.lastrowid:03d}','status':'draft',**payload.model_dump(),'forecast_deficit_kw':deficit}

@app.get('/events/{eid}/proposal')
def proposal(eid:str):
    if public_read_only() and ledger.SESSION_DB.get() is None:
        with ledger.connect() as con:
            e=c.row_event(con,eid)
            if e['proposal_json']:
                return json.loads(e['proposal_json'])|{'status':e['status']}
            return c.proposal(con,e,False)
    with transaction() as con:
        e=c.row_event(con,eid)
        if e['status']=='draft':
            evidence_replay.record(con,e, 'propose')
            c.transition(con,e,'proposed')
        if e['status'] in ('approved','running','closed','aborted') and e['proposal_json']: return json.loads(e['proposal_json'])|{'status':e['status']}
        return c.proposal(con,e)

@app.get('/events/{eid}/state')
def state(eid:str):
    with ledger.connect() as con: return c.state(con,c.row_event(con,eid))
def event_command(eid, action, token):
    with transaction() as con:
        event = c.row_event(con, eid)
        def run():
            result = evidence_replay.apply_event(con, event, action)
            if event['status'] != original_status or action == 'step':
                evidence_replay.record(con, event, action)
            return result
        original_status = event['status']
        return evidence_replay.once(con, f"{event['id']}/{action}", token, run)

@app.post('/events/{eid}/approve',dependencies=[Depends(read_only_token)])
def approve(eid:str, idempotency_key:str|None=Header(default=None,max_length=128)):
    return event_command(eid, 'approve', idempotency_key)
@app.post('/events/{eid}/step',dependencies=[Depends(read_only_token)])
def step(eid:str, idempotency_key:str|None=Header(default=None,max_length=128)):
    return event_command(eid, 'step', idempotency_key)
@app.post('/events/{eid}/close',dependencies=[Depends(read_only_token)])
def close(eid:str, idempotency_key:str|None=Header(default=None,max_length=128)):
    return event_command(eid, 'close', idempotency_key)
@app.post('/events/{eid}/abort',dependencies=[Depends(read_only_token)])
def abort(eid:str, idempotency_key:str|None=Header(default=None,max_length=128)):
    return event_command(eid, 'abort', idempotency_key)
@app.get('/events/{eid}/safety-case')
def safety_case(eid:str):
    with ledger.connect() as con: return c.safety_case(con,c.row_event(con,eid))
@app.post('/events/{eid}/replay')
def replay(eid:str):
    with ledger.connect() as con: return c.safety_case(con,c.row_event(con,eid))['replay']

class RenewableComparison(BaseModel):
    surplus_kw: list[float] = Field(min_length=16, max_length=16)
    cloudy_fraction: float = Field(default=.25, ge=0, le=1, allow_inf_nan=False)
    forecast_uncertainty: float = Field(default=.25, ge=0, le=1, allow_inf_nan=False)

    @field_validator('surplus_kw')
    @classmethod
    def valid_surplus(cls, values):
        import math
        if any(not math.isfinite(value) or not 0 <= value <= 10000 for value in values):
            raise ValueError('Each surplus value must be finite and between 0 and 10000 kW')
        return values


@app.post('/events/{eid}/renewable-comparison')
def renewable_comparison(eid: str, payload: RenewableComparison):
    from api.renewable import compare_surplus
    with ledger.connect() as con:
        event=c.row_event(con,eid)
        if event['status'] not in ('closed','aborted'):
            raise HTTPException(409,'Finish the event before comparing charging')
        projection=json.loads(event['rebound_json'] or '{}')
        if not projection.get('policies') or len(projection.get('curve', [])) != 16:
            raise HTTPException(409,'This event has no four-hour charging projection')
        return compare_surplus(projection, **payload.model_dump())

class SolarSchedule(RenewableComparison):
    window_start: Literal[0,4,8] = 4
    rooftop_surplus_kw: float = Field(default=.5, ge=0, le=100, allow_inf_nan=False)


@app.post('/events/{eid}/solar-schedule')
def solar_schedule(eid: str, payload: SolarSchedule):
    from api.network import valid_mapping
    from api.renewable import schedule_solar_charging
    with ledger.connect() as con:
        event = c.row_event(con, eid)
        projection = json.loads(event['rebound_json'] or '{}')
        if event['status'] not in ('closed', 'aborted') or len(projection.get('curve', [])) != 16:
            raise HTTPException(409, 'Finish an event with an available recharge projection')
        deadlines = json.loads(event['deadline_snapshot_json'] or '{}')
        mappings = json.loads(event.get('network_snapshot_json') or '{}').get('mappings', {})
        participants = con.execute("""SELECT d.home_id, d.kwh, h.cap_kwh, h.backed_kw
            FROM dispatch d JOIN home h ON d.home_id=h.id
            WHERE d.event_id=? AND d.kwh>0 ORDER BY d.home_id""", (event['id'],)).fetchall()
        homes = []
        for i, row in enumerate(participants):
            spec = c.event_battery_spec(event, {**dict(row), 'id': row['home_id']})
            shares = mappings.get(str(row['home_id']), {})
            if (not spec or any(not isinstance(value, (int, float)) or not np.isfinite(value) or value <= 0
                                for value in (row['backed_kw'], spec['max_charge_kw']))
                    or (projection.get('kind') == 'phase' and (not shares or not valid_mapping(shares)))):
                raise HTTPException(409, 'Equipment or phase mapping unavailable')
            homes.append({'debt': row['kwh'] / spec['discharge_efficiency'],
                          'cap': min(row['backed_kw'], spec['max_charge_kw']),
                          'efficiency': spec['charge_efficiency'], 'shares': shares,
                          'deadline': deadlines.get(str(row['home_id'])), 'rooftop': i % 2 == 0})
    rooftop = [payload.rooftop_surplus_kw if payload.window_start <= i < payload.window_start + 8 else 0 for i in range(16)]
    scenarios = []
    for weather, scale in (('Sunny', 1), ('Cloudy', payload.cloudy_fraction),
                           ('Lower solar forecast', 1 - payload.forecast_uncertainty)):
        scenarios.append({'weather': weather, **schedule_solar_charging(
            homes, projection, [kw * scale for kw in payload.surplus_kw], [kw * scale for kw in rooftop])})
    return {'label': '[SIM]', 'scenarios': scenarios}


class RooftopComparison(BaseModel):
    debt_kwh: float = Field(gt=0, le=100, allow_inf_nan=False)
    charger_kw: float = Field(gt=0, le=100, allow_inf_nan=False)
    charge_efficiency: float = Field(default=.9, ge=.01, le=1, allow_inf_nan=False)
    solar_surplus_kw: list[float] = Field(min_length=16, max_length=16)

    @field_validator('solar_surplus_kw')
    @classmethod
    def valid_rooftop_surplus(cls, values):
        import math
        if any(not math.isfinite(value) or not 0 <= value <= 100 for value in values):
            raise ValueError('Each rooftop surplus must be finite and between 0 and 100 kW')
        return values


@app.post('/battery/rooftop-comparison')
def rooftop_comparison(payload: RooftopComparison):
    from api.renewable import compare_rooftop
    return compare_rooftop(**payload.model_dump())


class UtilityResponseScenario(BaseModel):
    capacity_kw: float = Field(ge=0, le=10000, allow_inf_nan=False)
    delay_minutes: Literal[0,15,30,45,60] = 15
    shortfall_adjustments_kw: list[float] | None = Field(default=None, min_length=1, max_length=4)
    response_ramp_kw_per_interval: float | None = Field(default=None, ge=0, le=10000, allow_inf_nan=False)

    @field_validator('shortfall_adjustments_kw')
    @classmethod
    def valid_adjustments(cls, values):
        import math
        if values is not None and any(not math.isfinite(value) or not -10000 <= value <= 10000 for value in values):
            raise ValueError('Each adjustment must be finite and between -10000 and 10000 kW')
        return values


@app.post('/events/{eid}/utility-response')
def utility_response(eid: str, payload: UtilityResponseScenario):
    from api.utility_response import compare_response
    with ledger.connect() as con:
        event=c.row_event(con,eid)
        delivery=c.state(con,event)['delivery']
        if not delivery or not delivery['interval_kw']:
            raise HTTPException(409,'Complete a simulated interval before comparing a response')
        if payload.shortfall_adjustments_kw is not None and len(payload.shortfall_adjustments_kw) != len(delivery['interval_kw']):
            raise HTTPException(422,'Provide one adjustment for each completed interval')
        return compare_response(event['forecast_deficit_kw'], delivery['interval_kw'],
                                payload.capacity_kw, payload.delay_minutes,
                                payload.shortfall_adjustments_kw, payload.response_ramp_kw_per_interval)


class BusinessAssumptions(BaseModel):
    credit_rate: float = Field(default=8,ge=0,le=10000,allow_inf_nan=False)
    energy_rate: float = Field(default=8,ge=0,le=10000,allow_inf_nan=False)
    wear_rate: float = Field(default=1,ge=0,le=10000,allow_inf_nan=False)
    benefit_rate: float = Field(default=10,ge=0,le=10000,allow_inf_nan=False)
    fee: float = Field(default=100,ge=0,le=10000000,allow_inf_nan=False)
    annual_events: float = Field(default=20,ge=0,le=10000,allow_inf_nan=False)
    install: float = Field(default=50000,ge=0,le=1000000000,allow_inf_nan=False)
    lifetime: float = Field(default=5,gt=0,le=100,allow_inf_nan=False)
    om: float = Field(default=5000,ge=0,le=1000000000,allow_inf_nan=False)
    firm_kw: float = Field(default=30,ge=0,le=10000,allow_inf_nan=False)
    cost_low_factor: float = Field(default=.5,ge=0,le=1,allow_inf_nan=False)
    cost_high_factor: float = Field(default=1.5,ge=1,le=10,allow_inf_nan=False)
    cost_dimension: Literal['all','install','om','energy','wear'] = 'all'


@app.post('/events/{eid}/business-case')
def business_case(eid: str,payload: BusinessAssumptions):
    from api.business_case import calculate
    with ledger.connect() as con:
        event=c.row_event(con,eid)
        if event['status'] not in ('closed','aborted'):
            raise HTTPException(409,'Finish the event before estimating economics')
        state=c.state(con,event)
        projection=state['rebound'] or {}
        if projection.get('grid_required_kwh') is None:
            raise HTTPException(409,'This event has no usable recharge projection')
        delivered=con.execute('SELECT COALESCE(SUM(kwh),0) FROM dispatch WHERE event_id=?',(event['id'],)).fetchone()[0]
        return calculate(delivered,state['battery_debt_kwh'],projection['grid_required_kwh'],**payload.model_dump())


class SecondShortageRequest(BaseModel):
    slots: int = Field(default=4,ge=0,le=16)
    additional_shortage_kw: float = Field(default=0,ge=0,le=10000,allow_inf_nan=False)


@app.post('/events/{eid}/second-shortage')
def second_shortage(eid:str,payload:SecondShortageRequest):
    from api.second_shortage import compare
    from rebound import DISCHARGE_EFFICIENCY
    with ledger.connect() as con:
        event=c.row_event(con,eid)
        if event['status'] not in ('closed','aborted'):
            raise HTTPException(409,'Finish the event to compare a second shortage')
        projection=json.loads(event['rebound_json'] or '{}')
        phase=event.get('target_phase')
        if len(projection.get('curve',[]))!=16 or (phase and projection.get('kind')!='phase') or (not phase and 'limit_kw' not in projection):
            raise HTTPException(409,'Four-hour matching recharge projection unavailable')
        from api.network import valid_mapping
        mappings=json.loads(event.get('network_snapshot_json') or '{}').get('mappings',{})
        deadlines=json.loads(event['deadline_snapshot_json']) if event.get('deadline_snapshot_json') is not None else {}
        participants=con.execute("""SELECT d.home_id,d.kwh,h.cap_kwh,h.backed_kw,r.soc_after
            FROM dispatch d JOIN home h ON h.id=d.home_id LEFT JOIN receipt r ON r.dispatch_id=d.id
            WHERE d.event_id=? AND d.kwh>0 ORDER BY d.home_id""",(event['id'],)).fetchall()
        homes=[]
        for row in participants:
            spec=c.event_battery_spec(event,{'id':row['home_id'],'cap_kwh':row['cap_kwh'],'backed_kw':row['backed_kw']})
            if (not spec or any(not isinstance(v,(int,float)) or not np.isfinite(v) for v in (row['soc_after'],row['backed_kw'],spec.get('capacity_kwh'),spec.get('charge_efficiency'),spec.get('discharge_efficiency'),spec.get('max_charge_kw'))) or not 0 <= row['soc_after'] <= 1 or row['backed_kw']<=0 or spec['capacity_kwh']<=0 or not 0 < spec['charge_efficiency'] <= 1 or not 0 < spec['discharge_efficiency'] <= 1 or spec['max_charge_kw']<=0):
                raise HTTPException(409,'Participant charge or equipment data unavailable')
            shares=mappings.get(str(row['home_id'])) if phase else None
            if phase and (not isinstance(shares,dict) or not valid_mapping(shares)):
                raise HTTPException(409,'Participant phase mapping unavailable')
            homes.append({'shares':shares,'deadline':deadlines.get(str(row['home_id'])),'soc_after':row['soc_after'],'capacity':spec['capacity_kwh'],
                'backed_kw':row['backed_kw'],'debt':row['kwh']/spec['discharge_efficiency'],
                'discharge_efficiency':spec['discharge_efficiency'],'charge_efficiency':spec['charge_efficiency'],
                'charge_cap':min(row['backed_kw'],spec['max_charge_kw']),'reserve':c.event_reserve(event,row['home_id'])})
        from verification import source_fingerprint
        curve=[({'baseline_phases_kw':point['baseline_phases_kw'],'limits_kw':point['limits_kw']} if phase else
                {'baseline_kw':point['baseline_kw']}) for point in projection['curve']]
        inputs={'homes':homes,'curve':curve,'limit_kw':projection.get('limit_kw'),
                'target_kw':event['forecast_deficit_kw']+payload.additional_shortage_kw,'slots':payload.slots,'phase':phase}
        return {**compare(**inputs),'inputs':inputs,
                'event_id':eid,'additional_shortage_kw':payload.additional_shortage_kw,
                'source_fingerprint':source_fingerprint(), 'model_version':'second-shortage-v2'}


class RecoveryRequest(BaseModel):
    policy: Literal['immediate','staggered','feeder_aware']
    start_slot: int = Field(ge=0,le=15)
    slots: int = Field(ge=1,le=16)

@app.post('/events/{eid}/recover',dependencies=[Depends(read_only_token)])
def recover(eid:str, payload:RecoveryRequest):
    with transaction() as con:
        event=c.row_event(con,eid)
        params=payload.model_dump()
        def run():
            result=c.recover(con,event,**params)
            evidence_replay.record(con,event,'recover',**params)
            return result
        return evidence_replay.once(con,f"{event['id']}/recover",json.dumps(params,sort_keys=True),run)

@app.get('/events/{eid}/replay-package')
def replay_package(eid:str):
    with ledger.connect() as con:
        return evidence_replay.package(con,c.row_event(con,eid))

@app.post('/events/{eid}/verify-replay')
def verify_replay(eid:str):
    return evidence_replay.verify(replay_package(eid))

@app.get('/homes')
def homes(feeder_id:str='F-12'):
    with ledger.connect() as con:
        e=con.execute('SELECT * FROM event WHERE feeder_id=? ORDER BY id DESC LIMIT 1',(feeder_id,)).fetchone()
        hs=c.households(con,feeder_id)
        if e and (e['target_phase'] or e['equipment_guard']):
            _,_,reasons,_=c.select_event(hs,dict(e),e['forecast_deficit_kw']*1.1)
        else:
            _,_,reasons,_=select_live(hs,e['forecast_deficit_kw']*1.1 if e else 0,e['clock'] if e else SIM_EPOCH)
        active={r[0] for r in con.execute("SELECT home_id FROM dispatch WHERE status='relay_confirmed_open'")}
        credits={r[0]:r[1] for r in con.execute('SELECT home_id,SUM(credit) FROM receipt GROUP BY home_id')}
        result=[]
        for h in hs:
            hid=h['id']; h['id']=c.public_id(hid)
            h.update(dispatched=hid in active,exclusion_reason='DISPATCHED' if hid in active else reasons.get(hid,'ELIGIBLE'),credit=credits.get(h['id'],0),commissioning={r[0]:bool(r[1]) for r in con.execute('SELECT item,checked FROM commissioning WHERE home_id=?',(hid,))})
            result.append(h)
        return {'label':'[SIM]','homes':result}

@app.post('/homes/{hid}/skip',dependencies=[Depends(read_only_token)])
def skip(hid:str, idempotency_key:str|None=Header(default=None,max_length=128)):
    with transaction() as con:
        key=home_key(hid)
        def run():
            home=con.execute('SELECT skipped,medical,critical_backup,enrolled FROM home WHERE id=?',(key,)).fetchone()
            if home is None: raise HTTPException(404,'Unknown home')
            if home['medical'] or home['critical_backup'] or not home['enrolled']:
                raise HTTPException(409,'This household is not participating.')
            if home['skipped']:
                return {'home_id':c.public_id(key),'skipped':True,'label':'[SIM]'}
            for row in con.execute("""SELECT e.* FROM event e JOIN home h ON e.feeder_id=h.feeder_id
                                    WHERE h.id=? AND e.status IN ('draft','proposed','approved','running')""",(key,)):
                evidence_replay.record(con,dict(row),'skip',home_id=key)
            return evidence_replay.skip_home(con,key)
        return evidence_replay.once(con, f'home/{key}/skip', idempotency_key, run)

@app.get('/homes/{hid}/participation')
def household_participation(hid:str):
    with ledger.connect() as con:
        key=home_key(hid)
        home=con.execute('SELECT * FROM home WHERE id=?',(key,)).fetchone()
        if home is None: raise HTTPException(404,'Unknown home')
        row=con.execute('SELECT * FROM event WHERE feeder_id=? ORDER BY id DESC LIMIT 1',(home['feeder_id'],)).fetchone()
        result={'event_id':None,'state':'none','start':None,'request_end':None,'reserve_fraction':None,'receipt':None}
        if row is None: return result
        event=dict(row)
        dispatch=con.execute('SELECT * FROM dispatch WHERE event_id=? AND home_id=?',(event['id'],key)).fetchone()
        receipt=con.execute('''SELECT r.kwh_shifted,r.credit FROM receipt r JOIN dispatch d ON d.id=r.dispatch_id
                               WHERE d.event_id=? AND d.home_id=?''',(event['id'],key)).fetchone()
        status='none'
        if dispatch and dispatch['confirmed_at'] is not None:
            status='active' if dispatch['status']=='relay_confirmed_open' else 'completed'
        elif event['status']=='proposed' and event['proposal_json']:
            proposal=json.loads(event['proposal_json'])
            if proposal['recommended_action']=='dispatch':
                selected,*_=c.select_event(c.households(con,event['feeder_id']),event,proposal['target_kw'])
                if any(home['id']==key for home in selected): status='scheduled'
        start=event['start']
        return result|{'event_id':f"E-{event['id']:03d}",'state':status,
                       'start':start,'request_end':c.iso(datetime.fromisoformat(start).timestamp()+c.REQUEST_MINUTES*60) if start else None,
                       'reserve_fraction':c.event_reserve(event,key) if status!='none' else None,
                       'receipt':dict(receipt) if receipt else None}

class HouseholdPreferences(BaseModel):
    critical_backup: bool
    battery_type: BatteryType | None


@app.post('/homes/{hid}/preferences', dependencies=[Depends(read_only_token)])
def save_household_preferences(hid: str, payload: HouseholdPreferences):
    with transaction() as con:
        key = home_key(hid)
        preferences = payload.model_dump()
        result = evidence_replay.set_preferences(con, key, **preferences)
        for row in con.execute(
            "SELECT e.* FROM event e JOIN home h ON e.feeder_id=h.feeder_id "
            "WHERE h.id=? AND e.status IN ('draft','proposed','approved','running')", (key,)
        ).fetchall():
            evidence_replay.record(con, dict(row), 'household_preferences', home_id=key, **preferences)
        return result


@app.post('/homes/{hid}/commissioning',dependencies=[Depends(read_only_token)])
def commissioning(hid:str,payload:Commission | CommissionBatch):
    checks = payload.checks if isinstance(payload, CommissionBatch) else {payload.item: payload.checked}
    with transaction() as con:
        key=home_key(hid)
        if not con.execute('SELECT 1 FROM home WHERE id=?',(key,)).fetchone(): raise HTTPException(404,'Unknown home')
        ticket_id=payload.ticket_id if isinstance(payload,CommissionBatch) else None
        if ticket_id is not None:
            ticket=con.execute('SELECT event_id FROM ticket WHERE id=? AND home_id=?',(ticket_id,key)).fetchone()
            if ticket is None: raise HTTPException(404,'Repair job does not match this household')
        con.executemany(
            'INSERT INTO commissioning VALUES(?,?,?) ON CONFLICT(home_id,item) DO UPDATE SET checked=excluded.checked',
            [(key, item, checked) for item, checked in checks.items()],
        )
        if ticket_id is not None:
            event=c.row_event(con,ticket['event_id'])
            c.audit(con,event,'commissioning_checklist',{'ticket_id':ticket_id,'home_id':c.public_id(key),'checks':checks})
    return payload.model_dump(exclude_none=True)

@app.get('/faults')
def faults():
    with ledger.connect() as con:
        return {'tickets':[dict(r)|{'home_id':c.public_id(r['home_id']),'repair_within_hours':24}
                           for r in con.execute('''SELECT t.*,e.feeder_id,e.start,e.end FROM ticket t
                                                   JOIN event e ON e.id=t.event_id ORDER BY t.id DESC''')]}

@app.post('/events/{eid}/inject-fault',dependencies=[Depends(read_only_token)])
def inject_fault(eid:str,payload:Fault):
    blocked=False
    with transaction() as con:
        e=c.row_event(con,eid)
        result=evidence_replay.inject(con,e,payload.type,payload.count,home_key(payload.home_id) if payload.home_id else None)
        evidence_replay.record(con,e,'fault',kind=payload.type,count=payload.count,home_id=home_key(payload.home_id) if payload.home_id else None)
        blocked=payload.type=='medical_override'
    # Commit the rejected attempt to the audit before returning HTTP 403.
    if blocked: raise HTTPException(403,result)
    return result

@app.get('/receipts/verify')
def verify():
    with ledger.connect() as con: return ledger.verify_receipts(con)
@app.get('/receipts')
def receipts():
    with ledger.connect() as con: return {'label':'[SIM]','receipts':ledger.export_receipts(con)}
@app.get('/credits')
def credits():
    with ledger.connect() as con:
        rows=[dict(r) for r in con.execute('SELECT home_id,SUM(kwh_shifted) AS kwh,SUM(credit) AS credit FROM receipt GROUP BY home_id')]
        return {'label':'[SIM]','homes':rows,'total_kwh':sum(r['kwh'] for r in rows),'total_credit':sum(r['credit'] for r in rows)}

@lru_cache(maxsize=1)
def counterfactual_results():
    return [{'policy':label,'turn_gini':r['gini'],'household_blackouts':r['blackouts']} for pol,label in (('brownin','BrownIn Full Policy'),('brownin_nofair','No Fairness'),('naive','Naive')) for r in [summ(run(pol,P(seed=42),trials=8))]]
@lru_cache(maxsize=4)
def matched_month_result(scenario):
    from scenarios.matched_evidence import compare
    from verification import source_fingerprint
    return {**compare(scenario=scenario), 'source_fingerprint':source_fingerprint()}


@lru_cache(maxsize=1)
def cached_two_event_matrix():
    from scenarios.two_event import scenario_matrix
    from verification import source_fingerprint
    return {**scenario_matrix(),'source_fingerprint':source_fingerprint()}


@app.get('/evidence/commercial-case')
def commercial_case_evidence():
    from api.commercial_case import commercial_comparison
    return commercial_comparison()


@app.get('/evidence/portfolio')
def portfolio_evidence():
    from verification import source_fingerprint
    snapshot = Path(__file__).resolve().parents[1] / 'scenarios' / 'portfolio-evidence.json'
    if snapshot.is_file():
        data = json.loads(snapshot.read_text(encoding='utf-8'))
        if data.get('source_fingerprint') == source_fingerprint():
            return data
    from scenarios.portfolio import build
    return build()


@app.get('/evidence/division-business')
def division_business_defaults():
    return division_screen(DivisionInputs())


@app.post('/evidence/division-business')
def division_business_sensitivity(payload: DivisionInputs):
    return division_screen(payload)


@app.get('/evidence/two-event-matrix')
def two_event_matrix():
    return cached_two_event_matrix()


@app.get('/evidence/rotating-dispatch')
def rotating_dispatch(seed: int = Query(42, ge=0, le=100000),
                      enrollment: float = Query(.5, ge=0, le=1),
                      loss_fraction: float = Query(0., ge=0, le=1), retry: bool = False):
    from scenarios.recovery_dispatch import compare_support
    return compare_support(seed, enrollment=enrollment, loss_fraction=loss_fraction, retry=retry)


@app.get('/evidence/two-event')
def two_event_evidence(seed: int = 42, enrollment: float = .5, solar_drop_kw: float = 5, recovery_slots: int = 4, mid_event_loss_fraction: float = 0, outage_model: bool = False):
    from scenarios.two_event import experiment
    if not 0 <= seed <= 100000 or not np.isfinite(enrollment) or not 0 <= enrollment <= 1 or not np.isfinite(solar_drop_kw) or not 0 <= solar_drop_kw <= 100 or not 0 <= recovery_slots <= 8 or not np.isfinite(mid_event_loss_fraction) or not 0 <= mid_event_loss_fraction <= 1:
        raise HTTPException(422,'Invalid synthetic scenario inputs')
    from verification import source_fingerprint
    return {**experiment(seed,enrollment,solar_drop_kw,recovery_slots=recovery_slots,mid_event_loss_fraction=mid_event_loss_fraction,outage_model=outage_model),'source_fingerprint':source_fingerprint()}


@app.get('/evidence/matched-month')
def matched_month(scenario: Literal['reference','low_participation','reduced_capacity','poor_communications']='reference'):
    return matched_month_result(scenario)


@app.get('/evidence')
def evidence():
    path=Path(__file__).resolve().parents[1]
    checks=path/'verification.json'
    verification=json.loads(checks.read_text()) if checks.exists() else {}
    from verification import source_fingerprint
    verification['source_matches']=verification.get('source_fingerprint')==source_fingerprint()
    verification['deployment_commit']=os.getenv('RENDER_GIT_COMMIT') or None
    import re
    pytest_output=next((item.get('output','') for item in verification.get('checks',[]) if item.get('name')=='Full pytest suite'),'')
    match=re.search(r'(\d+) passed',pytest_output)
    verification['pytest_passed_count']=int(match.group(1)) if match else None
    return {'label':'[SIM]','counterfactual':counterfactual_results(),'limits':(path/'docs/limits.md').read_text(),'verification':verification,'scorecard':{'controller': 'GREEN' if verification.get('passed') and verification['source_matches'] else 'UNVERIFIED','physical_inverter':'RED / UNTESTED','shadow_mode':'RED / UNTESTED'}}
@app.post('/sim/run')
def sim_run(payload:dict):
    pol=payload.get('policy','brownin')
    if pol not in ('brownin','naive','baseline','brownin_nofair','brownin_open'): raise HTTPException(422,'Unknown policy')
    return {'label':'[SIM]','policy':pol,'seed':42,'result':summ(run(pol,P(seed=42),trials=5))}

LEGAL_TRANSITIONS=c.LEGAL
def legal(current,nxt): return nxt in c.LEGAL.get(current,set())

@app.get('/feeders/{feeder_id}/network')
def network_scenario(feeder_id: str, transformer_id: str | None = None):
    from api.network import phase_scenario, phase_plan, valid_phase_inputs
    with ledger.connect() as con:
        feeder = con.execute('SELECT * FROM feeder WHERE id=?', (feeder_id,)).fetchone()
        if feeder is None:
            raise HTTPException(404, 'Unknown feeder')
        nodes=con.execute('SELECT * FROM network_transformer WHERE feeder_id=? ORDER BY id',(feeder_id,)).fetchall()
        node=next((row for row in nodes if row['id']==transformer_id),None) if transformer_id else (nodes[0] if nodes else None)
        if not node:
            raise HTTPException(404, 'No synthetic transformer scenario')
        sample = [dict(row) for row in con.execute('''SELECT h.* FROM home h JOIN home_transformer ht ON ht.home_id=h.id
            WHERE h.feeder_id=? AND ht.transformer_id=? ORDER BY h.id''', (feeder_id,node['id']))]
        rows = con.execute('SELECT * FROM network_mapping WHERE transformer_id=?', (node['id'],)).fetchall()
        mappings = {}
        for row in rows:
            try: shares=json.loads(row['shares_json'])
            except (TypeError,ValueError): continue
            if isinstance(shares,dict):
                mappings[row['home_id']]={'verified':bool(row['verified']), 'shares':shares}
        phases = con.execute('SELECT * FROM network_phase WHERE transformer_id=?', (node['id'],)).fetchall()
        if not valid_phase_inputs({row['phase']:{'load_kw':row['load_kw'],'limit_kw':row['limit_kw']} for row in phases}):
            raise HTTPException(409,'Complete valid phase inputs are required for this transformer')
        loads = {row['phase']: row['load_kw'] for row in phases}
        limits = {row['phase']: row['limit_kw'] for row in phases}
        latest = con.execute('SELECT clock FROM event WHERE feeder_id=? ORDER BY id DESC LIMIT 1', (feeder_id,)).fetchone()
        clock = latest['clock'] if latest else SIM_EPOCH
        _, eligible, _, _ = select_live(sample, 0, clock)
        scenario = phase_scenario(sample, loads, limits, mappings)
        plans = [phase_plan(sample, eligible, mappings, row['phase'], row['shortage_kw'])
                 for row in scenario['phases']]
        return {'label':'[SIM]', 'feeder_id':feeder_id, 'transformer_id':node['id'],
                'transformers':[{'id':item['id'],'label':item['label']} for item in nodes], 'plans':plans,
                'hierarchy': {'state':node['state_name'], 'discom':node['discom_name'],
                              'substation':node['substation_name'], 'transformer':node['label']},
                'sample_homes':len(sample),
                **scenario}

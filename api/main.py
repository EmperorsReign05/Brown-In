"""BrownIn deterministic, synthetic operational API [SIM]."""
import json
import os
import sqlite3
import numpy as np
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import ledger
from ledger import init_db, SIM_EPOCH
from twin import P
from policy import summ, run, select_live
from forecasts import benchmark
from auth import issue_demo_token, read_only_token
from api import controller as c

app=FastAPI(title='BrownIn [SIM] API')
init_db()
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('ALLOWED_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(','),allow_methods=['GET','POST'],allow_headers=['Content-Type','Authorization'])

@contextmanager
def transaction():
    with ledger.connect() as con:
        con.execute('BEGIN IMMEDIATE')
        yield con

class EventCreate(BaseModel):
    feeder_id:str='F-12'
    forecast_deficit_kw:float|None=Field(default=None,ge=0,le=10000,allow_inf_nan=False)
    uncertainty:float=Field(default=.07,ge=0,le=1,allow_inf_nan=False)
class Fault(BaseModel):
    type:Literal['gateway_loss','stale_telemetry','medical_override']
    count:int=Field(default=15,ge=1,le=500)
    home_id:str|None=None
class Commission(BaseModel):
    item:Literal['consent','isolation','relay_test','battery_check','signoff']
    checked:bool

def home_key(hid):
    try: return int(str(hid).removeprefix('H-'))
    except ValueError: raise HTTPException(404,'Unknown home')

@app.get('/healthz')
def healthz(): return {'ok':True}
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
            _,eligible,_,_=select_live(hs,f['deficit_kw']*1.1,clock)
            f.update(enrolled_count=sum(h['enrolled'] for h in hs),home_count=len(hs),eligible_count=len(eligible),available_kw=sum(h['backed_kw'] for h in eligible),event_id=f"E-{e['id']:03d}" if e else None,event_status=e['status'] if e else None)
            # Forecast samples use seeded twin loads and the persisted feeder scale.
            from twin import homes as twin_homes, event as twin_event
            rng=np.random.default_rng(f['seed']); p=P(seed=f['seed'])
            ev=twin_event(rng,p,twin_homes(rng,p))
            f['forecast']=[{'timestamp':c.iso(clock+i*900),'forecast_net_load_kw':float(load.sum()),'available_supply_kw':f['base_kw']-f['deficit_kw'],'post_brownin_net_load_kw':float(load.sum())} for i,load in enumerate(ev['load'])]
            result.append(f)
        return {'label':'[SIM]','feeders':result}

@app.post('/events',dependencies=[Depends(read_only_token)])
def create_event(payload:EventCreate):
    with transaction() as con:
        feeder=con.execute('SELECT * FROM feeder WHERE id=?',(payload.feeder_id,)).fetchone()
        if feeder is None: raise HTTPException(404,'Unknown feeder')
        last=con.execute('SELECT MAX(clock) FROM event WHERE feeder_id=?',(payload.feeder_id,)).fetchone()[0]
        clock=last or SIM_EPOCH
        if con.execute("SELECT 1 FROM event WHERE feeder_id=? AND status IN ('approved','running')",(payload.feeder_id,)).fetchone():
            raise HTTPException(409,'Feeder already has an active event')
        deficit=payload.forecast_deficit_kw if payload.forecast_deficit_kw is not None else feeder['deficit_kw']
        cur=con.execute("INSERT INTO event(feeder_id,forecast_deficit_kw,status,seed,clock,start,uncertainty) VALUES(?,?,'draft',42,?,?,?)",(payload.feeder_id,deficit,clock,c.iso(clock),payload.uncertainty))
        return {'label':'[SIM]','event_id':f'E-{cur.lastrowid:03d}','status':'draft',**payload.model_dump(),'forecast_deficit_kw':deficit}

@app.get('/events/{eid}/proposal')
def proposal(eid:str):
    with transaction() as con:
        e=c.row_event(con,eid)
        if e['status']=='draft': c.transition(con,e,'proposed')
        if e['status'] in ('approved','running','closed','aborted') and e['proposal_json']: return json.loads(e['proposal_json'])|{'status':e['status']}
        return c.proposal(con,e)

@app.get('/events/{eid}/state')
def state(eid:str):
    with ledger.connect() as con: return c.state(con,c.row_event(con,eid))
@app.post('/events/{eid}/approve',dependencies=[Depends(read_only_token)])
def approve(eid:str):
    with transaction() as con: return c.approve(con,c.row_event(con,eid))
@app.post('/events/{eid}/step',dependencies=[Depends(read_only_token)])
def step(eid:str):
    with transaction() as con: return c.step(con,c.row_event(con,eid))
@app.post('/events/{eid}/close',dependencies=[Depends(read_only_token)])
def close(eid:str):
    with transaction() as con: return c.finish(con,c.row_event(con,eid),'closed')
@app.post('/events/{eid}/abort',dependencies=[Depends(read_only_token)])
def abort(eid:str):
    with transaction() as con: return c.finish(con,c.row_event(con,eid),'aborted')
@app.get('/events/{eid}/safety-case')
def safety_case(eid:str):
    with ledger.connect() as con: return c.safety_case(con,c.row_event(con,eid))
@app.post('/events/{eid}/replay')
def replay(eid:str):
    with ledger.connect() as con: return c.safety_case(con,c.row_event(con,eid))['replay']

@app.get('/homes')
def homes(feeder_id:str='F-12'):
    with ledger.connect() as con:
        e=con.execute('SELECT * FROM event WHERE feeder_id=? ORDER BY id DESC LIMIT 1',(feeder_id,)).fetchone()
        hs=c.households(con,feeder_id)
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
def skip(hid:str):
    with transaction() as con:
        key=home_key(hid)
        if not con.execute('SELECT 1 FROM home WHERE id=?',(key,)).fetchone(): raise HTTPException(404,'Unknown home')
        con.execute("UPDATE home SET skipped=1,exclusion_reason='HOUSEHOLD_SKIPPED' WHERE id=?",(key,))
        con.execute("INSERT INTO consent(home_id,version,skip_count) VALUES(?,'sim-v1',1) ON CONFLICT(home_id) DO UPDATE SET skip_count=skip_count+1",(key,))
        for r in con.execute("SELECT * FROM dispatch WHERE home_id=? AND status='relay_confirmed_open'",(key,)).fetchall():
            e=c.row_event(con,r['event_id']); c.release(con,e,dict(r),'REVOKED_MID_EVENT'); c.snapshot(con,e)
        return {'home_id':c.public_id(key),'skipped':True,'label':'[SIM]'}

@app.post('/homes/{hid}/commissioning',dependencies=[Depends(read_only_token)])
def commissioning(hid:str,payload:Commission):
    with transaction() as con:
        key=home_key(hid)
        if not con.execute('SELECT 1 FROM home WHERE id=?',(key,)).fetchone(): raise HTTPException(404,'Unknown home')
        con.execute('INSERT INTO commissioning VALUES(?,?,?) ON CONFLICT(home_id,item) DO UPDATE SET checked=excluded.checked',(key,payload.item,payload.checked))
        return payload.model_dump()

@app.get('/faults')
def faults():
    with ledger.connect() as con:
        return {'tickets':[dict(r)|{'home_id':c.public_id(r['home_id']),'repair_within_hours':24} for r in con.execute('SELECT * FROM ticket ORDER BY id DESC')]}

@app.post('/events/{eid}/inject-fault',dependencies=[Depends(read_only_token)])
def inject_fault(eid:str,payload:Fault):
    blocked=False
    with transaction() as con:
        e=c.row_event(con,eid)
        if e['status'] not in ('approved','running','proposed'): raise HTTPException(409,'Fault injection requires an active or proposed event')
        hs=c.households(con,e['feeder_id'])
        if payload.home_id:
            hs=[h for h in hs if h['id']==home_key(payload.home_id)]
            if not hs: raise HTTPException(404,'Unknown feeder home')
        if payload.type=='medical_override':
            selected=[h for h in hs if h['medical']][:1]
            if not selected: raise HTTPException(404,'No medical-protected home selected')
            blocked=True
        elif payload.type=='gateway_loss':
            ids={d['home_id'] for d in c.confirmed(con,e)}
            selected=[h for h in hs if h['id'] in ids][:payload.count]
            if not selected: raise HTTPException(409,'Gateway loss requires a confirmed open relay')
            for h in selected:
                g=c.gateway(h); g.fail()
                con.execute('UPDATE home SET online=0 WHERE id=?',(h['id'],))
                d=dict(con.execute('SELECT * FROM dispatch WHERE event_id=? AND home_id=?',(e['id'],h['id'])).fetchone())
                c.release(con,e,d,'GATEWAY_LOSS','unreachable')
                con.execute('INSERT INTO ticket(home_id,event_id,due_ts) VALUES(?,?,?)',(h['id'],e['id'],e['clock']+86400))
        else:
            # Prefer otherwise eligible homes so the exclusion is visible immediately.
            hs.sort(key=lambda h:(not h['enrolled'],h['medical'],h['skipped'],h['id']))
            selected=hs[:payload.count]
            for h in selected:
                con.execute('UPDATE home SET last_telemetry_ts=? WHERE id=?',(e['clock']-121,h['id']))
                d=con.execute("SELECT * FROM dispatch WHERE event_id=? AND home_id=? AND status='relay_confirmed_open'",(e['id'],h['id'])).fetchone()
                if d: c.release(con,e,dict(d),'STALE_TELEMETRY')
        result={'type':payload.type,'count':len(selected),'home_ids':[c.public_id(h['id']) for h in selected],'code':'MEDICAL_PROTECTED_IMMUTABLE' if blocked else 'FAULT_INJECTED','label':'[SIM]'}
        c.audit(con,e,'fault',result); c.snapshot(con,e)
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
@app.get('/evidence')
def evidence():
    path=Path(__file__).resolve().parents[1]
    checks=path/'verification.json'
    verification=json.loads(checks.read_text()) if checks.exists() else {}
    from verification import source_fingerprint
    verification['source_matches']=verification.get('source_fingerprint')==source_fingerprint()
    return {'label':'[SIM]','counterfactual':counterfactual_results(),'limits':(path/'docs/limits.md').read_text(),'verification':verification,'scorecard':{'controller': 'GREEN' if verification.get('passed') and verification['source_matches'] else 'UNVERIFIED','physical_inverter':'RED / UNTESTED','shadow_mode':'RED / UNTESTED'}}
@app.post('/sim/run')
def sim_run(payload:dict):
    pol=payload.get('policy','brownin')
    if pol not in ('brownin','naive','baseline','brownin_nofair','brownin_open'): raise HTTPException(422,'Unknown policy')
    return {'label':'[SIM]','policy':pol,'seed':42,'result':summ(run(pol,P(seed=42),trials=5))}

LEGAL_TRANSITIONS=c.LEGAL
def legal(current,nxt): return nxt in c.LEGAL.get(current,set())

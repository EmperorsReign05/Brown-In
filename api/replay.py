"""Replay synthetic event inputs in a private, in-memory ledger."""
import json
from fastapi import HTTPException
import ledger
from api import controller as c

VERSION = 'brownin-event-v1'


def once(con, scope, token, run):
    if token:
        cached = con.execute('SELECT response FROM request_result WHERE scope=? AND token=?',(scope,token)).fetchone()
        if cached:
            return json.loads(cached[0])
    result = run()
    if token:
        con.execute('INSERT INTO request_result VALUES(?,?,?)',(scope,token,json.dumps(result)))
    return result


def skip_home(con,key):
    if not con.execute('SELECT 1 FROM home WHERE id=?',(key,)).fetchone(): raise HTTPException(404,'Unknown home')
    con.execute("UPDATE home SET skipped=1,exclusion_reason='HOUSEHOLD_SKIPPED' WHERE id=?",(key,))
    con.execute("INSERT INTO consent(home_id,version,skip_count) VALUES(?,'sim-v1',1) ON CONFLICT(home_id) DO UPDATE SET skip_count=skip_count+1",(key,))
    for r in con.execute("SELECT * FROM dispatch WHERE home_id=? AND status='relay_confirmed_open'",(key,)).fetchall():
        e=c.row_event(con,r['event_id']); c.release(con,e,dict(r),'REVOKED_MID_EVENT'); c.snapshot(con,e)
    return {'home_id':c.public_id(key),'skipped':True,'label':'[SIM]'}


def set_preferences(con, key, critical_backup, battery_type):
    home = con.execute('SELECT critical_backup, battery_type FROM home WHERE id=?', (key,)).fetchone()
    if home is None:
        raise HTTPException(404, 'Unknown home')
    con.execute('UPDATE home SET critical_backup=?, battery_type=? WHERE id=?', (critical_backup, battery_type, key))
    if critical_backup and not home['critical_backup']:
        for row in con.execute("SELECT * FROM dispatch WHERE home_id=? AND status='relay_confirmed_open'", (key,)).fetchall():
            event = c.row_event(con, row['event_id'])
            c.release(con, event, dict(row), 'CRITICAL_BACKUP')
            c.snapshot(con, event)
    return {'critical_backup': critical_backup, 'battery_type': battery_type}


def inject(con,e,kind,count,home_id):
    blocked=False
    if e['status'] not in ('approved','running','proposed'): raise HTTPException(409,'Fault injection requires an active or proposed event')
    hs=c.households(con,e['feeder_id'])
    if home_id is not None:
        hs=[h for h in hs if h['id']==home_id]
        if not hs: raise HTTPException(404,'Unknown feeder home')
    if kind=='medical_override':
        selected=[h for h in hs if h['medical']][:1]
        if not selected: raise HTTPException(404,'No medical-protected home selected')
        blocked=True
    elif kind=='gateway_loss':
        ids={d['home_id'] for d in c.confirmed(con,e)}
        selected=[h for h in hs if h['id'] in ids][:count]
        if not selected: raise HTTPException(409,'Gateway loss requires a confirmed open relay')
        for h in selected:
            g=c.gateway(h); g.fail()
            con.execute('UPDATE home SET online=0 WHERE id=?',(h['id'],))
            d=dict(con.execute('SELECT * FROM dispatch WHERE event_id=? AND home_id=?',(e['id'],h['id'])).fetchone())
            c.release(con,e,d,'GATEWAY_LOSS','unreachable')
            con.execute('INSERT INTO ticket(home_id,event_id,due_ts) VALUES(?,?,?)',(h['id'],e['id'],e['clock']+86400))
    elif kind in ('missing_soc','consent_loss','medical_change','invalid_capacity'):
        ids={d['home_id'] for d in c.confirmed(con,e)}
        selected=[h for h in hs if h['id'] in ids][:count]
        if not selected: raise HTTPException(409,'This fault requires a confirmed open relay')
        for h in selected:
            if kind=='missing_soc':
                con.execute('UPDATE home SET soc_est=NULL WHERE id=?',(h['id'],))
            elif kind=='invalid_capacity':
                if e.get('profile_model'):
                    raise HTTPException(409,'Capacity fault applies to events without frozen battery profiles')
                con.execute('UPDATE home SET cap_kwh=0 WHERE id=?',(h['id'],))
            elif kind=='consent_loss':
                con.execute('UPDATE home SET enrolled=0 WHERE id=?',(h['id'],))
            else:
                con.execute('UPDATE home SET medical=1 WHERE id=?',(h['id'],))
    else:
        # Prefer otherwise eligible homes so the exclusion is visible immediately.
        hs.sort(key=lambda h:(not h['enrolled'],h['medical'],h['skipped'],h['id']))
        selected=hs[:count]
        for h in selected:
            con.execute('UPDATE home SET last_telemetry_ts=? WHERE id=?',(e['clock']-121,h['id']))
            d=con.execute("SELECT * FROM dispatch WHERE event_id=? AND home_id=? AND status='relay_confirmed_open'",(e['id'],h['id'])).fetchone()
            if d: c.release(con,e,dict(d),'STALE_TELEMETRY')
    result={'type':kind,'count':len(selected),'home_ids':[c.public_id(h['id']) for h in selected],'code':'MEDICAL_PROTECTED_IMMUTABLE' if blocked else 'FAULT_INJECTED','label':'[SIM]'}
    c.audit(con,e,'fault',result); c.snapshot(con,e)
    return result

def capture(con, event):
    feeder = event['feeder_id']
    fields = ('id','feeder_id','enrolled','medical','skipped','soc_est','soc_true','turns',
              'backed_kw','last_telemetry_ts','cap_kwh','online','reach','critical_backup')
    homes = [{key: home[key] for key in fields} for home in c.households(con,feeder)]
    start = {'model_version': VERSION, 'event': event, 'homes': homes,
             'feeder': dict(con.execute('SELECT * FROM feeder WHERE id=?',(feeder,)).fetchone())}
    con.execute('INSERT INTO replay_start VALUES(?,?)',(event['id'],json.dumps(start)))


def record(con,event,action,**params):
    con.execute('INSERT INTO replay_action(event_id,payload) VALUES(?,?)',
                (event['id'],json.dumps({'action':action, **params})))


def apply_event(con,event,action):
    if action == 'propose':
        c.transition(con,event,'proposed')
        return c.proposal(con,event)
    if action == 'approve':
        return c.approve(con,event)
    if action == 'step':
        return c.step(con,event)
    if action in ('close','abort'):
        return c.finish(con,event,'closed' if action == 'close' else 'aborted')
    raise ValueError('Unknown replay action')


def outcome(con,event):
    state = c.state(con,event)
    receipts = [dict(row) for row in con.execute("""SELECT r.home_id,r.kwh_shifted,r.minutes,
        r.credit,r.soc_before,r.soc_after,r.turns_after FROM receipt r JOIN dispatch d
        ON r.dispatch_id=d.id WHERE d.event_id=? ORDER BY r.home_id""",(event['id'],))]
    return {'status':state['status'], 'delivery':state['delivery'], 'battery_debt_kwh':state['battery_debt_kwh'],
            **({'applied_recovery':state['applied_recovery']} if state['applied_recovery'] else {}),
            'recovery':state['rebound'], 'receipts':receipts, 'timeline':state['series']}


def package(con,event):
    if event['status'] not in ('closed','aborted'):
        raise HTTPException(409,'Close or abort the event before checking its replay.')
    start = con.execute('SELECT payload FROM replay_start WHERE event_id=?',(event['id'],)).fetchone()
    if not start:
        raise HTTPException(409,'This older event has no saved starting conditions. Create a new event to verify a replay.')
    return {**json.loads(start[0]), 'actions':[json.loads(row[0]) for row in con.execute(
        'SELECT payload FROM replay_action WHERE event_id=? ORDER BY id',(event['id'],))],
        'expected': outcome(con,event)}


def restore(con,table,row):
    columns = [col['name'] for col in con.execute(f'PRAGMA table_info({table})') if col['name'] in row]
    placeholders = ','.join('?' for _ in columns)
    con.execute(f"INSERT INTO {table}({','.join(columns)}) VALUES({placeholders})",[row[k] for k in columns])


def difference(left,right,path='result'):
    if left == right:
        return None
    if isinstance(left,dict) and isinstance(right,dict) and left.keys()==right.keys():
        key=next(k for k in left if left[k]!=right[k])
        return difference(left[key],right[key],f'{path}.{key}')
    if isinstance(left,list) and isinstance(right,list):
        for i,(a,b) in enumerate(zip(left,right)):
            if a!=b:
                return difference(a,b,f'{path}[{i}]')
        return f'{path} length: expected {len(left)}, got {len(right)}'
    return f'{path}: expected {left}, got {right}'


def summary(result):
    delivery=result['delivery'] or {}
    return {'covered_minutes':delivery.get('covered_minutes'), 'shifted_kwh':delivery.get('shifted_kwh'),
            'battery_debt_kwh':result['battery_debt_kwh'],'receipts':len(result['receipts'])}


def verify(bundle):
    if bundle['model_version'] != VERSION:
        raise HTTPException(409,'This replay requires a different model version.')
    with ledger.connect(':memory:') as con:
        ledger.create_schema(con)
        restore(con,'event',bundle['event'])
        restore(con,'feeder',bundle['feeder'])
        for home in bundle['homes']:
            restore(con,'home',home)
            con.execute("INSERT INTO device(home_id,relay_state) VALUES(?,'closed')",(home['id'],))
        eid=bundle['event']['id']
        for index,command in enumerate(bundle['actions'],1):
            event=c.row_event(con,eid)
            action=command['action']
            try:
                if action=='recover':
                    c.recover(con,event,command['policy'],command['start_slot'],command['slots'])
                elif action=='skip':
                    skip_home(con,command['home_id'])
                elif action == 'household_preferences':
                    set_preferences(con, command['home_id'], command['critical_backup'], command['battery_type'])
                elif action=='fault':
                    inject(con,event,command['kind'],command['count'],command['home_id'])
                else:
                    apply_event(con,event,action)
            except (HTTPException,ValueError) as error:
                return {'matched':False,'first_difference':f'Action {index} ({action}): {error}',
                        'original':summary(bundle['expected']), 'replayed':None}
        actual=outcome(con,c.row_event(con,eid))
    diff=difference(bundle['expected'],actual)
    return {'matched':diff is None,'first_difference':diff,'original':summary(bundle['expected']),
            'replayed':summary(actual)}


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Verify a downloaded BrownIn simulated event.')
    parser.add_argument('file',type=Path)
    args=parser.parse_args()
    report=verify(json.loads(args.file.read_text(encoding='utf8')))
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['matched'] else 1)

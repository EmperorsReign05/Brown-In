"""Serialized SQLite-backed deterministic closed-loop controller [SIM]."""
import json
import math
from collections import Counter
from datetime import datetime, timezone
from fastapi import HTTPException
from emulator import Gateway
from ledger import SIM_EPOCH, append_receipt
from policy import select_live
from rebound import charge_interval, compare_charging, DISCHARGE_EFFICIENCY

LEGAL = {'draft':{'proposed','aborted'},'proposed':{'approved','aborted'},'approved':{'running','aborted','closed'},'running':{'closed','aborted'},'closed':set(),'aborted':set()}
REQUEST_MINUTES = 60

def public_id(hid): return f'H-{hid:04d}'
def iso(ts): return datetime.fromtimestamp(ts,timezone.utc).isoformat()
def row_event(con,eid):
    try: key=int(str(eid).removeprefix('E-'))
    except ValueError: raise HTTPException(404,'Unknown event')
    row=con.execute('SELECT * FROM event WHERE id=?',(key,)).fetchone()
    if row is None: raise HTTPException(404,'Unknown event')
    return dict(row)

def transition(con,e,status):
    if status not in LEGAL.get(e['status'],set()):
        raise HTTPException(409,f"Cannot transition from {e['status']} to {status}")
    con.execute('UPDATE event SET status=? WHERE id=?',(status,e['id']))
    audit(con,e,'transition',{'from':e['status'],'to':status})
    e['status']=status

def audit(con,e,kind,payload):
    con.execute('INSERT INTO audit(event_id,type,payload,ts) VALUES(?,?,?,?)',(e['id'],kind,json.dumps(payload),e['clock']))

def households(con,fid):
    return [dict(r) for r in con.execute('SELECT * FROM home WHERE feeder_id=? ORDER BY id',(fid,))]

def confirmed(con,e):
    return [dict(r) for r in con.execute("SELECT d.*,h.backed_kw FROM dispatch d JOIN home h ON h.id=d.home_id WHERE d.event_id=? AND d.status='relay_confirmed_open'",(e['id'],))]

def relief(con,e): return sum(d['backed_kw'] for d in confirmed(con,e))

def target_relief(con,e):
    if not e.get('target_phase'):
        return relief(con,e)
    from api.network import event_phase_estimate
    if not e.get('network_snapshot_json'):
        return 0.0
    estimate = event_phase_estimate(confirmed(con,e), json.loads(e['network_snapshot_json']))
    return estimate['estimated_kw'][e['target_phase']]

def select_event_unchecked(homes,e,target,duration=1.0):
    if not e.get('target_phase'):
        return select_live(homes,target,e['clock'],duration)
    from api.network import valid_mapping
    _, eligible, reasons, _ = select_live(homes,0,e['clock'],duration)
    network=json.loads(e['network_snapshot_json'] or '{}')
    mappings=network.get('mappings',{})
    candidates=[]
    for h in eligible:
        shares=mappings.get(str(h['id']))
        if network.get('home_transformers',{}).get(str(h['id'])) not in (None,network.get('transformer_id')):
            reasons[h['id']]='OTHER_TRANSFORMER'
        elif not isinstance(shares,dict) or not valid_mapping(shares):
            reasons[h['id']]='PHASE_UNKNOWN'
        elif shares.get(e['target_phase'],0)<=0:
            reasons[h['id']]='OTHER_PHASE'
        else:
            reasons.pop(h['id'],None)
            candidates.append((h,h['backed_kw']*shares[e['target_phase']]))
    selected=[]; power=0.0
    for home, contribution in sorted(candidates,key=lambda item:(item[0]['turns'],item[0]['id'])):
        if power < target:
            selected.append(home); power+=contribution
        else:
            reasons[home['id']]='NOT_NEEDED'
    return selected,[h for h,_ in candidates],reasons,power


def event_reserve(e, home_id):
    if not e.get('equipment_guard'):
        return .30
    details=json.loads(e.get('equipment_snapshot_json') or '{}').get(str(home_id),{})
    reserve=details.get('reserve_fraction')
    if not isinstance(reserve,(int,float)) or not math.isfinite(reserve) or not 0 <= reserve <= 1:
        return 1.0
    return max(.30,reserve)



def event_battery_spec(e, home):
    """Use a frozen simulation profile or the original common assumptions."""
    if not e.get('profile_model'):
        capacity=home.get('cap_kwh'); load=home.get('backed_kw')
        if any(not isinstance(v,(int,float)) or not math.isfinite(v) or v <= 0 for v in (capacity,load)):
            return None
        return {'capacity_kwh':capacity, 'discharge_efficiency':DISCHARGE_EFFICIENCY,
                'charge_efficiency':.90, 'max_charge_kw':home['backed_kw']}
    spec=json.loads(e.get('battery_snapshot_json') or '{}').get(str(home['id']))
    if not isinstance(spec,dict):
        return None
    for key in ('capacity_kwh','discharge_efficiency','charge_efficiency','max_charge_kw','max_discharge_kw'):
        value=spec.get(key)
        if not isinstance(value,(float,int)) or not math.isfinite(value) or value <= 0:
            return None
    if spec['discharge_efficiency']>1 or spec['charge_efficiency']>1:
        return None
    return spec


def select_profiled(homes,e,target,reasons):
    """Rank eligible homes once, allocating phase shares where applicable."""
    from api.network import valid_mapping
    network=json.loads(e.get('network_snapshot_json') or '{}')
    mappings=network.get('mappings',{})
    candidates=[]
    for h in homes:
        if e.get('target_phase'):
            shares=mappings.get(str(h['id']))
            if network.get('home_transformers',{}).get(str(h['id'])) not in (None,network.get('transformer_id')):
                reasons[h['id']]='OTHER_TRANSFORMER'; continue
            if not isinstance(shares,dict) or not valid_mapping(shares):
                reasons[h['id']]='PHASE_UNKNOWN'; continue
            share=shares.get(e['target_phase'],0)
            if share<=0:
                reasons[h['id']]='OTHER_PHASE'; continue
        else:
            share=1.0
        candidates.append((h,h['backed_kw']*share))
    chosen=[]; power=0.0
    for h,kw in sorted(candidates,key=lambda row:(row[0]['turns'],row[0]['id'])):
        if power < target:
            chosen.append(h); power+=kw
        else:
            reasons[h['id']]='NOT_NEEDED'
    return chosen,[h for h,_ in candidates],reasons,power

def select_event_base(homes,e,target,duration=1.0):
    if not e.get('equipment_guard'):
        return select_event_unchecked(homes,e,target,duration)
    from dataclasses import asdict
    from envelope import eligible
    from twin import P
    from api.battery_profiles import PROFILES
    frozen=json.loads(e.get('equipment_snapshot_json') or '{}')
    allowed=[]; reasons={}
    for h in homes:
        if h.get('medical'):
            reasons[h['id']]='MEDICAL_PROTECTED'; continue
        if h.get('critical_backup'):
            reasons[h['id']]='CRITICAL_BACKUP'; continue
        if not h.get('enrolled'):
            reasons[h['id']]='NOT_ENROLLED'; continue
        if h.get('skipped'):
            reasons[h['id']]='HOUSEHOLD_SKIPPED'; continue
        details=frozen.get(str(h['id']),{})
        if details.get('inverter_status')!='compatible':
            reasons[h['id']]='INVERTER_UNKNOWN_OR_INCOMPATIBLE'; continue
        if not e.get('profile_model') and details.get('battery_type') not in PROFILES:
            reasons[h['id']]='BATTERY_DETAILS_UNKNOWN'; continue
        reserve=details.get('reserve_fraction')
        if not isinstance(reserve,(int,float)) or not math.isfinite(reserve) or not 0 <= reserve <= 1:
            reasons[h['id']]='RESERVE_UNKNOWN'; continue
        params=asdict(P(seed=42)); params['floor']=event_reserve(e,h['id'])
        spec=event_battery_spec(e,h)
        if spec is None:
            reasons[h['id']]='BATTERY_DETAILS_UNKNOWN'; continue
        checked_home={**h,'cap_kwh':spec['capacity_kwh']}
        ok, reason=eligible(checked_home,h['soc_est'],h['turns'],params,h['backed_kw'],duration,
                            eta=spec['discharge_efficiency'],now=e['clock'])
        if not ok:
            reasons[h['id']]=reason; continue
        if e.get('profile_model') and h['backed_kw'] > spec['max_discharge_kw']:
            reasons[h['id']]='BATTERY_POWER_LIMIT'; continue
        allowed.append(h)
    if e.get('profile_model'):
        return select_profiled(allowed,e,target,reasons)
    selected,candidates,other,power=select_event_unchecked(allowed,e,target,duration)
    reasons.update(other)
    return selected,candidates,reasons,power

def select_event(homes,e,target,duration=1.0,remaining_cap=None):
    selected,eligible,reasons,power=select_event_base(homes,e,target,duration)
    limits=[]
    if e.get('max_active_kw') is not None:
        limits.append((e['max_active_kw'] if remaining_cap is None else max(0.0,remaining_cap),'EVENT_CAP'))
    if e.get('max_wave_kw') is not None:
        limits.append((e['max_wave_kw'],'WAVE_CAP'))
    if not limits:
        return selected,eligible,reasons,power
    budget,limit_reason=min(limits,key=lambda item:item[0])
    mappings=json.loads(e.get('network_snapshot_json') or '{}').get('mappings',{})
    chosen=[]; total=0.0; target_power=0.0
    for home in sorted(eligible,key=lambda h:(h['turns'],h['id'])):
        if target_power >= target:
            reasons[home['id']]='NOT_NEEDED'
            continue
        if total + home['backed_kw'] > budget + 1e-9:
            reasons[home['id']]=limit_reason
            continue
        chosen.append(home); reasons.pop(home['id'],None)
        total+=home['backed_kw']
        share=mappings[str(home['id'])].get(e['target_phase'],0) if e.get('target_phase') else 1.0
        target_power+=home['backed_kw']*share
    return chosen,eligible,reasons,target_power


def eligible_power(homes,e):
    if not e.get('target_phase'):
        return sum(h['backed_kw'] for h in homes)
    mapping=json.loads(e['network_snapshot_json'] or '{}').get('mappings',{})
    return sum(h['backed_kw']*mapping[str(h['id'])][e['target_phase']]
               for h in homes)


def proposal(con,e,store=True):
    hs=households(con,e['feeder_id'])
    selected,eligible,reasons,power=select_event(hs,e,e['forecast_deficit_kw']*1.1)
    counts=dict(Counter(reasons.values()))
    for code in ('MEDICAL_PROTECTED','HOUSEHOLD_SKIPPED','LOW_SOC_RESERVE','TURN_CAP_REACHED','STALE_TELEMETRY','NOT_NEEDED','NOT_ENROLLED'): counts.setdefault(code,0)
    safe=eligible_power(eligible,e)
    cap_ok = (e.get('max_active_kw') is None and e.get('max_wave_kw') is None) or power + 1e-9 >= e['forecast_deficit_kw']
    action='dispatch' if safe>=e['forecast_deficit_kw'] and cap_ok and e['uncertainty']<=0.20 else 'refuse_unsafe'
    protected=sum(not h['enrolled'] for h in hs) if not e.get('target_phase') and action=='dispatch' and e['forecast_deficit_kw']>0 else 0
    result={'profile_model':bool(e.get('profile_model')), 'equipment_guard':bool(e.get('equipment_guard')), 'target_phase':e.get('target_phase'),'label':'[SIM]','event_id':f"E-{e['id']:03d}",'status':e['status'],'deficit_kw':e['forecast_deficit_kw'],'target_kw':e['forecast_deficit_kw']*1.1,'eligible_homes':len(eligible),'recruited_homes':len(selected),'homes':len(selected),'expected_relief_kw':power,'safely_eligible_kw':safe,'unbacked_neighbours_protected':protected,'recommended_action':action,'exclusions':counts,'checks':{'soc_lower_bound_ok':len(eligible),'turn_cap_ok':len(eligible),'medical_excluded':counts['MEDICAL_PROTECTED'],'skipped_excluded':counts['HOUSEHOLD_SKIPPED']},'uncertainty':e['uncertainty']}
    if e.get('max_active_kw') is not None or e.get('max_wave_kw') is not None:
        result.update(max_active_kw=e.get('max_active_kw'), max_wave_kw=e.get('max_wave_kw'),
                      cap_allows_request=cap_ok, proposed_total_kw=sum(h['backed_kw'] for h in selected))
    if store:
        for h in hs:
            con.execute('UPDATE home SET exclusion_reason=? WHERE id=?',(reasons.get(h['id'],'SELECTED'),h['id']))
        con.execute('UPDATE event SET proposal_json=? WHERE id=?',(json.dumps(result),e['id']))
    return result

def gateway(home):
    g=Gateway(home['id'],reach=home['reach'],seed=42)
    g.online=bool(home['online'])
    return g

def recruit(con,e,target,wave):
    used={r[0] for r in con.execute('SELECT home_id FROM dispatch WHERE event_id=?',(e['id'],))}
    hs=[h for h in households(con,e['feeder_id']) if h['id'] not in used]
    remaining_cap=(max(0.0,e['max_active_kw']-relief(con,e)) if e.get('max_active_kw') is not None else None)
    selected,_,_,_=select_event(hs,e,target,max(.25,1-e['step_index']*.25),remaining_cap)
    con.execute('UPDATE event SET wave=? WHERE id=?',(wave,e['id'])); e['wave']=wave
    for home in selected:
        cur=con.execute("INSERT INTO dispatch(event_id,home_id,wave,commanded_at,status,soc_before) VALUES(?,?,?,?,'commanded',?)",(e['id'],home['id'],wave,iso(e['clock']),home['soc_est']))
        g=gateway(home)
        if g.command():
            con.execute("UPDATE dispatch SET status='acked',acked_at=? WHERE id=?",(iso(e['clock']),cur.lastrowid))
            if g.relay_state=='open':
                con.execute("UPDATE dispatch SET status='relay_confirmed_open',confirmed_at=? WHERE id=?",(e['clock'],cur.lastrowid))
                con.execute("UPDATE device SET relay_state='open' WHERE home_id=?",(home['id'],))
        else:
            con.execute("UPDATE dispatch SET status='unreachable',release_reason='NO_ACK' WHERE id=?",(cur.lastrowid,))
        audit(con,e,'command',{'home_id':public_id(home['id']),'wave':wave,'confirmed':g.relay_state=='open'})
    if confirmed(con,e) and e['status']=='approved': transition(con,e,'running')

def snapshot(con,e,rebound_kw=0.0):
    feeder=con.execute('SELECT * FROM feeder WHERE id=?',(e['feeder_id'],)).fetchone()
    power=relief(con,e)
    point={'step_index':e['step_index'],'timestamp':iso(e['clock']),'deficit_kw':e['forecast_deficit_kw'],'confirmed_relief_kw':power,'active_homes':len(confirmed(con,e)),'wave':e['wave'],'rebound_kw':rebound_kw,'forecast_net_load_kw':feeder['base_kw'],'available_supply_kw':feeder['base_kw']-e['forecast_deficit_kw'],'post_brownin_net_load_kw':feeder['base_kw']-power+rebound_kw}
    if e.get('target_phase'):
        # A transformer phase shortage is not a feeder-wide supply limit.
        point['available_supply_kw'] = None
        point['target_phase'] = e['target_phase']
    if e.get('network_snapshot_json'):
        from api.network import event_phase_estimate
        point['phase_estimate'] = event_phase_estimate(confirmed(con,e), json.loads(e['network_snapshot_json']))
    con.execute('INSERT INTO snapshot(event_id,payload) VALUES(?,?)',(e['id'],json.dumps(point)))
    return point

def event_delivery(con,e):
    records = [json.loads(row[0]) for row in con.execute(
        "SELECT payload FROM audit WHERE event_id=? AND type='delivery_interval' ORDER BY id",
        (e['id'],))]
    intervals = [r['delivered_kw'] for r in records]
    delivery = None  # Older events lack interval evidence.
    if len(intervals) == e['step_index']:
        target = e['forecast_deficit_kw']
        gaps = [max(0.0, target - kw) for kw in intervals]
        delivery = {
            'covered_minutes': 15 * sum(target > 0 and gap <= 1e-9 for gap in gaps),
            'shifted_kwh': sum(r.get('household_kw',r['delivered_kw']) for r in records) * 0.25,
            'latest_shortfall_kw': gaps[-1] if gaps else None,
            'largest_shortfall_kw': max(gaps, default=None),
        }
        delivery['interval_kw'] = intervals
    return delivery

def state(con,e):
    power=relief(con,e)
    hs=households(con,e['feeder_id'])
    delivery=event_delivery(con,e)
    if e.get('profile_model'):
        rows=con.execute('''SELECT d.home_id,d.kwh,h.cap_kwh,h.backed_kw FROM dispatch d
                            JOIN home h ON h.id=d.home_id WHERE d.event_id=?''',(e['id'],)).fetchall()
        debt=0.0
        for row in rows:
            spec=event_battery_spec(e,{'id':row['home_id'],'cap_kwh':row['cap_kwh'],'backed_kw':row['backed_kw']})
            if spec is None:
                raise HTTPException(409,'Saved battery profile is incomplete')
            debt+=row['kwh']/spec['discharge_efficiency']
    else:
        debt = con.execute('SELECT COALESCE(SUM(kwh), 0) FROM dispatch WHERE event_id=?',
                           (e['id'],)).fetchone()[0] / DISCHARGE_EFFICIENCY
    phase_estimate = None
    if e.get('network_snapshot_json'):
        from api.network import event_phase_estimate
        phase_estimate = event_phase_estimate(confirmed(con,e), json.loads(e['network_snapshot_json']))
    dispatches=con.execute('SELECT status,acked_at,confirmed_at,release_reason FROM dispatch WHERE event_id=?',(e['id'],)).fetchall()
    command_summary={'commanded':len(dispatches), 'acknowledged':sum(row['acked_at'] is not None for row in dispatches),
                     'ever_reported_open':sum(row['confirmed_at'] is not None for row in dispatches),
                     'currently_reported_open':sum(row['status']=='relay_confirmed_open' for row in dispatches),
                     'no_ack':sum(row['release_reason']=='NO_ACK' for row in dispatches),
                     'measured_reduction_kw':None}
    phase_transformer=(json.loads(e['network_snapshot_json']).get('transformer_id') if e.get('network_snapshot_json') else None)
    target_transformer=phase_transformer if e.get('target_phase') else None
    return {'phase_transformer_id':phase_transformer, 'target_transformer_id':target_transformer, 'command_summary':command_summary, 'recovery_unavailable':bool(con.execute("SELECT 1 FROM audit WHERE event_id=? AND type='recovery_unavailable'",(e['id'],)).fetchone()), 'max_active_kw':e.get('max_active_kw'), 'max_wave_kw':e.get('max_wave_kw'), 'profile_model':bool(e.get('profile_model')), 'equipment_guard':bool(e.get('equipment_guard')), 'target_phase':e.get('target_phase'), 'target_relief_kw':target_relief(con,e), 'phase_estimate':phase_estimate, 'solar_scenario':e.get('solar_scenario'),'applied_recovery':json.loads(e['recovery_json']) if e['recovery_json'] else None,'battery_debt_kwh':debt,'delivery':delivery,'label':'[SIM]','event_id':f"E-{e['id']:03d}",'status':e['status'],'relief_kw':power,'deficit_kw':e['forecast_deficit_kw'],'active_homes':len(confirmed(con,e)),'unbacked_neighbours_protected':sum(not h['enrolled'] for h in hs) if not e.get('target_phase') and e['forecast_deficit_kw']>0 and power>=e['forecast_deficit_kw']*.98 else 0,'wave':e['wave'],'step_index':e['step_index'],'series':[json.loads(r[0]) for r in con.execute('SELECT payload FROM snapshot WHERE event_id=? ORDER BY id',(e['id'],))],'rebound':json.loads(e['rebound_json']) if e['rebound_json'] else None}

def release(con,e,d,reason,status='relay_confirmed_closed'):
    home=dict(con.execute('SELECT * FROM home WHERE id=?',(d['home_id'],)).fetchone())
    g=gateway(home)
    if status=='unreachable': g.fail()
    else: g.command(False)
    con.execute("UPDATE dispatch SET status='released',release_reason=?,released_at=? WHERE id=?",(reason,iso(e['clock']),d['id']))
    # The local normally-closed fail-safe is confirmed even when its network is lost.
    con.execute('UPDATE device SET relay_state=? WHERE home_id=?',(g.relay_state,home['id']))
    con.execute('UPDATE dispatch SET status=? WHERE id=?',(status,d['id']))
    append_receipt(con,d,home)
    audit(con,e,'release',{'home_id':public_id(home['id']),'reason':reason,'relay_state':g.relay_state})

def approve(con,e):
    if e['status'] in ('approved','running'): return state(con,e)
    if e['status']!='proposed': raise HTTPException(409,'Event must be proposed before approval')
    if con.execute("SELECT 1 FROM event WHERE feeder_id=? AND status IN ('approved','running') AND id!=?",(e['feeder_id'],e['id'])).fetchone(): raise HTTPException(409,'Feeder already has an active event')
    p=proposal(con,e)
    if p['recommended_action']=='refuse_unsafe': raise HTTPException(409,{'code':'REFUSE_UNSAFE','proposal':p})
    transition(con,e,'approved')
    recruit(con,e,p['target_kw'],1)
    snapshot(con,e)
    return state(con,e)

def active_data_issue(home, clock, event=None):
    """Check the active simulated reading before heartbeat refresh or arithmetic."""
    if home.get('medical') != 0:
        return 'MEDICAL_PROTECTED'
    if home.get('critical_backup'):
        return 'CRITICAL_BACKUP'
    if home.get('enrolled') != 1:
        return 'CONSENT_WITHDRAWN'
    if home.get('skipped') != 0:
        return 'REVOKED_MID_EVENT'
    if home.get('online') != 1:
        return 'GATEWAY_LOSS'
    event=event or {}
    load=home.get('backed_kw')
    if not isinstance(load,(int,float)) or not math.isfinite(load) or load <= 0:
        return 'BATTERY_DATA_INVALID'
    if not event.get('profile_model'):
        capacity=home.get('cap_kwh')
        if not isinstance(capacity,(int,float)) or not math.isfinite(capacity) or capacity <= 0:
            return 'BATTERY_DATA_INVALID'
    timestamp=home.get('last_telemetry_ts')
    if not isinstance(timestamp,(int,float)) or not math.isfinite(timestamp):
        return 'TELEMETRY_UNKNOWN'
    age=clock-timestamp
    if age < 0:
        return 'TELEMETRY_FUTURE'
    if age > 120:
        return 'STALE_TELEMETRY'
    soc=home.get('soc_est')
    if not isinstance(soc,(int,float)) or not math.isfinite(soc) or not 0 <= soc <= 1:
        return 'BATTERY_DATA_INVALID'
    return None


def release_invalid_active(con,e):
    for dispatch in confirmed(con,e):
        home=dict(con.execute('SELECT * FROM home WHERE id=?',(dispatch['home_id'],)).fetchone())
        reason=active_data_issue(home,e['clock'],e)
        if reason:
            release(con,e,dispatch,reason,'unreachable' if reason=='GATEWAY_LOSS' else 'relay_confirmed_closed')


def release_above_event_cap(con,e):
    """Enforce the assumed cap at simulation action boundaries."""
    if e.get('max_active_kw') is None:
        return
    total=0.0
    for dispatch in sorted(confirmed(con,e), key=lambda item:item['id']):
        load=dispatch['backed_kw']
        if not isinstance(load,(int,float)) or not math.isfinite(load) or load <= 0:
            release(con,e,dispatch,'BATTERY_DATA_INVALID')
        elif total+load > e['max_active_kw']+1e-9:
            release(con,e,dispatch,'EVENT_CAP_EXCEEDED')
        else:
            total+=load


def step(con,e):
    if e['status'] not in ('approved','running'): raise HTTPException(409,'Only active events may step')
    release_invalid_active(con,e)
    release_above_event_cap(con,e)
    old=e['clock']; e['clock']+=900; e['step_index']+=1
    con.execute('UPDATE event SET clock=?,step_index=? WHERE id=?',(e['clock'],e['step_index'],e['id']))
    # Healthy gateways send periodic telemetry; deliberately stale devices stay stale.
    con.execute('UPDATE home SET last_telemetry_ts=? WHERE feeder_id=? AND online=1 AND last_telemetry_ts BETWEEN ? AND ?',(e['clock'],e['feeder_id'],old-120,old))
    for d in confirmed(con,e):
        h=dict(con.execute('SELECT * FROM home WHERE id=?',(d['home_id'],)).fetchone())
        energy=h['backed_kw']*.25
        spec=event_battery_spec(e,h)
        if spec is None:
            release(con,e,d,'BATTERY_DETAILS_UNKNOWN'); continue
        drop=energy/spec['discharge_efficiency']/spec['capacity_kwh']
        if h['soc_est']-.07-drop<=event_reserve(e,h['id']):
            release(con,e,d,'SOC_RESERVE_FLOOR'); continue
        if not h['online'] or e['clock']-h['last_telemetry_ts']>120:
            release(con,e,d,'STALE_TELEMETRY' if h['online'] else 'GATEWAY_LOSS', 'relay_confirmed_closed' if h['online'] else 'unreachable'); continue
        con.execute('UPDATE home SET soc_est=soc_est-?,soc_true=soc_true-? WHERE id=?',(drop,drop,h['id']))
        con.execute('UPDATE dispatch SET kwh=kwh+?,minutes=minutes+15 WHERE id=?',(energy,d['id']))
    audit(con, e, 'delivery_interval', {'delivered_kw': target_relief(con, e), 'household_kw': relief(con, e)})
    if e['step_index']>=REQUEST_MINUTES // 15: return finish(con,e,'closed')
    deficit=e['forecast_deficit_kw']
    if target_relief(con,e)<deficit*.98 and e['wave']<3:
        recruit(con,e,(deficit-target_relief(con,e))*1.1,e['wave']+1)
    snapshot(con,e)
    return state(con,e)

def finish(con,e,status):
    if e['status']==status: return state(con,e)
    if status not in LEGAL.get(e['status'],set()): raise HTTPException(409,'Illegal completion transition')
    release_invalid_active(con,e)
    release_above_event_cap(con,e)
    active=confirmed(con,e)
    schedule=[[] for _ in range(4)]
    for i,d in enumerate(active):
        home=dict(con.execute('SELECT * FROM home WHERE id=?',(d['home_id'],)).fetchone())
        group=i%4 if status!='aborted' else 0
        spec=event_battery_spec(e,home)
        if spec is None:
            group=0
            extra_drop=0
        else:
            extra_drop=home['backed_kw']*.25*group/spec['discharge_efficiency']/spec['capacity_kwh']
        if home['soc_est']-.07-extra_drop<=event_reserve(e,home['id']): group=0
        schedule[group].append(d)
    for i in range(4):
        for d in schedule[i]:
            fresh=dict(con.execute('SELECT * FROM dispatch WHERE id=?',(d['id'],)).fetchone())
            c_reason='EMERGENCY_ABORT' if status=='aborted' else 'EVENT_COMPLETE'
            release(con,e,fresh,c_reason)
        snapshot(con,e)
        audit(con,e,'reconnection_wave',{'wave':i+1, 'minute':i*15})
        if status=='aborted': break
        if i<3:
            for d in confirmed(con,e):
                h=dict(con.execute('SELECT * FROM home WHERE id=?',(d['home_id'],)).fetchone())
                spec=event_battery_spec(e,h)
                if spec is None:
                    release(con,e,d,'BATTERY_DETAILS_UNKNOWN'); continue
                energy=h['backed_kw']*.25; drop=energy/spec['discharge_efficiency']/spec['capacity_kwh']
                con.execute('UPDATE home SET soc_est=soc_est-?,soc_true=soc_true-? WHERE id=?',(drop,drop,h['id']))
                con.execute('UPDATE dispatch SET kwh=kwh+?,minutes=minutes+15 WHERE id=?',(energy,d['id']))
            e['clock']+=900
            con.execute('UPDATE event SET clock=? WHERE id=?',(e['clock'],e['id']))
            con.execute('UPDATE home SET last_telemetry_ts=? WHERE feeder_id=? AND online=1 AND last_telemetry_ts BETWEEN ? AND ?',(e['clock'],e['feeder_id'],e['clock']-1020,e['clock']-900))
    participants=con.execute('''SELECT h.backed_kw,h.cap_kwh FROM dispatch d JOIN home h ON h.id=d.home_id
        WHERE d.event_id=? AND d.kwh>0''',(e['id'],)).fetchall()
    invalid_load=any(not isinstance(row['backed_kw'],(int,float)) or not math.isfinite(row['backed_kw']) or row['backed_kw'] <= 0 for row in participants)
    invalid_capacity=not e.get('profile_model') and any(not isinstance(row['cap_kwh'],(int,float)) or not math.isfinite(row['cap_kwh']) or row['cap_kwh'] <= 0 for row in participants)
    if invalid_load or invalid_capacity:
        audit(con,e,'recovery_unavailable',{'reason':'INVALID_BACKED_LOAD' if invalid_load else 'INVALID_BATTERY_CAPACITY'})
        con.execute('UPDATE event SET rebound_json=NULL,end=? WHERE id=?',(iso(e['clock']),e['id']))
        e['rebound_json']=None
        transition(con,e,status)
        return state(con,e)
    deadlines = (json.loads(e['deadline_snapshot_json']) if e.get('deadline_snapshot_json') is not None else None)
    if e.get('target_phase'):
        from rebound import compare_phase_charging
        from api.network import valid_mapping
        network=json.loads(e.get('network_snapshot_json') or '{}')
        inputs=network.get('phase_inputs',{})
        participants=con.execute('''SELECT d.home_id,d.kwh,h.backed_kw FROM dispatch d
            JOIN home h ON h.id=d.home_id WHERE d.event_id=? AND d.kwh>0 ORDER BY h.id''',(e['id'],)).fetchall()
        mappings=network.get('mappings',{})
        if (all(p in inputs for p in ('A','B','C')) and
            all(valid_mapping(mappings.get(str(h['home_id']),{})) for h in participants)):
            homes=[dict(h)|{'shares':mappings[str(h['home_id'])]} for h in participants]
            if e.get('profile_model'):
                for h in homes:
                    spec=event_battery_spec(e,{'id':h['home_id']})
                    if spec is None: raise HTTPException(409,'Saved battery profile is incomplete')
                    h.update(spec)
            curve=compare_phase_charging(homes,inputs,deadlines)
            if e.get('profile_model'): curve['profile_model']=True
            con.execute('UPDATE event SET rebound_json=? WHERE id=?',(json.dumps(curve),e['id']))
            e['rebound_json']=json.dumps(curve)
        con.execute('UPDATE event SET end=? WHERE id=?',(iso(e['clock']),e['id']))
        transition(con,e,status)
        return state(con,e)
    feeder = con.execute('SELECT base_kw FROM feeder WHERE id=?', (e['feeder_id'],)).fetchone()
    limit = max(0.0, feeder['base_kw'] - e['forecast_deficit_kw'])
    # Synthetic recovery demand starts at the limit and falls to 90% over an hour.
    baseline = [limit * (1 - 0.025 * min(slot, 4)) for slot in range(16)]
    homes = con.execute("""SELECT h.id,d.kwh,h.backed_kw FROM dispatch d JOIN home h
                          ON d.home_id=h.id WHERE d.event_id=? AND d.kwh>0 ORDER BY h.id""",
                        (e['id'],)).fetchall()
    homes=[dict(row) for row in homes]
    if e.get('profile_model'):
        for home in homes:
            spec=event_battery_spec(e,home)
            if spec is None: raise HTTPException(409,'Saved battery profile is incomplete')
            home.update(spec)
    curve = compare_charging(homes, baseline, limit,deadlines)
    if e.get('profile_model'): curve['profile_model']=True
    if e.get('solar_scenario'):
        # All intervals align with quarter-hours. Only the assumed grid signal changes
        # between cases, so their dispatch and charger schedules remain comparable.
        curve['solar_scenario'] = e['solar_scenario']
        for point in curve['curve']:
            local_minutes = ((e['clock'] / 60) + 330 + point['minute']) % 1440
            point['sunny_window'] = 12 * 60 <= local_minutes < 14 * 60
            point['inside_window'] = point['sunny_window'] and e['solar_scenario'] == 'sunny'
        for key, metrics in curve['policies'].items():
            inside = sum((p[key] - p['baseline_kw']) * .25 for p in curve['curve'] if p['sunny_window'])
            metrics['sunny_inside_kwh'] = min(metrics['grid_kwh'], max(0.0, inside))
    con.execute('UPDATE event SET rebound_json=?,end=? WHERE id=?',(json.dumps(curve),iso(e['clock']),e['id'])); e['rebound_json']=json.dumps(curve)
    transition(con,e,status)
    return state(con,e)

def safety_case(con,e):
    p=json.loads(e['proposal_json']) if e['proposal_json'] else proposal(con,e,False)
    ds=[dict(r) for r in con.execute('SELECT d.*,h.soc_est,h.turns FROM dispatch d JOIN home h ON h.id=d.home_id WHERE event_id=?',(e['id'],))]
    receipts=[dict(row) for row in con.execute('''SELECT r.* FROM receipt r JOIN dispatch d
        ON d.id=r.dispatch_id WHERE d.event_id=? ORDER BY r.id''',(e['id'],))]
    settled={r['dispatch_id']:r for r in receipts}
    for d in ds:
        if d['id'] in settled:
            d['soc_est']=settled[d['id']]['soc_after']; d['turns']=settled[d['id']]['turns_after']
        elif e['status'] in ('closed','aborted'):
            d['soc_est']=d['soc_before']
    logs=[dict(r) for r in con.execute('SELECT type,payload,ts FROM audit WHERE event_id=? ORDER BY id',(e['id'],))]
    return {'label':'[SIM]','seed':e['seed'],'feeder_id':e['feeder_id'],'forecast_deficit_kw':e['forecast_deficit_kw'],'confirmed_relief_kw':relief(con,e),'recommended_action':p['recommended_action'],'exclusions_by_reason':p['exclusions'],'min_soc_margin':min((d['soc_est']-.07-event_reserve(e,d['home_id']) for d in ds if d['confirmed_at'] and isinstance(d['soc_est'],(int,float)) and math.isfinite(d['soc_est']) and 0 <= d['soc_est'] <= 1),default=None),'unknown_charge_readings':sum(d['confirmed_at'] is not None and (not isinstance(d['soc_est'],(int,float)) or not math.isfinite(d['soc_est']) or not 0 <= d['soc_est'] <= 1) for d in ds),'max_turns_after':max((d['turns'] for d in ds),default=0),'faults_injected':[json.loads(r['payload']) for r in logs if r['type']=='fault'],'failsafe_releases':sum(d['release_reason'] in ('GATEWAY_LOSS','SOC_RESERVE_FLOOR','REVOKED_MID_EVENT','STALE_TELEMETRY','TELEMETRY_UNKNOWN','TELEMETRY_FUTURE','BATTERY_DATA_INVALID','EVENT_CAP_EXCEEDED','MEDICAL_PROTECTED','CONSENT_WITHDRAWN') for d in ds),'rebound_comparison':json.loads(e['rebound_json']) if e['rebound_json'] else None,'receipt_chain_head_hash':receipts[-1]['receipt_hash'] if receipts else '0'*64,'audit':logs,'replay':{'seed':e['seed'],'dispatches':[{'home_id':public_id(d['home_id']),'wave':d['wave'],'status':d['status'],'kwh':d['kwh']} for d in ds],'series':state(con,e)['series']}}

def recover(con, event, policy, start_slot, slots):
    if event['status'] not in ('closed','aborted'):
        raise HTTPException(409,'Finish the event before recharging.')
    newer = con.execute('SELECT 1 FROM event WHERE feeder_id=? AND id>? LIMIT 1',
                        (event['feeder_id'], event['id'])).fetchone()
    if newer:
        raise HTTPException(409,'A later feeder event has already started.')
    projection = json.loads(event['rebound_json'] or '{}')
    if policy not in projection.get('policies', {}):
        raise HTTPException(409,'This event has no matching charging projection.')
    prior = json.loads(event['recovery_json'] or '{}')
    if prior.get('slots', 0) != start_slot or prior.get('policy', policy) != policy:
        raise HTTPException(409,'Recovery has changed. Refresh the event before continuing.')
    if start_slot + slots > len(projection['curve']):
        raise HTTPException(409,'The recovery window ends at four hours.')
    homes = con.execute("""SELECT h.id,h.cap_kwh,h.soc_est,h.backed_kw,d.kwh,d.soc_before
        FROM dispatch d JOIN home h ON h.id=d.home_id WHERE d.event_id=? AND d.kwh>0 ORDER BY h.id""",
        (event['id'],)).fetchall()
    if any(not isinstance(h['soc_est'],(int,float)) or not math.isfinite(h['soc_est']) or not 0 <= h['soc_est'] <= 1 for h in homes):
        raise HTTPException(409,'Cannot apply recovery while a participating home has unknown or invalid battery charge')
    if event.get('target_phase') and projection.get('kind') != 'phase':
        raise HTTPException(409,'This older phase event has no saved phase recharge inputs')
    mappings=json.loads(event.get('network_snapshot_json') or '{}').get('mappings',{})
    if event.get('target_phase'):
        from api.network import valid_mapping
        if not all(valid_mapping(mappings.get(str(h['id']),{})) for h in homes):
            raise HTTPException(409,'Phase mapping unavailable for a participating home')
    specs=[]
    for h in homes:
        spec=event_battery_spec(event,dict(h))
        if spec is None:
            raise HTTPException(409,'Cannot apply recovery: a participating battery capacity, backed load or saved profile is invalid')
        specs.append(spec)
    debts = ([row['remaining_kwh'] for row in prior['homes']] if prior else
             [h['kwh'] / spec['discharge_efficiency'] for h,spec in zip(homes,specs)])
    initial = debts.copy()
    caps = [min(h['backed_kw'],spec['max_charge_kw']) for h,spec in zip(homes,specs)]
    efficiencies=[spec['charge_efficiency'] for spec in specs]
    grid = prior.get('grid_kwh', 0.0)
    inside = prior.get('inside_window_kwh', 0.0)
    deadlines = (json.loads(event['deadline_snapshot_json'])
                 if event.get('deadline_snapshot_json') is not None else None)
    deadline_checks=dict(prior.get('deadline_checks',{}))
    for slot in range(start_slot, start_slot + slots):
        point = projection['curve'][slot]
        if event.get('target_phase'):
            from rebound import phase_charge_interval
            shares=[mappings[str(h['id'])] for h in homes]
            draws=phase_charge_interval(debts,caps,shares,policy,slot,
                                        point['baseline_phases_kw'],point['limits_kw'],efficiencies)
            drawn=sum(draws.values()) * .25
        else:
            drawn = charge_interval(debts,caps,policy,slot,point['baseline_kw'],point['limit_kw'],efficiencies) * .25
        grid += drawn
        if deadlines is not None:
            for home,debt in zip(homes,debts):
                hid=str(home['id'])
                if deadlines.get(hid)==(slot+1)*15:
                    deadline_checks[public_id(home['id'])]={'met':debt<=1e-9,'remaining_kwh':debt}
        if point.get('inside_window'):
            inside += drawn
    rows = []
    for home, spec, before, after in zip(homes,specs,initial,debts):
        gain = (before - after) / spec['capacity_kwh']
        con.execute('UPDATE home SET soc_est=min(1,soc_est+?),soc_true=min(1,soc_true+?) WHERE id=?',
                    (gain,gain,home['id']))
        soc = min(1.0,home['soc_est']+gain)
        # Estimate runtime using the same event reserve in both cases.
        minutes_per_soc = spec['capacity_kwh'] * spec['discharge_efficiency'] * 60 / home['backed_kw']
        reserve = event_reserve(event,home['id'])
        ordinary = max(0,home['soc_before']-reserve) * minutes_per_soc
        available = max(0,soc-reserve) * minutes_per_soc
        hid=str(home['id'])
        deadline=deadlines.get(hid) if deadlines is not None else None
        check=deadline_checks.get(public_id(home['id']))
        deadline_fields=({'deadline_minutes':deadline,
                          'deadline_status':('unknown' if deadline is None else
                                             'met' if check and check['met'] else
                                             'missed' if check else 'pending'),
                          'deadline_remaining_kwh':check['remaining_kwh'] if check else None}
                         if deadlines is not None else {})
        rows.append({'home':public_id(home['id']), 'load_kw':home['backed_kw'], 'remaining_kwh':after,
                     'ordinary_minutes':ordinary,'brownin_minutes':available,'soc_est':soc,
                     **({'reserve_fraction':reserve} if event.get('equipment_guard') else {}),
                     **deadline_fields})
    result = {'slots':start_slot+slots,'policy':policy,'grid_kwh':grid,'remaining_kwh':sum(debts),'homes':rows}
    if deadlines is not None:
        result['deadline_checks']=deadline_checks
    if projection.get('solar_scenario'):
        result.update(inside_window_kwh=inside, outside_window_kwh=grid-inside)
    clock = event['clock'] + slots * 900
    con.execute('UPDATE event SET clock=?,recovery_json=? WHERE id=?',(clock,json.dumps(result),event['id']))
    con.execute('UPDATE home SET last_telemetry_ts=? WHERE feeder_id=? AND online=1 AND last_telemetry_ts BETWEEN ? AND ?',
                (clock,event['feeder_id'],event['clock']-120,event['clock']))
    return result

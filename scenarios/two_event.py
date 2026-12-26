"""Matched synthetic two-event experiment; no physical grid or device control."""
import numpy as np
from twin import P, homes
from rebound import charge_interval, phase_charge_interval
from policy import gini

VERSION='two-event-v8'

def experiment(seed=42, enrollment=.5, solar_drop_kw=5, capacity_factor=1.0, reach=1.0, phase_target=None, unknown_phase_fraction=0, unknown_battery_fraction=0, mid_event_loss_fraction=0, recovery_slots=4, outage_model=False):
    if not isinstance(recovery_slots,int) or isinstance(recovery_slots,bool) or not 0<=recovery_slots<=8:
        raise ValueError('Recovery must be between zero and eight 15-minute intervals')
    p=P(seed=seed,enrol=enrollment); rng=np.random.default_rng(seed); sample=homes(rng,p)
    soc0=np.clip(rng.normal(.8,.08,p.n_homes),.35,1).tolist()
    loads=(sample['base']*sample['phi']).tolist(); caps=(sample['cap']*capacity_factor).tolist()
    reachable=(rng.random(p.n_homes)<reach).tolist()
    enrolled=sample['enr'].tolist(); medical=sample['med'].tolist()
    phase_labels=rng.choice(['A','B','C'],size=p.n_homes,p=[.2,.4,.4]).tolist()
    known=(rng.random(p.n_homes)>=unknown_phase_fraction).tolist()
    battery_known=(rng.random(p.n_homes)>=unknown_battery_fraction).tolist()
    fails_mid_event=(rng.random(p.n_homes)<mid_event_loss_fraction).tolist()
    shares=[{label:1.0} if known[i] else {} for i,label in enumerate(phase_labels)]
    shortage=([10.0,10.0+solar_drop_kw] if phase_target else [30.0,30.0+solar_drop_kw])
    # For a phase trip use true synthetic assignments, even when the controller
    # lacks a mapping. All sampled households are assumed to own backup.
    exposed = [i for i, label in enumerate(phase_labels) if phase_target is None or label == phase_target]
    outage_demand_kwh = sum(sample['base'][i] for i in exposed) * p.step_h
    baseline=[150.+5.*min(slot,3) for slot in range(recovery_slots)]; limit=170.
    phase_baseline=[{'A':58.+min(slot,3),'B':45.+min(slot,3),'C':40.+min(slot,3)} for slot in range(recovery_slots)]
    phase_limits={'A':60.,'B':60.,'C':60.}
    rows=[]
    for policy in ('baseline','naive','brownin'):
        soc=soc0.copy(); turns=[0]*p.n_homes; debt=[0.]*p.n_homes; results=[]; timeline=[]; grid=0.; peak=None; deadline_missed=None; released=0
        for event_no,target in enumerate(shortage):
            candidates=[i for i in range(p.n_homes) if enrolled[i] and not medical[i] and reachable[i] and (event_no == 0 or not fails_mid_event[i]) and (not phase_target or shares[i].get(phase_target,0)>0)]
            if policy=='brownin':
                candidates=[i for i in candidates if battery_known[i] and soc[i]-.07-loads[i]/(.85*caps[i])>.3 and turns[i]<p.turn_cap]
                candidates.sort(key=lambda i:(turns[i],i))
            elif policy=='naive':
                candidates=[i for i in candidates if soc[i]>0]
                candidates.sort(key=lambda i:(-caps[i],i))
            else: candidates=[]
            selected=[]; offered=0.
            for i in candidates:
                if offered>=target: break
                selected.append(i);offered+=loads[i]*(shares[i].get(phase_target,0) if phase_target else 1.)
            unmet=0.; served=0.; violations=set(); interval_power=[]
            unserved = 0.0
            outage_minutes = 0
            for interval in range(4):
                power=0.
                active=[i for i in selected if not (event_no==0 and interval>=2 and fails_mid_event[i])]
                if event_no==0 and interval==2: released=len(selected)-len(active)
                for i in active:
                    available=max(0., (soc[i] - (p.cutoff if outage_model else 0.0))*caps[i])
                    battery=min(loads[i]*.25/.85,available)
                    soc[i]-=battery/caps[i];debt[i]+=battery;power+=battery*.85/.25*(shares[i].get(phase_target,0) if phase_target else 1.)
                    if soc[i]<.3-1e-9: violations.add(i)
                # Trip the affected scope for this interval if dispatch falls
                # short. Backup operation during a trip is not feeder relief.
                tripped = outage_model and power + 1e-9 < target
                interval_unserved = None
                if outage_model:
                    interval_unserved = 0.0
                    if tripped:
                        outage_minutes += 15
                        active_homes = set(active)
                        backup_kwh = power * p.step_h
                        for i in exposed:
                            if i in active_homes:
                                continue
                            available = max(0.0, (soc[i] - p.cutoff) * caps[i])
                            used = min(loads[i] * p.step_h / p.eta_inv, available)
                            soc[i] -= used / caps[i]
                            debt[i] += used
                            backup_kwh += used * p.eta_inv
                        interval_unserved = max(0.0, outage_demand_kwh - backup_kwh)
                        unserved += interval_unserved
                interval_power.append(power)
                served+=power*.25;unmet+=max(0.,target-power)*.25
                timeline.append({'stage':'first_shortage' if event_no==0 else 'second_shortage',
                    'minute_end':(0 if event_no==0 else 60+15*recovery_slots)+15*(interval+1),
                    'request_kw':target,'delivered_kw':power,'gap_kw':max(0.,target-power),
                    'charging_kw':None,'network_kw':None,'debt_kwh':sum(debt),
                    'household_unserved_kwh':interval_unserved})
            for i in selected: turns[i]+=1
            results.append({'request_kw':target,'selected_homes':len(selected),'offered_kw':offered,
                'delivered_kwh':served,'min_interval_kw':min(interval_power),'shortfall_minutes':15*sum(power+1e-9<target for power in interval_power),'unmet_reduction_kwh':unmet,'reserve_violations':len(violations),
                'min_soc':min(soc),'household_unserved_kwh':unserved if outage_model else None,
                'outage_minutes':outage_minutes if outage_model else None})
            if event_no==0:
                before=debt.copy()
                for slot,base in enumerate(baseline):
                    if phase_target:
                        draws=({'A':0.,'B':0.,'C':0.} if policy=='baseline' and not outage_model else
                            phase_charge_interval(debt,loads,shares,'immediate' if policy!='brownin' else 'feeder_aware',slot,phase_baseline[slot],phase_limits))
                        draw=sum(draws.values())
                        phase_loads={key:phase_baseline[slot][key]+draws[key] for key in phase_limits}
                        if policy!='baseline' or outage_model: peak=max(peak or 0,max(phase_loads.values()))
                        network_kw=None
                    else:
                        draw=0. if policy=='baseline' and not outage_model else charge_interval(debt,loads,'immediate' if policy!='brownin' else 'feeder_aware',slot,base,limit)
                        network_kw=base+draw; phase_loads=None
                        if policy!='baseline' or outage_model: peak=max(peak or 0,network_kw)
                    grid+=draw*.25
                    if slot==3: deadline_missed=sum(debt[i]>1e-9 for i in selected)
                    timeline.append({'stage':'recharge','minute_end':60+15*(slot+1),
                        'request_kw':None,'delivered_kw':None,'gap_kw':None,
                        'charging_kw':draw,'network_kw':network_kw,'phase_loads_kw':phase_loads,'debt_kwh':sum(debt)})
                # If the second shortage starts before the one-hour deadline,
                # no recharge occurs during it. First-event debt outstanding at
                # its start therefore remains outstanding at the deadline.
                if recovery_slots<4: deadline_missed=sum(debt[i]>1e-9 for i in selected)
                for i in range(p.n_homes): soc[i]=min(1.,soc[i]+(before[i]-debt[i])/caps[i])
        pool=[turns[i] for i in range(p.n_homes) if enrolled[i] and not medical[i]]
        rows.append({'policy':policy,'events':results,'recharge_grid_kwh':grid,'recharge_peak_kw':peak,
                     'one_hour_deadline_misses':deadline_missed,'mid_event_releases':released,'turn_gini':gini(pool) if pool else 0.0,
                     'max_turns':max(turns,default=0),'debt_after_second_kwh':sum(debt),'timeline':timeline})
    return {'label':'[SIM]','model_version':VERSION,'seed':seed,'enrollment':enrollment,
            'solar_drop_kw':solar_drop_kw,'capacity_factor':capacity_factor,'reach':reach,'phase_target':phase_target,
            'unknown_phase_homes':sum(not value for value in known) if phase_target else None,
            'unknown_battery_homes':sum(not value for value in battery_known),
            'mid_event_loss_fraction':mid_event_loss_fraction,'recovery_slots':recovery_slots,'outage_model':outage_model,
            'phase_baseline_kw':phase_baseline if phase_target else None,'phase_limits_kw':phase_limits if phase_target else None,
            'recovery_baseline_kw':baseline if not phase_target else None,'feeder_limit_kw':limit if not phase_target else None,'policies':rows}


def scenario_matrix():
    scenarios={'reference':{},'low_participation':{'enrollment':.25},
               'aged_capacity':{'capacity_factor':.55},'communication_loss':{'reach':.6},
               'higher_supply_gap':{'solar_drop_kw':15},
               'unbalanced_phase':{'phase_target':'A'},
               'unknown_phase':{'phase_target':'A','unknown_phase_fraction':.3},
               'unknown_battery':{'unknown_battery_fraction':.3},
               'mid_event_gateway_loss':{'mid_event_loss_fraction':.3},
               'early_second_shortage':{'recovery_slots':2},
               'outage_with_ordinary_backup':{'outage_model':True},
               'outage_low_participation':{'outage_model':True,'enrollment':.25,'recovery_slots':2}}
    seeds=(42,1042,2042,3042,4042)
    runs=[]; summaries=[]
    for name,params in scenarios.items():
        experiments=[experiment(seed=seed,**params) for seed in seeds]
        runs.extend({'scenario':name,**result} for result in experiments)
        for policy in ('baseline','naive','brownin'):
            rows=[next(r for r in result['policies'] if r['policy']==policy) for result in experiments]
            relief=[r['events'][1]['min_interval_kw'] for r in rows]
            summaries.append({'scenario':name,'policy':policy,'runs':len(rows),
                'median_second_min_kw':float(np.median(relief)),
                'p10_second_min_kw':float(np.percentile(relief,10,method='linear')),
                'worst_second_min_kw':min(relief),
                'mean_first_gap_kwh':float(np.mean([r['events'][0]['unmet_reduction_kwh'] for r in rows])),
                'mean_mid_event_releases':float(np.mean([r['mid_event_releases'] for r in rows])),
                'mean_second_unserved_kwh':float(np.mean([r['events'][1]['household_unserved_kwh'] for r in rows])) if params.get('outage_model') else None,
                'min_second_unserved_kwh':min(r['events'][1]['household_unserved_kwh'] for r in rows) if params.get('outage_model') else None,
                'max_second_unserved_kwh':max(r['events'][1]['household_unserved_kwh'] for r in rows) if params.get('outage_model') else None,
                'mean_second_gap_kwh':float(np.mean([r['events'][1]['unmet_reduction_kwh'] for r in rows])),
                'mean_reserve_violations':float(np.mean([r['events'][1]['reserve_violations'] for r in rows])),
                'mean_debt_kwh':float(np.mean([r['debt_after_second_kwh'] for r in rows])),
                'mean_shortfall_minutes':float(np.mean([r['events'][1]['shortfall_minutes'] for r in rows])),
                'mean_deadline_misses':float(np.mean([r['one_hour_deadline_misses'] for r in rows])),
                'mean_turn_gini':float(np.mean([r['turn_gini'] for r in rows])),
                'failed_to_cover':sum(r['events'][1]['unmet_reduction_kwh']>1e-9 for r in rows)})
    return {'label':'[SIM]','model_version':VERSION,'seeds':list(seeds),'scenario_parameters':scenarios,
            'runs':runs,'summaries':summaries,
            'definitions':{'lower_tail':'10th percentile with linear interpolation across five seeded runs of minimum 15-minute relief in the second event; not a field firm-capacity guarantee.',
              'unmet':'Reduction gap integrated over one hour, not household unserved energy.',
              'outages':'Optional: insufficient dispatch trips the affected feeder or phase for that interval. All homes have ordinary backup for backed loads down to the inverter cutoff. Baseline and naive recharge immediately; BrownIn constrains recharge. Actual trips and equipment behaviour are unverified.',
              'timeline':'Fifteen-minute interval end times: one-hour first shortage, zero to two hours of recharge, then a one-hour second shortage. Debt is battery energy to restore at interval end; network load is available for feeder scenarios during recharge only.',
              'deadline':'All first-event participants are assumed to request full restoration within one hour; missed if first-event debt remains at that time. If the second shortage begins earlier, no charging occurs during it and first-event debt outstanding at its start is still outstanding at the deadline.',
              'gateway_loss':'A seeded subset of gateways fails after 30 minutes of the first event; selected homes release immediately in the model, receive no replacements and remain unreachable for the second event. Recharge is an idealized separate process, not controlled through the failed gateway.',
              'unknown_battery':'Reserve-aware selection excludes unknown battery data; naive selection ignores this information flag. Synthetic battery physics remain known to the simulator.',
              'limits':'Synthetic two-event model; phase scenarios assume one phase per home and matching charger phase; no actual solar generation, field measurements or live hardware.'}}


def verify_export(bundle):
    """Recompute the fixed, versioned matrix; downloaded data is not authenticated."""
    from verification import source_fingerprint
    if not isinstance(bundle, dict) or bundle.get('model_version') != VERSION:
        raise ValueError('Unsupported matrix version')
    if bundle.get('source_fingerprint') != source_fingerprint():
        return {'matched': False, 'source_matches': False, 'reason': 'Source fingerprint differs.'}
    actual = scenario_matrix()
    matched = all(bundle.get(key) == value for key, value in actual.items())
    return {'matched': matched, 'source_matches': True,
            'reason': 'Matrix reproduced.' if matched else 'Recomputed matrix differs.'}


def main():
    import argparse, json
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Recompute the fixed synthetic two-event matrix.')
    parser.add_argument('file', type=Path)
    args = parser.parse_args()
    try:
        result = verify_export(json.loads(args.file.read_text(encoding='utf-8')))
    except (ValueError, TypeError, OSError, KeyError) as exc:
        print(json.dumps({'matched': False, 'reason': str(exc)})); return 1
    print(json.dumps(result, indent=2)); return 0 if result['matched'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

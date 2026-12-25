"""Matched synthetic two-event experiment; no physical grid or device control."""
import numpy as np
from twin import P, homes
from rebound import charge_interval

VERSION='two-event-v2'

def experiment(seed=42, enrollment=.5, solar_drop_kw=5, capacity_factor=1.0, reach=1.0):
    p=P(seed=seed,enrol=enrollment); rng=np.random.default_rng(seed); sample=homes(rng,p)
    soc0=np.clip(rng.normal(.8,.08,p.n_homes),.35,1).tolist()
    loads=(sample['base']*sample['phi']).tolist(); caps=(sample['cap']*capacity_factor).tolist()
    reachable=(rng.random(p.n_homes)<reach).tolist()
    enrolled=sample['enr'].tolist(); medical=sample['med'].tolist()
    shortage=[30.0,30.0+solar_drop_kw]; baseline=[150.,155.,160.,165.]; limit=170.
    rows=[]
    for policy in ('baseline','naive','brownin'):
        soc=soc0.copy(); turns=[0]*p.n_homes; debt=[0.]*p.n_homes; results=[]; grid=0.; peak=None
        for event_no,target in enumerate(shortage):
            candidates=[i for i in range(p.n_homes) if enrolled[i] and not medical[i] and reachable[i]]
            if policy=='brownin':
                candidates=[i for i in candidates if soc[i]-.07-loads[i]/(.85*caps[i])>.3 and turns[i]<p.turn_cap]
                candidates.sort(key=lambda i:(turns[i],i))
            elif policy=='naive':
                candidates=[i for i in candidates if soc[i]>0]
                candidates.sort(key=lambda i:(-caps[i],i))
            else: candidates=[]
            selected=[]; offered=0.
            for i in candidates:
                if offered>=target: break
                selected.append(i);offered+=loads[i]
            unmet=0.; served=0.; violations=set(); interval_power=[]
            for _ in range(4):
                power=0.
                for i in selected:
                    available=max(0.,soc[i]*caps[i])
                    battery=min(loads[i]*.25/.85,available)
                    soc[i]-=battery/caps[i];debt[i]+=battery;power+=battery*.85/.25
                    if soc[i]<.3-1e-9: violations.add(i)
                interval_power.append(power)
                served+=power*.25;unmet+=max(0.,target-power)*.25
            for i in selected: turns[i]+=1
            results.append({'request_kw':target,'selected_homes':len(selected),'offered_kw':offered,
                'delivered_kwh':served,'min_interval_kw':min(interval_power),'unmet_reduction_kwh':unmet,'reserve_violations':len(violations),
                'min_soc':min(soc)})
            if event_no==0:
                if policy!='baseline':
                    before=debt.copy()
                    for slot,base in enumerate(baseline):
                        draw=charge_interval(debt,loads,'immediate' if policy=='naive' else 'feeder_aware',slot,base,limit)
                        grid+=draw*.25;peak=max(peak or 0,base+draw)
                    for i in range(p.n_homes): soc[i]=min(1.,soc[i]+(before[i]-debt[i])/caps[i])
        rows.append({'policy':policy,'events':results,'recharge_grid_kwh':grid,'recharge_peak_kw':peak,
                     'debt_after_second_kwh':sum(debt)})
    return {'label':'[SIM]','model_version':VERSION,'seed':seed,'enrollment':enrollment,
            'solar_drop_kw':solar_drop_kw,'capacity_factor':capacity_factor,'reach':reach,'recovery_baseline_kw':baseline,'feeder_limit_kw':limit,'policies':rows}


def scenario_matrix():
    scenarios={'reference':{},'low_participation':{'enrollment':.25},
               'aged_capacity':{'capacity_factor':.55},'communication_loss':{'reach':.6},
               'higher_supply_gap':{'solar_drop_kw':15}}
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
                'mean_second_gap_kwh':float(np.mean([r['events'][1]['unmet_reduction_kwh'] for r in rows])),
                'mean_reserve_violations':float(np.mean([r['events'][1]['reserve_violations'] for r in rows])),
                'mean_debt_kwh':float(np.mean([r['debt_after_second_kwh'] for r in rows])),
                'failed_to_cover':sum(r['events'][1]['unmet_reduction_kwh']>1e-9 for r in rows)})
    return {'label':'[SIM]','model_version':VERSION,'seeds':list(seeds),'scenario_parameters':scenarios,
            'runs':runs,'summaries':summaries,
            'definitions':{'lower_tail':'10th percentile with linear interpolation across five seeded runs of minimum 15-minute relief in the second event; not a field firm-capacity guarantee.',
              'unmet':'Reduction gap integrated over one hour, not household unserved energy.',
              'limits':'Synthetic two-event model; no phase, actual solar generation, household outage backup, field measurements or live hardware.'}}

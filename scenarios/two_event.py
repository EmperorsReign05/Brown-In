"""Matched synthetic two-event experiment; no physical grid or device control."""
import numpy as np
from twin import P, homes
from rebound import charge_interval

VERSION='two-event-v1'

def experiment(seed=42, enrollment=.5, solar_drop_kw=5):
    p=P(seed=seed,enrol=enrollment); rng=np.random.default_rng(seed); sample=homes(rng,p)
    soc0=np.clip(rng.normal(.8,.08,p.n_homes),.35,1).tolist()
    loads=(sample['base']*sample['phi']).tolist(); caps=sample['cap'].tolist()
    enrolled=sample['enr'].tolist(); medical=sample['med'].tolist()
    shortage=[30.0,30.0+solar_drop_kw]; baseline=[150.,155.,160.,165.]; limit=170.
    rows=[]
    for policy in ('baseline','naive','brownin'):
        soc=soc0.copy(); turns=[0]*p.n_homes; debt=[0.]*p.n_homes; results=[]; grid=0.; peak=None
        for event_no,target in enumerate(shortage):
            candidates=[i for i in range(p.n_homes) if enrolled[i] and not medical[i]]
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
            unmet=0.; served=0.; violations=set()
            for _ in range(4):
                power=0.
                for i in selected:
                    available=max(0.,soc[i]*caps[i])
                    battery=min(loads[i]*.25/.85,available)
                    soc[i]-=battery/caps[i];debt[i]+=battery;power+=battery*.85/.25
                    if soc[i]<.3-1e-9: violations.add(i)
                served+=power*.25;unmet+=max(0.,target-power)*.25
            for i in selected: turns[i]+=1
            results.append({'request_kw':target,'selected_homes':len(selected),'offered_kw':offered,
                'delivered_kwh':served,'unmet_reduction_kwh':unmet,'reserve_violations':len(violations),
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
            'solar_drop_kw':solar_drop_kw,'recovery_baseline_kw':baseline,'feeder_limit_kw':limit,'policies':rows}

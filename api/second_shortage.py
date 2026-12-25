"""Read-only paired recovery and second-shortage what-if [SIM]."""
from rebound import charge_interval, phase_charge_interval


def compare(homes, curve, limit_kw, target_kw, slots, phase=None):
    rows=[]
    for policy in ('immediate','feeder_aware'):
        debts=[h['debt'] for h in homes]; initial=debts.copy()
        caps=[h['charge_cap'] for h in homes]; etas=[h['charge_efficiency'] for h in homes]
        peak=0.0; phase_peaks={p:0.0 for p in ('A','B','C')}; grid=0.0; over=0
        deadlines={'met':0,'missed':0,'pending':0,'unknown':0}
        for home in homes:
            if home.get('deadline') is None: deadlines['unknown']+=1
            elif home['deadline']>slots*15: deadlines['pending']+=1
        for slot in range(slots):
            if phase:
                base=curve[slot]['baseline_phases_kw']; limits=curve[slot]['limits_kw']
                draws=phase_charge_interval(debts,caps,[h['shares'] for h in homes],policy,slot,base,limits,etas)
                grid+=sum(draws.values())*.25
                for p in phase_peaks: phase_peaks[p]=max(phase_peaks[p],base[p]+draws[p])
                if any(base[p]+draws[p]>limits[p]+1e-9 for p in phase_peaks): over+=15
            else:
                base=curve[slot]['baseline_kw']
                draw=charge_interval(debts,caps,policy,slot,base,limit_kw,etas)
                grid+=draw*.25; peak=max(peak,base+draw)
                if base+draw>limit_kw+1e-9: over+=15
            for home,debt in zip(homes,debts):
                if home.get('deadline')==(slot+1)*15:
                    deadlines['met' if debt<=1e-9 else 'missed']+=1
        eligible=[]
        for home,before,after in zip(homes,initial,debts):
            soc=min(1.0,home['soc_after']+(before-after)/home['capacity'])
            needed=home['backed_kw']*.25/(home['discharge_efficiency']*home['capacity'])
            if soc-.07-needed>home['reserve']:
                eligible.append(home['backed_kw']*(home['shares'].get(phase,0) if phase else 1.0))
        available=sum(eligible); gap=max(0.0,target_kw-available)
        rows.append({'policy':policy,'grid_kwh':grid,'recharge_peak_kw':peak if slots and not phase else None,
                     'phase_peaks_kw':phase_peaks if slots and phase else None,
                     'above_limit_minutes':over,'debt_kwh':sum(debts),'deadlines':deadlines,
                     'eligible_homes':len(eligible),'eligible_kw':available,
                     'second_shortfall_kw':gap,'second_gap_kwh':gap*.25})
    return {'label':'[SIM]','slots':slots,'target_kw':target_kw,'target_phase':phase,'policies':rows}


def verify_export(bundle):
    """Recompute a bounded, anonymous comparison; this does not authenticate inputs."""
    import math
    from verification import source_fingerprint
    if not isinstance(bundle,dict) or bundle.get('model_version') != 'second-shortage-v2':
        raise ValueError('Unsupported comparison version')
    inputs=bundle.get('inputs')
    if not isinstance(inputs,dict): raise ValueError('Missing comparison inputs')
    homes=inputs.get('homes'); curve=inputs.get('curve'); phase=inputs.get('phase')
    slots=inputs.get('slots'); target=inputs.get('target_kw'); limit=inputs.get('limit_kw')
    def finite(v, low=0, high=1e9):
        return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and low<=v<=high
    if not isinstance(homes,list) or len(homes)>500 or not isinstance(curve,list) or len(curve)!=16:
        raise ValueError('Invalid participant or interval count')
    if phase not in (None,'A','B','C') or not isinstance(slots,int) or isinstance(slots,bool) or not 0<=slots<=16 or not finite(target):
        raise ValueError('Invalid scenario')
    if phase is None and not finite(limit): raise ValueError('Invalid feeder limit')
    from api.network import valid_mapping
    for h in homes:
        if not isinstance(h,dict) or not all(finite(h.get(k)) for k in ('soc_after','capacity','backed_kw','debt','charge_cap','charge_efficiency','discharge_efficiency','reserve')):
            raise ValueError('Invalid participant inputs')
        if not (0<=h['soc_after']<=1 and h['capacity']>0 and h['backed_kw']>0 and h['charge_cap']>0 and 0<h['charge_efficiency']<=1 and 0<h['discharge_efficiency']<=1 and 0<=h['reserve']<=1):
            raise ValueError('Invalid participant bounds')
        if h.get('deadline') not in (None,15,30,60,120,180,240): raise ValueError('Invalid deadline')
        if phase and (not isinstance(h.get('shares'),dict) or not valid_mapping(h['shares'])): raise ValueError('Invalid phase shares')
    for point in curve:
        if not isinstance(point,dict): raise ValueError('Invalid recovery curve')
        if phase:
            for key in ('baseline_phases_kw','limits_kw'):
                values=point.get(key)
                if not isinstance(values,dict) or set(values)!={'A','B','C'} or not all(finite(v) for v in values.values()): raise ValueError('Invalid phase inputs')
        elif not finite(point.get('baseline_kw')): raise ValueError('Invalid feeder baseline')
    if bundle.get('source_fingerprint')!=source_fingerprint():
        return {'matched':False,'source_matches':False,'reason':'Source fingerprint differs.'}
    result=compare(homes,curve,limit,target,slots,phase)
    expected={key:bundle.get(key) for key in ('label','slots','target_kw','target_phase','policies')}
    return {'matched':result==expected,'source_matches':True,
            'reason':'Comparison reproduced.' if result==expected else 'Recomputed results differ.'}


def main():
    import argparse,json
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Recompute an anonymous second-shortage projection [SIM].')
    parser.add_argument('file',type=Path); args=parser.parse_args()
    try: result=verify_export(json.loads(args.file.read_text(encoding='utf-8')))
    except (ValueError,TypeError,OSError,KeyError) as exc:
        print(json.dumps({'matched':False,'reason':str(exc)})); return 1
    print(json.dumps(result,indent=2)); return 0 if result['matched'] else 1


if __name__=='__main__': raise SystemExit(main())

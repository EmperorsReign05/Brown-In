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

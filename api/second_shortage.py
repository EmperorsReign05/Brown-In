"""Read-only paired recovery and second-shortage what-if for one feeder event."""
from rebound import charge_interval


def compare(homes, curve, limit_kw, target_kw, slots):
    rows=[]
    for policy in ('immediate','feeder_aware'):
        debts=[h['debt'] for h in homes]
        initial=debts.copy()
        caps=[h['charge_cap'] for h in homes]
        etas=[h['charge_efficiency'] for h in homes]
        peak=0.0; grid=0.0; over=0
        for slot in range(slots):
            base=curve[slot]['baseline_kw']
            draw=charge_interval(debts,caps,policy,slot,base,limit_kw,etas)
            grid+=draw*.25; peak=max(peak,base+draw)
            if base+draw>limit_kw+1e-9: over+=15
        eligible=[]
        for home,before,after in zip(homes,initial,debts):
            soc=min(1.0,home['soc_after']+(before-after)/home['capacity'])
            needed=home['backed_kw']*.25/(home['discharge_efficiency']*home['capacity'])
            if soc-.07-needed>home['reserve']:
                eligible.append(home['backed_kw'])
        available=sum(eligible); delivered=min(target_kw,available)
        gap=max(0.0,target_kw-delivered)
        rows.append({'policy':policy,'grid_kwh':grid,'recharge_peak_kw':peak if slots else None,
                     'above_limit_minutes':over,'debt_kwh':sum(debts),
                     'eligible_homes':len(eligible),'eligible_kw':available,
                     'second_shortfall_kw':gap,'second_gap_kwh':gap*.25})
    return {'label':'[SIM]','slots':slots,'target_kw':target_kw,'policies':rows}

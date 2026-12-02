import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from twin import P
from policy import POLICIES, run, summ

SCENARIOS = {
    '1 Normal evening (no deficit)':        dict(deficit_frac=(0.0, 0.0)),
    '2 Moderate deficit':                   dict(deficit_frac=(0.10, 0.20)),
    '3 Severe deficit':                     dict(deficit_frac=(0.35, 0.50)),
    '4 Low battery availability':           dict(soc0_mean=0.60, soc0_sd=0.15),
    '5 Poor communication (60% reach)':     dict(reach=0.60),
    '6 High opt-out (40% skip)':            dict(skip_p=0.40),
    '7 Forecast error (sd 25%, bias -15%)': dict(fc_sigma=0.25, fc_bias=-0.15),
}



def multi_day_stress(seed=42):
    """Three cloudy evenings; carry actual remaining SOC, with zero recharge [SIM]."""
    import numpy as np
    from dataclasses import asdict
    from twin import homes
    from envelope import eligible
    p=P(seed=seed,base_kw_mean=.4,base_kw_sd=0,cap_choices=(1.2,),cap_probs=(1.0,),health=(1.0,1.0),backed_frac=(.6,.6))
    H=homes(np.random.default_rng(seed),p)
    soc=np.full(p.n_homes,.92)
    pool=H['enr'] & ~H['med']
    deficit=float((H['base']*H['phi'])[pool].sum()*.95)
    turns=np.zeros(p.n_homes,int); days=[]
    for day in range(1,4):
        selected=[]
        for i in np.where(pool)[0]:
            h={'enrolled':True,'medical':False,'cap_kwh':float(H['cap'][i])}
            ok,_=eligible(h,float(soc[i]),int(turns[i]),asdict(p),float(H['base'][i]*H['phi'][i]),1)
            if ok: selected.append(i)
        power=float((H['base']*H['phi'])[selected].sum())
        action='dispatch' if power>=deficit else 'refuse_unsafe'
        if action=='dispatch':
            soc[selected]-=(H['base']*H['phi'])[selected]/p.eta_inv/H['cap'][selected]
            turns[selected]+=1
        days.append({'day':day,'recommended_action':action,'safely_eligible_kw':power,'deficit_kw':deficit,'min_soc':float(soc[pool].min()),'household_blackouts':int((soc[pool]<=p.cutoff).sum())})
    return {'label':'[SIM]','seed':seed,'scenario':'Multi-Day SOC Stress','recharge_kwh':0,'days':days}


if __name__ == '__main__':
    res = {'label':'[SIM]', 'multi_day_stress':multi_day_stress(), 'main': {}, 'scen': {}}
    for e in (0.3, 0.5, 0.7):
        pe = P(enrol=e)
        res['main'][str(e)] = {pol: summ(run(pol, pe)) for pol in POLICIES}
    for name, kw in SCENARIOS.items():
        ps = P(enrol=0.5, trials=60, **kw)
        res['scen'][name] = {pol: summ(run(pol, ps)) for pol in ('baseline', 'naive', 'brownin')}
    json.dump(res, open('scenarios/results.json', 'w'), indent=1)
    print('[SIM] done')

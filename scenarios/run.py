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

if __name__ == '__main__':
    res = {'main': {}, 'scen': {}}
    for e in (0.3, 0.5, 0.7):
        pe = P(enrol=e)
        res['main'][str(e)] = {pol: summ(run(pol, pe)) for pol in POLICIES}
    for name, kw in SCENARIOS.items():
        ps = P(enrol=0.5, trials=60, **kw)
        res['scen'][name] = {pol: summ(run(pol, ps)) for pol in ('baseline', 'naive', 'brownin')}
    json.dump(res, open('scenarios/results.json', 'w'), indent=1)
    print('done')

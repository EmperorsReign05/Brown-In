import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from twin import P
from policy import run, summ

if __name__ == '__main__':
    base = P(enrol=0.5, trials=60)
    out = {'label':'[SIM]'}
    for name, kw in {'reach 0.75': dict(reach=0.75), 'skip 20%': dict(skip_p=0.20),
                     'floor 40%': dict(floor=0.40), 'soc est sd 12%': dict(soc_est_sigma=0.12),
                     'turn cap 4': dict(turn_cap=4), 'p_event 20%': dict(p_event=0.20),
                     'forecast sd 25%': dict(fc_sigma=0.25)}.items():
        ps = P(**{**base.__dict__, **kw})
        b = summ(run('baseline', ps)); bn = summ(run('brownin', ps))
        out[name] = {'baseline': b['outage_h'], 'brownin': bn['outage_h']}
    json.dump(out, open('scenarios/sensitivity.json', 'w'), indent=1)
    print('[SIM] done')

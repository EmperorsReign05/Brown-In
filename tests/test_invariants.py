import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import numpy as np
from dataclasses import replace
from twin import P, homes, event
from policy import run, summ, run_event, POLICIES

def test_reproducibility():
    p = replace(P(), trials=20)
    a = summ(run('brownin', p)); b = summ(run('brownin', p))
    assert a == b

def test_no_deficit():
    p = replace(P(), trials=20, deficit_frac=(0.0, 0.0))
    z = summ(run('brownin', p))
    assert z['cmds'] == 0 and z['outage_h'] == 0 and z['shifted'] == 0

def test_turn_cap():
    p = replace(P(), turn_cap=2, enrol=0.7, trials=20)
    r = run('brownin', p)
    assert r['max_turns'].max() <= 2 + 1e-9

def test_energy_conservation():
    p = replace(P(), trials=20)
    for pol in ('naive', 'brownin'):
        r = summ(run(pol, p))
        assert r['shifted'] <= r['thru'] * p.eta_inv + 1e-6

def test_brownin_beats_baseline():
    p = replace(P(), enrol=0.7, trials=20)
    base = summ(run('baseline', p)); bn = summ(run('brownin', p))
    assert bn['outage_h'] <= base['outage_h'] + 1e-9

def test_medical_never_dispatched():
    rng = np.random.default_rng(5)
    p = P()
    H = homes(rng, p); ev = event(rng, p, H); turns = np.zeros(p.n_homes)
    for pol in ('naive', 'brownin_open', 'brownin_nofair', 'brownin'):
        o = run_event(pol, ev, H, p, turns)
        sel = o['served_active']
        assert not (sel & (ev['skip'] | H['med'])).any()
        assert not (sel & ~H['enr']).any()

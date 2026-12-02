"""
BrownIn v2: audited feeder simulation (SYNTHETIC DATA, fixed seeds, paired comparisons).

What changed versus brownin_simulation.py (the deck's v1):
  * 15-minute control steps with real energy accounting (kW vs kWh, inverter efficiency).
  * State of charge (SOC) is uncertain: the controller sees an ESTIMATE, the battery has a TRUE SOC.
  * Protected battery reserve (floor), inverter hard cut-off, unsafe-cut-off and reserve-violation counters.
  * Opt-outs, medical-equipment exclusion, communication failures, forecast error + bias, meter latency.
  * Five policies on identical (paired) random inputs:
        baseline        whole-feeder trip whenever there is a deficit
        naive           open loop, picks the biggest batteries first, ignores SOC/turn history
        brownin_open    fairness + SOC-aware eligibility, but NO feedback (ablation)
        brownin_nofair  closed loop + SOC-aware, but greedy by energy (ablation, shows fairness cost)
        brownin         closed loop + SOC-aware + fewest-turns fairness + turn cap
  * Fairness (Gini of turns), battery throughput, ENS, ledger-style 'delivered' energy that only counts
    steps in which the feeder was actually kept up.
Everything here is a model. Nothing in it is a field measurement.
"""
from dataclasses import dataclass, replace
import numpy as np, json, sys

@dataclass(frozen=True)
class P:
    n_homes: int = 500
    enrol: float = 0.5
    days: int = 30
    p_event: float = 0.35               # share of evenings with a supply deficit (ASSUMPTION)
    dur_h: tuple = (1.0, 3.0)
    deficit_frac: tuple = (0.10, 0.35)  # deficit as share of feeder load (ASSUMPTION)
    base_kw_mean: float = 0.40          # evening grid draw per home (ASSUMPTION)
    base_kw_sd: float = 0.15
    backed_frac: tuple = (0.35, 0.60)   # share of a home's load that sits behind the inverter
    cap_choices: tuple = (1.2, 1.8, 2.4)  # nameplate kWh: 100/150/200 Ah at 12 V
    cap_probs: tuple = (0.3, 0.5, 0.2)
    health: tuple = (0.65, 1.0)         # ageing: usable fraction of nameplate
    soc0_mean: float = 0.92
    soc0_sd: float = 0.12
    floor: float = 0.30                 # protected reserve (policy)
    cutoff: float = 0.20                # inverter low-battery shutdown (hardware)
    eta_inv: float = 0.85               # inverter + battery discharge efficiency
    soc_est_sigma: float = 0.07         # SOC estimator error (1 sd, fraction of capacity)
    soc_k: float = 1.0                  # eligibility uses a k-sigma lower bound
    reach: float = 0.90                 # probability a command is received and executed
    skip_p: float = 0.05                # opt-out / skip rate per event
    medical_frac: float = 0.03          # homes flagged never-dispatch
    fc_sigma: float = 0.12              # forecast error (relative sd)
    fc_bias: float = 0.0                # forecast bias (negative = under-forecast)
    margin: float = 1.10                # first-wave over-dispatch
    tol: float = 0.02                   # relief tolerance
    max_waves: int = 3
    step_h: float = 0.25
    turn_cap: int = 8                   # max turns per home per month (fairness / wear envelope)
    trials: int = 100
    seed: int = 11

def homes(rng, p):
    n = p.n_homes
    enr = np.zeros(n, bool); enr[rng.permutation(n)[:int(round(p.enrol * n))]] = True
    return dict(base=np.clip(rng.normal(p.base_kw_mean, p.base_kw_sd, n), 0.10, None),
                phi=rng.uniform(*p.backed_frac, n),
                cap=rng.choice(p.cap_choices, n, p=p.cap_probs) * rng.uniform(*p.health, n),
                enr=enr, med=rng.random(n) < p.medical_frac)

def event(rng, p, H):
    n = p.n_homes
    d = rng.uniform(*p.dur_h); ns = max(4, int(round(d / p.step_h)))
    shape = 1.0 + 0.08 * np.sin(np.linspace(0, np.pi, ns))
    load = H['base'][None, :] * shape[:, None] * np.clip(1 + rng.normal(0, 0.08, (ns, n)), 0.5, None)
    f = rng.uniform(*p.deficit_frac)
    eps = np.zeros(ns); e = 0.0
    for t in range(ns):
        e = 0.7 * e + rng.normal(0, 0.04); eps[t] = e
    return dict(ns=ns, load=load, D=f * load[0].sum() * (1 + eps), D_true=f * load[0].sum(),
                soc0=np.clip(rng.normal(p.soc0_mean, p.soc0_sd, n), 0.35, 1.0),
                soc_err=rng.normal(0, p.soc_est_sigma, n), skip=rng.random(n) < p.skip_p,
                reach_u=rng.random(n), fc=rng.normal(0, p.fc_sigma), tie=rng.random(n))

def run_event(pol, ev, H, p, turns):
    n, ns, dt = p.n_homes, ev['ns'], p.step_h
    phi, cap, enr, med = H['phi'], H['cap'], H['enr'], H['med']
    soc, socest = ev['soc0'].copy(), np.clip(ev['soc0'] + ev['soc_err'], 0, 1)
    smart = pol in ('brownin', 'brownin_open', 'brownin_nofair')
    closed = pol in ('brownin', 'brownin_nofair')
    fair = pol in ('brownin', 'brownin_open')
    p_hat = phi * H['base']
    D_hat = ev['D_true'] * (1 + p.fc_bias + ev['fc'])
    elig = enr & ~med & ~ev['skip']
    if smart:
        lb = np.clip(socest - p.soc_k * p.soc_est_sigma - p.floor, 0, None) * cap
        elig &= (turns < p.turn_cap) & (lb >= p_hat * ns * dt / p.eta_inv)
    active = np.zeros(n, bool); commanded = np.zeros(n, bool)
    out = dict(trip_steps=0, ens=0.0, shifted=0.0, thru=0.0, blackouts=0, viol=0, waves=0, cmds=0, noresp=0,
               served_active=np.zeros(n, bool), relief_sum=0.0)
    viol_set = np.zeros(n, bool)

    def recruit(target):
        cand = np.where(elig & ~commanded)[0]
        if pol == 'baseline' or len(cand) == 0 or target <= 0: return
        key = (turns[cand] + 0.5 * ev['tie'][cand]) if fair else -cap[cand]
        cand = cand[np.argsort(key)]
        k = int(np.searchsorted(np.cumsum(p_hat[cand]), target)) + 1
        sel = cand[:k]; commanded[sel] = True
        ok = sel[ev['reach_u'][sel] < p.reach]; active[ok] = True
        out['cmds'] += len(sel); out['noresp'] += len(sel) - len(ok); out['waves'] += 1

    if pol != 'baseline' and D_hat > 0: recruit(p.margin * D_hat)
    Dprev = None
    for t in range(ns):
        l = ev['load'][t]
        if smart:                                    # release homes whose ESTIMATED SOC reached the floor
            active &= ~(socest <= p.floor)
        if closed and t > 0 and out['waves'] < p.max_waves + 1:
            Rp = (phi * l)[active].sum(); resid = Dprev - Rp
            if resid > p.tol * Dprev: recruit(1.05 * resid)
        R = (phi * l)[active].sum()
        trip = (pol == 'baseline') or (R < ev['D'][t] * (1 - p.tol))
        if trip:
            out['trip_steps'] += 1
            live = enr & (soc > p.cutoff)
            e_ac = phi * l * dt
            out['ens'] += l[~enr].sum() * dt + ((1 - phi) * l)[enr].sum() * dt + (phi * l)[enr & ~live].sum() * dt
            drain = np.where(live, e_ac / p.eta_inv, 0.0)
            soc -= drain / cap; socest -= drain / cap; out['thru'] += drain.sum()
        else:
            e_ac = phi * l * dt
            drain = np.where(active, e_ac / p.eta_inv, 0.0)
            soc -= drain / cap; socest -= drain / cap
            out['shifted'] += e_ac[active].sum(); out['thru'] += drain.sum(); out['relief_sum'] += R
            out['served_active'] |= active
            viol_set |= active & (soc < p.floor)
            dead = active & (soc <= p.cutoff)        # inverter shut down while relay open = household blackout
            out['blackouts'] += int(dead.sum()); active &= ~dead
        Dprev = ev['D'][t]
    out['viol'] = int(viol_set.sum())
    return out

def gini(x):
    x = np.sort(np.asarray(x, float))
    if x.sum() == 0: return 0.0
    n = len(x); return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum()))

def month(pol, p, seed):
    rng = np.random.default_rng(seed)
    H = homes(rng, p); evs = [event(rng, p, H) for _ in range(p.days) if rng.random() < p.p_event]
    turns = np.zeros(p.n_homes)
    A = dict(outage_h=0.0, deficit_h=0.0, ens=0.0, shifted=0.0, thru=0.0, blackouts=0, viol=0, waves=0,
             events=len(evs), avoided=0, cmds=0, noresp=0, relief=0.0, steps_ok=0)
    for ev in evs:
        o = run_event(pol, ev, H, p, turns)
        A['outage_h'] += o['trip_steps'] * p.step_h; A['deficit_h'] += ev['ns'] * p.step_h
        for k in ('ens', 'shifted', 'thru', 'blackouts', 'viol', 'waves', 'cmds', 'noresp'): A[k] += o[k]
        A['avoided'] += int(o['trip_steps'] == 0); A['relief'] += o['relief_sum']
        A['steps_ok'] += ev['ns'] - o['trip_steps']
        turns[o['served_active']] += 1
    pool = H['enr'] & ~H['med']
    A['gini'] = gini(turns[pool]) if pool.any() else 0.0
    A['max_turns'] = float(turns.max()); A['pool'] = int(pool.sum())
    A['cycles'] = A['thru'] / max(1e-9, H['cap'][H['enr']].sum() / max(1, H['enr'].sum())) / max(1, H['enr'].sum())
    return A

def run(pol, p, trials=None):
    rs = [month(pol, p, p.seed + 1000 * i) for i in range(trials or p.trials)]
    g = lambda k: np.array([r[k] for r in rs], float)
    return {k: g(k) for k in rs[0]}

def summ(a):
    return {k: float(v.mean()) for k, v in a.items()}

POLICIES = ('baseline', 'naive', 'brownin_open', 'brownin_nofair', 'brownin')

SCENARIOS = {
    '1 Normal evening (no deficit)':        dict(deficit_frac=(0.0, 0.0)),
    '2 Moderate deficit':                   dict(deficit_frac=(0.10, 0.20)),
    '3 Severe deficit':                     dict(deficit_frac=(0.35, 0.50)),
    '4 Low battery availability':           dict(soc0_mean=0.60, soc0_sd=0.15),
    '5 Poor communication (60% reach)':     dict(reach=0.60),
    '6 High opt-out (40% skip)':            dict(skip_p=0.40),
    '7 Forecast error (sd 25%, bias -15%)': dict(fc_sigma=0.25, fc_bias=-0.15),
    'Reference (base assumptions)':         dict(),
}

def selfcheck():
    """Invariants that must always hold. Raises AssertionError on failure."""
    p = replace(P(), trials=20)
    # reproducibility
    a, b = summ(run('brownin', p)), summ(run('brownin', p))
    assert a == b, 'not reproducible'
    # no deficit => no dispatch, no outage, no ledger energy
    z = summ(run('brownin', replace(p, deficit_frac=(0.0, 0.0))))
    assert z['cmds'] == 0 and z['outage_h'] == 0 and z['shifted'] == 0, 'dispatched without deficit'
    # opted-out and medical homes are never commanded; instrument by re-running one month by hand
    rng = np.random.default_rng(5); H = homes(rng, p); ev = event(rng, p, H); turns = np.zeros(p.n_homes)
    import types
    # eligibility mask replica: commands only go to enr & ~med & ~skip
    for pol in ('naive', 'brownin_open', 'brownin_nofair', 'brownin'):
        o = run_event(pol, ev, H, p, turns)
        sel = o['served_active']
        assert not (sel & (ev['skip'] | H['med'])).any(), f'{pol}: opt-out or medical home dispatched'
        assert not (sel & ~H['enr']).any(), f'{pol}: non-enrolled home dispatched'
    # energy conservation for the ledger: shifted AC energy <= battery throughput * efficiency
    for pol in ('naive', 'brownin'):
        r = summ(run(pol, p)); assert r['shifted'] <= r['thru'] * p.eta_inv + 1e-6, 'ledger exceeds physical energy'
    # turn cap respected
    r = run('brownin', replace(p, turn_cap=2, enrol=0.7)); assert r['max_turns'].max() <= 2 + 1e-9, 'turn cap violated'
    # baseline never beats brownin on outage hours on paired inputs when flexibility is plentiful
    base = summ(run('baseline', replace(p, enrol=0.7))); bn = summ(run('brownin', replace(p, enrol=0.7)))
    assert bn['outage_h'] <= base['outage_h'] + 1e-9, 'brownin worse than baseline'
    return 'all invariants hold'

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'selfcheck':
        print('[SIM]',selfcheck()); sys.exit()
    res = {'label':'[SIM]', 'main': {}, 'scen': {}, 'robust': {}}
    for e in (0.3, 0.5, 0.7):
        pe = replace(P(), enrol=e)
        res['main'][str(e)] = {pol: summ(run(pol, pe)) for pol in POLICIES}
    for name, kw in SCENARIOS.items():
        ps = replace(P(), enrol=0.5, trials=60, **kw)
        res['scen'][name] = {pol: summ(run(pol, ps)) for pol in ('baseline', 'naive', 'brownin')}
    for name, kw in {'reach 0.75': dict(reach=0.75), 'skip 20%': dict(skip_p=0.20), 'floor 40%': dict(floor=0.40),
                     'soc est sd 12%': dict(soc_est_sigma=0.12), 'turn cap 4': dict(turn_cap=4),
                     'p_event 20%': dict(p_event=0.20), 'forecast sd 25%': dict(fc_sigma=0.25)}.items():
        ps = replace(P(), enrol=0.5, trials=60, **kw)
        res['robust'][name] = {pol: summ(run(pol, ps)) for pol in ('baseline', 'brownin')}
    json.dump(res, open('v2_results.json', 'w'), indent=1)
    print('[SIM] done')

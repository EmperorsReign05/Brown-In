import numpy as np
from twin import P, homes, event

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
        if smart:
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
            dead = active & (soc <= p.cutoff)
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


def select_live(households, target_kw, now, duration_h=1.0):
    """Same reserve/turn constraints as the twin, ordered by monthly participation."""
    from envelope import eligible
    from dataclasses import asdict
    checks = asdict(P(seed=42))
    candidates=[]; reasons={}
    for home in households:
        ok, reason=eligible(home,home['soc_est'],home['turns'],checks,home['backed_kw'],duration_h,now=now)
        if ok:
            candidates.append(home)
        else:
            reasons[home['id']]=reason
    selected=[]; power=0.0
    for home in sorted(candidates,key=lambda h:(h['turns'],h['id'])):
        if power < target_kw:
            selected.append(home); power+=home['backed_kw']
        else:
            reasons[home['id']]='NOT_NEEDED'
    return selected,candidates,reasons,power

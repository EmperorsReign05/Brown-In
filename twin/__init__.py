from dataclasses import dataclass, replace
import numpy as np, json, sys

@dataclass(frozen=True)
class P:
    n_homes: int = 500
    enrol: float = 0.5
    days: int = 30
    p_event: float = 0.35
    dur_h: tuple = (1.0, 3.0)
    deficit_frac: tuple = (0.10, 0.35)
    base_kw_mean: float = 0.40
    base_kw_sd: float = 0.15
    backed_frac: tuple = (0.35, 0.60)
    cap_choices: tuple = (1.2, 1.8, 2.4)
    cap_probs: tuple = (0.3, 0.5, 0.2)
    health: tuple = (0.65, 1.0)
    soc0_mean: float = 0.92
    soc0_sd: float = 0.12
    floor: float = 0.30
    cutoff: float = 0.20
    eta_inv: float = 0.85
    soc_est_sigma: float = 0.07
    soc_k: float = 1.0
    reach: float = 0.90
    skip_p: float = 0.05
    medical_frac: float = 0.03
    fc_sigma: float = 0.12
    fc_bias: float = 0.0
    margin: float = 1.10
    tol: float = 0.02
    max_waves: int = 3
    step_h: float = 0.25
    turn_cap: int = 8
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

"""Reproduce matched three-episode reliability chains with state carried forward."""

import argparse
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from scenarios.continuous_recovery import improve_current_slot, pull_into_measured_headroom
from scenarios.portfolio import (
    EPS, ETA, HOMES, INV, STEP, backup, default_charge, earliest_recovery, fallback_kw, phase_totals, run_window,
)
from scenarios.portfolio_inputs import DT_LIMITS, FEEDER_LIMIT, PHASE_LIMITS, SECOND_OUTAGE, SLOTS, windows
HERE = Path(__file__).resolve().parent
LOCK = HERE / 'continuous-baseline.json'
RELEASE = HERE / 'portfolio-evidence.json'
POLICIES = {'ordinary': 'ordinary', 'staggered': 'staggered',
            'brownin_reference': 'charge_only', 'brownin_candidate': 'charge_only',
            'duration_guard': 'charge_only'}
METRICS = ('fallback_kwh', 'household_unserved_kwh', 'missed_deadlines',
           'deadline_debt_kwh', 'controlled_reserve_breaches', 'overload_minutes',
           'homes_below_reserve_before_second')


def digest(path):
    return sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def experiment_fingerprint():
    paths = (HERE.parent / 'rebound.py', HERE / 'portfolio_inputs.py', HERE / 'portfolio.py',
             HERE / 'continuous_recovery.py', Path(__file__))
    return sha256(''.join(digest(path) for path in paths).encode('ascii')).hexdigest()


def load_baseline():
    baseline = json.loads(LOCK.read_text(encoding='utf-8'))
    if digest(RELEASE) != baseline['release_evidence_sha256']:
        raise ValueError('The frozen release evidence has changed')
    for name, value in (('portfolio_source_sha256', HERE / 'portfolio_inputs.py'),
                        ('cohort_and_windows_sha256', HERE / 'continuous-fixtures.json')):
        if digest(value) != baseline[name]:
            raise ValueError(f'Frozen baseline input has changed: {value.name}')
    return baseline


def upgraded_cohort(baseline):
    rates = HOMES.charger_kw.copy()
    for upgrade in baseline['upgrades']:
        i = upgrade['home'] - 1
        if abs(rates[i] - upgrade['existing_kw']) > EPS:
            raise ValueError('The frozen charger cohort has changed')
        rates[i] = upgrade['modeled_minimum_kw']
    return replace(HOMES, charger_kw=rates)


def chain_fixture(homes, chain_id, seed, settings):
    mode = settings['modes'][chain_id % len(settings['modes'])]
    count = settings['episodes_per_chain']
    base = windows(homes, count, seed)
    if mode == 'low-control':
        compatible = homes.compatible & (np.arange(len(homes.phase)) % 3 == 0)
        homes = replace(homes, compatible=compatible)
    episodes = []
    for index, window in enumerate(base):
        # Apply the same disturbance and equipment state to every comparator.
        if mode == 'forecast-stress':
            shock = np.zeros_like(window.load)
            shock[SECOND_OUTAGE + 1:SECOND_OUTAGE + 4, window.target_phase] = 3.
            window = replace(window, load=window.load + shock)
        if mode in ('short-surge', 'sustained'):
            pulse = np.zeros_like(window.load)
            pulse[:SECOND_OUTAGE if mode == 'short-surge' else SLOTS] = 4.
            window = replace(window, load=window.load + pulse, forecast=window.forecast + pulse)
        if mode == 'back-to-back' and index > 0:
            window = replace(window, outage_hours=1.5)
        episodes.append(window)
    return homes, mode, episodes


def replay_chain(homes, episodes, policy, shift, *, trace=False):
    energy = homes.start.copy()
    turns = np.zeros(len(homes.phase), dtype=int)
    rows = []
    for episode in episodes:
        guard = policy == 'duration_guard'
        refine = {'brownin_candidate': improve_current_slot, 'duration_guard': pull_into_measured_headroom}
        row = run_window(homes, episode, POLICIES[policy], shift,
                         turns, initial_energy=energy, capture_state=True,
                         refine=refine.get(policy),
                         protect_duration=guard)
        energy = row['ending_energy']
        _validate_episode(homes, episode, row)
        rows.append(row)
    summary = {k: sum(row[k] for row in rows) for k in METRICS}
    summary.update(peak_kw=max(row['peak_kw'] for row in rows),
                   deadline_checks=len(homes.phase) * len(episodes),
                   deadline_miss_rate=summary['missed_deadlines'] / (len(homes.phase) * len(episodes)),
                   ending_debt_kwh=rows[-1]['ending_debt_kwh'],
                   grid_import_kwh=float(sum(row['grid_imports'].sum() for row in rows)),
                   initial_fallback_kwh=sum(row['initial_residual_kw'] * STEP for row in rows),
                   unserved_second_outage_kwh=sum(row['second_outage_unserved_kwh'] for row in rows),
                   device_limited_misses=sum(row['device_limited_misses'] for row in rows),
                   additional_misses=sum(row['additional_misses'] for row in rows),
                   distinct_homes_missing_deadlines=len({
                       receipt['home'] for row in rows for receipt in row['deadline_receipts']}))
    if trace:
        summary['episodes'] = [{
            **{k: row[k] for k in (*METRICS, 'battery_draw_kwh', 'stored_kwh',
                                   'initial_outage_unserved_kwh', 'second_outage_unserved_kwh',
                                   'initial_request_kw', 'initial_residual_kw', 'ending_debt_kwh',
                                   'intervals', 'deadline_receipts')},
            'starting_battery_kwh': row['initial_energy'].tolist(),
            'after_initial_outage_kwh': row['after_initial_outage_energy'].tolist(),
            'battery_by_slot_kwh': row['battery_states'].tolist(),
            'charger_input_by_slot_kwh': row['charging'].tolist(),
        } for row in rows]
    return summary


def charger_feasibility(homes, episodes):
    """Carry forward the maximum attainable state with the same equipment."""
    starting = homes.start.copy()
    device_misses = np.zeros(len(starting), dtype=int)
    required = homes.charger_kw.copy()
    for window in episodes:
        energy, _ = backup(homes, starting, window.outage_hours)
        impossible = earliest_recovery(homes, energy) > EPS
        device_misses += impossible
        low = homes.charger_kw.copy()
        high = np.maximum(low, (homes.start - energy + homes.backup_load * STEP / INV) / (STEP * ETA))
        for _ in range(25):
            mid = (low + high) / 2
            misses = earliest_recovery(replace(homes, charger_kw=mid), energy) > EPS
            low = np.where(misses, mid, low)
            high = np.where(misses, high, mid)
        required = np.maximum(required, np.where(impossible, np.ceil(high * 1000) / 1000, homes.charger_kw))
        starting = energy
        for slot in range(SLOTS):
            if slot == SECOND_OUTAGE:
                starting, _ = backup(homes, starting, STEP)
            else:
                starting += default_charge(starting, homes.start, homes) * STEP * ETA
    return device_misses, required


def _validate_episode(homes, window, row):
    start = row['initial_energy']
    states = row['battery_states']
    charge = row['charging']
    if np.any(charge < -EPS) or np.any(charge > homes.charger_kw * STEP + EPS):
        raise ValueError('Charging exceeded equipment limits')
    if np.any(states < -EPS) or np.any(states > homes.capacity + EPS):
        raise ValueError('Battery state outside capacity bounds')
    if np.any(charge[SECOND_OUTAGE] > EPS):
        raise ValueError('Grid charging during the second outage')
    if np.any(row['discharge'] > EPS):
        raise ValueError('This benchmark compares charging without deliberate discharge')
    state, lost = backup(homes, start, window.outage_hours)
    draw = float((start - state).sum())
    relief = row['initial_residual_kw'] * STEP
    if row['initial_residual_kw'] != window.shortage_kw:
        raise ValueError('Charge-only scheduling cannot reduce the initial shortage')
    for slot, interval in enumerate(row['intervals']):
        if slot == SECOND_OUTAGE:
            after, shortfall = backup(homes, state, STEP)
            draw += float((state - after).sum())
            state = after
            lost += shortfall
        else:
            state += charge[slot] * ETA
            load = window.load[slot] + phase_totals(homes, charge[slot] / STEP)
            gap = fallback_kw(load)
            if abs(gap - interval['utility_fallback_kw']) > EPS:
                raise ValueError('The interval breached a limit without recording required utility relief')
            relief += gap * STEP
        if not np.allclose(state, states[slot], rtol=0, atol=EPS):
            raise ValueError('Per-home battery energy did not reconcile across the episode')
    if abs(relief - row['fallback_kwh']) > EPS or abs(lost - row['household_unserved_kwh']) > EPS:
        raise ValueError('Utility relief or unserved energy did not reconcile')
    if abs(draw - row['battery_draw_kwh']) > EPS or abs(charge.sum() * ETA - row['stored_kwh']) > EPS:
        raise ValueError('Battery draw or restored energy did not reconcile')


def summarize(cases, policy):
    rows = [case['policies'][policy] for case in cases]
    totals = {k: sum(row[k] for row in rows) for k in
            (*METRICS, 'ending_debt_kwh', 'initial_fallback_kwh', 'unserved_second_outage_kwh',
             'device_limited_misses', 'additional_misses', 'grid_import_kwh', 'deadline_checks')}
    return totals | {'peak_kw': max(row['peak_kw'] for row in rows),
                     'deadline_miss_rate': totals['missed_deadlines'] / totals['deadline_checks']}


def compare(cases, comparator, policy='brownin_candidate'):
    candidate = [case['policies'][policy] for case in cases]
    reference = [case['policies'][comparator] for case in cases]
    delta = np.array([old['fallback_kwh'] - new['fallback_kwh'] for old, new in zip(reference, candidate)])
    rng = np.random.default_rng(44291)
    samples = delta[rng.integers(0, len(delta), (2500, len(delta)))].sum(axis=1)
    return dict(relief_saved_kwh=float(delta.sum()),
                relief_saved_pct=float(100 * delta.sum() / sum(r['fallback_kwh'] for r in reference)),
                paired_bootstrap_95_pct_kwh=np.quantile(samples, [.025, .975]).tolist(),
                min_median_max_paired_relief_saved_kwh=np.quantile(delta, [0, .5, 1]).tolist(),
                improved_chains=int((delta > EPS).sum()), tied_chains=int((abs(delta) <= EPS).sum()),
                worse_chains=int((delta < -EPS).sum()),
                chains_worse_by_metric={k: sum(new[k] > old[k] + EPS for old, new in zip(reference, candidate))
                                        for k in (*METRICS, 'ending_debt_kwh', 'peak_kw')})


def _plain(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    return value


def freeze_fixtures(settings):
    """Serialize the actual cohort, held-out inputs and comparators for review."""
    payload = dict(phase_limits_kw=PHASE_LIMITS.tolist(), transformer_limits_kw=DT_LIMITS.tolist(),
                   feeder_limit_kw=FEEDER_LIMIT, step_hours=STEP, charge_efficiency=ETA,
                   inverter_efficiency=INV)
    payload['cohort'] = {k: _plain(v) for k, v in asdict(HOMES).items()}
    for split in ('train', 'held_out'):
        chains = []
        for i in range(settings[f'{split}_chains']):
            seed = settings[f'{split}_seed_start'] + i * settings['episodes_per_chain']
            homes, mode, episodes = chain_fixture(HOMES, i, seed, settings)
            chains.append(dict(seed=seed, mode=mode, compatible=homes.compatible.tolist(),
                               episodes=[{k: _plain(v) for k, v in asdict(w).items()} for w in episodes]))
        payload[split] = chains
    return json.dumps(payload, separators=(',', ':'), allow_nan=False) + '\n'


def reference_windows(homes, baseline, frozen_metrics):
    """Confirm the released settings and compare the candidate on the exact fixture."""
    reference = baseline['reference_windows']
    shift = baseline['tuned_stagger_offset']
    cases = []
    for window in windows(homes, reference['count'], reference['seed_start']):
        cases.append(dict(policies={p: replay_chain(homes, [window], p, shift)
                                    for p in ('staggered', 'brownin_reference', 'brownin_candidate')}))
    for policy, published in (('staggered', 'staggered'), ('brownin_reference', 'charge_only')):
        actual = summarize(cases, policy)
        expected = frozen_metrics[published]
        for got, name in ((actual['fallback_kwh'], 'matched_fallback_kwh'),
                          (actual['missed_deadlines'], 'total_missed_deadlines'),
                          (actual['peak_kw'], 'peak_kw'),
                          (actual['controlled_reserve_breaches'], 'reserve_breaches'),
                          (actual['household_unserved_kwh'] / len(cases), 'mean_household_unserved_kwh')):
            if abs(got - expected[name]) > EPS:
                raise ValueError(f'Frozen {published} comparison changed: {name}')
    return dict(policies={p: summarize(cases, p) for p in cases[0]['policies']},
                versus_staggered=compare(cases, 'staggered'),
                versus_previous_brownin=compare(cases, 'brownin_reference'))


def experiment(homes, count, seed_start, baseline, *, trace=False, policies=POLICIES):
    settings = baseline['continuous']
    cases = []
    device_misses = np.zeros(len(homes.phase), dtype=int)
    required_rates = homes.charger_kw.copy()
    for index in range(count):
        seed = seed_start + index * settings['episodes_per_chain']
        cohort, mode, episodes = chain_fixture(homes, index, seed, settings)
        row = dict(id=index + 1, mode=mode, seed=seed, controllable_homes=int(
            (cohort.compatible & ~cohort.opted_out & ~cohort.critical).sum()))
        row['policies'] = {name: replay_chain(cohort, episodes, name, baseline['tuned_stagger_offset'], trace=trace)
                           for name in policies}
        misses, rates = charger_feasibility(cohort, episodes)
        device_misses += misses
        required_rates = np.maximum(required_rates, rates)
        if trace:
            row['cohort'] = {k: _plain(v) for k, v in asdict(cohort).items()}
            row['inputs'] = [{k: _plain(v) for k, v in asdict(episode).items()} for episode in episodes]
        cases.append(row)
    primary = 'brownin_candidate' if 'brownin_candidate' in policies else 'duration_guard'
    by_mode = {mode: compare([case for case in cases if case['mode'] == mode], 'staggered', primary)
               for mode in settings['modes'] if any(case['mode'] == mode for case in cases)}
    return dict(policies={name: summarize(cases, name) for name in policies},
                charger_feasibility=dict(
                    total_device_only_misses=int(device_misses.sum()),
                    affected_homes=[dict(home=int(i) + 1, misses=int(device_misses[i]),
                                         installed_kw=float(homes.charger_kw[i]),
                                         screened_kw=float(required_rates[i]))
                                    for i in np.flatnonzero(device_misses)],
                    scope='Full-rate charging ignores network limits. Rates are retrospective for '
                          'best attainable arrival states and known interruptions. Round up to a watt. This is equipment '
                          'screening, not a matched upgrade replay or a network-feasibility result.'),
                versus_staggered=compare(cases, 'staggered', primary),
                duration_guard_vs_staggered=compare(cases, 'staggered', 'duration_guard'),
                duration_guard_vs_previous_candidate=compare(cases, 'brownin_candidate', 'duration_guard')
                if 'brownin_candidate' in policies else None,
                versus_previous_brownin=compare(cases, 'brownin_reference') if 'brownin_reference' in policies else None,
                versus_staggered_by_mode=by_mode, cases=cases)


def training_sized_chargers(homes, baseline):
    """Size a separate equipment sensitivity using only the training split."""
    settings = baseline['continuous']
    rates = homes.charger_kw.copy()
    for index in range(settings['train_chains']):
        seed = settings['train_seed_start'] + index * settings['episodes_per_chain']
        cohort, _, episodes = chain_fixture(homes, index, seed, settings)
        _, screened = charger_feasibility(cohort, episodes)
        rates = np.maximum(rates, screened)
    changes = [dict(home=int(i) + 1, from_kw=float(homes.charger_kw[i]), to_kw=float(rates[i]))
               for i in np.flatnonzero(rates > homes.charger_kw + EPS)]
    return replace(homes, charger_kw=rates), changes


def build(split, *, trace=False):
    baseline = load_baseline()
    settings = baseline['continuous']
    prefix = 'train' if split == 'train' else 'held_out'
    count, seed = settings[f'{prefix}_chains'], settings[f'{prefix}_seed_start']
    upgraded = upgraded_cohort(baseline)
    if freeze_fixtures(settings) != (HERE / 'continuous-fixtures.json').read_text(encoding='utf-8'):
        raise ValueError('Generated inputs no longer reproduce the frozen fixtures')
    sensitivity = None
    if split == 'held-out':
        sized, changes = training_sized_chargers(upgraded, baseline)
        sensitivity = dict(changes=changes, **experiment(
            sized, count, seed, baseline, trace=trace, policies=('staggered', 'duration_guard')))
    return dict(version='continuous-reliability-v2', split=split, experiment_fingerprint=experiment_fingerprint(),
                baseline_sha256=digest(LOCK), settings=settings, tuned_stagger_offset=baseline['tuned_stagger_offset'],
                scope=('Synthetic 120-home portfolio. Fixed cohort within each three-episode chain. '
                       'External relief is required capacity at the affected location; availability and cost are unverified. '
                       'Forecast-stress shifts actual load outside the reference envelope. Duration guard '
                       'only advances charging into headroom measured in the current simulated slot. '
                       'Bootstrap resamples whole chains and describes this fixture only.'),
                existing_chargers=experiment(HOMES, count, seed, baseline, trace=trace),
                frozen_upgrades=experiment(upgraded, count, seed, baseline, trace=trace),
                training_sized_chargers=sensitivity,
                original_windows={
                    'existing_chargers': reference_windows(HOMES, baseline, baseline['reference_metrics']),
                    'frozen_upgrades': reference_windows(upgraded, baseline, baseline['upgrade_metrics']),
                } if split == 'held-out' else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--split', choices=['train', 'held-out'], default='held-out')
    parser.add_argument('--trace', action='store_true', help='Include per-home battery states, charger energy and inputs')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    text = json.dumps(build(args.split, trace=args.trace), indent=2, allow_nan=False) + '\n'
    if args.verify:
        if args.path.read_text(encoding='utf-8') != text:
            raise SystemExit('Continuous reliability evidence differs')
        print('Continuous reliability evidence reproduced')
    else:
        args.path.parent.mkdir(parents=True, exist_ok=True)
        args.path.write_text(text, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()

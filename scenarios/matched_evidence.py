"""Matched-seed monthly comparison; synthetic independent-event SOC resets."""
from dataclasses import asdict, replace
from statistics import mean
from policy import month
from twin import P

VERSION='brownin-matched-month-v1'
POLICIES=('baseline','naive','brownin')
SCENARIOS={
    'reference':{},
    'low_participation':{'enrol':.25},
    'reduced_capacity':{'health':(.4,.65)},
    'poor_communications':{'reach':.6},
}


def compare(seeds=(42,1042,2042), scenario='reference', base=None):
    if scenario not in SCENARIOS: raise ValueError('Unknown scenario')
    p=replace(base or P(),**SCENARIOS[scenario])
    runs=[]
    for seed in seeds:
        # month() creates homes and events from seed before applying policy.
        for policy in POLICIES:
            result=month(policy,p,seed)
            runs.append({'seed':seed,'policy':policy,'events':result['events'],
                         'unserved_kwh':result['ens'],'shortage_minutes':result['outage_h']*60,
                         'shifted_kwh':result['shifted'],'reserve_violations':result['viol'],
                         'household_blackouts':result['blackouts'],'turn_gini':result['gini'],
                         'max_turns':result['max_turns']})
    summaries=[]
    for policy in POLICIES:
        rows=[r for r in runs if r['policy']==policy]
        summaries.append({'policy':policy,'mean_unserved_kwh':mean(r['unserved_kwh'] for r in rows),
                          'mean_shortage_minutes':mean(r['shortage_minutes'] for r in rows),
                          'mean_shifted_kwh':mean(r['shifted_kwh'] for r in rows),
                          'mean_reserve_violations':mean(r['reserve_violations'] for r in rows),
                          'mean_household_blackouts':mean(r['household_blackouts'] for r in rows),
                          'mean_turn_gini':mean(r['turn_gini'] for r in rows)})
    return {'label':'[SIM]','model_version':VERSION,'scenario':scenario,'seeds':list(seeds),
            'config':asdict(p),'policies':list(POLICIES),'runs':runs,'summaries':summaries,
            'definitions':{'unserved_kwh':'Modelled unserved household load during tripped intervals; baseline is the same seeded event without demand response.',
                           'shortage_minutes':'Minutes when the model trips for insufficient relief; baseline assumes a trip on every modelled event interval.',
                           'reserve_violations':'Count of active homes below the model reserve, summed across events.',
                           'turn_gini':'Gini of participation turns among enrolled non-medical homes; 0 means equal turns.',
                           'limits':'Synthetic monthly model resets SOC at each event. It does not model renewable input, phase constraints, recovery, continuous SOC, physical devices or measured reliability.'}}


def verify_export(bundle):
    """Recompute the published fixed-size scenario and compare every exported value."""
    import json
    from verification import source_fingerprint
    if not isinstance(bundle,dict) or bundle.get('model_version') != VERSION:
        raise ValueError('Unsupported matched comparison version')
    scenario=bundle.get('scenario')
    if scenario not in SCENARIOS or bundle.get('seeds') != [42,1042,2042]:
        raise ValueError('Unsupported scenario or seed set')
    config=json.loads(json.dumps(asdict(replace(P(),**SCENARIOS[scenario]))))
    if bundle.get('config') != config:
        raise ValueError('Export does not use the published scenario configuration')
    current=source_fingerprint()
    if bundle.get('source_fingerprint') != current:
        return {'matched':False,'source_matches':False,'reason':'Source fingerprint differs; use the original tested source.'}
    expected=json.loads(json.dumps(compare(scenario=scenario)))
    actual={key:value for key,value in bundle.items() if key != 'source_fingerprint'}
    if expected != actual:
        return {'matched':False,'source_matches':True,'reason':'Recomputed inputs or results differ.'}
    return {'matched':True,'source_matches':True,'reason':'Inputs and results reproduced.'}


def main():
    import argparse
    import json
    import sys
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Recompute a BrownIn matched monthly export [SIM].')
    parser.add_argument('file',type=Path)
    args=parser.parse_args()
    try:
        report=verify_export(json.loads(args.file.read_text(encoding='utf-8')))
    except (ValueError,TypeError,OSError) as error:
        print(json.dumps({'matched':False,'reason':str(error)}))
        return 1
    print(json.dumps(report,indent=2))
    return 0 if report['matched'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

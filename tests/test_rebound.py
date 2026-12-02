import pytest
from rebound import reconnection_curve

def test_staggered_peak():
    r=reconnection_curve([.2]*40)
    assert r['staggered_rebound_peak_kw']<r['unstaggered_rebound_peak_kw']
    assert sum(p['staggered_rebound_kw'] for p in r['curve'])==pytest.approx(sum(p['unstaggered_rebound_kw'] for p in r['curve']))

def test_empty_rebound():
    assert reconnection_curve([])['staggered_rebound_peak_kw']==0

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from envelope import eligible, check_dispatch

def test_medical_refused():
    home = {'enrolled': True, 'medical': True, 'skipped': False, 'cap_kwh': 1.8}
    ok, reason = eligible(home, 0.9, 0, {'turn_cap': 8, 'soc_k': 1.0, 'soc_est_sigma': 0.07, 'floor': 0.3}, 0.19, 2.0)
    assert not ok and reason == 'medical'

def test_turn_cap_refused():
    home = {'enrolled': True, 'medical': False, 'skipped': False, 'cap_kwh': 1.8}
    ok, reason = eligible(home, 0.9, 8, {'turn_cap': 8, 'soc_k': 1.0, 'soc_est_sigma': 0.07, 'floor': 0.3}, 0.19, 2.0)
    assert not ok and reason == 'turn_cap'

def test_soc_lower_bound_refused():
    home = {'enrolled': True, 'medical': False, 'skipped': False, 'cap_kwh': 1.8}
    ok, reason = eligible(home, 0.35, 0, {'turn_cap': 8, 'soc_k': 1.0, 'soc_est_sigma': 0.07, 'floor': 0.3}, 0.19, 2.0)
    assert not ok and reason == 'soc_lower_bound'

def test_allowed():
    home = {'enrolled': True, 'medical': False, 'skipped': False, 'cap_kwh': 1.8}
    ok, reason = eligible(home, 0.9, 0, {'turn_cap': 8, 'soc_k': 1.0, 'soc_est_sigma': 0.07, 'floor': 0.3}, 0.19, 2.0)
    assert ok and reason == 'ok'

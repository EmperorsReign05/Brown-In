import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from emulator import Gateway

def test_relay_closes_on_gateway_loss():
    g = Gateway(1)
    assert g.command(open_relay=True) is True
    assert g.relay_state == 'open'
    g.fail()
    assert g.relay_state == 'closed'
    assert g.is_closed_on_loss()


def test_zero_reach_refuses_command_without_changing_relay():
    g = Gateway(1, reach=0)
    assert g.command(open_relay=True) is False
    assert g.relay_state == 'closed'

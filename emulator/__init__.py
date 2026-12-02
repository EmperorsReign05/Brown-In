import time, random

class Gateway:
    def __init__(self, device_id, reach=1.0, seed=42):
        if not 0 <= reach <= 1:
            raise ValueError('reach must be between 0 and 1')
        self.device_id = device_id
        self.rng = random.Random(f"{seed}:{device_id}")
        self.reach = reach
        self.relay_state = 'closed'
        self.last_heartbeat = time.time()
        self.online = True
    def command(self, open_relay=True):
        if not self.online: return False
        if self.reach == 0: return False
        if self.rng.random() > self.reach: return False
        self.relay_state = 'open' if open_relay else 'closed'
        return True
    def heartbeat(self):
        self.last_heartbeat = time.time()
    def fail(self):
        self.online = False
        # relay closes on gateway loss
        self.relay_state = 'closed'
    def recover(self):
        self.online = True
    def is_closed_on_loss(self):
        return self.relay_state == 'closed'

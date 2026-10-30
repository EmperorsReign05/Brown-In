import time, random

class Gateway:
    def __init__(self, device_id, reach=0.9):
        self.device_id = device_id
        self.reach = reach
        self.relay_state = 'closed'
        self.last_heartbeat = time.time()
        self.online = True
    def command(self, open_relay=True):
        if not self.online: return False
        if random.random() > self.reach: return False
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

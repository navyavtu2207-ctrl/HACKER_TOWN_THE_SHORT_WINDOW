import hmac, hashlib

KEY = b"hackertown-demo-key"      # demo key only; a real node would have a per-node key


def mac2(payload, key=KEY):
    """2-byte truncated HMAC-SHA256 tag."""
    return hmac.new(key, payload, hashlib.sha256).digest()[:2]


def verify(payload, tag, key=KEY):
    return hmac.compare_digest(mac2(payload, key), tag)


class AlarmDetector:
    """Persistence check: an alarm needs `needed` consecutive readings above threshold."""
    def __init__(self, threshold=50, needed=2):
        self.threshold, self.needed, self.count = threshold, needed, 0

    def update(self, level):
        self.count = self.count + 1 if level > self.threshold else 0
        return self.count >= self.needed


class Buffer:
    """Fixed-size sample store. Alarm samples are locked; low-score samples are evicted first."""
    def __init__(self, capacity, alarm_threshold=50):
        self.capacity, self.alarm_threshold, self.items = capacity, alarm_threshold, []

    def add(self, sample):
        s = dict(sample)
        s["locked"] = s["level"] > self.alarm_threshold
        if len(self.items) >= self.capacity:
            unlocked = [x for x in self.items if not x["locked"]]
            if unlocked:
                victim = min(unlocked, key=lambda x: x["score"])
                if not s["locked"] and s["score"] <= victim["score"]:
                    return False                      # new sample is the least valuable
                self.items.remove(victim)
            elif s["locked"]:                         # buffer is all alarms: drop the weakest
                self.items.remove(min(self.items, key=lambda x: x["score"]))
            else:
                return False
        self.items.append(s)
        return True
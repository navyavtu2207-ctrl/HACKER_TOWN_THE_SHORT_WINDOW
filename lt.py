import math, random
from functools import lru_cache

@lru_cache(None)
def weights(k, c=0.1, delta=0.5):
    """Robust soliton degree distribution, index = degree."""
    S = c * math.log(k / delta) * math.sqrt(k)
    rho = [0.0, 1.0 / k] + [1.0 / (d * (d - 1)) for d in range(2, k + 1)]
    tau = [0.0] * (k + 1)
    pivot = max(1, min(k, round(k / S)))
    for d in range(1, pivot):
        tau[d] = S / (k * d)
    tau[pivot] = max(0.0, S * math.log(S / delta) / k)
    w = [r + t for r, t in zip(rho, tau)]
    z = sum(w)
    return [x / z for x in w]

@lru_cache(maxsize=None)
def mask_for(seed, k):
    """Sender and receiver both derive WHICH blocks are XORed from the 2-byte seed."""
    rng = random.Random(seed * 7919 + k)
    d = rng.choices(range(1, k + 1), weights=weights(k)[1:])[0]
    m = 0
    for i in rng.sample(range(k), d):
        m |= 1 << i
    return m

def encode(mask, blocks):               # blocks: list of ints (20-byte blocks)
    v = 0
    for i, b in enumerate(blocks):
        if (mask >> i) & 1:
            v ^= b
    return v

class Decoder:
    def __init__(self, k):
        self.k, self.rows = k, {}       # pivot bit -> (mask, value)
    def add(self, mask, val):
        while mask:
            p = mask.bit_length() - 1
            if p in self.rows:
                m, v = self.rows[p]
                mask ^= m
                val ^= v
            else:
                self.rows[p] = (mask, val)
                return
    def done(self):
        return len(self.rows) == self.k
    def solve(self):
        out = [0] * self.k
        for p in range(self.k):
            m, v = self.rows[p]
            for q in range(p):
                if (m >> q) & 1:
                    v ^= out[q]
            out[p] = v
        return out

if __name__ == "__main__":              # TEST: correctness + overhead
    import statistics
    for k in (4, 8, 16, 32):
        need = []
        for t in range(1000):
            rng = random.Random(t)
            blocks = [rng.getrandbits(160) for _ in range(k)]
            start = rng.randrange(1, 60000)      # random start seed each trial
            d, seed = Decoder(k), start
            while not d.done():
                seed += 1
                d.add(mask_for(seed, k), encode(mask_for(seed, k), blocks))
            assert d.solve() == blocks
            need.append(seed - start)
        print(f"k={k}: mean frames needed {statistics.mean(need):.1f} "
              f"(overhead {statistics.mean(need)/k:.2f}x, worst {max(need)})")
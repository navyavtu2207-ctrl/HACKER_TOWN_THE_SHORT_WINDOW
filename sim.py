import math, random, struct, statistics, sys
from lt import mask_for, encode, Decoder

BLOCK, SPB = 20, 5        # 20-byte block = 5 samples x 4 bytes
TAU = 600                 # freshness time constant (seconds)
ALARM_LEVEL = 50          # level above this = alarm-grade
ALARM_FRESH = 600         # an alarm sample older than this is not an active alarm


# ---------------------------------------------------------------- data
def supersede(samples, normal_level=ALARM_LEVEL):
    """If the NEWEST reading is back to normal, demote older spikes."""
    if samples[-1]["level"] <= normal_level:
        for s in samples:
            if s["level"] > normal_level:
                s["priority"] *= 0.05


def make_backlog(rng, n=60, scenario="flood", alpha=0.3):
    """Chronological list: samples[0] oldest, samples[-1] newest.
    flood : ramp in the last 6 samples (event is happening now)
    stale : ramp ended ~34 minutes ago, readings normal since"""
    ramp_end = n if scenario == "flood" else 26
    start = ramp_end - 6
    levels = []
    for i in range(n):
        lv = 10 + rng.gauss(0, 0.5)
        if start <= i < ramp_end:
            lv = 10 + (i - start + 1) * 20 + rng.gauss(0, 1)
        levels.append(lv)
    pred, samples = levels[0], []
    for i, lv in enumerate(levels):
        w = 3.0 if lv > ALARM_LEVEL else 1.0
        score = abs(lv - pred) * w                     # EWMA surprise x class weight
        age = (n - 1 - i) * 60
        samples.append(dict(id=i, level=lv, age=age, score=score,
                            priority=score * math.exp(-age / TAU)))
        pred = alpha * lv + (1 - alpha) * pred
    supersede(samples)
    return samples


def pack(sl):
    b = b"".join(struct.pack(">HH",
                             min(65535, max(0, int(round(s["level"] * 10)))),
                             min(65535, int(s["age"]))) for s in sl)
    return b.ljust(BLOCK, b"\0")


def is_alarm(s):
    return s["level"] > ALARM_LEVEL and s["age"] <= ALARM_FRESH


def finish(samples, got):
    """got = {sample id: time delivered}. Value is measured on priority for ALL methods."""
    total = sum(s["priority"] for s in samples) or 1e-9
    value = sum(samples[i]["priority"] for i in got) / total
    ts = [t for i, t in got.items() if is_alarm(samples[i])]
    return dict(alarm=bool(ts), t=min(ts) if ts else None, value=value)


def beacon_delay(rng, loss, gap=0.1):
    """Beacon repeats every 0.1 s; each copy is lost with prob `loss`."""
    t = 0.0
    while rng.random() < loss:
        t += gap
    return t


# ---------------------------------------------------------------- ours
class Single:
    """k=1 tier: no coding needed, any one frame carries the block."""
    def __init__(self): self.v = None
    def add(self, mask, val): self.v = val
    def done(self): return self.v is not None
    def solve(self): return [self.v]


def make_decoder(k):
    return Decoder(k) if k > 1 else Single()


def make_mask(seed, k):
    return mask_for(seed, k) if k > 1 else 1


def run_ours(samples, W, rng, loss, air, k1=2, digest_copies=3, state=None):
    order = sorted(samples, key=lambda s: (-s["priority"], s["age"]))
    groups = [order[i:i + SPB] for i in range(0, len(order), SPB)]
    tiers = [t for t in (groups[:k1], groups[k1:]) if t]
    blks = [[int.from_bytes(pack(g), "big") for g in tier] for tier in tiers]
    ids_of = [[s["id"] for g in tier for s in g] for tier in tiers]
    if state is None:
        state = {}
    state.setdefault("seed", rng.randrange(1, 50000))
    if "dec" not in state:
        state["dec"] = [make_decoder(len(t)) for t in tiers]

    got = {}
    t = beacon_delay(rng, loss)

    # 1) digest frame x3: carries the single top-priority sample + alarm flag
    top = order[0]["id"]
    for _ in range(digest_copies):
        t += air
        if t > W + 1e-9:
            return finish(samples, got)
        if rng.random() >= loss and top not in got:
            got[top] = t

    # 2) tiers already decoded in an earlier window are free (state carried over)
    resumed = [d.done() for d in state["dec"]]
    for ti in range(len(tiers)):
        if resumed[ti]:
            for i in ids_of[ti]:
                got.setdefault(i, 0.0)

    # 3) fountain frames, tier by tier, repeated in passes until the cutoff.
    #    The sender gets no feedback, so it never skips a tier.
    while not all(d.done() for d in state["dec"]):
        for ti, tier in enumerate(tiers):
            if resumed[ti]:
                continue
            k, dec = len(tier), state["dec"][ti]
            for _ in range(math.ceil((k + 3) / (1 - loss))):
                t += air
                if t > W + 1e-9:
                    return finish(samples, got)
                state["seed"] += 1
                if rng.random() < loss:
                    continue
                if not dec.done():
                    m = make_mask(state["seed"], k)
                    dec.add(m, encode(m, blks[ti]))
                    if dec.done():
                        assert dec.solve() == blks[ti], "LT decode mismatch"
                        for i in ids_of[ti]:
                            got.setdefault(i, t)
    return finish(samples, got)


# ---------------------------------------------------------------- baseline
def run_arq(samples, W, rng, loss, air, order="oldest", handshake=0.0,
            ack_time=0.1, timeout=0.3, ack_loss=True):
    if order == "oldest":
        seq = sorted(samples, key=lambda s: -s["age"])
    elif order == "score":
        seq = sorted(samples, key=lambda s: (-s["score"], s["age"]))
    else:  # "priority"
        seq = sorted(samples, key=lambda s: (-s["priority"], s["age"]))
    frames = [seq[i:i + SPB] for i in range(0, len(seq), SPB)]
    got = {}
    t = beacon_delay(rng, loss) + handshake
    i = 0
    while i < len(frames):
        t += air
        if t > W + 1e-9:
            break
        if rng.random() < loss:              # data frame lost
            t += timeout
            continue
        for s in frames[i]:
            got.setdefault(s["id"], t)
        if ack_loss and rng.random() < loss:  # delivered, but ACK lost -> resend
            t += timeout
            continue
        t += ack_time
        i += 1
    return finish(samples, got)


# ---------------------------------------------------------------- experiment
def make_methods(k1, ack_loss):
    return {
        "FIFO+ARQ (2 s handshake)": lambda s, W, r, l, a: run_arq(
            s, W, r, l, a, order="oldest", handshake=2.0, ack_loss=ack_loss),
        "FIFO+ARQ (no handshake)": lambda s, W, r, l, a: run_arq(
            s, W, r, l, a, order="oldest", ack_loss=ack_loss),
        "Score+ARQ": lambda s, W, r, l, a: run_arq(
            s, W, r, l, a, order="score", ack_loss=ack_loss),
        "Priority+ARQ": lambda s, W, r, l, a: run_arq(
            s, W, r, l, a, order="priority", ack_loss=ack_loss),
        "Ours (digest+fountain)": lambda s, W, r, l, a: run_ours(
            s, W, r, l, a, k1=k1),
    }


def experiment(wfun, nodes=200, trials=10, loss=0.3, air=0.08, seed=1,
               scenario="flood", k1=2, ack_loss=True):
    rng = random.Random(seed)
    methods = make_methods(k1, ack_loss)
    acc = {m: dict(hit=0, vals=[], ts=[]) for m in methods}
    active = 0
    for _ in range(trials):
        for _ in range(nodes):
            samples = make_backlog(rng, scenario=scenario)
            W = wfun(rng)
            if samples[-1]["level"] > ALARM_LEVEL:
                active += 1
            for name, fn in methods.items():
                r = fn(samples, W, random.Random(rng.randrange(10**9)), loss, air)
                a = acc[name]
                a["vals"].append(r["value"])
                if r["alarm"]:
                    a["hit"] += 1
                    a["ts"].append(r["t"])
    out = {}
    for name, a in acc.items():
        out[name] = dict(
            alarm=100 * a["hit"] / active if active else 0.0,   # 0 in stale scenario: ignore it there
            value=100 * statistics.mean(a["vals"]),
            t=statistics.median(a["ts"]) if a["ts"] else None)
    return out


# ---------------------------------------------------------------- main
def short(r, key):
    return {m[:12]: round(v[key]) for m, v in r.items()}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "stale":
        print("STALE scenario (alarm column meaningless here; look at value %)")
        for W in (1, 2, 3):
            r = experiment(lambda rng: W, nodes=100, trials=3, scenario="stale")
            print(W, short(r, "value"))
        sys.exit()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    Ws, rows = list(range(1, 9)), {}
    for W in Ws:
        rows[W] = experiment(lambda rng: W, trials=3)
        print(W, {m[:12]: (round(v["alarm"]), round(v["value"])) for m, v in rows[W].items()})

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
    for name in rows[1]:
        ax[0].plot(Ws, [rows[W][name]["alarm"] for W in Ws], marker="o", label=name)
        ax[1].plot(Ws, [rows[W][name]["value"] for W in Ws], marker="o", label=name)
    ax[0].set_title("Flood alarms delivered before cutoff")
    ax[1].set_title("Value delivered before cutoff")
    for a in ax:
        a.set_xlabel("window length (s)")
        a.set_ylabel("%")
        a.grid(alpha=0.3)
    ax[0].legend(fontsize=7)
    plt.tight_layout()
    plt.savefig("value_vs_window.png", dpi=150)
    print("Saved value_vs_window.png")

    wb = lambda rng: min(8, max(3, rng.weibullvariate(5, 2.0)))
    print("Realistic Weibull windows:", experiment(wb, trials=3))
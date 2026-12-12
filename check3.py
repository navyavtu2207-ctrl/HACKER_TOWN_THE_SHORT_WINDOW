import sim

def arq_repeat(samples, W, rng, loss, air, copies=3, timeout=0.18, ack_loss=True):
    seq = sorted(samples, key=lambda s: (-s["priority"], s["age"]))
    frames = [seq[i:i + sim.SPB] for i in range(0, len(seq), sim.SPB)]
    got = {}
    t = sim.beacon_delay(rng, loss)
    for _ in range(copies):                      # blind copies of the top frame
        t += air
        if t > W + 1e-9:
            return sim.finish(samples, got)
        if rng.random() >= loss:
            for s in frames[0]:
                got.setdefault(s["id"], t)
    i = 1                                        # then normal stop-and-wait
    while i < len(frames):
        t += air
        if t > W + 1e-9:
            break
        if rng.random() < loss:
            t += timeout
            continue
        for s in frames[i]:
            got.setdefault(s["id"], t)
        if ack_loss and rng.random() < loss:
            t += timeout
            continue
        t += 0.1
        i += 1
    return sim.finish(samples, got)

orig_make = sim.make_methods

def patched(k1, ack_loss):
    m = orig_make(k1, ack_loss)
    m["ARQ tuned 0.18"] = lambda s, W, r, l, a: sim.run_arq(
        s, W, r, l, a, order="priority", timeout=0.18, ack_loss=ack_loss)
    m["ARQ+3 blind"] = lambda s, W, r, l, a: arq_repeat(s, W, r, l, a, ack_loss=ack_loss)
    return m

sim.make_methods = patched

for loss in (0.5, 0.7, 0.85):
    for W in (1, 2):
        r = sim.experiment(lambda rng: W, nodes=100, trials=3, loss=loss)
        print(loss, W, {m[:14]: (round(v["alarm"]), round(v["value"]))
                        for m, v in r.items() if m in ("ARQ tuned 0.18", "ARQ+3 blind", "Ours (digest+fountain)")})
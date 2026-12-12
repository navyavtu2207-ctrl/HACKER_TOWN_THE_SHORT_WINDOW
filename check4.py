import sim

orig_make = sim.make_methods

def patched(k1, ack_loss):
    m = {}
    for c in (0, 1, 3):
        m[f"Ours digest x{c}"] = (lambda c: lambda s, W, r, l, a: sim.run_ours(
            s, W, r, l, a, k1=k1, digest_copies=c))(c)
    m["ARQ tuned 0.18"] = lambda s, W, r, l, a: sim.run_arq(
        s, W, r, l, a, order="priority", timeout=0.18, ack_loss=ack_loss)
    return m

sim.make_methods = patched

for loss in (0.5, 0.7, 0.85):
    for W in (1, 2):
        r = sim.experiment(lambda rng: W, nodes=100, trials=5, loss=loss)
        print(loss, W, {m[-8:]: (round(v["alarm"]), round(v["value"])) for m, v in r.items()})
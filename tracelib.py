import math, random
import sim
from sim import SPB, finish, beacon_delay, make_decoder, make_mask, pack
from lt import encode
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle, Patch

NAMES = ["FIFO+ARQ (no handshake)", "FIFO+ARQ (2 s handshake)",
         "Priority+ARQ", "Ours (digest+fountain)"]
GREEN, RED, GREY, BLUE, GOLD = "#2e9e5b", "#d64545", "#b8b8b8", "#7fb2e5", "#e6a700"


# ------------------------------------------------ traced copies of the sim logic
def trace_arq(samples, W, rng, loss, air, order="oldest", handshake=0.0,
              ack_time=0.1, timeout=0.3, ack_loss=True):
    if order == "oldest":
        seq = sorted(samples, key=lambda s: -s["age"])
    else:
        seq = sorted(samples, key=lambda s: (-s["priority"], s["age"]))
    frames = [seq[i:i + SPB] for i in range(0, len(seq), SPB)]
    ev, got = [], {}
    b = beacon_delay(rng, loss)
    t = b + handshake
    if b > 0:
        ev.append(dict(kind="wait", t0=0, t1=b, label="beacon lost"))
    if handshake > 0:
        ev.append(dict(kind="wait", t0=b, t1=t, label="handshake"))
    i = 0
    while i < len(frames):
        t += air
        ids = [s["id"] for s in frames[i]]
        alarm = any(sim.is_alarm(s) for s in frames[i])
        lab = f"F{i + 1}"
        if t > W + 1e-9:
            ev.append(dict(kind="cut", t0=t - air, t1=t, label=lab, alarm=alarm))
            break
        if rng.random() < loss:
            ev.append(dict(kind="data", ok=False, t0=t - air, t1=t, label=lab, alarm=alarm))
            ev.append(dict(kind="wait", t0=t, t1=t + timeout, label="timeout"))
            t += timeout
            continue
        for s in frames[i]:
            got.setdefault(s["id"], t)
        ev.append(dict(kind="data", ok=True, t0=t - air, t1=t, label=lab, alarm=alarm))
        if ack_loss and rng.random() < loss:
            ev.append(dict(kind="wait", t0=t, t1=t + timeout, label="ACK lost"))
            t += timeout
            continue
        ev.append(dict(kind="ack", t0=t, t1=t + ack_time, label=""))
        t += ack_time
        i += 1
    return ev, got, finish(samples, got)


def trace_ours(samples, W, rng, loss, air, k1=2, digest_copies=3):
    order = sorted(samples, key=lambda s: (-s["priority"], s["age"]))
    groups = [order[i:i + SPB] for i in range(0, len(order), SPB)]
    tiers = [t for t in (groups[:k1], groups[k1:]) if t]
    blks = [[int.from_bytes(pack(g), "big") for g in tier] for tier in tiers]
    ids_of = [[s["id"] for g in tier for s in g] for tier in tiers]
    tier_alarm = [any(sim.is_alarm(samples[i]) for i in ids) for ids in ids_of]
    seed = rng.randrange(1, 50000)
    decs = [make_decoder(len(t)) for t in tiers]
    ev, got = [], {}
    b = beacon_delay(rng, loss)
    t = b
    if b > 0:
        ev.append(dict(kind="wait", t0=0, t1=b, label="beacon lost"))
    top = order[0]["id"]
    top_alarm = sim.is_alarm(samples[top])
    for _ in range(digest_copies):
        t += air
        if t > W + 1e-9:
            ev.append(dict(kind="cut", t0=t - air, t1=t, label="D", alarm=top_alarm))
            return ev, got, finish(samples, got)
        ok = rng.random() >= loss
        ev.append(dict(kind="data", ok=ok, t0=t - air, t1=t, label="D", alarm=top_alarm))
        if ok and top not in got:
            got[top] = t
    while not all(d.done() for d in decs):
        for ti, tier in enumerate(tiers):
            k, dec = len(tier), decs[ti]
            for _ in range(math.ceil((k + 3) / (1 - loss))):
                t += air
                lab = f"T{ti + 1}"
                if t > W + 1e-9:
                    ev.append(dict(kind="cut", t0=t - air, t1=t, label=lab, alarm=tier_alarm[ti]))
                    return ev, got, finish(samples, got)
                seed += 1
                if rng.random() < loss:
                    ev.append(dict(kind="data", ok=False, t0=t - air, t1=t,
                                   label=lab, alarm=tier_alarm[ti]))
                    continue
                ev.append(dict(kind="data", ok=True, t0=t - air, t1=t,
                               label=lab, alarm=tier_alarm[ti]))
                if not dec.done():
                    m = make_mask(seed, k)
                    dec.add(m, encode(m, blks[ti]))
                    if dec.done():
                        assert dec.solve() == blks[ti], "LT decode mismatch"
                        for i in ids_of[ti]:
                            got.setdefault(i, t)
                        ev.append(dict(kind="mark", t0=t, t1=t, label=f"{lab} decoded"))
    return ev, got, finish(samples, got)


def run_method(name, samples, W, seed, loss, air):
    rng = random.Random(seed)
    if name == NAMES[0]:
        return trace_arq(samples, W, rng, loss, air, order="oldest")
    if name == NAMES[1]:
        return trace_arq(samples, W, rng, loss, air, order="oldest", handshake=2.0)
    if name == NAMES[2]:
        return trace_arq(samples, W, rng, loss, air, order="priority")
    return trace_ours(samples, W, rng, loss, air)


def sim_method(name, samples, W, seed, loss, air):
    """Same call, but through the real simulator functions in sim.py."""
    rng = random.Random(seed)
    if name == NAMES[0]:
        return sim.run_arq(samples, W, rng, loss, air, order="oldest")
    if name == NAMES[1]:
        return sim.run_arq(samples, W, rng, loss, air, order="oldest", handshake=2.0)
    if name == NAMES[2]:
        return sim.run_arq(samples, W, rng, loss, air, order="priority")
    return sim.run_ours(samples, W, rng, loss, air)


def same(a, b):
    return (a["alarm"] == b["alarm"] and a["t"] == b["t"]
            and abs(a["value"] - b["value"]) < 1e-9)


# ------------------------------------------------ drawing
def draw(samples, W, runs):
    n = len(runs)
    xmax = W + max(0.3, 0.12 * W)
    fig = Figure(figsize=(12, 1.5 * n + 8), layout="constrained")
    gs = fig.add_gridspec(n + 3, 1, height_ratios=[1] * n + [2, 2, 1.5])
    tl = [fig.add_subplot(gs[i]) for i in range(n)]
    axc = fig.add_subplot(gs[n])
    axv = fig.add_subplot(gs[n + 1])
    axm = fig.add_subplot(gs[n + 2], sharex=axv)

    for ax, (name, ev, got, res) in zip(tl, runs):
        for e in ev:
            if e["kind"] == "mark":
                ax.axvline(e["t0"], ymax=0.8, color="#1b6e3c", ls=":")
                ax.text(e["t0"], 1.0, e["label"], fontsize=7, ha="center", color="#1b6e3c")
                continue
            kind = e["kind"]
            h, y = (0.8, 0.1) if kind in ("data", "cut") else (0.35, 0.32)
            fc = {"wait": GREY, "ack": BLUE, "cut": "white"}.get(kind, GREEN if e.get("ok") else RED)
            al = e.get("alarm")
            ax.add_patch(Rectangle((e["t0"], y), e["t1"] - e["t0"], h, facecolor=fc,
                                   edgecolor=GOLD if al else "black",
                                   linewidth=2.4 if al else 0.4,
                                   hatch="//" if kind == "cut" else None))
            if (e["t1"] - e["t0"]) / xmax > 0.03 and e.get("label"):
                ax.text((e["t0"] + e["t1"]) / 2, y + h / 2, e["label"],
                        fontsize=6, ha="center", va="center")
        ax.axvspan(W, xmax, color="#dddddd", alpha=0.6)
        ax.axvline(W, color=RED, ls="--", lw=1.5)
        ax.text(W, 1.22, " cutoff: bus gone", color=RED, fontsize=7, va="top")
        if res["alarm"]:
            ax.plot([res["t"]], [1.12], marker="*", color=GOLD, markersize=13,
                    markeredgecolor="black")
            head = f"{name}  -  alarm reached the bus at {res['t']:.2f} s"
        else:
            head = f"{name}  -  no valid alarm reached the bus"
        ax.set_title(head, loc="left", fontsize=9)
        ax.set_xlim(0, xmax)
        ax.set_ylim(0, 1.3)
        ax.set_yticks([])
        ax.set_xlabel("seconds after the window opens", fontsize=7)

    total = sum(s["priority"] for s in samples) or 1e-9
    for name, ev, got, res in runs:
        xs, ys, c = [0], [0], 0
        for t, p in sorted((t, samples[i]["priority"]) for i, t in got.items()):
            c += p
            xs.append(t)
            ys.append(100 * c / total)
        xs.append(xmax)
        ys.append(ys[-1])
        axc.step(xs, ys, where="post", lw=2, label=name)
    axc.axvline(W, color=RED, ls="--")
    axc.set_xlim(0, xmax)
    axc.set_ylim(0, 105)
    axc.set_title("Value delivered so far (% of total priority)", loc="left", fontsize=9)
    axc.set_xlabel("seconds after the window opens", fontsize=8)
    axc.grid(alpha=0.3)
    axc.legend(fontsize=7, loc="lower right")

    xs = [-s["age"] / 60 for s in samples]
    cols = []
    for s in samples:
        if sim.is_alarm(s):
            cols.append(RED)
        elif s["level"] > sim.ALARM_LEVEL:
            cols.append("#f0a040")
        else:
            cols.append("#8fa3b8")
    axv.bar(xs, [s["priority"] for s in samples], width=0.8, color=cols)
    ax2 = axv.twinx()
    ax2.plot(xs, [math.exp(-s["age"] / sim.TAU) for s in samples], "k:", lw=1.5)
    ax2.set_ylim(0, 1.05)
    ax2.set_ylabel("freshness weight", fontsize=8)
    axv.set_ylabel("priority", fontsize=8)
    axv.set_title("Time validity: how much each reading is worth now "
                  "(dotted line = freshness weight)", loc="left", fontsize=9)
    axv.legend(handles=[Patch(color=RED, label="valid alarm (>50 cm, newer than 10 min)"),
                        Patch(color="#f0a040", label="alarm-level but expired or superseded"),
                        Patch(color="#8fa3b8", label="normal reading")],
               fontsize=7, loc="upper left")

    for r, (name, ev, got, res) in enumerate(runs):
        y = n - 1 - r
        for s in samples:
            axm.scatter(-s["age"] / 60, y, s=34,
                        color=GREEN if s["id"] in got else "#e4e4e4",
                        edgecolors=RED if sim.is_alarm(s) else "none", linewidths=1.6)
    axm.set_yticks(range(n))
    axm.set_yticklabels([r[0] for r in runs][::-1], fontsize=7)
    axm.set_ylim(-0.7, n - 0.3)
    axm.set_xlabel("age of reading (minutes ago, newest on the right)", fontsize=8)
    axm.set_title("Which readings reached the bus before cutoff "
                  "(green = delivered, red ring = valid alarm)", loc="left", fontsize=9)

    fig.legend(handles=[
        Patch(facecolor=GREEN, label="frame received"),
        Patch(facecolor=RED, label="frame lost"),
        Patch(facecolor=GREY, label="waiting (beacon / timeout / handshake)"),
        Patch(facecolor=BLUE, label="ACK returning"),
        Patch(facecolor="white", edgecolor=GOLD, linewidth=2, label="gold border = carries a valid alarm"),
        Patch(facecolor="white", edgecolor="black", hatch="//", label="would end after cutoff")],
        loc="outside upper center", ncol=3, fontsize=8)
    return fig


if __name__ == "__main__":
    n, bad = 300, 0
    for s in range(n):
        r = random.Random(s)
        samples = sim.make_backlog(r, scenario=r.choice(["flood", "stale"]))
        W = r.choice([0.5, 1, 2, 3, 5, 8])
        loss = r.choice([0.1, 0.3, 0.5, 0.7, 0.85])
        for name in NAMES:
            a = run_method(name, samples, W, s, loss, 0.08)[2]
            b = sim_method(name, samples, W, s, loss, 0.08)
            if not same(a, b):
                bad += 1
                print("MISMATCH", name, "W", W, "loss", loss, "seed", s)
    print(f"{n * len(NAMES)} comparisons, {bad} mismatches")
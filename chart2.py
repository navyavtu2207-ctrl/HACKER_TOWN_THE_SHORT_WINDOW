import sim
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOSSES = [0.1, 0.3, 0.5, 0.7, 0.85]
WINDOWS = [1, 2]
orig = sim.run_arq


def sweep(timeout):
    sim.run_arq = lambda *a, **k: orig(*a, timeout=timeout, **k)
    out = {}
    for W in WINDOWS:
        for loss in LOSSES:
            r = sim.experiment(lambda rng: W, nodes=100, trials=3, loss=loss)
            out[(W, loss)] = r
            print("timeout", timeout, "W", W, "loss", loss,
                  "ARQ", round(r["Priority+ARQ"]["alarm"]),
                  "Ours", round(r["Ours (digest+fountain)"]["alarm"]))
    sim.run_arq = orig
    return out


padded = sweep(0.3)
tuned = sweep(0.18)

fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
for a, W in zip(ax, WINDOWS):
    a.plot(LOSSES, [padded[(W, l)]["Priority+ARQ"]["alarm"] for l in LOSSES],
           marker="o", label="Priority+ARQ (timeout 0.3 s)")
    a.plot(LOSSES, [tuned[(W, l)]["Priority+ARQ"]["alarm"] for l in LOSSES],
           marker="o", label="Priority+ARQ (tuned, 0.18 s)")
    a.plot(LOSSES, [tuned[(W, l)]["Ours (digest+fountain)"]["alarm"] for l in LOSSES],
           marker="o", label="Ours (digest+fountain)")
    a.set_title(f"Flood alarms delivered, window = {W} s")
    a.set_xlabel("frame loss probability")
    a.set_ylabel("% of active alarms delivered")
    a.grid(alpha=0.3)
ax[0].legend(fontsize=8)
plt.tight_layout()
plt.savefig("loss_vs_alarm.png", dpi=150)
print("Saved loss_vs_alarm.png")
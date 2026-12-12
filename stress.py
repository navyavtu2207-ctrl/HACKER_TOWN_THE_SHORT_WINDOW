from sim import experiment

for loss in (0.3, 0.5, 0.7, 0.85):
    for W in (1, 2, 3):
        r = experiment(lambda *a: W, nodes=100, trials=3, loss=loss)
        print(loss, W, {m[:12]: (round(v["alarm"]), round(v["value"])) for m, v in r.items()})
        
import random
from lt import mask_for, encode, Decoder
from sim import make_backlog, run_ours
from sensor import mac2, verify, AlarmDetector, Buffer


def test_lt_decodes_with_30pct_loss():
    rng = random.Random(5)
    k = 8
    blocks = [rng.getrandbits(160) for _ in range(k)]
    d, seed = Decoder(k), 0
    while not d.done():
        seed += 1
        assert seed < 2000, "decoder never finished"
        if rng.random() < 0.3:
            continue
        m = mask_for(seed, k)
        d.add(m, encode(m, blocks))
    assert d.solve() == blocks


def test_single_spike_is_not_an_alarm():
    assert not AlarmDetector().update(80)


def test_spike_then_normal_resets():
    d = AlarmDetector()
    d.update(80)
    d.update(10)
    assert not d.update(80)


def test_buffer_keeps_alarms_when_full():
    b = Buffer(3)
    b.add(dict(level=80, score=100))
    for i in range(10):
        b.add(dict(level=10, score=1 + i))
    assert any(x["level"] > 50 for x in b.items)
    assert len(b.items) == 3


def test_forged_digest_rejected():
    payload = b"digest:ALARM"
    tag = mac2(payload)
    assert verify(payload, tag)
    assert not verify(b"digest:ALARN", tag)
    assert not verify(payload, bytes([tag[0] ^ 1]) + tag[1:])


def test_cutoff_before_first_frame():
    samples = make_backlog(random.Random(1))
    r = run_ours(samples, 0.01, random.Random(2), 0.3, 0.08)
    assert r["alarm"] is False and r["value"] == 0


def test_state_carries_across_windows():
    samples = make_backlog(random.Random(1))
    rng = random.Random(3)
    state = {}
    run_ours(samples, 0.5, rng, 0.3, 0.08, state=state)
    assert not all(d.done() for d in state["dec"])   # one short window cannot finish tier 2
    for _ in range(60):
        run_ours(samples, 0.5, rng, 0.3, 0.08, state=state)
    assert all(d.done() for d in state["dec"])       # progress was kept across windows


if __name__ == "__main__":
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for t in tests:
        t()
        print("ok  ", t.__name__)
    print(f"{len(tests)} tests passed")
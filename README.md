# Short Window Protocol - simulator (HackerTown Track 1, PS2)

Python simulation of a protocol for flood-gauge nodes that get a short window to a passing bus.
Everything here is simulated: independent frame loss, fixed 80 ms frame airtime, 60-sample backlog per node.
It is not tested on real radios.

Live demo: https://navyavtu2207-ctrl-hacker-town-the-short-window-app-gcy0ly.streamlit.app

## What it does
- Scores each sample: EWMA surprise x class weight, decayed by age. Older spikes are demoted if the newest reading is normal.
- Sends the top-priority sample first in a small alarm digest, repeated 3 times.
- Sends the rest as an LT fountain stream, so the sender needs no ACKs.
- Baselines: FIFO+ARQ (with and without a 2 s handshake), Score+ARQ, Priority+ARQ.

## Run it
    python -m pip install -r requirements.txt
    python tests.py
    python tracelib.py
    python sim.py
    python -m streamlit run app.py

The dashboard has two pages: the main simulator, and "Visual timeline", which draws every frame of one drain
(sent, lost, waiting, cutoff) and how the value of each reading falls with age.
`python tracelib.py` checks that the timeline pictures give exactly the same results as sim.py (1200 random comparisons).

## Results (30% loss, the spec)
- FIFO+ARQ delivers about 0% of flood alarms in 1-3 s windows, and 80% at an 8 s window (43% at 8 s if it also needs a 2 s handshake).
- Score+ARQ, Priority+ARQ and our protocol all deliver about 100% of alarms from a 2 s window up. At 30% loss they tie.

## Results (heavy loss)
- At 70% loss and above, the repeated alarm digest delivers about 7-16 points more alarms than a tuned ARQ (0.18 s timeout) in our runs.
- It does not deliver more total value, and at 1 s windows it delivers less.
- Digest ablation (check4.py): with the digest turned off, our protocol is at or below tuned ARQ. The advantage comes from the digest, not the fountain code.

## Assumptions
- ARQ baselines get a working ACK channel with a 0.3 s timeout (0.18 s in the tuned comparison).
- Each drain is simulated separately. Drains do not compete for the radio channel.
- Loss is independent per frame. Real radio loss is usually bursty.

## Known weaknesses
- Stale-alarm scenario: at a 2 s window we deliver 73% of value against 84% for Priority+ARQ, because the bulk tier decodes all-or-nothing.
- Value is dominated by the few flood samples, so any method that sends the top 10 samples scores about 99%.
- The MAC, persistence check and locked buffer (sensor.py) are unit-tested but not wired into the simulation.
- Not built: MQTT bridge, clock-drift test, learned digest table.

## Files
lt.py (LT code), sim.py (simulation), sensor.py (MAC, alarm check, buffer), tests.py (7 tests),
app.py (dashboard), pages/1_Visual_timeline.py (frame-by-frame timeline page), tracelib.py (traced runs and self-check),
stress.py, check*.py, chart2.py (the experiments behind the claims).
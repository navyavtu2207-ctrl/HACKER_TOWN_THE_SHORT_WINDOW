import random
import pandas as pd
import streamlit as st
import sim
import tracelib

st.set_page_config(page_title="Visual timeline", layout="wide")
st.title("Visual timeline - watch one drain talk to the bus")
st.markdown(
    "One drain holds 60 readings and has a short window to send them. "
    "Change the controls on the left and the picture updates by itself.")

with st.expander("How to read this page", expanded=True):
    st.markdown(
        "- **Top rows:** one row per method. Each box is one frame on the radio. "
        "Green = received, red = lost, grey = the sender is waiting.\n"
        "- **Red dashed line:** the bus leaves. Anything after it is wasted.\n"
        "- **Gold border / star:** a frame carrying a still-valid alarm, and the moment it arrives.\n"
        "- **FIFO** sends the oldest readings first, so the alarm is at the end of the queue.\n"
        "- **Priority+ARQ** sends the most important frame first, then waits for an ACK after every frame.\n"
        "- **Ours** sends the top reading three times without waiting, then streams the rest as coded frames. "
        "Coded frames are only useful once enough of them arrive, so the tier is decoded as a whole.\n"
        "- **Time validity (bottom):** a reading's priority falls with age, and an old spike is demoted "
        "if the newest reading is normal. Try Scenario = stale to see an old alarm lose its value.")

with st.sidebar:
    st.header("Controls")
    W = st.slider("Window length (s)", 1.0, 8.0, 2.0, 0.5)
    loss = st.slider("Frame loss", 0.0, 0.9, 0.3, 0.05)
    air = st.slider("Frame airtime (s)", 0.02, 0.30, 0.08, 0.01)
    scenario = st.radio("Scenario", ["flood", "stale"])
    seed = st.number_input("Drain number (random seed)", 1, 9999, 1,
                           help="Each number gives a different random drain and different radio luck.")
    chosen = st.multiselect("Methods to compare", tracelib.NAMES,
                            default=[tracelib.NAMES[0], tracelib.NAMES[2], tracelib.NAMES[3]])

if not chosen:
    st.info("Pick at least one method in the sidebar.")
    st.stop()

seed = int(seed)
samples = sim.make_backlog(random.Random(seed), scenario=scenario)
runs, checks = [], []
for name in chosen:
    ev, got, res = tracelib.run_method(name, samples, W, seed, loss, air)
    ref = tracelib.sim_method(name, samples, W, seed, loss, air)
    runs.append((name, ev, got, res))
    checks.append(tracelib.same(res, ref))

cols = st.columns(len(runs))
for col, (name, ev, got, res) in zip(cols, runs):
    if scenario == "stale":
        headline = "no active alarm"
    elif res["alarm"]:
        headline = f"alarm at {res['t']:.2f} s"
    else:
        headline = "ALARM MISSED"
    col.metric(name, headline, f"value {100 * res['value']:.0f}%", delta_color="off")

if all(checks):
    st.caption("Check passed: these pictures give the same numbers as the simulator in sim.py "
               "for the same seed.")
else:
    st.warning("Mismatch between this picture and sim.py. Do not trust this page.")
if scenario == "stale":
    st.warning("Stale scenario: the flood ended long ago, so there is no valid alarm. "
               "Compare the value numbers and the bottom charts.")

st.pyplot(tracelib.draw(samples, W, runs), use_container_width=True)

with st.expander("Every event, with exact times"):
    for name, ev, got, res in runs:
        st.markdown(f"**{name}**")
        st.dataframe(pd.DataFrame([{
            "start (s)": round(e["t0"], 3), "end (s)": round(e["t1"], 3),
            "what": e["kind"], "label": e.get("label", ""),
            "received": e.get("ok", None)} for e in ev]), hide_index=True)

st.subheader("One drain can be lucky or unlucky - repeat many times")
N = st.select_slider("Number of random drains", [50, 100, 200], 100)
if st.button("Repeat with these settings"):
    hits = {n: 0 for n in chosen}
    vals = {n: 0.0 for n in chosen}
    with st.spinner("Running..."):
        for s in range(1, N + 1):
            smp = sim.make_backlog(random.Random(s), scenario=scenario)
            for n in chosen:
                r = tracelib.run_method(n, smp, W, s, loss, air)[2]
                hits[n] += 1 if r["alarm"] else 0
                vals[n] += r["value"]
    st.dataframe(pd.DataFrame([{
        "Method": n,
        "Alarms delivered %": round(100 * hits[n] / N, 1),
        "Value delivered %": round(100 * vals[n] / N, 1)} for n in chosen]), hide_index=True)
    st.caption("Same simulator logic as the main page. With only 50-200 drains, "
               "differences of a few points are noise.")
import streamlit as st
import pandas as pd
from sim import experiment

st.set_page_config(page_title="Short Window Protocol", layout="wide")
st.title("Short Window Protocol - simulator")
st.caption("All results are simulated: independent frame loss, fixed airtime, "
           "60-sample backlog, ARQ gets a working ACK channel with a 0.3 s timeout "
           "(a tuned 0.18 s timeout narrows the gap; see the loss chart).")

with st.sidebar:
    W = st.slider("Window length (s)", 1.0, 8.0, 2.0, 0.5)
    loss = st.slider("Frame loss", 0.0, 0.9, 0.3, 0.05)
    air = st.slider("Frame airtime (s)", 0.02, 0.30, 0.08, 0.01)
    nodes = st.slider("Nodes", 20, 200, 100, 20)
    scenario = st.radio("Scenario", ["flood", "stale"])
    ack_loss = st.checkbox("ACK frames can be lost (ARQ)", True)
    seed = st.number_input("Random seed", 1, 9999, 1)
    run = st.button("Run simulation")

if run:
    with st.spinner("Simulating..."):
        r = experiment(lambda rng: W, nodes=nodes, trials=2, loss=loss, air=air,
                       seed=int(seed), scenario=scenario, ack_loss=ack_loss)
    df = pd.DataFrame([{
        "Method": m,
        "Alarms delivered %": round(v["alarm"], 1),
        "Value delivered %": round(v["value"], 1),
        "Median time to alarm (s)": None if v["t"] is None else round(v["t"], 2),
    } for m, v in r.items()])
    if scenario == "stale":
        st.warning("Stale scenario: no active alarm exists, so the alarm column is meaningless. Read the value column.")
    st.dataframe(df, hide_index=True)
    st.bar_chart(df.set_index("Method")[["Alarms delivered %", "Value delivered %"]], stack=False)
else:
    st.info("Choose settings in the sidebar, then press Run simulation.")
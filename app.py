import streamlit as st
import pandas as pd
from sim import experiment


st.set_page_config(page_title="Short Window Protocol", layout="wide")
st.title("Short Window Protocol - simulator")
st.caption("All results are simulated: independent frame loss, fixed airtime, "
           "60-sample backlog, ARQ gets a working ACK channel with a 0.3 s timeout "
           "(a tuned 0.18 s timeout narrows the gap; see the loss chart).")


st.markdown(
    "200 flood gauges in storm drains. A bus passes for only 3-8 seconds. "
    "About 30% frames are lost. Question: does the flood alarm reach the bus before it leaves?"
)


with st.expander("1. What is the problem in plain words?"):
    st.markdown(
        "- Each drain stores 60 water readings, 1 per minute.\n"
        "- Normal level is ~10 cm. Flood jumps to 50-130 cm in last 6 readings.\n"
        "- Bus gives a 1-byte beacon, then a 3-8 s window. Frame = 24 bytes, ~80 ms airtime.\n"
        "- About 30% frames are lost. Alarm must arrive before cutoff.\n"
        "- FIFO sends oldest first, so alarm is at the back and misses the bus.\n"
        "- In this simulator each drain is run one at a time with its own bus window. "
        "Drains do not compete for the radio channel."
    )


with st.expander("2. How does our protocol work? 5 steps"):
    st.markdown(
        "1. SCORE: surprise = |actual - predicted| x weight. Predicted by EWMA.\n"
        "2. FRESHNESS: priority = score x exp(-age/600). Old spike demoted if newest reading is normal.\n"
        "3. DIGEST FIRST: top sample sent 3 times blindly, no ACK wait. This is what wins at heavy loss.\n"
        "4. FOUNTAIN REST: remaining samples as LT codes. Sender never waits. Receiver needs enough "
        "useful coded frames: about 1.2k on average for k data frames, sometimes many more.\n"
        "5. RESUME: decoder state kept, next bus continues where last left off."
    )


with st.expander("3. What are the 5 methods in the table?"):
    st.markdown(
        "- FIFO+ARQ (2 s handshake): oldest first + 2 s handshake. Should be worst.\n"
        "- FIFO+ARQ (no handshake): oldest first, no handshake. Still bad.\n"
        "- Score+ARQ: biggest surprise first, no age decay.\n"
        "- Priority+ARQ: biggest priority first, with age decay. Our strongest rival.\n"
        "- Ours (digest+fountain): priority first + digest x3 + fountain, no ACK wait."
    )


with st.expander("4. How to read results? 30-second guide"):
    st.markdown(
        "- Press Run simulation. FIFO should be ~0%. Others ~100% at loss 0.3.\n"
        "- Alarms delivered % = % of floods where bus learned the alarm in time.\n"
        "- Value delivered % = % of important data delivered. Flood samples count most.\n"
        "- Median time to alarm = when alarm arrived. None = no alarm arrived.\n"
        "- Now set Frame loss to 0.70 and Run again. Ours should beat Priority+ARQ on alarms.\n"
        "- Try Scenario = stale. No active flood. Read Value column only, Alarm column is meaningless there."
    )


with st.sidebar:
    st.header("Controls")
    W = st.slider("Window length (s) - bus contact time", 1.0, 8.0, 2.0, 0.5,
                  help="How long the bus is in range. Spec says 3-8 s. Short = harder.")
    loss = st.slider("Frame loss - how bad is the radio?", 0.0, 0.9, 0.3, 0.05,
                     help="Chance each frame is lost. Spec says 0.3. 0.7+ is heavy stress.")
    air = st.slider("Frame airtime (s) - time per frame", 0.02, 0.30, 0.08, 0.01,
                    help="80 ms default. Bigger = fewer frames fit in window.")
    nodes = st.slider("Nodes - how many drains?", 20, 200, 100, 20,
                      help="Number of simulated drains. Each drain is simulated separately "
                           "(they do not share the radio channel). More = smoother average, slower run.")
    scenario = st.radio("Scenario - what is happening?", ["flood", "stale"])
    st.caption("flood = happening now. stale = flood 34 min ago, now normal.")
    ack_loss = st.checkbox("ACK frames can be lost (ARQ)", True,
                           help="If ticked, ARQ return ACKs can also be lost. Untick = most generous to ARQ.")
    seed = st.number_input("Random seed - repeat same test", 1, 9999, 1,
                           help="Same seed = same numbers. Change to test another random case.")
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
        st.warning("Stale scenario: no active alarm exists, so Alarm column is meaningless. Read Value column only.")


    st.subheader("Result table")
    st.dataframe(df, hide_index=True)


    st.subheader("Result chart - higher is better, 100 is perfect")
    st.bar_chart(df.set_index("Method")[["Alarms delivered %", "Value delivered %"]], stack=False)


    try:
        fifo = r["FIFO+ARQ (no handshake)"]["alarm"]
        prio = r["Priority+ARQ"]["alarm"]
        prio_v = r["Priority+ARQ"]["value"]
        ours_a = r["Ours (digest+fountain)"]["alarm"]
        ours_v = r["Ours (digest+fountain)"]["value"]
        if scenario == "flood":
            if fifo < 5 and ours_a > 90:
                st.success(f"Takeaway: ordering wins. FIFO gets {fifo:.0f}% alarms, Ours gets {ours_a:.0f}%. "
                           "Sending oldest first misses the bus.")
            if abs(ours_a - prio) < 4:
                st.info(f"At this loss, Ours ({ours_a:.0f}%) ties Priority+ARQ ({prio:.0f}%). "
                        "Digest matters only when loss is heavy. Try loss 0.7.")
            elif ours_a > prio + 4:
                st.success(f"At heavy loss, Ours leads {ours_a:.0f}% vs {prio:.0f}% on alarms. "
                           f"On value it is {ours_v:.0f}% vs {prio_v:.0f}%. We win alarms, not always value.")
            elif prio > ours_a + 4:
                st.warning(f"Here Priority+ARQ leads {prio:.0f}% vs {ours_a:.0f}%. Honest result - report it.")
    except Exception:
        pass


    st.caption("Time to alarm None means no alarm arrived in that run. "
               "Small differences of 2-3 points are noise from only 2 trials.")
else:
    st.info("Choose settings on the left, then press Run simulation. Start with defaults, then try loss 0.7.")


st.markdown("---")
st.caption("Limitations, honestly: simulated only, not real LoRa. Independent loss. "
           "Each drain is simulated separately, with no shared-channel contention between drains. "
           "MAC + buffer are unit-tested in tests.py, not wired into net sim. "
           "No MQTT, no clock-drift test. At 30% loss we tie tuned ARQ. Digest x3 wins alarms at 70%+ loss, not value.")
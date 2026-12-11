import json

import streamlit as st

import core

st.set_page_config(page_title="Signal Desk: stock research for beginners", layout="wide")
st.title("Signal Desk")
st.write("Research an Indian stock in four steps: enter your key and an NSE symbol in the "
         "sidebar, press Run research, read the summary, then check the evidence.")
st.warning("Education and research only. Not investment advice. Paper trades only. "
           "No returns are promised. Markets can cause losses.")


def secret(name):
    try:
        return st.secrets.get(name, "")
    except Exception:
        return ""


with st.sidebar:
    key = secret("GEMINI_API_KEY") or st.text_input("Gemini API key", type="password",
        help="Get a key from Google AI Studio. It is not saved by this app.")
    ticker = core.normalise_ticker(st.text_input(
        "NSE stock symbol", "RELIANCE", help="Example: RELIANCE, TCS or INFY"))
    language = st.selectbox("Explain in", ["English", "Hindi", "Hinglish"],
                            help="Language of the plain explanation")
    capital = st.number_input("Paper capital (₹)", 10000, 10_000_000, 100000, 10000,
                              help="Pretend money. No real trades are made.")
    run = st.button("Run research", type="primary")

st.session_state.setdefault("added", [])
st.session_state.setdefault("portfolio", {})

with st.expander("Add an item to the feed (rate hike, rumour, document)"):
    with st.form("add", clear_on_submit=True):
        text = st.text_area("News or document text")
        url = st.text_input("Source URL (optional)")
        add = st.form_submit_button("Add and re-run")
    if add and text.strip():
        n = len(st.session_state.added) + 1
        st.session_state.added.append({
            "id": f"U{n}", "kind": "user", "title": text.strip()[:90], "text": text.strip(),
            "url": url.strip(), "official": core.is_official(url.strip())})
    st.caption(f"{len(st.session_state.added)} item(s) added.")
    if st.button("Clear added items"):
        st.session_state.added = []

if run or add:
    if not key:
        st.error("Enter a Gemini API key in the sidebar.")
        st.stop()
    try:
        with st.status("Working...") as status:
            status.write("Fetching data")
            if run or st.session_state.get("ticker") != ticker:
                st.session_state.data = core.fetch_sources(ticker)
                st.session_state.ticker = ticker
            sources, hist = st.session_state.data
            ask = core.make_llm(key)
            status.write("Checking for manipulation")
            trusted, rejected = core.screen(ask, ticker, sources + st.session_state.added)
            status.write("Agents are debating")
            views, verdict, dropped = core.debate(ask, ticker, trusted, language)
            status.update(label="Done", state="complete")
        previous = st.session_state.get("result")
        before = (previous["verdict"]["probability_beat_nifty_4w"]
                  if previous and previous["ticker"] == ticker else None)
        st.session_state.result = dict(
            ticker=ticker, trusted=trusted, rejected=rejected, views=views,
            verdict=verdict, dropped=dropped, close=hist["Close"], before=before)
    except Exception as err:
        st.error(str(err))

r = st.session_state.get("result")
if not r:
    st.info("Enter a symbol and press Run research.")
    st.stop()

p = r["verdict"]["probability_beat_nifty_4w"]
st.subheader(r["ticker"])
st.metric("Chance of beating Nifty 50 in 4 weeks", f"{p}%",
          None if r["before"] is None else f"{p - r['before']:+d} points since last run")
st.caption("A model estimate that has not been back-tested.")
st.write(r["verdict"].get("thesis", ""))
st.write("**What would change this view:** " + str(r["verdict"].get("what_would_change_my_mind", "")))
close = r["close"]
st.subheader("Price over the last year")
st.line_chart(close, x_label="Date", y_label="Closing price (INR)")
move = "rose" if close.iloc[-1] >= close.iloc[0] else "fell"
st.write(f"Text summary of the chart: the closing price {move} from "
         f"₹{close.iloc[0]:,.2f} to ₹{close.iloc[-1]:,.2f}. Lowest ₹{close.min():,.2f}, "
         f"highest ₹{close.max():,.2f}.")
with st.expander("View price data as a table"):
    st.dataframe(close.rename("Closing price (INR)"))

debate_tab, shield_tab, risk_tab, source_tab = st.tabs(
    ["Debate", f"Rejected ({len(r['rejected'])})", "Paper portfolio", "Sources"])

with debate_tab:
    for name, claims in r["views"].items():
        st.subheader(f"{name} view")
        if not claims:
            st.write("No verified claims from this agent.")
        for c in claims:
            st.write(f"- {c['claim']}")
            link = f" ([Open source {c['source_id']} for this quote]({c['url']}))" if c["url"] else f" ({c['source_id']})"
            st.caption(f"“{c['quote']}”{link}")
    st.caption(f"{len(r['dropped'])} claim(s) removed: quote not found in the cited source.")

with shield_tab:
    for s in r["rejected"]:
        st.error(f"Rejected source {s['id']}: {s['title']}\n\nReason: {s['reason']}")
    if not r["rejected"]:
        st.success("Nothing rejected in this run.")

with risk_tab:
    held = st.session_state.portfolio
    info = next((s["text"] for s in r["trusted"] if s["kind"] == "fundamentals"), "")
    sector = info.split("Sector: ")[1].split(".")[0] if "Sector: " in info else "Unknown"
    used = sum(h["value"] for t, h in held.items()
               if h["sector"] == sector and t != r["ticker"]) / capital
    plan = core.risk_plan(r["close"], p, capital, used)
    a, b, c = st.columns(3)
    a.metric("Position size", f"{plan['weight']:.1%}", f"{plan['shares']} shares")
    b.metric("Yearly volatility", f"{plan['volatility']:.0%}")
    c.metric("Worst fall in 1 year", f"{plan['max_drawdown']:.0%}")
    st.write(f"Limits: 10% per stock, 25% per sector ({sector}). "
             f"Stress test: a 20% fall loses about ₹{plan['stress_loss']:,.0f}.")
    if p <= 50:
        st.info("No position suggested: the estimate is 50% or below, so the model sees no edge.")
    elif plan["shares"] == 0:
        st.info("The suggested position is too small to buy even one share with this paper capital.")
    if sector == "Unknown":
        st.caption("Sector data was not available from Yahoo Finance, so all such stocks share one sector limit.")
    if st.button("Add to paper portfolio", disabled=plan["shares"] == 0):
        held[r["ticker"]] = {"sector": sector, "shares": plan["shares"], "value": plan["value"]}
    if held:
        st.table([{"stock": t, **h} for t, h in held.items()])

with source_tab:
    for s in r["trusted"]:
        title = s["title"].replace("[", "(").replace("]", ")")
        st.markdown(f"**{s['id']}** " + (f"[{title}]({s['url']})" if s["url"] else title))
        st.caption(s["text"])
    st.download_button("Download report (JSON)", json.dumps(
        {k: v for k, v in r.items() if k != "close"}, default=str, indent=2), "report.json")

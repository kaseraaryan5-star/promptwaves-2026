# Signal Desk
A small multi-agent research desk for Indian stocks, built during PromptWaves 2026.

**Education and research only. Not investment advice. Paper trades only.**

## What it does
- Bull, Bear and Risk officer agents debate; a judge gives a probability.
- A claim is shown only if its quote is found in the cited source.
- Rules and a model check reject hype, hidden instructions and unverified allegations.
- Add a news item or document and re-run the analysis.
- Paper portfolio with position and sector limits.

## Limits
- News is read from headlines only. Company filings are not parsed yet.
- Citation check confirms the quote exists, not that it proves the claim.
- The probability is not back-tested.

## Run
    pip install -r requirements.txt
    streamlit run app.py

Set `GEMINI_API_KEY` in `.streamlit/secrets.toml` or type it in the sidebar. Never commit it.

## Data sources
Yahoo Finance (via yfinance), Google News RSS.

## Models and tools
Google Gemini API. Streamlit. Code written with the help of an AI assistant (Claude).

## Tests
    pip install pytest
    python -m pytest -q

Tests use a fake model, so they need no API key or network. They cover ticker handling,
manipulation rules, source screening, quote verification, probability limits, risk limits
and page loading.

## Accessibility
- Every input has a text label and help text.
- The price chart has a text summary and a data table.
- Results and rejections are stated in words, not by colour alone.
- Explanations are available in English, Hindi or Hinglish.
- Not yet tested with a screen reader.

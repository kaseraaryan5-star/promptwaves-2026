# Signal Desk

A multi-agent research desk and quantitative API for Indian stocks — combining **source screening**, **prompt-injection blocking**, **quote verification**, **SSE streaming**, **multi-ticker screening**, and **deterministic backtesting**. Built solo during PromptWaves 2026.

> **Education and research only. Not investment advice. Paper trades only.**

**Live demo:** [Open Signal Desk](https://promptwaves-2026-mmnpxmy64hjmavzwpqlzzs.streamlit.app/)

## Demo

https://github.com/user-attachments/assets/5ad3c926-d869-4f4b-b609-d9840e923c02

[result.png]

Hidden instructions inside a source are automatically rejected before reaching the debate agents:

[rejected.png]

## Architecture

```mermaid
flowchart LR
  A[Ticker / Headlines / Docs] --> B[Source Screening<br/>rules + model check]
  B -->|Rejected| R[Rejected Tab]
  B -->|Clean| C[Bull / Bear / Risk<br/>Debate Agents]
  C --> D[Quote Verification<br/>exact substring check]
  D --> E[Judge<br/>bounded probability]
  E --> F[Paper Portfolio<br/>position & sector limits]
```

1. Fetches historical prices (Yahoo Finance via `yfinance`) and news headlines (Google News RSS) for a ticker.
2. **Source screening (`core.py`)** runs deterministic rules and a model check to reject hype, hidden instructions (prompt injections), and unverified allegations.
3. **Bull**, **Bear**, and **Risk officer** agents debate from surviving sources and attach a direct quote to every claim.
4. **Quote verification** drops any claim whose cited quote is missing from its source.
5. The **Judge** synthesizes surviving arguments into a bounded probability, and paper trades enforce position and sector limits.

## Key Features (v2 & v3)

- **Async FastAPI Backend (`api.py`):** Non-blocking `/research`, `/research/stream`, `/screen`, `/v3/screen`, `/v3/backtest`, and `/stats` routes using `asyncio.to_thread`.
- **SSE Pipeline Streaming (`POST /research/stream`):** Real-time progress events (`fetch` → `screen` → `debate` → `done`).
- **Upstash Redis Cache (`cache.py`):** Caches `(ticker, language, capital)` research reports with automatic fallback when Redis is unavailable.
- **Rate Limiting & Observability (`middleware.py`):** Sliding-window per-IP `429` protection and structured JSON request logs (`X-Request-ID`).
- **Multi-Ticker Batch Screener (`POST /v3/screen`, `quant_engine.py`):** Ranks watchlists by annualized Sharpe ratio and total return, allocating inverse-volatility position weights capped by `max_single_weight`.
- **Deterministic Strategy Backtester (`POST /v3/backtest`, `quant_engine.py`):** Simulates SMA crossover strategies with deterministic equity curves, win-rate tracking, annualized Sharpe ratio, and max drawdown.
- **Accessibility & Languages:** English, Hindi, and Hinglish explanations; labeled inputs with help text; text summary + data table backing the price chart; text-based status indicators (not color alone).

## Quickstart

### Streamlit UI

```bash
pip install -r requirements.txt
streamlit run app.py
```

Set `GEMINI_API_KEY` in `.streamlit/secrets.toml` or enter it in the sidebar. Never commit API keys.

### FastAPI Server

```bash
uvicorn api:app --port 8000
```

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/research` | `POST` | Run full multi-agent research pipeline |
| `/research/stream` | `POST` | Stream live pipeline progress via SSE |
| `/screen` / `/v3/screen` | `POST` | Multi-ticker Sharpe ranking & inverse-volatility weighting |
| `/v3/backtest` | `POST` | Deterministic SMA crossover backtest with equity curve |
| `/stats` | `GET` | Runtime telemetry & cache metrics |

### Docker Compose

```bash
docker-compose up --build
```

## Testing (28 Automated Pytest CI Checks)

Tests use a fake model so they require **no API key or network**, covering ticker handling, manipulation rules, prompt-injection screening, quote verification, probability bounds, risk limits, SSE streaming, Redis caching, multi-ticker screening, strategy backtesting, and UI page loading.

```bash
pip install pytest
python -m pytest -q
```

## Known Limitations

- News ingestion reads headlines only; full company filings are not parsed yet.
- Quote verification confirms the quote exists in the source text, not semantic entailment.
- Judge probabilities are not back-tested against live market outcomes.
- Not yet tested with a screen reader.

## Project Layout

```text
app.py               Streamlit UI (live demo)
api.py               Async FastAPI routes (v1/v2/v3)
core.py              Multi-agent debate, screening, quote verification, risk limits
quant_engine.py      Multi-ticker screener & deterministic SMA backtester
cache.py             Upstash Redis caching with fallback
middleware.py        Sliding-window rate limiting & structured JSON logs
test_*.py            28 Pytest CI checks (core, app, API, quant)
Dockerfile / docker-compose.yml
```

## Author

**Aryan Kasera** · [GitHub](https://github.com/kaseraaryan5-star) · [LinkedIn](https://linkedin.com/in/aryan-kasera-ai) · [Portfolio](https://aryan-kasera-ai.netlify.app)

*Data sources: Yahoo Finance (`yfinance`), Google News RSS. Model: Google Gemini API. Built with assistance from Claude.*
from fastapi.testclient import TestClient
from api import app

client = TestClient(app)

def test_v3_multi_ticker_screener():
    payload = {
        "universe": [
            {"ticker": "TCS.NS", "prices": [3800, 3840, 3890, 3950, 4020, 4100]},
            {"ticker": "INFY.NS", "prices": [1500, 1480, 1520, 1470, 1510, 1490]},
        ],
        "max_single_weight": 0.60,
    }
    res = client.post("/v3/screen", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["screened_count"] == 2
    assert data["top_pick"] == "TCS.NS"
    assert data["rankings"][0]["rank"] == 1
    assert data["rankings"][0]["total_return_pct"] > 0

def test_v3_strategy_backtest():
    payload = {
        "ticker": "RELIANCE.NS",
        "prices": [2800, 2810, 2825, 2850, 2890, 2940, 2980, 3030],
        "short_window": 2,
        "long_window": 4,
        "initial_capital": 100000.0,
    }
    res = client.post("/v3/backtest", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["ticker"] == "RELIANCE.NS"
    assert data["final_equity"] >= 100000.0
    assert data["trade_count"] >= 1
    assert len(data["equity_curve"]) == 5

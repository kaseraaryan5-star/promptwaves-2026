"""Deterministic Multi-Ticker Screener & Strategy Backtest Engine (v3.0.0)."""
from __future__ import annotations

import math
from typing import Any, Dict, List


def compute_series_metrics(prices: List[float], risk_free_annual: float = 0.06) -> Dict[str, float]:
    """Compute return, annualized volatility, Sharpe ratio, and max drawdown from closing prices."""
    if len(prices) < 2:
        return {"total_return_pct": 0.0, "annual_vol_pct": 0.0, "sharpe_ratio": 0.0, "max_drawdown_pct": 0.0}

    returns = [(prices[i] - prices[i - 1]) / prices[i - 1] for i in range(1, len(prices)) if prices[i - 1] > 0]
    if not returns:
        return {"total_return_pct": 0.0, "annual_vol_pct": 0.0, "sharpe_ratio": 0.0, "max_drawdown_pct": 0.0}

    total_return = (prices[-1] - prices[0]) / prices[0]
    mean_ret = sum(returns) / len(returns)
    variance = sum((r - mean_ret) ** 2 for r in returns) / max(len(returns) - 1, 1)
    daily_vol = math.sqrt(variance)
    annual_vol = daily_vol * math.sqrt(252)

    rf_daily = risk_free_annual / 252.0
    sharpe = ((mean_ret - rf_daily) / daily_vol * math.sqrt(252)) if daily_vol > 1e-9 else 0.0

    peak = prices[0]
    max_dd = 0.0
    for p in prices:
        if p > peak:
            peak = p
        dd = (peak - p) / peak if peak > 0 else 0.0
        if dd > max_dd:
            max_dd = dd

    return {
        "total_return_pct": round(total_return * 100, 2),
        "annual_vol_pct": round(annual_vol * 100, 2),
        "sharpe_ratio": round(sharpe, 2),
        "max_drawdown_pct": round(max_dd * 100, 2),
    }


def screen_tickers(universe: List[Dict[str, Any]], max_single_weight: float = 0.40) -> Dict[str, Any]:
    """Rank tickers by risk-adjusted momentum (Sharpe) and compute inverse-volatility weights."""
    scored: List[Dict[str, Any]] = []
    inv_vols: List[float] = []

    for item in universe:
        ticker = item["ticker"].upper().strip()
        prices = [float(x) for x in item.get("prices", [])]
        metrics = compute_series_metrics(prices)
        vol = max(metrics["annual_vol_pct"], 1.0)
        inv_vol = 1.0 / vol
        inv_vols.append(inv_vol)
        scored.append({"ticker": ticker, **metrics, "_inv_vol": inv_vol})

    total_inv_vol = sum(inv_vols) or 1.0
    for row in scored:
        raw_w = row.pop("_inv_vol") / total_inv_vol
        row["suggested_weight_pct"] = round(min(raw_w, max_single_weight) * 100, 2)

    ranked = sorted(scored, key=lambda x: (x["sharpe_ratio"], x["total_return_pct"]), reverse=True)
    for idx, row in enumerate(ranked, start=1):
        row["rank"] = idx

    return {
        "screened_count": len(ranked),
        "top_pick": ranked[0]["ticker"] if ranked else None,
        "rankings": ranked,
    }


def run_strategy_backtest(
    ticker: str,
    prices: List[float],
    short_window: int = 3,
    long_window: int = 5,
    initial_capital: float = 100000.0,
) -> Dict[str, Any]:
    """Run a deterministic SMA crossover backtest with equity curve and trade telemetry."""
    if len(prices) <= long_window or short_window >= long_window:
        raise ValueError("Require len(prices) > long_window and short_window < long_window")

    equity = float(initial_capital)
    equity_curve = [round(equity, 2)]
    position = 0  # 1 = long, 0 = flat
    trades = 0
    wins = 0
    entry_price = 0.0

    for i in range(long_window, len(prices)):
        short_sma = sum(prices[i - short_window : i]) / short_window
        long_sma = sum(prices[i - long_window : i]) / long_window
        curr_price = prices[i]
        prev_price = prices[i - 1]

        if position == 1 and prev_price > 0:
            equity *= curr_price / prev_price

        if short_sma > long_sma and position == 0:
            position = 1
            entry_price = curr_price
            trades += 1
        elif short_sma <= long_sma and position == 1:
            position = 0
            if curr_price > entry_price:
                wins += 1

        equity_curve.append(round(equity, 2))

    if position == 1 and prices[-1] > entry_price:
        wins += 1

    metrics = compute_series_metrics(equity_curve)
    win_rate = round((wins / trades) * 100, 2) if trades > 0 else 0.0

    return {
        "ticker": ticker.upper().strip(),
        "initial_capital": round(initial_capital, 2),
        "final_equity": round(equity, 2),
        "trade_count": trades,
        "win_rate_pct": win_rate,
        **metrics,
        "equity_curve": equity_curve,
    }

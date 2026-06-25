"""指标计算：收益率 / 做T次数 / 回撤 / 超额 等。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .backtester import BacktestResult


def compute_metrics(result: BacktestResult) -> dict:
    """根据回测结果计算综合指标。返回 dict，键名见下文。"""
    de = result.daily_equity
    if de is None or de.empty:
        return {}

    sells = [t for t in result.trades if t.side == "sell"]
    buys = [t for t in result.trades if t.side == "buy"]

    total_pnl = sum(t.pnl for t in sells)
    t_count = len(sells)
    avg_pnl = total_pnl / t_count if t_count else 0.0
    max_pnl = max((t.pnl for t in sells), default=0.0)
    min_pnl = min((t.pnl for t in sells), default=0.0)

    initial = result.initial_cash
    final = result.final_total
    total_return = (final - initial) / initial if initial else 0.0

    n_days = (de.index[-1] - de.index[0]).days or 1
    annual_return = (1 + total_return) ** (365 / n_days) - 1

    eq = de["total_assets"]
    peak = eq.cummax()
    drawdown = (eq - peak) / peak
    max_drawdown = float(drawdown.min())

    daily_ret = eq.pct_change().dropna()
    sharpe = float(daily_ret.mean() / daily_ret.std() * np.sqrt(252)) if daily_ret.std() > 0 else 0.0

    close_first = float(de["close"].iloc[0])
    close_last = float(de["close"].iloc[-1])
    benchmark_return = (close_last - close_first) / close_first if close_first else 0.0
    excess_return = total_return - benchmark_return

    if result.pending_buys:
        holding_qty = sum(t.qty for t in result.pending_buys.values())
        avg_cost = sum(t.price * t.qty for t in result.pending_buys.values()) / holding_qty
        unrealized_pnl = (close_last - avg_cost) * holding_qty
    else:
        avg_cost = 0.0
        unrealized_pnl = 0.0

    triggered_levels = {t.grid_index for t in result.trades}
    grid_hit_rate = len(triggered_levels) / result.config.grids if result.config.grids else 0.0

    return {
        "initial_capital": initial,
        "final_total_assets": final,
        "total_return": total_return,
        "annual_return": annual_return,
        "benchmark_return": benchmark_return,
        "excess_return": excess_return,
        "max_drawdown": max_drawdown,
        "sharpe": sharpe,
        "n_days": n_days,
        "total_pnl": total_pnl,
        "t_count": t_count,
        "buy_count": len(buys),
        "avg_pnl_per_t": avg_pnl,
        "max_pnl_per_t": max_pnl,
        "min_pnl_per_t": min_pnl,
        "holding_qty_end": holding_qty if result.pending_buys else 0,
        "avg_hold_cost": avg_cost,
        "unrealized_pnl": unrealized_pnl,
        "grid_hit_rate": grid_hit_rate,
    }


def format_metrics(metrics: dict) -> pd.DataFrame:
    """把指标 dict 格式化为可读的 DataFrame（中文标签 + 格式化值）。"""
    pct = lambda x: f"{x*100:.2f}%"
    money = lambda x: f"{x:,.2f}"
    rows = [
        ("初始资金", money(metrics["initial_capital"])),
        ("期末总资产", money(metrics["final_total_assets"])),
        ("总收益率", pct(metrics["total_return"])),
        ("年化收益率", pct(metrics["annual_return"])),
        ("基准(单纯持有)收益", pct(metrics["benchmark_return"])),
        ("超额收益", pct(metrics["excess_return"])),
        ("最大回撤", pct(metrics["max_drawdown"])),
        ("Sharpe 比率", f"{metrics['sharpe']:.2f}"),
        ("回测天数", f"{metrics['n_days']}"),
        ("做T次数（卖出次数）", f"{metrics['t_count']}"),
        ("买入次数", f"{metrics['buy_count']}"),
        ("总套利收益", money(metrics["total_pnl"])),
        ("平均单次套利", money(metrics["avg_pnl_per_t"])),
        ("最大单次套利", money(metrics["max_pnl_per_t"])),
        ("最大单次亏损", money(metrics["min_pnl_per_t"])),
        ("期末持仓股数", f"{metrics['holding_qty_end']}"),
        ("期末持仓均价", money(metrics["avg_hold_cost"])),
        ("期末浮盈亏", money(metrics["unrealized_pnl"])),
        ("网格触发率", pct(metrics["grid_hit_rate"])),
    ]
    return pd.DataFrame(rows, columns=["指标", "值"])

"""Plotly 可视化函数集合。"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .backtester import BacktestResult
from .strategy import _BaseStrategy


def plot_price_with_grids(
    prices: pd.DataFrame,
    strategy: _BaseStrategy,
    result: BacktestResult,
) -> go.Figure:
    """主图：收盘价折线 + 网格线 + 买卖点。"""
    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=prices.index,
        y=prices["close"],
        mode="lines",
        name="收盘价",
        line=dict(color="#888", width=1),
    ))

    for lv in strategy.levels:
        fig.add_hline(
            y=lv.buy_price,
            line=dict(color="rgba(34,139,34,0.35)", width=1, dash="dot"),
            annotation_text=f"买{lv.buy_price}",
            annotation_position="right",
            annotation_font_size=9,
            annotation_font_color="green",
        )
        fig.add_hline(
            y=lv.sell_price,
            line=dict(color="rgba(178,34,34,0.35)", width=1, dash="dot"),
        )

    buy_trades = [t for t in result.trades if t.side == "buy"]
    sell_trades = [t for t in result.trades if t.side == "sell"]

    if buy_trades:
        fig.add_trace(go.Scatter(
            x=[t.date for t in buy_trades],
            y=[t.price for t in buy_trades],
            mode="markers",
            name=f"买入({len(buy_trades)})",
            marker=dict(symbol="triangle-up", size=10, color="green"),
        ))
    if sell_trades:
        fig.add_trace(go.Scatter(
            x=[t.date for t in sell_trades],
            y=[t.price for t in sell_trades],
            mode="markers",
            name=f"卖出({len(sell_trades)})",
            marker=dict(symbol="triangle-down", size=10, color="red"),
        ))

    fig.update_layout(
        title="价格走势与网格线",
        xaxis_title="日期",
        yaxis_title="价格",
        height=500,
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


def plot_equity_vs_baseline(result: BacktestResult) -> go.Figure:
    """资产曲线 vs 单纯持有ETF基准。"""
    de = result.daily_equity
    initial = result.initial_cash

    n_shares_if_hold = initial / de["close"].iloc[0]
    baseline_value = de["close"] * n_shares_if_hold

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=de.index, y=de["total_assets"],
        mode="lines", name="网格策略资产",
        line=dict(color="royalblue", width=2),
    ))
    fig.add_trace(go.Scatter(
        x=de.index, y=baseline_value,
        mode="lines", name="单纯持有ETF",
        line=dict(color="orange", width=2, dash="dash"),
    ))
    fig.update_layout(
        title="资产曲线：网格策略 vs 单纯持有",
        xaxis_title="日期",
        yaxis_title="资产(元)",
        height=400,
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


def plot_holding_qty(result: BacktestResult) -> go.Figure:
    """持仓股数随时间变化。"""
    de = result.daily_equity
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=de.index, y=de["holding_qty"],
        name="持仓股数",
        marker_color="rgba(70,130,180,0.6)",
    ))
    fig.update_layout(
        title="持仓股数变化",
        xaxis_title="日期",
        yaxis_title="股数",
        height=300,
        template="plotly_white",
    )
    return fig


def plot_grid_trigger_heatmap(strategy: _BaseStrategy, result: BacktestResult) -> go.Figure:
    """网格档位触发情况（每档被买入次数）。"""
    from collections import Counter

    counter = Counter(t.grid_index for t in result.trades if t.side == "buy")
    levels = strategy.levels
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=[f"档{lv.index}\n{lv.buy_price}" for lv in levels],
        y=[counter.get(lv.index, 0) for lv in levels],
        marker_color="rgba(60,179,113,0.7)",
        name="触发买入次数",
    ))
    fig.update_layout(
        title="各网格档位买入触发次数",
        xaxis_title="档位",
        yaxis_title="次数",
        height=300,
        template="plotly_white",
    )
    return fig


def plot_pnl_distribution(result: BacktestResult) -> go.Figure:
    """每次做T实现盈亏分布直方图。"""
    pnls = [t.pnl for t in result.trades if t.side == "sell"]
    fig = go.Figure()
    if pnls:
        fig.add_trace(go.Histogram(
            x=pnls,
            nbinsx=40,
            marker_color="rgba(106,90,205,0.7)",
            name="单次套利",
        ))
    fig.update_layout(
        title="做T单次套利盈亏分布",
        xaxis_title="单次套利盈亏(元)",
        yaxis_title="频次",
        height=300,
        template="plotly_white",
    )
    return fig

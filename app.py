"""A股ETF网格交易测算工具 — Streamlit 主入口。

启动：streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from grid_trading import (
    POPULAR_ETFS,
    Backtester,
    DEFAULT_FEE_RATE,
    DEFAULT_MIN_FEE,
    DEFAULT_TRANSFER_FEE_RATE,
    GridConfig,
    build_strategy,
    compute_metrics,
    format_metrics,
    load_etf_daily,
)
from grid_trading.plots import (
    plot_equity_vs_baseline,
    plot_holding_qty,
    plot_grid_trigger_heatmap,
    plot_pnl_distribution,
    plot_price_with_grids,
)

st.set_page_config(page_title="A股ETF网格交易测算", page_icon="📈", layout="wide")


# ---------- 数据加载（缓存） ----------
@st.cache_data(show_spinner="拉取ETF日线数据…")
def _load(symbol: str, start: str, end: str, source: str) -> pd.DataFrame:
    return load_etf_daily(symbol, start, end, source=source)


@st.cache_data(show_spinner="回测中…")
def _run_backtest(
    symbol: str, start: str, end: str, source: str,
    upper: float, lower: float, grids: int, grid_type: str,
    capital: float, base_shares: int,
    fee_rate: float, min_fee: float, transfer_fee_rate: float,
):
    prices = load_etf_daily(symbol, start, end, source=source)
    cfg = GridConfig(
        upper=upper, lower=lower, grids=grids,
        grid_type=grid_type, total_capital=capital, base_shares=base_shares,
    )
    strat = build_strategy(cfg)
    bt = Backtester(
        strat,
        fee_rate=fee_rate, min_fee=min_fee, transfer_fee_rate=transfer_fee_rate,
    )
    result = bt.run(prices)
    metrics = compute_metrics(result)
    return prices, strat, result, metrics


# ---------- 侧边栏配置 ----------
with st.sidebar:
    st.header("📈 标的选择")

    popular_labels = [f"{code} {name}" for code, name in POPULAR_ETFS.items()]
    selected = st.selectbox("常用ETF", popular_labels, index=0)
    default_code = selected.split(" ")[0]
    symbol = st.text_input("ETF代码（6位）", value=default_code).strip()

    today = pd.Timestamp.today().normalize()
    col1, col2 = st.columns(2)
    with col1:
        start_date = st.date_input("起始日期", today - pd.Timedelta(days=730))
    with col2:
        end_date = st.date_input("结束日期", today)

    source = st.radio("数据源", ["sina", "em"], index=0, horizontal=True,
                      help="sina稳定但无复权；em支持复权但易被反爬")

    st.divider()
    st.header("💰 网格参数")

    if symbol:
        try:
            preview_df = _load(symbol, start_date.strftime("%Y%m%d"), end_date.strftime("%Y%m%d"), source)
            lo = float(preview_df["low"].min())
            hi = float(preview_df["high"].max())
            mid = float(preview_df["close"].median())
            st.caption(f"区间价格范围：{lo:.3f} ~ {hi:.3f}，中位价 {mid:.3f}")
            default_lower = round(lo * 0.95, 3)
            default_upper = round(hi * 1.05, 3)
        except Exception as e:
            st.warning(f"无法预加载数据：{e}")
            default_lower, default_upper = 1.0, 2.0
    else:
        default_lower, default_upper = 1.0, 2.0

    lower = st.number_input("网格下界", value=default_lower, min_value=0.001, step=0.05, format="%.3f")
    upper = st.number_input("网格上界", value=default_upper, min_value=0.001, step=0.05, format="%.3f")
    grids = st.number_input("网格档数", value=15, min_value=2, max_value=200, step=1)
    grid_type = st.selectbox("网格类型", ["arith", "geom"],
                             format_func=lambda x: "等差" if x == "arith" else "等比")

    capital = st.number_input("总资金(元)", value=100000.0, min_value=1000.0, step=10000.0)
    base_shares = st.number_input("初始底仓(股)", value=0, min_value=0, step=1000,
                                   help="可留底仓用于首日就能做T；按手平均分到各档位")

    st.divider()
    st.header("🏦 费率设置")
    fee_rate = st.number_input("佣金费率(万)", value=DEFAULT_FEE_RATE * 10000,
                                min_value=0.0, step=0.5, format="%.2f") / 10000
    min_fee = st.number_input("最低佣金(元)", value=DEFAULT_MIN_FEE, min_value=0.0, step=1.0)
    transfer_fee_rate = st.number_input("过户费率(万)", value=DEFAULT_TRANSFER_FEE_RATE * 10000,
                                          min_value=0.0, step=0.1, format="%.2f") / 10000
    st.caption("ETF 免印花税；佣金双边收取。")

    run_btn = st.button("▶ 运行回测", type="primary", use_container_width=True)


# ---------- 主面板 ----------
st.title("A股 ETF 网格交易测算工具")
st.caption("T+1 规则下，统计长时间网格套利数据、做T次数及与单纯持有的收益对比。")

if not run_btn and "first_run" not in st.session_state:
    st.info("👈 在左侧设置参数并点击「运行回测」开始测算。")
    st.stop()

st.session_state["first_run"] = True

try:
    prices, strat, result, metrics = _run_backtest(
        symbol=symbol,
        start=start_date.strftime("%Y%m%d"),
        end=end_date.strftime("%Y%m%d"),
        source=source,
        upper=float(upper), lower=float(lower), grids=int(grids),
        grid_type=grid_type, capital=float(capital), base_shares=int(base_shares),
        fee_rate=float(fee_rate), min_fee=float(min_fee),
        transfer_fee_rate=float(transfer_fee_rate),
    )
except Exception as e:
    st.error(f"回测失败：{e}")
    st.stop()

# 关键指标卡片
st.subheader("📊 关键指标")
m = metrics
c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("总收益率", f"{m['total_return']*100:.2f}%", f"基准 {m['benchmark_return']*100:.2f}%")
c2.metric("年化收益", f"{m['annual_return']*100:.2f}%")
c3.metric("做T次数", f"{m['t_count']}")
c4.metric("总套利", f"{m['total_pnl']:,.0f}元")
c5.metric("最大回撤", f"{m['max_drawdown']*100:.2f}%")
c6.metric("超额收益", f"{m['excess_return']*100:.2f}%")

# 图表
st.subheader("📈 价格与网格")
st.plotly_chart(plot_price_with_grids(prices, strat, result), use_container_width=True)

left, right = st.columns([3, 2])
with left:
    st.plotly_chart(plot_equity_vs_baseline(result), use_container_width=True)
with right:
    st.plotly_chart(plot_pnl_distribution(result), use_container_width=True)

st.subheader("📊 持仓与档位触发")
col_a, col_b = st.columns(2)
with col_a:
    st.plotly_chart(plot_holding_qty(result), use_container_width=True)
with col_b:
    st.plotly_chart(plot_grid_trigger_heatmap(strat, result), use_container_width=True)

# 完整指标表
st.subheader("📋 完整指标")
st.dataframe(format_metrics(metrics), use_container_width=True, hide_index=True)

# 交易明细
st.subheader("📝 交易明细")
trades_df = pd.DataFrame([
    {
        "日期": t.date.date(),
        "方向": "买入" if t.side == "buy" else "卖出",
        "档位": t.grid_index,
        "价格": t.price,
        "股数": t.qty,
        "金额": round(t.price * t.qty, 2),
        "费用": round(t.fee, 2),
        "本次套利": round(t.pnl, 2) if t.side == "sell" else None,
    } for t in result.trades
])
filter_side = st.radio("筛选", ["全部", "买入", "卖出"], horizontal=True)
show_df = trades_df if filter_side == "全部" else trades_df[trades_df["方向"] == filter_side]
st.dataframe(show_df, use_container_width=True, hide_index=True)
st.caption(f"共 {len(trades_df)} 笔交易，其中买入 {len(trades_df[trades_df['方向']=='买入'])} 笔，"
           f"卖出 {len(trades_df[trades_df['方向']=='卖出'])} 笔。")

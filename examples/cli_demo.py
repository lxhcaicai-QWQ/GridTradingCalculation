"""命令行版示例：脱离 Streamlit 也能跑完整回测并输出指标 + matplotlib PNG 图。

用法：
    python examples/cli_demo.py
或：
    python examples/cli_demo.py --symbol 512000 --upper 1.1 --lower 0.85 --grids 20 --type geom
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# macOS / 常见中文字体回退
for _f in ("PingFang SC", "Heiti TC", "Arial Unicode MS", "Microsoft YaHei", "SimHei"):
    try:
        from matplotlib.font_manager import findfont, FontProperties
        if findfont(FontProperties(family=_f), fallback_to_default=False):
            plt.rcParams["font.sans-serif"] = [_f, "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False
            break
    except Exception:
        continue

from grid_trading import (  # noqa: E402
    Backtester,
    GridConfig,
    build_strategy,
    compute_metrics,
    format_metrics,
    load_etf_daily,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A股ETF网格交易回测命令行示例")
    parser.add_argument("--symbol", default="510300", help="6位ETF代码")
    parser.add_argument("--start", default="20230101", help="起始日期 YYYYMMDD")
    parser.add_argument("--end", default="20240601", help="结束日期 YYYYMMDD")
    parser.add_argument("--source", default="sina", choices=["sina", "em"])
    parser.add_argument("--upper", type=float, default=4.5, help="网格上界")
    parser.add_argument("--lower", type=float, default=3.5, help="网格下界")
    parser.add_argument("--grids", type=int, default=15, help="网格档数")
    parser.add_argument("--type", dest="gtype", default="arith", choices=["arith", "geom"])
    parser.add_argument("--capital", type=float, default=100000.0)
    parser.add_argument("--base-shares", type=int, default=0)
    parser.add_argument("--out", default="grid_demo.png", help="输出图片路径")
    args = parser.parse_args(argv)

    print(f"=== 加载 {args.symbol} 数据 ===")
    prices = load_etf_daily(args.symbol, args.start, args.end, source=args.source)
    print(f"  数据行数 {len(prices)}，范围 {prices.index.min().date()} ~ {prices.index.max().date()}")

    cfg = GridConfig(
        upper=args.upper, lower=args.lower, grids=args.grids,
        grid_type=args.gtype, total_capital=args.capital,
        base_shares=args.base_shares,
    )
    strat = build_strategy(cfg)
    bt = Backtester(strat)
    print(f"=== 运行回测：{args.gtype} 网格 {args.grids} 档 ===")
    result = bt.run(prices)
    metrics = compute_metrics(result)

    print("=== 指标 ===")
    print(format_metrics(metrics).to_string(index=False))

    # matplotlib 图：2x2 子图
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    ax1, ax2, ax3, ax4 = axes.flatten()

    ax1.plot(prices.index, prices["close"], color="#888", lw=1, label="close")
    for lv in strat.levels:
        ax1.axhline(lv.buy_price, color="green", alpha=0.25, lw=0.6)
        ax1.axhline(lv.sell_price, color="red", alpha=0.25, lw=0.6, ls="--")
    buys = [t for t in result.trades if t.side == "buy"]
    sells = [t for t in result.trades if t.side == "sell"]
    ax1.scatter([t.date for t in buys], [t.price for t in buys],
                marker="^", color="green", s=30, label=f"buy({len(buys)})")
    ax1.scatter([t.date for t in sells], [t.price for t in sells],
                marker="v", color="red", s=30, label=f"sell({len(sells)})")
    ax1.set_title("价格与网格 + 买卖点")
    ax1.legend(loc="best", fontsize=8)

    de = result.daily_equity
    n_shares = result.initial_cash / de["close"].iloc[0]
    baseline = de["close"] * n_shares
    ax2.plot(de.index, de["total_assets"], label="网格", color="royalblue", lw=1.5)
    ax2.plot(de.index, baseline, label="持有基准", color="orange", lw=1.5, ls="--")
    ax2.set_title(f"资产曲线（网格 {metrics['total_return']*100:.2f}% vs 基准 {metrics['benchmark_return']*100:.2f}%）")
    ax2.legend(loc="best", fontsize=8)

    ax3.bar(de.index, de["holding_qty"], color="steelblue", alpha=0.7, width=1)
    ax3.set_title("持仓股数")

    pnls = [t.pnl for t in sells]
    if pnls:
        ax4.hist(pnls, bins=30, color="mediumpurple", alpha=0.8)
        ax4.set_title(f"做T单次套利分布（n={len(pnls)}）")
        ax4.axvline(0, color="black", lw=0.8)
    else:
        ax4.text(0.5, 0.5, "无卖出", ha="center", va="center", transform=ax4.transAxes)

    plt.tight_layout()
    out_path = Path(args.out)
    plt.savefig(out_path, dpi=120)
    print(f"=== 图表已保存到 {out_path} ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""回测引擎：T+1 约束下的网格交易回测。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

from .constants import DEFAULT_FEE_RATE, DEFAULT_MIN_FEE, DEFAULT_TRANSFER_FEE_RATE
from .strategy import GridConfig, _BaseStrategy


@dataclass
class Trade:
    """单笔交易记录。"""
    date: pd.Timestamp
    side: Literal["buy", "sell"]
    grid_index: int
    price: float
    qty: int
    fee: float
    pnl: float = 0.0


@dataclass
class BacktestResult:
    """回测结果容器。"""
    config: GridConfig
    trades: list[Trade] = field(default_factory=list)
    daily_equity: pd.DataFrame | None = None
    pending_buys: dict[int, Trade] = field(default_factory=dict)
    initial_cash: float = 0.0
    final_total: float = 0.0


class Backtester:
    """网格交易回测引擎。

    约定：
    - 每档网格买入价触发后买入，触及其上一档买入价（=本档卖出价）后卖出。
    - T+1：当日买入次日才能卖出。
    - 每档同时最多持有一笔未卖出的买单（避免反复触发同档位）。
    """

    def __init__(
        self,
        strategy: _BaseStrategy,
        fee_rate: float = DEFAULT_FEE_RATE,
        min_fee: float = DEFAULT_MIN_FEE,
        transfer_fee_rate: float = DEFAULT_TRANSFER_FEE_RATE,
    ) -> None:
        self.strategy = strategy
        self.fee_rate = fee_rate
        self.min_fee = min_fee
        self.transfer_fee_rate = transfer_fee_rate

    def _buy_fee(self, amount: float) -> float:
        return max(amount * self.fee_rate, self.min_fee) + amount * self.transfer_fee_rate

    def _sell_fee(self, amount: float) -> float:
        return max(amount * self.fee_rate, self.min_fee) + amount * self.transfer_fee_rate

    def run(self, prices: pd.DataFrame) -> BacktestResult:
        """跑回测。

        Args:
            prices: 日线 DataFrame，至少含列 high / low / close，index 为日期
        """
        cfg = self.strategy.config
        cash = float(cfg.total_capital)
        pending: dict[int, Trade] = {}
        trades: list[Trade] = []
        equity_rows: list[dict] = []

        initial_cash = cash
        first_date = prices.index[0]

        # ---- 底仓初始化：将 base_shares 平均拆到各档位作为"虚拟持仓"，date 设为首日前一天以满足 T+1 ----
        if cfg.base_shares > 0:
            pre_date = first_date - pd.Timedelta(days=1)
            per_grid = max((cfg.base_shares // cfg.grids // 100) * 100, 100)
            assigned = 0
            for lv in self.strategy.levels:
                if assigned + per_grid > cfg.base_shares:
                    break
                fake_buy = Trade(
                    date=pre_date,
                    side="buy",
                    grid_index=lv.index,
                    price=lv.buy_price,
                    qty=per_grid,
                    fee=0.0,
                )
                pending[lv.index] = fake_buy
                assigned += per_grid

        for day, row in prices.iterrows():
            high = float(row["high"])
            low = float(row["low"])
            close = float(row["close"])

            # ---- 1) 卖出：遍历已持仓（从高到低更接近"先卖高档获利"的常见做法） ----
            for grid_index in sorted(pending.keys(), reverse=True):
                buy_trade = pending[grid_index]
                if buy_trade.date == day:
                    continue  # T+1：当日买入不可卖
                level = self.strategy.levels[grid_index]
                sell_price = level.sell_price
                if high >= sell_price:
                    qty = buy_trade.qty
                    amount = sell_price * qty
                    fee = self._sell_fee(amount)
                    buy_fee_at_buy = buy_trade.fee
                    pnl = (sell_price - buy_trade.price) * qty - fee - buy_fee_at_buy
                    trades.append(Trade(
                        date=day,
                        side="sell",
                        grid_index=grid_index,
                        price=sell_price,
                        qty=qty,
                        fee=fee,
                        pnl=pnl,
                    ))
                    cash += amount - fee
                    del pending[grid_index]

            # ---- 2) 买入：从低档到高档逐档尝试 ----
            for level in self.strategy.levels:
                if level.index in pending:
                    continue
                if low <= level.buy_price:
                    qty = level.qty_per_trade
                    amount = level.buy_price * qty
                    fee = self._buy_fee(amount)
                    if cash < amount + fee:
                        continue
                    trades.append(Trade(
                        date=day,
                        side="buy",
                        grid_index=level.index,
                        price=level.buy_price,
                        qty=qty,
                        fee=fee,
                    ))
                    cash -= amount + fee
                    pending[level.index] = trades[-1]

            # ---- 3) 记录日终资产 ----
            position_value = sum(t.price * t.qty for t in pending.values())
            equity_rows.append({
                "date": day,
                "cash": cash,
                "position_value": position_value,
                "holding_qty": sum(t.qty for t in pending.values()),
                "total_assets": cash + position_value,
                "close": close,
            })

        daily_equity = pd.DataFrame(equity_rows).set_index("date")
        result = BacktestResult(
            config=cfg,
            trades=trades,
            daily_equity=daily_equity,
            pending_buys=pending,
            initial_cash=initial_cash,
            final_total=(daily_equity["total_assets"].iloc[-1] if not daily_equity.empty else initial_cash),
        )
        return result

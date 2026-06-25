"""网格策略层：等差/等比两种类型。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass
class GridConfig:
    """网格配置。"""
    upper: float
    lower: float
    grids: int
    grid_type: Literal["arith", "geom"]
    total_capital: float
    base_shares: int = 0

    def __post_init__(self) -> None:
        if self.upper <= self.lower:
            raise ValueError(f"上界 {self.upper} 必须大于下界 {self.lower}")
        if self.grids < 2:
            raise ValueError(f"网格数 {self.grids} 必须 >= 2")
        if self.grid_type not in ("arith", "geom"):
            raise ValueError(f"未知 grid_type: {self.grid_type}")
        if self.total_capital <= 0:
            raise ValueError("总资金必须 > 0")
        if self.base_shares < 0:
            raise ValueError("底仓股数不能为负")


@dataclass
class GridLevel:
    """一档网格。买入价 / 卖出价 / 单次买卖股数。"""
    index: int
    buy_price: float
    sell_price: float
    qty_per_trade: int


class _BaseStrategy:
    """策略基类，负责生成网格档位和资金分配。"""

    def __init__(self, config: GridConfig) -> None:
        self.config = config
        self.levels: list[GridLevel] = self._build_levels()

    def _build_levels(self) -> list[GridLevel]:
        raise NotImplementedError

    def _compute_qty_per_trade(self, buy_prices: list[float]) -> int:
        median = sorted(buy_prices)[len(buy_prices) // 2]
        per_grid_capital = self.config.total_capital / self.config.grids
        raw = per_grid_capital / median
        lots = int(raw // 100)
        return max(lots * 100, 100)


class ArithmeticGridStrategy(_BaseStrategy):
    """等差网格：相邻档位价差固定。"""

    def _build_levels(self) -> list[GridLevel]:
        c = self.config
        step = (c.upper - c.lower) / c.grids
        buy_prices = [c.lower + i * step for i in range(c.grids)]
        qty = self._compute_qty_per_trade(buy_prices)
        levels: list[GridLevel] = []
        for i, p in enumerate(buy_prices):
            sell_p = p + step
            levels.append(GridLevel(index=i, buy_price=round(p, 4), sell_price=round(sell_p, 4), qty_per_trade=qty))
        return levels


class GeometricGridStrategy(_BaseStrategy):
    """等比网格：相邻档位比例固定。"""

    def _build_levels(self) -> list[GridLevel]:
        c = self.config
        ratio = (c.upper / c.lower) ** (1 / c.grids)
        buy_prices = [c.lower * (ratio ** i) for i in range(c.grids)]
        qty = self._compute_qty_per_trade(buy_prices)
        levels: list[GridLevel] = []
        for i, p in enumerate(buy_prices):
            sell_p = p * ratio
            levels.append(GridLevel(index=i, buy_price=round(p, 4), sell_price=round(sell_p, 4), qty_per_trade=qty))
        return levels


def build_strategy(config: GridConfig) -> _BaseStrategy:
    """工厂函数。"""
    if config.grid_type == "arith":
        return ArithmeticGridStrategy(config)
    if config.grid_type == "geom":
        return GeometricGridStrategy(config)
    raise ValueError(f"未知 grid_type: {config.grid_type}")

"""A股ETF网格交易测算工具包。"""
from .strategy import GridConfig, GridLevel, ArithmeticGridStrategy, GeometricGridStrategy, build_strategy
from .data import load_etf_daily
from .backtester import Backtester, Trade, BacktestResult
from .metrics import compute_metrics, format_metrics
from .constants import POPULAR_ETFS, DEFAULT_FEE_RATE, DEFAULT_MIN_FEE, DEFAULT_TRANSFER_FEE_RATE

__all__ = [
    "GridConfig",
    "GridLevel",
    "ArithmeticGridStrategy",
    "GeometricGridStrategy",
    "build_strategy",
    "load_etf_daily",
    "Backtester",
    "Trade",
    "BacktestResult",
    "compute_metrics",
    "format_metrics",
    "POPULAR_ETFS",
    "DEFAULT_FEE_RATE",
    "DEFAULT_MIN_FEE",
    "DEFAULT_TRANSFER_FEE_RATE",
]

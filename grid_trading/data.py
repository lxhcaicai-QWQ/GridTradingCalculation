"""数据层：通过 akshare 获取A股ETF日线数据，带本地 parquet 缓存。

数据源策略：
- 默认使用新浪数据源 `fund_etf_hist_sina`（稳定，不被反爬）
- 备选东财 `fund_etf_hist_em`（支持复权，但易被反爬拦截）

A股数据源无需走用户的系统代理（Clash 等），故在请求期间自动绕过代理。
"""
from __future__ import annotations

import os
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Literal

import akshare as ak
import pandas as pd

_CACHE_DIR = Path.home() / ".cache" / "grid_trading"

DataSource = Literal["sina", "em"]

_NO_PROXY_DOMAINS = "*.eastmoney.com,*.sina.com.cn,*.xueqiu.com,*.sse.com.cn,*.szse.cn"


@contextmanager
def _bypass_proxy() -> Iterator[None]:
    """临时绕过系统代理（macOS CFNetwork 与 env 代理均屏蔽）。

    A股数据源（东财/新浪/雪球）本就不需要代理，用户开启的 Clash 等代理反而
    会导致 RemoteDisconnected。本上下文管理器在调用 akshare 期间禁用所有代理。
    """
    saved_env = {k: os.environ.pop(k, None) for k in (
        "HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy",
        "ALL_PROXY", "all_proxy",
    )}
    saved_no_proxy = os.environ.get("NO_PROXY")
    os.environ["NO_PROXY"] = _NO_PROXY_DOMAINS

    orig_getproxies = urllib.request.getproxies
    urllib.request.getproxies = lambda: {}
    try:
        yield
    finally:
        for k, v in saved_env.items():
            if v is not None:
                os.environ[k] = v
        if saved_no_proxy is None:
            os.environ.pop("NO_PROXY", None)
        else:
            os.environ["NO_PROXY"] = saved_no_proxy
        urllib.request.getproxies = orig_getproxies


def _sina_symbol(symbol: str) -> str:
    """根据 ETF 代码推断 sina 行情前缀（sh/sz）。"""
    s = symbol.strip()
    if s.startswith(("5", "6", "9", "11", "13")):
        return f"sh{s}"
    return f"sz{s}"


def _load_sina(symbol: str, start: str, end: str) -> pd.DataFrame:
    sina_sym = _sina_symbol(symbol)
    with _bypass_proxy():
        raw = ak.fund_etf_hist_sina(symbol=sina_sym)
    if raw is None or raw.empty:
        raise ValueError(f"sina 返回空数据，请检查代码 {symbol} 是否正确。")
    df = raw.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()
    start_ts = pd.to_datetime(start)
    end_ts = pd.to_datetime(end)
    df = df.loc[(df.index >= start_ts) & (df.index <= end_ts)]
    for col in ("open", "close", "high", "low", "amount"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce").astype("int64")
    if "pct_change" not in df.columns:
        df["pct_change"] = df["close"].pct_change() * 100
    if "turnover" not in df.columns:
        df["turnover"] = 0.0
    if "change" not in df.columns:
        df["change"] = df["close"].diff()
    if "amplitude" not in df.columns:
        df["amplitude"] = (df["high"] - df["low"]) / df["close"].shift(1) * 100
    return df[["open", "close", "high", "low", "volume", "amount", "amplitude", "pct_change", "change", "turnover"]]


def _load_em(symbol: str, start: str, end: str, adjust: str) -> pd.DataFrame:
    col_map = {
        "日期": "date", "开盘": "open", "收盘": "close", "最高": "high", "最低": "low",
        "成交量": "volume", "成交额": "amount", "振幅": "amplitude",
        "涨跌幅": "pct_change", "涨跌额": "change", "换手率": "turnover",
    }
    with _bypass_proxy():
        raw = ak.fund_etf_hist_em(
            symbol=symbol.strip(),
            period="daily",
            start_date=start.replace("-", ""),
            end_date=end.replace("-", ""),
            adjust=adjust,
        )
    if raw is None or raw.empty:
        raise ValueError(f"akshare(东财) 返回空数据，请检查代码 {symbol}。")
    df = raw.rename(columns=col_map).copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()
    for col in ("open", "close", "high", "low", "amount", "amplitude", "pct_change", "change", "turnover"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce").astype("int64")
    return df[["open", "close", "high", "low", "volume", "amount", "amplitude", "pct_change", "change", "turnover"]]


def _cache_path(symbol: str, start: str, end: str, source: DataSource, adjust: str) -> Path:
    sym = symbol.strip()
    s = start.replace("-", "")
    e = end.replace("-", "")
    return _CACHE_DIR / f"{sym}_{s}_{e}_{source}_{adjust or 'raw'}.parquet"


def load_etf_daily(
    symbol: str,
    start: str,
    end: str,
    adjust: str = "qfq",
    use_cache: bool = True,
    source: DataSource = "sina",
) -> pd.DataFrame:
    """加载ETF日线数据。

    Args:
        symbol: 6位ETF代码，如 "510300"
        start: 起始日期，"YYYYMMDD" 或 "YYYY-MM-DD"
        end: 结束日期，同上
        adjust: 复权类型，"qfq"/"hfq"/""。仅 source="em" 生效；sina 不支持复权
        use_cache: 是否使用本地 parquet 缓存
        source: 数据源，"sina"(默认,稳定) 或 "em"(支持复权但易被反爬)

    Returns:
        DataFrame，列：open / close / high / low / volume / amount /
                      amplitude / pct_change / change / turnover，index 为 date
    """
    cache = _cache_path(symbol, start, end, source, adjust)
    if use_cache and cache.exists():
        return pd.read_parquet(cache)

    if source == "sina":
        df = _load_sina(symbol, start, end)
    elif source == "em":
        df = _load_em(symbol, start, end, adjust)
    else:
        raise ValueError(f"未知 source: {source}")

    if df.empty:
        raise ValueError(f"日期区间 [{start}, {end}] 内无数据，请扩大区间或检查代码 {symbol}。")

    if use_cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(cache)
    return df


if __name__ == "__main__":
    print(load_etf_daily("510300", "2024-01-01", "2024-06-01", source="sina").head())

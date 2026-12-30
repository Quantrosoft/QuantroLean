# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""backtesting.test: SMA, SmaCross and the sample frames GOOG (daily), EURUSD (hourly), BTCUSD (daily).

The original package's sample data is not shipped. GOOG, EURUSD and BTCUSD are stand-ins with the same columns
(Open, High, Low, Close, Volume on a DatetimeIndex): bars of the folder QL_BACKTESTING_BARS names (or
%LOCALAPPDATA%/Quantrosoft/BotCorpus/bars) when it has them - NAS100 daily for GOOG, EURUSD hourly, BTCUSD daily,
prices above 500 divided by a power of ten into 50 - 500 -, else a fixed random walk (seed 0) of 2000 bars.
SOURCE, a function (symbol, time frame) -> frame or None, answers first (the bars of a run, run_backtestingpy.py [SAMPLE-PRICES])."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtesting import Strategy
from ..lib import crossover

__all__ = ["GOOG", "EURUSD", "BTCUSD", "SMA", "SmaCross"]

_SOURCES = {"GOOG": ("NAS100", "1d", "D"), "EURUSD": ("EURUSD", "1h", "h"), "BTCUSD": ("BTCUSD", "1d", "D")}
_CACHE: dict = {}
SOURCE = None


def SMA(arr: pd.Series, n: int) -> pd.Series:  # noqa: N802 - the name backtesting.test exports
    """simple moving average of the last n values"""
    return pd.Series(arr).rolling(n).mean()


class SmaCross(Strategy):
    """long when the fast average crosses above the slow one, short when it crosses below"""
    fast = 10
    slow = 30

    def init(self):
        self.sma1 = self.I(SMA, self.data.Close, self.fast)
        self.sma2 = self.I(SMA, self.data.Close, self.slow)

    def next(self):
        if crossover(self.sma1, self.sma2):
            self.position.close()
            self.buy()
        elif crossover(self.sma2, self.sma1):
            self.position.close()
            self.sell()


def _folder() -> Path:
    env = os.environ.get("QL_BACKTESTING_BARS")
    if env:
        return Path(env)
    return Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus" / "bars"


def _from_bars(symbol: str, tf: str):
    path = _folder() / f"{symbol}_{tf}.csv"
    if not path.is_file():
        return None
    df = pd.read_csv(path)
    out = pd.DataFrame({"Open": df["open"], "High": df["high"], "Low": df["low"], "Close": df["close"],
                        "Volume": df["volume"]})
    out.index = pd.to_datetime(df["time"], unit="s")
    out.index.name = None
    scale = 1.0
    while len(out) and float(out["Close"].iloc[0]) / scale >= 500.0:
        scale *= 10.0
    out[["Open", "High", "Low", "Close"]] /= scale
    return out


def _random_walk(freq: str) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    n = 2000
    close = 100 * np.exp(np.cumsum(rng.normal(0, .01, n)))
    open_ = np.concatenate(([100.0], close[:-1]))
    spread = np.abs(rng.normal(0, .005, n)) * close
    out = pd.DataFrame({"Open": open_, "High": np.maximum(open_, close) + spread,
                        "Low": np.minimum(open_, close) - spread, "Close": close,
                        "Volume": rng.integers(1000, 100000, n).astype(float)},
                       index=pd.date_range("2018-01-01", periods=n, freq=freq))
    return out


def __getattr__(name):
    if name not in _SOURCES:
        raise AttributeError(f"module 'backtesting.test' has no attribute {name!r}")
    if name not in _CACHE:
        symbol, tf, freq = _SOURCES[name]
        frame = SOURCE(symbol, tf) if SOURCE else None
        if frame is None:
            frame = _from_bars(symbol, tf)
        _CACHE[name] = frame if frame is not None else _random_walk(freq)
    return _CACHE[name].copy()

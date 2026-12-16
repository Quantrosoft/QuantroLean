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
"""DataProvider as a strategy sees it in a backtest: historic candles of any pair / timeframe the engine can load, the
analyzed frame cut at the current candle, the whitelist (the run's pair) and market metadata. Live-only data
(ohlcv cache, ticker, orderbook) behaves as in a freqtrade backtest: empty, or an error the engine reports."""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from freqtrade.enums import CandleType, RunMode
from freqtrade.exceptions import OperationalException

MAX_DATAFRAME_CANDLES = 1000


class DataProvider:
    def __init__(self, config: dict, exchange=None, pairlists=None, rpc=None) -> None:
        self._config = config
        self._exchange = exchange
        self._pairlists = pairlists
        self._loader = None          # engine: fn(pair, timeframe) -> DataFrame (date, open, high, low, close, volume)
        self._analyzed: dict = {}    # (pair, timeframe) -> analyzed frame
        self._slice_index: dict = {}  # pair -> number of rows visible (backtest: up to the current candle)
        self._cache: dict = {}
        self._msgs: list = []

    # ---------------------------------------------------------------- engine side
    def _set_loader(self, loader):
        self._loader = loader

    def _set_cached_df(self, pair: str, timeframe: str, dataframe: pd.DataFrame, candle_type=None) -> None:
        self._analyzed[(pair, timeframe)] = dataframe

    def _set_dataframe_max_index(self, pair: str, limit_index: int) -> None:
        self._slice_index[pair] = limit_index

    # ---------------------------------------------------------------- strategy side
    @property
    def runmode(self) -> RunMode:
        return RunMode(self._config.get("runmode", RunMode.BACKTEST))

    def historic_ohlcv(self, pair: str, timeframe: str | None = None, candle_type: str = "") -> pd.DataFrame:
        tf = timeframe or self._config["timeframe"]
        key = (pair, tf)
        if key not in self._cache:
            if self._loader is None:
                return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"])
            self._cache[key] = self._loader(pair, tf)
        return self._cache[key].copy()

    def get_pair_dataframe(self, pair: str, timeframe: str | None = None, candle_type: str = "") -> pd.DataFrame:
        return self.historic_ohlcv(pair, timeframe, candle_type)

    def ohlcv(self, pair: str, timeframe: str | None = None, copy: bool = True, candle_type: str = "") -> pd.DataFrame:
        if self.runmode in (RunMode.DRY_RUN, RunMode.LIVE):
            return self.historic_ohlcv(pair, timeframe)
        return pd.DataFrame()

    def get_analyzed_dataframe(self, pair: str, timeframe: str):
        df = self._analyzed.get((pair, timeframe))
        if df is None:
            return pd.DataFrame(), datetime.fromtimestamp(0, tz=timezone.utc)
        n = self._slice_index.get(pair)
        if n is not None:   # the candles closed before the current one, at most MAX_DATAFRAME_CANDLES
            df = df.iloc[max(0, n - MAX_DATAFRAME_CANDLES):n]
        last = df["date"].iloc[-1].to_pydatetime() if len(df) else datetime.fromtimestamp(0, tz=timezone.utc)
        return df.copy(), last

    def current_whitelist(self) -> list:
        return list(self._config.get("exchange", {}).get("pair_whitelist", []))

    @property
    def available_pairs(self):
        return [(p, self._config["timeframe"], CandleType.SPOT) for p in self.current_whitelist()]

    def market(self, pair: str) -> dict:
        base, _, quote = pair.partition("/")
        return {"symbol": pair, "base": base, "quote": quote.split(":")[0], "active": True, "spot": True,
                "precision": {"amount": 1e-8, "price": 1e-8}, "limits": {"amount": {"min": 0.0, "max": None},
                                                                          "cost": {"min": 0.0, "max": None},
                                                                          "leverage": {"min": 1.0, "max": 1.0}},
                "contractSize": 1.0, "type": "spot", "maker": 0.001, "taker": 0.001,
                "id": pair.replace("/", "").split(":")[0]}

    def ticker(self, pair: str) -> dict:
        return {}

    def orderbook(self, pair: str, maximum: int):
        raise OperationalException("orderbook is live-only data; a backtest has none")

    def send_msg(self, message: str, *, always_send: bool = False) -> None:
        self._msgs.append(message)

    def refresh(self, *a, **k):
        pass

    def get_required_startup(self, timeframe: str) -> int:
        return int(self._config.get("startup_candle_count", 0))

    def get_producer_pairs(self, producer_name: str = "default"):
        return []

    def get_producer_df(self, pair, timeframe=None, candle_type=None, producer_name="default"):
        return pd.DataFrame(), datetime.fromtimestamp(0, tz=timezone.utc)

    def check_delay(self, *a, **k):
        return False

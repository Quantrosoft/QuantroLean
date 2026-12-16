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
"""The @informative decorator: a `populate_indicators_<x>` method computed on another timeframe (and asset) and merged
into the strategy's frame before its own populate_indicators runs.

Column names: `fmt` with {base}/{quote} (lower case), {BASE}/{QUOTE}, {asset}, {column}, {timeframe}; the default is
'{column}_{timeframe}' without an asset and '{base}_{quote}_{column}_{timeframe}' with one. The asset may hold
{stake} (the stake currency); an empty asset is the strategy's own pair."""
from __future__ import annotations

from typing import Callable, NamedTuple


class InformativeData(NamedTuple):
    asset: str | None
    timeframe: str
    fmt: str | Callable | None
    ffill: bool
    candle_type: str | None


def informative(timeframe: str, asset: str = "", fmt: str | Callable | None = None, *, candle_type=None,
                ffill: bool = True):
    def decorator(fn):
        infos = getattr(fn, "_ft_informative", [])
        infos.append(InformativeData(asset, timeframe, fmt, ffill, candle_type))
        fn._ft_informative = infos
        return fn
    return decorator


def _format_names(fmt, base, quote, asset, timeframe, column):
    args = {"BASE": base.upper(), "QUOTE": quote.upper(), "base": base.lower(), "quote": quote.lower(),
            "asset": asset, "timeframe": timeframe, "column": column}
    if callable(fmt):
        return fmt(**args)
    return fmt.format(**args)


def create_and_merge_informative(strategy, dataframe, metadata, inf: InformativeData, populate_fn):
    from freqtrade.strategy.strategy_helper import merge_informative_pair
    stake = strategy.config.get("stake_currency", "USDT")
    asset = inf.asset or ""
    if asset:   # '{base}/BTC': base and quote of the pair being analysed, {stake} the stake currency
        cur_base, _, cur_quote = metadata["pair"].partition("/")
        asset = asset.format(stake=stake, base=cur_base, quote=cur_quote.split(":")[0])
        pair = asset if "/" in asset else f"{asset}/{stake}"
    else:
        pair = metadata["pair"]
    base, _, quote = pair.partition("/")
    quote = quote.split(":")[0]
    fmt = inf.fmt or ("{base}_{quote}_{column}_{timeframe}" if inf.asset else "{column}_{timeframe}")
    inf_df = strategy.dp.get_pair_dataframe(pair, inf.timeframe)
    inf_df = populate_fn(strategy, inf_df, {"pair": pair, "timeframe": inf.timeframe})
    inf_df = inf_df.rename(columns=lambda col: _format_names(fmt, base, quote, pair, inf.timeframe, col))
    date_col = _format_names(fmt, base, quote, pair, inf.timeframe, "date")
    if date_col in dataframe.columns:
        raise ValueError(f"Duplicate column name {date_col} exists in dataframe! Ensure column names are unique!")
    return merge_informative_pair(dataframe, inf_df, strategy.timeframe, inf.timeframe, ffill=inf.ffill,
                                  append_timeframe=False, date_column=date_col)

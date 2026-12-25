# MIT License
#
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
"""[FILE-RUNS] A corpus file whose backtest sits in a function that nobody calls (a module of a larger project, a
pytest test, a main() the author starts by hand) is driven: each module-level function that reaches the framework's
backtest, directly or through the file's other functions, is called with its required parameters filled by name -
callers first, so the function that sets the whole test up comes before the pieces it uses."""
from __future__ import annotations

import inspect
import os
import re
import types

import pandas as pd

SERIES_ARGS = {"close": "Close", "closes": "Close", "close_price": "Close", "close_prices": "Close", "price": "Close",
               "prices": "Close", "price_series": "Close", "series": "Close", "src": "Close", "source": "Close",
               "open": "Open", "open_price": "Open", "high": "High", "low": "Low", "volume": "Volume",
               "vol": "Volume", "kapanis": "Close", "acilis": "Open", "yuksek": "High", "dusuk": "Low",
               "hacim": "Volume", "kapanis_fiyatlari": "Close", "close_data": "Close", "benchmark": "Close", "bench": "Close"}
FRAME_ARGS = {"df", "data", "ohlcv", "ohlc", "bars", "candles", "dataframe", "frame", "df_ohlcv", "ohlcv_df",
              "price_data", "prices_df", "market_data", "data_df", "stock_data", "hist", "history", "klines",
              "df_price", "price_df", "dfs", "raw", "raw_data", "candle_data", "ohlcv_data", "df_data", "df_prices",
              "historical_data"}
FRAME_FIRST = {"price", "prices", "series", "src", "source"}   # a frame where the framework takes only OHLC frames
SYMBOL_ARGS = {"symbol", "ticker", "pair", "asset", "coin", "instrument", "stock", "market", "security", "code",
               "stock_code"}
SYMBOLS_ARGS = {"symbols", "tickers", "pairs", "assets", "coins", "instruments", "stocks"}
START_ARGS = {"start", "start_date", "since", "from_date", "begin", "fromdate", "date_from", "startdate"}
END_ARGS = {"end", "end_date", "until", "to_date", "todate", "date_to", "enddate"}
TF_ARGS = {"interval", "timeframe", "tf", "freq", "granularity"}
TITLE_ARGS = {"title", "label", "name", "baslik", "tag"}
CASH_ARGS = {"init_cash", "initial_cash", "cash", "capital", "initial_capital", "starting_cash", "start_cash",
             "startcash", "initial_balance"}
COST_ARGS = {"fees", "fee", "fee_rate", "commission", "slippage", "slippage_fraction", "fixed_fees", "comm", "fee_bps",
             "slippage_bps", "fees_bps", "commission_bps", "commission_rate", "fee_pct", "slippage_pct", "commission_pct"}
STRATEGY_ARGS = {"strategy", "strategy_class", "strategy_cls", "strat", "strat_class", "strategyclass", "cls"}
DECIDED = re.compile(r"(?:^|_)(?:entry|entries|exits?|signals?|sig|buys?|sells?|positions?|weights?|orders?|trades?)(?:_|$)")
MISSING = object()


class AnyCaseFrame(pd.DataFrame):
    """the OHLCV frame handed to a driven function: df["close"] and df.close find "Close" as well"""

    @property
    def _constructor(self):
        return pd.DataFrame

    def __getitem__(self, key):
        try:
            return super().__getitem__(key)
        except KeyError:
            if isinstance(key, str):
                for c in self.columns:
                    if isinstance(c, str) and c.lower() == key.lower():
                        return super().__getitem__(c)
            raise

    def __getattr__(self, name):
        if not name.startswith("_"):
            for c in pd.DataFrame.__getattribute__(self, "columns"):
                if isinstance(c, str) and c.lower() == name.lower():
                    return pd.DataFrame.__getitem__(self, c)
        return pd.DataFrame.__getattr__(self, name)


def handed(frame: pd.DataFrame) -> AnyCaseFrame:
    """the frame a function gets; [COLUMN-CASE] with lower-case columns where the file writes them so (a copy of the frame is
    a plain one and finds only the names it has)"""
    return AnyCaseFrame(frame.rename(columns=str.lower) if frame.attrs.get("lower_columns") else frame)


def _code_names(code) -> set:
    names = set(code.co_names)
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            names |= _code_names(c)
    return names


def driven_functions(mod, file: str, build_names: set) -> list:
    """(name, function) of the file's module-level functions whose code names one of build_names, directly or through
    its other functions; those no other such function calls first, then the rest, in file order"""
    here = os.path.abspath(file)
    funcs = {}
    for n, f in vars(mod).items():
        g = inspect.unwrap(f) if isinstance(f, types.FunctionType) else None
        if isinstance(g, types.FunctionType) and os.path.abspath(g.__code__.co_filename) == here:
            funcs[n] = (f, g)
    names = {n: _code_names(g.__code__) for n, (_, g) in funcs.items()}
    reach = {n for n, used in names.items() if used & build_names}
    grew = True
    while grew:
        grew = False
        for n, used in names.items():
            if n not in reach and used & reach:
                reach.add(n)
                grew = True
    called = set()
    for n in reach:
        called |= names[n] & reach - {n}
    order = [n for n in funcs if n in reach and n not in called] + [n for n in funcs if n in reach and n in called]
    return [(n, funcs[n][0]) for n in order]


def arg_value(param, frame: pd.DataFrame, symbol: str, tf: str, classes: list | None = None):
    """a value for a required parameter, by its name (or its DataFrame / Series annotation), MISSING without one: the
    corpus bars, their symbol, dates and time frame, 10000 of cash, no costs. classes: the file's own strategy classes
    for a framework whose backtest takes a class and an OHLC frame (its only class answers `strategy`), None for one
    that works on price series. The runner invents no strategy values."""
    name = param.name.lower()
    ann = param.annotation
    ann_name = getattr(ann, "__name__", str(ann)) if ann is not inspect.Parameter.empty else ""
    if classes is not None and name in FRAME_FIRST:
        return handed(frame)
    if name in SERIES_ARGS:
        return frame[SERIES_ARGS[name]].rename(SERIES_ARGS[name])
    if name in ("returns", "rets", "ret"):
        return frame["Close"].pct_change().rename("Close")
    if name in FRAME_ARGS or (ann_name == "DataFrame" and not DECIDED.search(name)):
        return handed(frame)
    if ann_name == "Series" and not DECIDED.search(name):       # entries: pd.Series is a decision, not a price
        return frame["Close"]
    if name in SYMBOL_ARGS:
        return symbol
    if name in SYMBOLS_ARGS:
        return [symbol]
    if name in START_ARGS:
        return str(frame.index[0].date())
    if name in END_ARGS:
        return str(frame.index[-1].date())
    if name in TF_ARGS:
        return tf
    if name in TITLE_ARGS:
        return symbol
    if name in CASH_ARGS:
        return 10000.0
    if name in COST_ARGS:
        return 0.0
    if classes and name in STRATEGY_ARGS and len(classes) == 1:
        return classes[0]
    return MISSING


def known_value(prices, symbol: str, tf: str):
    """name -> what the runner knows for a command line argument of that name [ASKED-ARGS], None without one"""
    def value(name: str):
        low = name.lower()
        if low in SYMBOL_ARGS | SYMBOLS_ARGS:
            return symbol
        if low in START_ARGS:
            return prices.window(symbol)[0].date()
        if low in END_ARGS:
            return prices.window(symbol)[1].date()
        if low in TF_ARGS:
            return tf
        return 10000 if low in CASH_ARGS else 0 if low in COST_ARGS else None
    return value


def share_frame(prices, symbol: str) -> tuple:
    """(the OHLCV frame for a function's data argument, its entry for prices.handed): the symbol's bars with their
    prices divided by a power of ten into 50 - 500, as the engines that trade whole units get them"""
    frame = prices.frame(symbol).tz_localize(None)
    given = dict(prices.handed.pop())      # not bars the file asked for: known only once a function gets them
    scale = 1.0
    while float(frame["Close"].iloc[0]) / scale >= 500.0:
        scale *= 10.0
    for c in ("Open", "High", "Low", "Close"):
        frame[c] = frame[c] / scale
    given.update(price_scale=given["price_scale"] * scale, close=frame["Close"].to_numpy(dtype=float))
    return frame, given


def parametrized(fn) -> dict:
    """the first values of a test's pytest.mark.parametrize marks: {argument: value}"""
    out = {}
    for mark in getattr(fn, "pytestmark", None) or []:
        if getattr(mark, "name", "") != "parametrize" or len(getattr(mark, "args", ())) < 2:
            continue
        names, values = mark.args[0], list(mark.args[1])
        names = [n.strip() for n in names.split(",")] if isinstance(names, str) else list(names)
        if values:
            first = getattr(values[0], "values", values[0])     # pytest.param(...) holds .values
            if callable(first):
                first = values[0]
            row = [first] if len(names) == 1 and not (isinstance(first, tuple) and hasattr(values[0], "marks")) else list(first)
            out.update(zip(names, row))
    return out


def arguments(fn, frame: pd.DataFrame, symbol: str, tf: str, classes: list | None = None, more=None) -> tuple:
    """(keyword arguments for the function's required parameters, names of those without a value); more: asked for a parameter
    arg_value has nothing for (plans.Filler)"""
    given = parametrized(fn)
    kwargs, missing = {}, []
    for prm in inspect.signature(fn).parameters.values():
        if prm.kind in (prm.VAR_POSITIONAL, prm.VAR_KEYWORD):
            continue
        if prm.name in given:
            kwargs[prm.name] = given[prm.name]
            continue
        if prm.default is not prm.empty:
            continue
        v = arg_value(prm, frame, symbol, tf, classes)
        if v is MISSING and more is not None:
            v = more(prm)
        if v is MISSING:
            missing.append(prm.name)
        else:
            kwargs[prm.name] = v
    return kwargs, missing

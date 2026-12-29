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
"""[PRICE-CLIENTS] Stand-ins for the clients of brokers, exchanges and data vendors, as far as a script fetches bars with them: they
answer with corpus bars (standins.Prices) in the shape the client's public documentation gives - python-binance, MetaTrader5,
openalgo, alpaca_trade_api, alpaca-py, akshare, tushare, baostock, pandas_datareader, yahoo_fin, openbb, polygon, tvDatafeed, alpha_vantage. Nothing here
reaches a network, a terminal or an account: any other name of these packages (orders, positions, balances) stays the
placeholder that raises MissingModuleError. A module is put in place only for a script that names it.

[ASKED-FRAME] and [ASKED-RANGE] hold as for yfinance and ccxt: bars of the interval a call names, back to where it asks for
them; a call that pages (a start with a limit) gets pages until a short one."""
from __future__ import annotations

import bisect
import enum
import importlib.machinery
import re
import sys
import types

import numpy as np
import pandas as pd

from quantrolean_shims.runner_common import placeholder
from quantrolean_shims.standins import Prices, corpus_tf, ticker_list

OHLCV = ["open", "high", "low", "close", "volume"]
PLAIN = {"d": "1d", "day": "1d", "daily": "1d", "w": "1w", "week": "1w", "weekly": "1w", "month": "1M", "monthly": "1M",
         "h": "1h", "hour": "1h", "hourly": "1h", "minute": "1m", "min": "1m"}


def _tf(interval, minutes: bool = False):
    """an interval as these clients write it: "D", "daily", 15 or "15" (minutes), "1h", "5min", "1Day", a TimeFrame"""
    text = str(getattr(interval, "value", interval)).strip()
    if text == "M":
        return "1M"
    if re.fullmatch(r"[0-9]+", text):
        return f"{text}m" if minutes else None
    return PLAIN.get(text.lower(), text)


def _part(name: str, **names) -> types.ModuleType:
    """a module of a client: its own names, any other one a placeholder; put into sys.modules"""
    m = types.ModuleType(name)
    m.__spec__ = importlib.machinery.ModuleSpec(name, None, is_package=True)
    m.__path__ = []

    def other(attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        return placeholder(f"{name}.{attr}")

    m.__dict__.update(names)
    m.__getattr__ = other
    sys.modules[name] = m
    if "." in name:
        up, _, last = name.rpartition(".")
        if up in sys.modules:
            setattr(sys.modules[up], last, m)
    return m


def _other(cls, name: str):
    """any other method of a client: the placeholder of a package that is not here"""
    def __getattr__(self, attr):
        if attr.startswith("_"):
            raise AttributeError(attr)
        return placeholder(f"{name}.{attr}")
    cls.__getattr__ = __getattr__
    return cls


class Bars:
    """what the clients take from the corpus: lower-case frames and pages of rows"""

    def __init__(self, prices: Prices):
        self.prices, self.pages = prices, {}

    def frame(self, ticker, interval=None, start=None) -> pd.DataFrame:
        return self.prices.frame(ticker, interval, start).rename(columns=str.lower)

    def last(self, ticker) -> float:
        return float(self.prices.frame(ticker)["Close"].iloc[-1])

    def page(self, ticker, interval, start_ms=None, limit=None) -> pd.DataFrame:
        """the bars from a start, at most `limit` of them (a script pages until a short page); without a start all"""
        key = str(ticker), corpus_tf(interval, self.prices.tf)
        if key not in self.pages or (start_ms is not None and not self.pages[key][1]):
            df = self.frame(ticker, interval, start_ms)
            self.pages[key] = df, start_ms is not None, [int(t.timestamp() * 1000) for t in df.index]
        df, _, ms = self.pages[key]
        if start_ms is None:
            return df
        first = bisect.bisect_left(ms, int(start_ms))
        return df.iloc[first:first + int(limit) if limit else None]


def _ms(index) -> list:
    return [int(t.timestamp() * 1000) for t in index]


def binance(bars: Bars) -> None:
    """python-binance (Client) and binance-connector (Spot, UMFutures, CMFutures): candles, prices, the list of pairs"""
    intervals = {"1MINUTE": "1m", "3MINUTE": "3m", "5MINUTE": "5m", "15MINUTE": "15m", "30MINUTE": "30m", "1HOUR": "1h", "2HOUR": "2h",
                 "4HOUR": "4h", "6HOUR": "6h", "8HOUR": "8h", "12HOUR": "12h", "1DAY": "1d", "3DAY": "3d", "1WEEK": "1w", "1MONTH": "1M"}
    words = {f"KLINE_INTERVAL_{k}": v for k, v in intervals.items()}
    orders = ("LIMIT", "MARKET", "STOP_LOSS", "STOP_LOSS_LIMIT", "TAKE_PROFIT", "TAKE_PROFIT_LIMIT", "LIMIT_MAKER")
    words.update({f"ORDER_TYPE_{k}": k for k in orders})
    words.update({f"FUTURE_ORDER_TYPE_{k}": k for k in ("LIMIT", "MARKET", "STOP", "STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET",
                                                       "LIMIT_MAKER", "TRAILING_STOP_MARKET")})
    words.update({f"ORDER_STATUS_{k}": k for k in ("NEW", "PARTIALLY_FILLED", "FILLED", "CANCELED", "PENDING_CANCEL", "REJECTED", "EXPIRED")})
    words.update({f"ORDER_RESP_TYPE_{k}": k for k in ("ACK", "RESULT", "FULL")})
    words.update({f"TIME_IN_FORCE_{k}": k for k in ("GTC", "IOC", "FOK", "GTX")})
    words.update(SIDE_BUY="BUY", SIDE_SELL="SELL", SYMBOL_TYPE_SPOT="SPOT")

    def rows(df) -> list:
        step = int((df.index[1] - df.index[0]).total_seconds() * 1000) if len(df) > 1 else 60000
        return [[t, repr(o), repr(h), repr(low), repr(c), repr(v), t + step - 1, repr(v * c), 0, repr(v / 2), repr(v * c / 2), "0"]
                for t, o, h, low, c, v in zip(_ms(df.index), *(df[k].tolist() for k in OHLCV))]

    class Client:
        def __init__(self, *args, **kwargs):
            self.response = types.SimpleNamespace(headers={})

        def get_historical_klines(self, symbol, interval, start_str=None, end_str=None, limit=None, **kwargs):
            return rows(bars.frame(symbol, interval, start_str))

        def get_historical_klines_generator(self, symbol, interval, start_str=None, end_str=None, **kwargs):
            return iter(self.get_historical_klines(symbol, interval, start_str))

        futures_historical_klines = get_historical_klines

        def get_klines(self, symbol=None, interval="1d", startTime=None, limit=None, **kwargs):
            return rows(bars.page(symbol or kwargs.get("pair"), interval, startTime, limit))

        klines = futures_klines = futures_continous_klines = get_klines

        def get_symbol_ticker(self, symbol=None, **kwargs):
            return {"symbol": symbol, "price": repr(bars.last(symbol))} if symbol else [self.get_symbol_ticker(symbol=s) for s in self._pairs()]

        ticker_price = futures_symbol_ticker = get_symbol_ticker

        def get_server_time(self):
            return {"serverTime": _ms(bars.prices.frame("BTCUSDT").index[-1:])[0]}

        time = get_server_time

        @staticmethod
        def _pairs():
            from quantrolean_shims.bars import COINS
            return [s[:-3] + "USDT" for s in sorted(bars.prices.bars.available) if s in COINS]

        def get_exchange_info(self, **kwargs):
            return {"symbols": [self.get_symbol_info(s) for s in self._pairs()]}

        exchange_info = futures_exchange_info = get_exchange_info

        def get_symbol_info(self, symbol):
            return {"symbol": symbol, "status": "TRADING", "baseAsset": str(symbol)[:-4], "quoteAsset": str(symbol)[-4:],
                    "isSpotTradingAllowed": True, "filters": []}

        def ping(self):
            return {}

        def close_connection(self):
            pass

    for k, v in words.items():
        setattr(Client, k, v)
    _other(Client, "binance.client.Client")
    errors = {n: type(n, (Exception,), {"__module__": "binance.exceptions"}) for n in
              ("BinanceAPIException", "BinanceRequestException", "BinanceOrderException")}
    _part("binance", Client=Client)
    _part("binance.client", Client=Client)
    _part("binance.enums", **words)
    _part("binance.exceptions", **errors)
    _part("binance.error", ClientError=type("ClientError", (Exception,), {}), ServerError=type("ServerError", (Exception,), {}))
    _part("binance.spot", Spot=Client)
    _part("binance.um_futures", UMFutures=Client)
    _part("binance.cm_futures", CMFutures=Client)


def metatrader5(bars: Bars) -> None:
    """MetaTrader5: rates of a running terminal"""
    frames = {**{f"M{n}": (n, f"{n}m") for n in (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30)},
              **{f"H{n}": (16384 + n, f"{n}h") for n in (1, 2, 3, 4, 6, 8, 12)}, "D1": (16408, "1d"), "W1": (32769, "1w"), "MN1": (49153, "1M")}
    names = {n: tf for n, tf in frames.values()}
    kind = [("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("tick_volume", "<u8"),
            ("spread", "<i4"), ("real_volume", "<u8")]

    def rates(df):
        a = np.zeros(len(df), dtype=kind)
        a["time"] = [int(t.timestamp()) for t in df.index]
        for k in OHLCV[:4]:
            a[k] = df[k].to_numpy(float)
        a["tick_volume"] = df["volume"].to_numpy(float).astype("u8")
        return a

    def from_pos(symbol, timeframe, start_pos=0, count=None):
        df = bars.frame(symbol, names.get(int(timeframe)))
        end = len(df) - int(start_pos)
        return rates(df.iloc[:max(end, 0)])                 # never fewer than the run's bars [ASKED-RANGE]

    def in_range(symbol, timeframe, date_from=None, date_to=None):
        return rates(bars.frame(symbol, names.get(int(timeframe)), date_from))

    def info(symbol):
        price = bars.last(symbol)
        digits = 5 if price < 20 else 3 if price < 1000 else 2
        return types.SimpleNamespace(name=symbol, path=str(symbol), visible=True, digits=digits, point=10.0 ** -digits, spread=0, bid=price, ask=price, last=price,
                                     volume_min=0.01, volume_max=100.0, volume_step=0.01, trade_contract_size=1.0,
                                     trade_tick_size=10.0 ** -digits, trade_tick_value=10.0 ** -digits, trade_mode=4)

    yes = lambda *a, **k: True      # noqa: E731
    terminal = types.SimpleNamespace(name="MetaTrader 5", connected=True, trade_allowed=False)
    account = types.SimpleNamespace(login=0, server="", name="", company="", currency="USD", balance=10000.0, equity=10000.0, profit=0.0, margin=0.0, margin_free=10000.0,
                                    margin_level=0.0, leverage=100, trade_allowed=False, trade_expert=False)
    none = lambda *a, **k: ()       # noqa: E731
    _part("MetaTrader5", terminal_info=lambda: terminal, initialize=yes, login=yes, shutdown=lambda: None, symbol_select=yes, last_error=lambda: (1, "Success"),
          copy_rates_from_pos=from_pos, copy_rates_range=in_range, symbol_info=info, symbol_info_tick=info,
          copy_rates_from=lambda symbol, timeframe, date_from=None, count=None: from_pos(symbol, timeframe),
          version=lambda: (500, 4755, "01 Aug 2024"), account_info=lambda: account, positions_get=none, orders_get=none, history_deals_get=none, history_orders_get=none,
          positions_total=lambda: 0, orders_total=lambda: 0,
          symbols_get=lambda *a, **k: tuple(info(s) for s in sorted(bars.prices.bars.available)), RES_S_OK=1,
          **{f"TIMEFRAME_{k}": n for k, (n, _) in frames.items()})


def openalgo(bars: Bars) -> None:
    """openalgo: api(...).history and the `ta` helpers its public pages describe (docs.openalgo.in, Technical Indicators). An
    indicator returns the container it was given, a signal helper (crossover, exrem, flip, ...) a plain array. The pages
    do not say how an average starts: here as TA-Lib's"""
    import talib

    class api:      # noqa: N801 - the package's own name
        def __init__(self, *args, **kwargs):
            pass

        def history(self, symbol, exchange=None, interval="D", start_date=None, end_date=None, **kwargs):
            tf = _tf(interval)
            df = bars.frame(symbol, tf, start_date)
            df.index = df.index.tz_localize(None).normalize() if corpus_tf(tf, "1d")[-1] in "dwM" else df.index.tz_convert("Asia/Kolkata")
            return df.rename_axis("timestamp")[["close", "high", "low", "open", "volume"]]

        def quotes(self, symbol, exchange=None, **kwargs):
            return {"status": "success", "data": {"ltp": bars.last(symbol)}}

        def intervals(self):
            return {"status": "success", "data": {"days": ["D"], "hours": ["1h"], "minutes": ["1m", "5m", "15m", "30m"]}}

    def same(like, *arrays):
        out = tuple(pd.Series(a, index=like.index) if isinstance(like, pd.Series) else a for a in arrays)
        return out[0] if len(out) == 1 else out

    def num(x):
        return np.asarray(x, dtype=float)

    def flag(x):
        a = np.asarray(x)
        return a if a.dtype == bool else np.array([bool(v) and v == v for v in a.tolist()], dtype=bool)

    def both(a, b):
        a, b = num(a), np.broadcast_to(num(b), np.shape(num(a))) if np.ndim(b) == 0 else num(b)
        return (np.broadcast_to(a, b.shape), b) if np.ndim(a) == 0 else (a, b)

    def crossover(a, b):
        a, b = both(a, b)
        out = np.zeros(len(a), dtype=bool)
        out[1:] = (a[1:] > b[1:]) & (a[:-1] <= b[:-1])
        return out

    def exrem(primary, secondary):
        out, on = np.zeros(len(primary), dtype=bool), False
        for i, (p, s) in enumerate(zip(flag(primary).tolist(), flag(secondary).tolist())):
            if not on and p:
                out[i] = on = True
            elif on and s:
                on = False
        return out

    def flip(primary, secondary):
        out, on = np.zeros(len(primary), dtype=bool), False
        for i, (p, s) in enumerate(zip(flag(primary).tolist(), flag(secondary).tolist())):
            on = True if p and not on else False if s and on else on
            out[i] = on
        return out

    def supertrend(high, low, close, period=10, multiplier=3.0):
        h, lo, c = num(high), num(low), num(close)
        width = float(multiplier) * talib.ATR(h, lo, c, timeperiod=int(period))
        up, down = (h + lo) / 2 + width, (h + lo) / 2 - width
        line, side, d = np.full(len(c), np.nan), np.full(len(c), np.nan), 1.0
        for i in range(len(c)):
            if np.isnan(width[i]):
                continue
            if i and not np.isnan(width[i - 1]):
                down[i] = max(down[i], down[i - 1]) if c[i - 1] > down[i - 1] else down[i]
                up[i] = min(up[i], up[i - 1]) if c[i - 1] < up[i - 1] else up[i]
                d = (-1.0 if c[i] > up[i] else 1.0) if d > 0 else (1.0 if c[i] < down[i] else -1.0)
            line[i], side[i] = (down[i], -1.0) if d < 0 else (up[i], 1.0)
        return same(close, line, side)

    def rolled(data, period, how):
        return getattr(pd.Series(num(data)).rolling(int(period)), how)().to_numpy()

    def change(data, length=1):
        a = num(data)
        out = np.full(len(a), np.nan)
        out[length:] = a[length:] - a[:len(a) - length]
        return out

    def donchian(high, low, period=20):
        up, down = rolled(high, period, "max"), rolled(low, period, "min")
        return same(high, up, (up + down) / 2, down)

    class ta:       # noqa: N801
        sma = staticmethod(lambda data, period=20: same(data, talib.SMA(num(data), timeperiod=int(period))))
        ema = staticmethod(lambda data, period=20: same(data, talib.EMA(num(data), timeperiod=int(period))))
        wma = staticmethod(lambda data, period=20: same(data, talib.WMA(num(data), timeperiod=int(period))))
        rsi = staticmethod(lambda data, period=14: same(data, talib.RSI(num(data), timeperiod=int(period))))
        mom = staticmethod(lambda data, period=10: same(data, talib.MOM(num(data), timeperiod=int(period))))
        atr = staticmethod(lambda high, low, close, period=14: same(close, talib.ATR(num(high), num(low), num(close), timeperiod=int(period))))
        macd = staticmethod(lambda data, fast_period=12, slow_period=26, signal_period=9: same(
            data, *talib.MACD(num(data), fastperiod=int(fast_period), slowperiod=int(slow_period), signalperiod=int(signal_period))))
        bbands = staticmethod(lambda data, period=20, std_dev=2.0: same(
            data, *talib.BBANDS(num(data), timeperiod=int(period), nbdevup=float(std_dev), nbdevdn=float(std_dev))))
        highest = staticmethod(lambda data, period: rolled(data, period, "max"))
        lowest = staticmethod(lambda data, period: rolled(data, period, "min"))
        stdev = staticmethod(lambda data, period: talib.STDDEV(num(data), timeperiod=int(period)))
        roc = staticmethod(lambda data, length: talib.ROC(num(data), timeperiod=int(length)))
        rising = staticmethod(lambda data, length: change(data, length) > 0)
        falling = staticmethod(lambda data, length: change(data, length) < 0)
        crossunder = staticmethod(lambda a, b: crossover(b, a))
        cross = staticmethod(lambda a, b: crossover(a, b) | crossover(b, a))

    for name, fn in (("crossover", crossover), ("exrem", exrem), ("flip", flip), ("supertrend", supertrend), ("change", change), ("donchian", donchian)):
        setattr(ta, name, staticmethod(fn))
    _other(api, "openalgo.api")
    _other(ta, "openalgo.ta")
    _part("openalgo", api=api, ta=ta())


class _Asked(types.SimpleNamespace):
    """a request object: what the script filled in"""

    def __init__(self, *args, **kwargs):
        super().__init__(**kwargs)
        self.args = args


def _time_frame(module: str) -> tuple:
    """alpaca's TimeFrame and TimeFrameUnit: TimeFrame.Day, TimeFrame(5, TimeFrameUnit.Minute)"""
    class TimeFrameUnit(str, enum.Enum):
        Minute, Hour, Day, Week, Month = "Min", "Hour", "Day", "Week", "Month"

    class TimeFrame:
        def __init__(self, amount=1, unit=TimeFrameUnit.Day):
            self.amount, self.amount_value, self.unit, self.unit_value = amount, amount, unit, unit
            self.value = f"{amount}{getattr(unit, 'value', unit)}"

        def __str__(self):
            return self.value

    for unit in TimeFrameUnit:
        setattr(TimeFrame, unit.name, TimeFrame(1, unit))
    return TimeFrame, TimeFrameUnit


def _span(timeframe) -> str:
    text = str(getattr(timeframe, "value", timeframe))
    m = re.fullmatch(r"(\d*)\s*([A-Za-z]+)", text)
    return f"{m[1] or 1}{ {'month': 'M'}.get(m[2].lower(), m[2].lower()) }" if m else text


def alpaca(bars: Bars) -> None:
    """alpaca_trade_api.REST.get_bars(...).df and alpaca-py's historical data clients"""
    def table(symbols, timeframe, start, nested) -> pd.DataFrame:
        names = ticker_list(symbols)
        parts = {s: bars.frame(s, _span(timeframe), start).assign(trade_count=0, vwap=lambda d: d["close"]) for s in names}
        if nested:
            return pd.concat(parts, names=["symbol", "timestamp"])
        out = pd.concat([p.rename_axis("timestamp") if len(names) == 1 else p.rename_axis("timestamp").assign(symbol=s) for s, p in parts.items()])
        return out[["close", "high", "low", "trade_count", "open", "volume", "vwap"] + (["symbol"] if len(names) > 1 else [])]

    class REST:
        def __init__(self, *args, **kwargs):
            pass

        def get_bars(self, symbol, timeframe, start=None, end=None, *args, **kwargs):
            return types.SimpleNamespace(df=table(symbol, timeframe, start, False))

        get_crypto_bars = get_bars

    class DataClient:
        def __init__(self, *args, **kwargs):
            pass

        def _bars(self, request, *args, **kwargs):
            asked = getattr(request, "symbol_or_symbols", None)
            return types.SimpleNamespace(df=table(asked, getattr(request, "timeframe", "1Day"), getattr(request, "start", None), True))

        get_stock_bars = get_crypto_bars = _bars

    _other(REST, "alpaca_trade_api.REST")
    _other(DataClient, "alpaca.data.historical")
    frame, unit = _time_frame("alpaca")
    requests = {n: type(n, (_Asked,), {}) for n in ("StockBarsRequest", "CryptoBarsRequest")}
    clients = {n: DataClient for n in ("StockHistoricalDataClient", "CryptoHistoricalDataClient")}
    _part("alpaca_trade_api", REST=REST, TimeFrame=frame, TimeFrameUnit=unit)
    _part("alpaca_trade_api.rest", REST=REST, TimeFrame=frame, TimeFrameUnit=unit)
    _part("alpaca")
    _part("alpaca.data", TimeFrame=frame, TimeFrameUnit=unit, **clients, **requests)
    _part("alpaca.data.historical", **clients)
    _part("alpaca.data.historical.stock", **clients)
    _part("alpaca.data.historical.crypto", **clients)
    _part("alpaca.data.requests", **requests)
    _part("alpaca.data.timeframe", TimeFrame=frame, TimeFrameUnit=unit)


def chinese(bars: Bars) -> None:
    """akshare and tushare: daily bars"""
    # its columns: date, open, close, high, low, volume, turnover, range %, change %, change, share of the float traded
    def hist(symbol="", period="daily", start_date=None, end_date=None, adjust="", **kwargs):
        df = bars.frame(symbol, _tf(period), start_date)
        c, back = df["close"], df["close"].shift(1).fillna(df["open"])
        return pd.DataFrame({"\u65e5\u671f": df.index.strftime("%Y-%m-%d"), "\u5f00\u76d8": df["open"], "\u6536\u76d8": c, "\u6700\u9ad8": df["high"], "\u6700\u4f4e": df["low"],
                             "\u6210\u4ea4\u91cf": df["volume"], "\u6210\u4ea4\u989d": df["volume"] * c, "\u632f\u5e45": (df["high"] - df["low"]) / back * 100,
                             "\u6da8\u8dcc\u5e45": (c / back - 1) * 100, "\u6da8\u8dcc\u989d": c - back, "\u6362\u624b\u7387": 0.0}).reset_index(drop=True)

    def daily(symbol="", start_date=None, end_date=None, adjust="", **kwargs):
        df = bars.frame(symbol, "1d", start_date)
        return df.assign(date=df.index.strftime("%Y-%m-%d"), amount=df["volume"] * df["close"])[["date"] + OHLCV + ["amount"]].reset_index(drop=True)

    _part("akshare", stock_zh_a_hist=hist, index_zh_a_hist=hist, stock_hk_hist=hist, stock_us_hist=hist, fund_etf_hist_em=hist,
          stock_zh_a_daily=daily, fund_etf_hist_sina=daily, stock_zh_index_daily=daily, futures_zh_daily_sina=daily,
          futures_main_sina=daily, stock_us_daily=daily, stock_hk_daily=daily,
          tool_trade_date_hist_sina=lambda: pd.DataFrame({"trade_date": bars.frame("000001", "1d").index.date}))

    def pro_daily(ts_code="", trade_date=None, start_date=None, end_date=None, fields=None, **kwargs):
        df = bars.frame(ts_code, "1d", start_date)
        back = df["close"].shift(1).fillna(df["open"])
        out = pd.DataFrame({"ts_code": ts_code, "trade_date": df.index.strftime("%Y%m%d"), "open": df["open"], "high": df["high"],
                            "low": df["low"], "close": df["close"], "pre_close": back, "change": df["close"] - back,
                            "pct_chg": (df["close"] / back - 1) * 100, "vol": df["volume"], "amount": df["volume"] * df["close"] / 1000})
        out = out.iloc[::-1].reset_index(drop=True)         # the newest day first
        return out[[f.strip() for f in fields.split(",") if f.strip() in out.columns]] if isinstance(fields, str) and fields.strip() else out

    def k_data(code="", start=None, end=None, ktype="D", **kwargs):
        df = bars.frame(code, _tf(ktype, True), start)
        return pd.DataFrame({"date": df.index.strftime("%Y-%m-%d"), "open": df["open"], "close": df["close"], "high": df["high"],
                             "low": df["low"], "volume": df["volume"], "code": code}).reset_index(drop=True)

    class Pro:
        daily = index_daily = fund_daily = hk_daily = us_daily = fut_daily = staticmethod(pro_daily)

    _other(Pro, "tushare.pro_api")
    _part("tushare", set_token=lambda *a, **k: None, pro_api=lambda *a, **k: Pro(), pro_bar=pro_daily, get_k_data=k_data,
          get_hist_data=lambda code="", start=None, end=None, ktype="D", **k: k_data(code, start, end, ktype).set_index("date").iloc[::-1])


def baostock(bars: Bars) -> None:
    """baostock: rows of texts, taken one by one or as a frame"""
    class Rows:
        error_code, error_msg = "0", "success"

        def __init__(self, rows=(), fields=()):
            self.fields, self.data, self.cur = list(fields), [list(x) for x in rows], -1

        def next(self):
            self.cur += 1
            return self.cur < len(self.data)

        def get_row_data(self):
            return self.data[self.cur] if 0 <= self.cur < len(self.data) else []

        def get_data(self):
            return pd.DataFrame(self.data[max(self.cur, 0):], columns=self.fields)

    def history(code, fields="date,open,high,low,close,volume", start_date=None, end_date=None, frequency="d", adjustflag="3"):
        tf = {"m": "1M"}.get(str(frequency).lower()) or _tf(str(frequency).lower(), True)
        df = bars.frame(code, tf, start_date)
        back = df["close"].shift(1).fillna(df["open"])
        out = pd.DataFrame({"date": df.index.strftime("%Y-%m-%d"), "time": df.index.strftime("%Y%m%d%H%M%S000"), "code": code, "adjustflag": str(adjustflag), "tradestatus": "1", "isST": "0"}, index=df.index)
        for k, v in {**{k: df[k] for k in OHLCV[:4]}, "preclose": back, "amount": df["volume"] * df["close"], "turn": df["close"] * 0, "pctChg": (df["close"] / back - 1) * 100}.items():
            out[k] = v.map("{:.10f}".format)
        out["volume"] = df["volume"].map("{:.0f}".format)
        asked = [f.strip() for f in (fields.split(",") if isinstance(fields, str) else fields) if f.strip()]
        for f in asked:
            if f not in out:        # the ratios of a company: none here
                out[f] = ""
        return Rows(out[asked].to_numpy().tolist(), asked)

    def days(start_date=None, end_date=None):
        df = bars.frame("sh.000001", "1d", start_date)
        have, every = set(df.index.normalize()), pd.date_range(df.index[0].normalize(), df.index[-1].normalize())
        return Rows([(d.strftime("%Y-%m-%d"), str(int(d in have))) for d in every], ("calendar_date", "is_trading_day"))

    _part("baostock", login=lambda *a, **k: Rows(), logout=lambda *a, **k: Rows(), query_history_k_data_plus=history, query_history_k_data=history, query_trade_dates=days,
          query_stock_basic=lambda code="", code_name="": Rows([(code, code_name or code, "1990-12-19", "", "1", "1")] if code else (), ("code", "code_name", "ipoDate", "outDate", "type", "status")))


def datareader(bars: Bars) -> None:
    """pandas_datareader: daily prices of the vendors of shares; of FRED only the series that are prices of a market"""
    fred = {"SP500": "^GSPC", "NASDAQCOM": "^IXIC", "NASDAQ100": "^NDX", "DJIA": "^DJI", "DEXUSEU": "EURUSD=X", "DEXUSUK": "GBPUSD=X", "DEXJPUS": "USDJPY=X", "DCOILWTICO": "CL=F",
            "GOLDAMGBD228NLBM": "GC=F", "GOLDPMGBD228NLBM": "GC=F", "CBBTCUSD": "BTC-USD", "CBETHUSD": "ETH-USD"}
    columns = ["High", "Low", "Open", "Close", "Volume", "Adj Close"]

    class RemoteDataError(IOError):
        pass

    def table(name, start, interval):
        df = bars.frame(name, _tf({"d": "1d", "wk": "1wk", "mo": "1mo", "m": "1mo", "w": "1wk"}.get(str(interval), interval or "1d")), start)
        df = df.tz_localize(None).rename(columns=str.capitalize)
        return df.assign(**{"Adj Close": df["Close"]})[columns]

    def reader(name=None, data_source=None, start=None, end=None, retry_count=3, pause=0.1, session=None, api_key=None, interval="d", **kwargs):
        source = str(data_source or "yahoo").lower()
        series = [name] if isinstance(name, str) else list(name)
        if source == "fred" and all(s in fred for s in series):
            out = pd.concat({s: table(fred[s], start, "d")["Close"] for s in series}, axis=1)
            out.index = out.index.normalize().rename("DATE")
            return out
        if source in ("fred", "famafrench", "oecd", "eurostat", "tsp", "econdb", "bankofcanada", "nasdaq", "yahoo-actions", "yahoo-dividends", "stlouisfed", "wb"):
            raise RemoteDataError(f"no series of {source} here: {name}")
        if isinstance(name, str):
            out = table(name, start, interval)
        else:
            names = [str(n) for n in name]
            out = pd.concat({n: table(n, start, interval) for n in names}, axis=1).swaplevel(0, 1, axis=1)[[(c, n) for c in ["Adj Close", "Close", "High", "Low", "Open", "Volume"] for n in names]]
            out.columns.names = ["Attributes", "Symbols"]
        if source == "stooq":           # the last day first, no second close
            out = out.iloc[::-1].drop(columns="Adj Close", level=0 if out.columns.nlevels > 1 else None)
        elif source in ("iex", "av-daily", "av-daily-adjusted", "tiingo"):
            out.columns = out.columns.map(lambda c: c.lower() if isinstance(c, str) else (c[0].lower(), c[1]))
        return out

    def by(source):
        return lambda symbols=None, start=None, end=None, *args, **kwargs: reader(symbols, source, start, end, interval=kwargs.get("interval") or "d")

    def reader_class(source):
        class Reader:
            def __init__(self, symbols=None, start=None, end=None, *args, **kwargs):
                self.args = symbols, source, start, end

            def read(self):
                return reader(*self.args)
        return Reader

    calls = {"DataReader": reader, "get_data_yahoo": by("yahoo"), "get_data_stooq": by("stooq"), "get_data_google": by("google"), "get_data_tiingo": by("tiingo"), "get_data_alphavantage": by("av-daily"),
             "get_data_quandl": by("quandl"), "get_data_moex": by("moex"), "get_data_fred": by("fred")}
    _part("pandas_datareader", **calls)
    _part("pandas_datareader.data", **calls, RemoteDataError=RemoteDataError)
    _part("pandas_datareader._utils", RemoteDataError=RemoteDataError)
    _part("pandas_datareader.yahoo")
    _part("pandas_datareader.yahoo.daily", YahooDailyReader=reader_class("yahoo"))
    _part("pandas_datareader.stooq", StooqDailyReader=reader_class("stooq"))


def vendors(bars: Bars) -> None:
    """yahoo_fin, openbb, polygon, tvDatafeed, alpha_vantage"""
    def get_data(ticker, start_date=None, end_date=None, index_as_date=True, interval="1d", **kwargs):
        df = bars.frame(ticker, interval, start_date)
        df.index = df.index.tz_localize(None)
        df = df.assign(adjclose=df["close"], ticker=str(ticker).upper())[["open", "high", "low", "close", "adjclose", "volume", "ticker"]]
        return df if index_as_date else df.rename_axis("date").reset_index()

    _part("yahoo_fin")
    _part("yahoo_fin.stock_info", get_data=get_data, get_live_price=bars.last)

    liked = types.SimpleNamespace(output_type="OBBject")

    def historical(symbol="SPY", start_date=None, end_date=None, interval="1d", **kwargs):
        names = ticker_list(symbol)
        parts = {s: bars.frame(s, interval, start_date).tz_localize(None).rename_axis("date") for s in names}
        df = parts[names[0]] if len(names) == 1 else pd.concat([p.assign(symbol=s) for s, p in parts.items()])
        if liked.output_type == "dataframe":
            return df
        return types.SimpleNamespace(to_df=lambda *a, **k: df.copy(), to_dataframe=lambda *a, **k: df.copy(), results=df.reset_index().to_dict("records"))

    price = types.SimpleNamespace(price=types.SimpleNamespace(historical=historical))
    names = {k: price for k in ("equity", "crypto", "currency", "index", "etf")}
    names["user"] = types.SimpleNamespace(preferences=liked, credentials=types.SimpleNamespace())
    _part("openbb", obb=_other(type("OBB", (), names), "openbb.obb")())

    def load(symbol, start_date=None, *args, interval=1440, **kwargs):
        df = bars.prices.frame(symbol, _tf(interval, True), start_date).tz_localize(None).rename_axis("date")
        return df.assign(**{"Adj Close": df["Close"]})[["Open", "High", "Low", "Close", "Adj Close", "Volume"]]

    _part("openbb_terminal")
    _part("openbb_terminal.sdk", openbb=_other(type("SDK", (), {k: types.SimpleNamespace(load=load) for k in ("stocks", "crypto", "forex", "etf")}),
                                               "openbb_terminal.sdk.openbb")())

    class RESTClient:
        def __init__(self, *args, **kwargs):
            pass

        def get_aggs(self, ticker, multiplier=1, timespan="day", from_=None, to=None, **kwargs):
            df = bars.frame(ticker, _span(f"{multiplier}{timespan}"), from_)
            return [types.SimpleNamespace(timestamp=t, open=o, high=h, low=low, close=c, volume=v, vwap=c, transactions=0)
                    for t, o, h, low, c, v in zip(_ms(df.index), *(df[k].tolist() for k in OHLCV))]

        def list_aggs(self, *args, **kwargs):
            return iter(self.get_aggs(*args, **kwargs))

    _part("polygon", RESTClient=_other(RESTClient, "polygon.RESTClient"))
    _part("polygon.rest", RESTClient=RESTClient)

    Interval = enum.Enum("Interval", {f"in_{k}": v for k, v in {
        "1_minute": "1", "3_minute": "3", "5_minute": "5", "15_minute": "15", "30_minute": "30", "45_minute": "45", "1_hour": "1H", "2_hour": "2H",
        "3_hour": "3H", "4_hour": "4H", "daily": "1D", "weekly": "1W", "monthly": "1M"}.items()})

    class TvDatafeed:
        def __init__(self, *args, **kwargs):
            pass

        def get_hist(self, symbol, exchange="NSE", interval=Interval.in_daily, n_bars=10, *args, **kwargs):
            v = str(getattr(interval, "value", interval))
            df = bars.frame(symbol, "1M" if v == "1M" else _tf(v, True)).rename_axis("datetime")
            df.index = df.index.tz_localize(None)
            return df.assign(symbol=f"{exchange}:{symbol}")[["symbol"] + OHLCV]

    _part("tvDatafeed", TvDatafeed=_other(TvDatafeed, "tvDatafeed.TvDatafeed"), Interval=Interval)

    class TimeSeries:
        def __init__(self, *args, output_format="json", **kwargs):
            self.pandas = output_format == "pandas"

        def _get(self, symbol, interval="1d", adjusted=False):
            df = bars.frame(symbol, interval)[OHLCV]
            df.index = df.index.tz_localize(None)
            names = ["1. open", "2. high", "3. low", "4. close"] + (["5. adjusted close", "6. volume"] if adjusted else ["5. volume"])
            df = df.assign(adj=df["close"])[OHLCV[:4] + (["adj"] if adjusted else []) + ["volume"]].iloc[::-1].rename_axis("date")
            df.columns = names
            meta = {"2. Symbol": symbol}
            return (df, meta) if self.pandas else ({str(t): {k: str(v) for k, v in r.items()} for t, r in df.to_dict("index").items()}, meta)

        def get_daily(self, symbol, *args, **kwargs):
            return self._get(symbol)

        def get_daily_adjusted(self, symbol, *args, **kwargs):
            return self._get(symbol, adjusted=True)

        def get_intraday(self, symbol, interval="15min", *args, **kwargs):
            return self._get(symbol, interval)

    _part("alpha_vantage")
    _part("alpha_vantage.timeseries", TimeSeries=_other(TimeSeries, "alpha_vantage.timeseries.TimeSeries"))


CLIENTS = ((binance, ("binance",)), (metatrader5, ("MetaTrader5",)), (openalgo, ("openalgo",)), (alpaca, ("alpaca_trade_api", "alpaca")),
           (chinese, ("akshare", "tushare")), (baostock, ("baostock",)), (datareader, ("pandas_datareader",)), (vendors, ("yahoo_fin", "openbb", "openbb_terminal", "polygon", "tvDatafeed", "alpha_vantage")))


def install(prices: Prices, *texts: str) -> list:
    """put the clients in place that the script or a module of its repository imports, after install_missing_finder (which takes
    an installed live client away); returns the packages put in place"""
    named = set()
    for text in texts:
        named |= set(re.findall(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", text, re.M))
    bars, out = Bars(prices), []
    for make, packages in CLIENTS:
        if named & set(packages):
            make(bars)
            for p in packages:
                if p not in named:      # another package of the same maker stays what it was
                    for m in [m for m in sys.modules if m == p or m.startswith(p + ".")]:
                        del sys.modules[m]
            out += [p for p in packages if p in named]
    return out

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
"""tradingview_ta after its public documentation: the technical rating of a market, computed from the prices a program sees here.

[RATING] Eleven oscillators and fifteen averages vote buy, sell or neutral by the rules TradingView publishes for its technical ratings; the rating
is the mean of the two groups' means (above 0.1 BUY, above 0.5 STRONG_BUY, and the same below). As on the website the candle under way is the
last one. A column nobody publishes the arithmetic of is None.
"""
from __future__ import annotations

import datetime as dt
import types

import numpy as np

try:
    from scipy.signal import lfilter
except ImportError:
    lfilter = None

SECONDS = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "1d": 86400, "1W": 604800, "1M": 2592000}
ROWS = 700      # candles behind an average of 200


def sma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = np.convolve(x, np.full(n, 1.0 / n), "valid")
    return out


def smooth(x, a, n):
    """an exponential average that begins with the mean of its first n values"""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    first = int(np.argmax(~np.isnan(x))) if len(x) else 0
    if len(x) - first < n:
        return out
    last = out[first + n - 1] = x[first:first + n].mean()
    if lfilter is not None:
        out[first + n:] = lfilter([a], [1.0, a - 1.0], x[first + n:], zi=[(1.0 - a) * last])[0]
        return out
    for i in range(first + n, len(x)):
        last = out[i] = last + a * (x[i] - last)
    return out


def ema(x, n):
    return smooth(x, 2.0 / (n + 1), n)


def rma(x, n):
    return smooth(x, 1.0 / n, n)


def windows(x, n):
    return np.lib.stride_tricks.sliding_window_view(x, n) if len(x) >= n else np.empty((0, n))


def over(x, n, how):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = how(windows(x, n), axis=1)
    return out


def wma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = windows(x, n) @ np.arange(1, n + 1) / (n * (n + 1) / 2)
    return out


def rsi(x, n=14):
    d = np.diff(x, prepend=np.nan)
    up, down = rma(np.where(np.isnan(d), np.nan, np.maximum(d, 0)), n), rma(np.where(np.isnan(d), np.nan, np.maximum(-d, 0)), n)
    return np.where(down == 0, 100.0, 100.0 - 100.0 / (1.0 + up / np.where(down == 0, 1.0, down)))


def stoch(x, low, high, n):
    a, b = over(low, n, np.min), over(high, n, np.max)
    return np.where(b > a, (x - a) / np.where(b > a, b - a, 1.0) * 100.0, 50.0)


def columns(rows) -> dict:
    """name -> (value, value a candle before)"""
    o, h, low, c, v = rows[:, 1:].T
    out = {"open": o, "high": h, "low": low, "close": c, "volume": v}
    for n in (5, 10, 20, 30, 50, 100, 200):
        out[f"SMA{n}"], out[f"EMA{n}"] = sma(c, n), ema(c, n)
    out["RSI"], out["RSI7"] = rsi(c), rsi(c, 7)
    k = sma(stoch(c, low, h, 14), 3)
    out["Stoch.K"], out["Stoch.D"] = k, sma(k, 3)
    r = out["RSI"]
    k = sma(stoch(r, r, r, 14), 3)
    out["Stoch.RSI.K"], out["Stoch.RSI.D"] = k, sma(k, 3)
    x = (h + low + c) / 3.0
    away = over(x, 20, lambda w, axis: np.abs(w - w.mean(axis=1, keepdims=True)).mean(axis=1))
    out["CCI20"] = (x - sma(x, 20)) / (0.015 * np.where(away == 0, np.nan, away))
    before = np.r_[np.nan, c[:-1]]
    tr = np.fmax(h - low, np.fmax(np.abs(h - before), np.abs(low - before)))
    atr = out["ATR"] = rma(tr, 14)
    up, down = np.diff(h, prepend=np.nan), -np.diff(low, prepend=np.nan)
    plus = out["ADX+DI"] = 100.0 * rma(np.where((up > down) & (up > 0), up, 0.0), 14) / atr
    minus = out["ADX-DI"] = 100.0 * rma(np.where((down > up) & (down > 0), down, 0.0), 14) / atr
    out["ADX"] = rma(100.0 * np.abs(plus - minus) / np.where(plus + minus == 0, 1.0, plus + minus), 14)
    mid = (h + low) / 2.0
    out["AO"] = sma(mid, 5) - sma(mid, 34)
    out["Mom"] = np.r_[np.full(min(10, len(c)), np.nan), c[10:] - c[:-10]]
    line = out["MACD.macd"] = ema(c, 12) - ema(c, 26)
    out["MACD.signal"] = ema(line, 9)
    out["MACD.hist"] = line - out["MACD.signal"]
    out["W.R"] = stoch(c, low, h, 14) - 100.0
    e = ema(c, 13)
    out["BBPower"], out["bull"], out["bear"] = h + low - 2 * e, h - e, low - e
    press, span = c - np.fmin(low, before), np.fmax(h, before) - np.fmin(low, before)
    parts = [sma(np.nan_to_num(press), n) / np.where(sma(np.nan_to_num(span), n) == 0, np.nan, sma(np.nan_to_num(span), n)) for n in (7, 14, 28)]
    out["UO"] = 100.0 * (4 * parts[0] + 2 * parts[1] + parts[2]) / 7.0
    half = lambda n: (over(h, n, np.max) + over(low, n, np.min)) / 2.0      # noqa: E731
    out["Ichimoku.BLine"], out["conversion"] = half(26), half(9)
    out["lead1"], out["lead2"] = (out["Ichimoku.BLine"] + out["conversion"]) / 2.0, half(52)
    out["VWMA"] = sma(c * v, 20) / np.where(sma(v, 20) == 0, np.nan, sma(v, 20))
    out["HullMA9"] = wma(2 * wma(c, 4) - wma(c, 9), 3)
    dev = over(c, 20, np.std)
    out["BB.upper"], out["BB.lower"] = out["SMA20"] + 2 * dev, out["SMA20"] - 2 * dev
    out["change"] = np.r_[np.nan, (c[1:] / c[:-1] - 1.0) * 100.0]
    return {k: (float(x[-1]), float(x[-2]) if len(x) > 1 else np.nan) for k, x in out.items()}


def votes(k) -> tuple:
    """({oscillator: 1, 0 or -1}, {average: 1, 0 or -1})"""
    now, last = (lambda n: k[n][0]), (lambda n: k[n][1])
    close = now("close")
    rises = close > now("EMA50")
    crossed = lambda a, b: 1 if last(a) <= last(b) and now(a) > now(b) else -1 if last(a) >= last(b) and now(a) < now(b) else 0      # noqa: E731
    lines = lambda a, b, low, high: 1 if now(a) < low and now(b) < low and crossed(a, b) > 0 else -1 if now(a) > high and now(b) > high and crossed(a, b) < 0 else 0      # noqa: E731
    turned = lambda n, low, high: 1 if now(n) < low and now(n) > last(n) else -1 if now(n) > high and now(n) < last(n) else 0      # noqa: E731
    di = crossed("ADX+DI", "ADX-DI")
    ao = 1 if last("AO") <= 0 < now("AO") else -1 if last("AO") >= 0 > now("AO") else 0
    first = {"RSI": turned("RSI", 30, 70), "STOCH.K": lines("Stoch.K", "Stoch.D", 20, 80), "CCI": turned("CCI20", -100, 100), "ADX": di if now("ADX") > 20 else 0, "AO": ao,
             "Mom": int(np.sign(np.nan_to_num(now("Mom") - last("Mom")))), "MACD": int(np.sign(np.nan_to_num(now("MACD.macd") - now("MACD.signal")))),
             "Stoch.RSI": 1 if not rises and lines("Stoch.RSI.K", "Stoch.RSI.D", 20, 1e9) > 0 else -1 if rises and lines("Stoch.RSI.K", "Stoch.RSI.D", -1e9, 80) < 0 else 0,
             "W%R": turned("W.R", -80, -20), "BBP": 1 if rises and now("bear") < 0 and now("bear") > last("bear") else -1 if not rises and now("bull") > 0 and now("bull") < last("bull") else 0,
             "UO": 1 if now("UO") > 70 else -1 if now("UO") < 30 else 0}
    second = {}
    for n in (10, 20, 30, 50, 100, 200):
        for kind in ("EMA", "SMA"):
            second[f"{kind}{n}"] = 0 if np.isnan(now(f"{kind}{n}")) else int(np.sign(close - now(f"{kind}{n}")))
    base, turn, a, b = now("Ichimoku.BLine"), now("conversion"), now("lead1"), now("lead2")
    second["Ichimoku"] = 1 if a > b and base > a and turn > base and close > turn else -1 if a < b and base < a and turn < base and close < turn else 0
    for name, n in (("VWMA", "VWMA"), ("HullMA", "HullMA9")):
        second[name] = 0 if np.isnan(now(n)) else int(np.sign(close - now(n)))
    return first, second


def word(x) -> str:
    return "STRONG_BUY" if x > 0.5 else "BUY" if x > 0.1 else "STRONG_SELL" if x < -0.5 else "SELL" if x < -0.1 else "NEUTRAL"


def told(group, mean) -> dict:
    n = lambda x: sum(v == x for v in group.values())       # noqa: E731
    return {"RECOMMENDATION": word(mean), "BUY": n(1), "SELL": n(-1), "NEUTRAL": n(0)}


class Analysis:
    exchange = symbol = screener = interval = ""
    time = summary = oscillators = moving_averages = indicators = None


class Interval:
    INTERVAL_1_MINUTE, INTERVAL_5_MINUTES, INTERVAL_15_MINUTES, INTERVAL_30_MINUTES, INTERVAL_1_HOUR, INTERVAL_2_HOURS, INTERVAL_4_HOURS, INTERVAL_1_DAY, INTERVAL_1_WEEK, INTERVAL_1_MONTH = SECONDS


class Exchange:
    FOREX, CFD = "FX_IDC", "TVC"


def modules(account, ask) -> dict:
    def look(symbol, exchange, screener, interval) -> Analysis:
        ask()
        market = account.market(f"{exchange}:{symbol}" if exchange.upper() == "NSE" else symbol)
        if market is None:
            raise Exception("Exchange or symbol not found.")
        name = (market.name, interval)
        rows = market.candles(SECONDS.get(interval, 86400), ROWS)
        account.asked[market.name, SECONDS.get(interval, 86400)] = account.asked.get((market.name, SECONDS.get(interval, 86400)), 0) + 1
        if len(rows) < 2:
            raise Exception("Exchange or symbol not found.")
        key = (name, rows[-1].tobytes())
        if key in kept:
            return kept[key]
        with np.errstate(all="ignore"):
            k = columns(rows)
            first, second = votes(k)
        other, mean = float(np.mean(list(first.values()))), float(np.mean(list(second.values())))
        a = Analysis()
        a.symbol, a.exchange, a.screener, a.interval, a.time = symbol, exchange, screener, interval, dt.datetime.now()
        a.summary, a.oscillators, a.moving_averages = told(first | second, (other + mean) / 2), told(first, other), told(second, mean)
        for part, group in ((a.oscillators, first), (a.moving_averages, second)):
            part["COMPUTE"] = {n: {1: "BUY", -1: "SELL"}.get(v, "NEUTRAL") for n, v in group.items()}
        seen = {n: (None if np.isnan(x) else x) for n, (x, _) in k.items() if n not in ("bull", "bear", "conversion", "lead1", "lead2")}
        seen |= {n + "[1]": (None if np.isnan(k[n][1]) else k[n][1]) for n in ("RSI", "Stoch.K", "Stoch.D", "CCI20", "ADX+DI", "ADX-DI", "AO", "Mom")}
        a.indicators = Known(seen | {"Recommend.All": (other + mean) / 2, "Recommend.Other": other, "Recommend.MA": mean})
        kept.clear()
        kept[key] = a
        return a

    kept: dict = {}

    class TA_Handler:
        def __init__(self, screener="", exchange="", symbol="", interval="", timeout=None, proxies=None, **k):
            self.screener, self.exchange, self.symbol, self.interval, self.timeout, self.proxies = screener, exchange, symbol, interval, timeout, proxies
            self.indicators = []

        def set_screener_as_stock(self, country):
            self.screener = country

        def set_screener_as_crypto(self):
            self.screener = "crypto"

        def set_screener_as_cfd(self):
            self.screener = "cfd"

        def set_screener_as_forex(self):
            self.screener = "forex"

        def set_exchange_as_forex(self):
            self.exchange = Exchange.FOREX

        def set_exchange_as_cfd(self):
            self.exchange = Exchange.CFD

        def set_exchange_as_crypto_or_stock(self, exchange):
            self.exchange = exchange

        def set_interval_as(self, interval):
            self.interval = interval

        def set_symbol_as(self, symbol):
            self.symbol = symbol

        def add_indicators(self, indicators):
            self.indicators += indicators

        def get_indicators(self, indicators=()):
            got = self.get_analysis().indicators
            return {n: got[n] for n in indicators} if indicators else got

        def get_analysis(self):
            return look(self.symbol, self.exchange or "", self.screener, self.interval or "1d")

    def get_multiple_analysis(screener="", interval="1d", symbols=(), additional_indicators=(), timeout=None, proxies=None, **k):
        out = {}
        for name in symbols:
            exchange, _, symbol = str(name).rpartition(":")
            try:
                out[str(name).upper()] = look(symbol, exchange, screener, interval or "1d")
            except Exception:       # noqa: BLE001 - one that is not found is None there
                out[str(name).upper()] = None
        return out

    m = types.ModuleType("tradingview_ta")
    m.__dict__.update(TA_Handler=TA_Handler, Analysis=Analysis, Interval=Interval, Exchange=Exchange, get_multiple_analysis=get_multiple_analysis, __version__="3.3.0",
                      TradingView=types.SimpleNamespace(indicators=[]), Compute=types.SimpleNamespace(), Recommendation=types.SimpleNamespace(buy="BUY", sell="SELL", neutral="NEUTRAL", strong_buy="STRONG_BUY", strong_sell="STRONG_SELL"))
    m.main = m
    return {"tradingview_ta": m, "tradingview_ta.main": m}


class Known(dict):
    def __missing__(self, name):
        return None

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
"""The `TA` class of finta 1.3 for strategies that import it, own implementation with the same results.

Every method takes the price frame first and is called on the class (`TA.SMA(df, 20)`). As in finta, the frame's
column names are matched in lower case, a `column=` keyword is lower-cased, and a frame without the needed
open/high/low/close (and volume) columns raises LookupError. The caller's frame is never changed.

Full rolling windows (mean, sum, max, min, std) go through Lean via `quantrolean_shims.rolling`; the weighted
average goes through the TA-Lib shim's WMA (Lean's LinearWeightedMovingAverage). Exponential averages keep pandas'
`ewm` because finta's `adjust=True` weighting and its `min_periods` have no Lean counterpart.

finta's own quirks are kept, because strategies were tuned on them: DEMA, BBANDS' middle band, KAMA's efficiency
ratio, IFT_RSI and PZO read `close` whatever `column` says; ADX smooths its DI with adjust=True; MOBO ignores its
period and multiplier; SQZMI ignores a given MA; STOCHRSI and SAR scale with the whole series' extremes / spread;
PSAR returns psar, psarbear, psarbull with the rising line in both of the last two; QSTICK returns only the last `period` rows; ICHIMOKU's chikou line
looks ahead; FISH switches numpy's divide warning off for the process. KAMA and EVWMA are computed as finta meant
them (its loops call `Series.iteritems`, which pandas 2 removed); LWMA, VIDYA, ALMA, MAMA, SWI and TMF raise
NotImplementedError as in finta.
"""
from __future__ import annotations

import functools
import math

import numpy as np
import pandas as pd
from pandas import DataFrame, Series

from quantrolean_shims.rolling import decimal_safe, gapless, rolling as _roll

_NAMES = {"o": "open", "h": "high", "l": "low", "v": "volume"}


def _validated(need: str = "ohlc"):
    """a TA method: finta's input check (see _check) around a function called on the class"""

    def deco(fn):
        return staticmethod(_check(need)(fn))

    return deco


def _check(need: str = "ohlc"):
    """finta's input check: lower-case the frame's columns (on a copy) and the `column` keyword, then require the
    columns of `need` (o, h, l, c, v; c = the requested column). Methods that need volume carry two checks, the
    outer one for o/h/l/c first, as in finta."""

    def deco(fn):
        @functools.wraps(fn)
        def call(*args, **kwargs):
            args = list(args)
            k = 0 if args and isinstance(args[0], pd.DataFrame) else 1
            frame = args[k]
            lower = [c.lower() for c in frame.columns]
            if lower != list(frame.columns):
                frame = frame.rename(columns=dict(zip(frame.columns, lower)))
            col = kwargs.get("column", "close").lower()
            if col != "close":
                kwargs["column"] = col
            for ch in need:
                name = col if ch == "c" else _NAMES[ch]
                if name not in frame.columns:
                    raise LookupError(f'Must have a dataframe column named "{name}"')
            args[k] = frame
            return fn(*args, **kwargs)

        return call

    return deco


def _ewm(s: Series, **kw) -> Series:
    return s.ewm(**kw).mean()


def _wma(s: Series, n: int) -> np.ndarray:
    """linear weights 1..n over full windows (a window with a gap gives NaN), Lean's LWMA where it applies"""
    a = s.to_numpy(dtype=float, na_value=np.nan)
    out = np.full(len(a), np.nan)
    n = int(n)
    if n < 1 or len(a) < n:
        return out
    if gapless(a) and decimal_safe(a, "sum", n * n):
        import talib
        return np.asarray(talib.WMA(a, timeperiod=n), dtype=float)
    w = np.arange(1, n + 1, dtype=float)
    with np.errstate(invalid="ignore", over="ignore"):
        out[n - 1:] = np.lib.stride_tricks.sliding_window_view(a, n) @ w / (n * (n + 1) / 2)
    return out


def _sign(s: Series) -> np.ndarray:
    """+1 / -1 / 0 for rising / falling / flat (a gap counts as flat), as finta's sign lambda"""
    a = s.to_numpy(dtype=float, na_value=np.nan)
    return (a > 0).astype(np.int64) - (a < 0).astype(np.int64)


def _py_min(a, b):
    """Python's min(a, b): b only when b < a (a NaN in either keeps a)"""
    return np.where(b < a, b, a)


def _rsi(close: Series, period, adjust) -> Series:
    delta = close.diff()
    up = delta.where(~(delta < 0), 0.0)
    down = delta.where(~(delta > 0), 0.0).abs()
    rs = _ewm(up, alpha=1.0 / period, adjust=adjust) / _ewm(down, alpha=1.0 / period, adjust=adjust)
    return 100 - 100 / (1 + rs)


class TA:
    __version__ = "1.3"

    # ------------------------------------------------------------------------------------------------ averages
    @_validated()
    def SMA(ohlc: DataFrame, period: int = 41, column: str = "close") -> Series:
        return pd.Series(_roll(ohlc[column], period, "mean"), name=f"{period} period SMA")

    @_validated()
    def SMM(ohlc: DataFrame, period: int = 9, column: str = "close") -> Series:
        return pd.Series(ohlc[column].rolling(window=period).median(), name=f"{period} period SMM")

    @_validated()
    def SSMA(ohlc: DataFrame, period: int = 9, column: str = "close", adjust: bool = True) -> Series:
        return pd.Series(_ewm(ohlc[column], ignore_na=False, alpha=1.0 / period, min_periods=0, adjust=adjust),
                         name=f"{period} period SSMA")

    @_validated()
    def EMA(ohlc: DataFrame, period: int = 9, column: str = "close", adjust: bool = True) -> Series:
        return pd.Series(_ewm(ohlc[column], span=period, adjust=adjust), name=f"{period} period EMA")

    @_validated()
    def DEMA(ohlc: DataFrame, period: int = 9, column: str = "close", adjust: bool = True) -> Series:
        e = TA.EMA(ohlc, period)  # finta: the close line, adjust=True, whatever column / adjust say
        return pd.Series(2 * e - _ewm(e, span=period, adjust=adjust), name=f"{period} period DEMA")

    @_validated()
    def TEMA(ohlc: DataFrame, period: int = 9, adjust: bool = True) -> Series:
        e = TA.EMA(ohlc, period)
        e2 = _ewm(e, span=period, adjust=adjust)
        e3 = _ewm(_ewm(e, ignore_na=False, span=period, adjust=adjust), ignore_na=False, span=period, adjust=adjust)
        return pd.Series(3 * e - 3 * e2 + e3, name=f"{period} period TEMA")

    @_validated()
    def TRIMA(ohlc: DataFrame, period: int = 18) -> Series:
        return pd.Series(_roll(TA.SMA(ohlc, period), period, "sum") / period, name=f"{period} period TRIMA")

    @_validated()
    def TRIX(ohlc: DataFrame, period: int = 20, column: str = "close", adjust: bool = True) -> Series:
        m = ohlc[column]
        for _ in range(3):
            m = _ewm(m, span=period, adjust=adjust)
        return pd.Series(100 * (m.diff() / m), name=f"{period} period TRIX")

    @_validated()
    def LWMA(ohlc: DataFrame, period: int, column: str = "close") -> Series:
        raise NotImplementedError

    @_validated()
    @_check("ohlcv")
    def VAMA(ohlcv: DataFrame, period: int = 8, column: str = "close") -> Series:
        c, v = ohlcv[column], ohlcv["volume"]
        ratio = pd.Series(v * c / _roll(v, period, "mean"), name="VAMA")
        return pd.Series(_roll(ratio * c, period, "sum") / _roll(ratio, period, "sum"), name=f"{period} period VAMA")

    @_validated()
    @_check("ohlcv")
    def VIDYA(ohlcv: DataFrame, period: int = 9, smoothing_period: int = 12, column: str = "close") -> Series:
        raise NotImplementedError

    @_validated()
    def ER(ohlc: DataFrame, period: int = 10, column: str = "close") -> Series:
        c = ohlc[column]
        return pd.Series(c.diff(period).abs() / _roll(c.diff().abs(), period, "sum"), name=f"{period} period ER")

    @_validated()
    def KAMA(ohlc: DataFrame, er: int = 10, ema_fast: int = 2, ema_slow: int = 30, period: int = 20,
             column: str = "close") -> Series:
        fast, slow = 2 / (ema_fast + 1), 2 / (ema_slow + 1)
        sc = ((TA.ER(ohlc, er) * (fast - slow) + slow) ** 2).tolist()  # finta: ER of close
        sma = _roll(ohlc[column], period, "mean")
        seed = sma.shift().tolist()
        out = []
        for s, ma, price in zip(sc, seed, ohlc[column].tolist()):
            prev = out[-1] if out else None
            if prev is not None:
                out.append(prev + s * (price - prev))
            elif pd.notnull(ma):
                out.append(ma + s * (price - ma))
            else:
                out.append(None)
        return pd.Series(out, index=sma.index, name=f"{period} period KAMA.")

    @_validated()
    def ZLEMA(ohlc: DataFrame, period: int = 26, adjust: bool = True, column: str = "close") -> Series:
        c = ohlc[column]
        lagged = pd.Series(c + c.diff((period - 1) / 2), name=f"{period} period ZLEMA.")
        return pd.Series(_ewm(lagged, span=period, adjust=adjust), name=f"{period} period ZLEMA")

    @_validated()
    def WMA(ohlc: DataFrame, period: int = 9, column: str = "close") -> Series:
        c = ohlc[column]
        return pd.Series(_wma(c, period), index=c.index, name=f"{period} period WMA.")

    @_validated()
    def HMA(ohlc: DataFrame, period: int = 16) -> Series:
        c = ohlc["close"]
        delta = pd.Series(2 * _wma(c, int(period / 2)) - _wma(c, period), index=c.index)
        return pd.Series(_wma(delta, int(math.sqrt(period))), index=c.index, name=f"{period} period HMA.")

    @_validated()
    @_check("ohlcv")
    def EVWMA(ohlcv: DataFrame, period: int = 20) -> Series:
        v = ohlcv["volume"]
        # pandas' running sum on purpose: the x == 0 test below sees its rounding residue after a run of zero
        # volume (measured: Lean's exact sum gives 0 where finta continues with the close)
        vol_sum = v.rolling(window=period).sum()
        decay = ((vol_sum - v) / vol_sum).fillna(0).tolist()
        add = (v * ohlcv["close"] / vol_sum).tolist()
        out, prev = [], 0
        for x, y in zip(decay, add):
            prev = 0 if (x == 0 or y == 0) else prev * x + y
            out.append(prev)
        return pd.Series(out, index=ohlcv.index, name=f"{period} period EVWMA.")

    @_validated()
    @_check("ohlcv")
    def VWAP(ohlcv: DataFrame) -> Series:
        v = ohlcv["volume"]
        return pd.Series((v * TA.TP(ohlcv)).cumsum() / v.cumsum(), name="VWAP.")

    @_validated()
    def SMMA(ohlc: DataFrame, period: int = 42, column: str = "close", adjust: bool = True) -> Series:
        return pd.Series(_ewm(ohlc[column], alpha=1 / period, adjust=adjust), name="SMMA")

    @_validated()
    def ALMA(ohlc: DataFrame, period: int = 9, sigma: int = 6, offset: int = 0.85) -> Series:
        raise NotImplementedError

    @_validated()
    def MAMA(ohlc: DataFrame, period: int = 16) -> Series:
        raise NotImplementedError

    @_validated()
    def FRAMA(ohlc: DataFrame, period: int = 16, batch: int = 10) -> Series:
        if period % 2 != 0:
            print("FRAMA period must be even")
            raise AssertionError(None)
        c = ohlc.close
        window = batch * 2
        n1 = (_roll(c, batch, "max") - _roll(c, batch, "min")) / batch
        n3 = (_roll(c, window, "max") - _roll(c, window, "min")) / window
        with np.errstate(divide="ignore", invalid="ignore"):
            d = (np.log(n1 + n1.shift(batch)) - np.log(n3)) / np.log(2)
            alpha = np.clip(np.exp(-4.6 * (d - 1)), 0.01, 1).to_numpy()
        price = c.to_numpy()
        filt = price.copy()
        for i in range(window, len(filt)):
            filt[i] = price[i] * alpha[i] + (1 - alpha[i]) * filt[i - 1]
        return pd.Series(filt, index=ohlc.index, name=f"{period} period FRAMA.")

    # ------------------------------------------------------------------------------------------------ MACD family
    @_validated()
    def MACD(ohlc: DataFrame, period_fast: int = 12, period_slow: int = 26, signal: int = 9, column: str = "close",
             adjust: bool = True) -> DataFrame:
        c = ohlc[column]
        macd = pd.Series(_ewm(c, ignore_na=False, span=period_fast, adjust=adjust)
                         - _ewm(c, ignore_na=False, span=period_slow, adjust=adjust), name="MACD")
        sig = pd.Series(_ewm(macd, ignore_na=False, span=signal, adjust=adjust), name="SIGNAL")
        return pd.concat([macd, sig], axis=1)

    @_validated()
    def PPO(ohlc: DataFrame, period_fast: int = 12, period_slow: int = 26, signal: int = 9, column: str = "close",
            adjust: bool = True) -> DataFrame:
        c = ohlc[column]
        fast = _ewm(c, ignore_na=False, span=period_fast, adjust=adjust)
        slow = _ewm(c, ignore_na=False, span=period_slow, adjust=adjust)
        ppo = pd.Series((fast - slow) / slow * 100, name="PPO")
        sig = pd.Series(_ewm(ppo, ignore_na=False, span=signal, adjust=adjust), name="SIGNAL")
        return pd.concat([ppo, sig, pd.Series(ppo - sig, name="HISTO")], axis=1)

    @_validated()
    @_check("ohlcv")
    def VW_MACD(ohlcv: DataFrame, period_fast: int = 12, period_slow: int = 26, signal: int = 9,
                column: str = "close", adjust: bool = True) -> DataFrame:
        v = ohlcv["volume"]
        vp = v * ohlcv[column]

        def vwema(span):
            return _ewm(vp, ignore_na=False, span=span, adjust=adjust) / _ewm(v, ignore_na=False, span=span,
                                                                             adjust=adjust)

        macd = pd.Series(vwema(period_fast) - vwema(period_slow), name="MACD")
        sig = pd.Series(_ewm(macd, ignore_na=False, span=signal, adjust=adjust), name="SIGNAL")
        return pd.concat([macd, sig], axis=1)

    @_validated()
    @_check("ohlcv")
    def EV_MACD(ohlcv: DataFrame, period_fast: int = 20, period_slow: int = 40, signal: int = 9,
                adjust: bool = True) -> DataFrame:
        macd = pd.Series(TA.EVWMA(ohlcv, period_fast) - TA.EVWMA(ohlcv, period_slow), name="MACD")
        sig = pd.Series(_ewm(macd, ignore_na=False, span=signal, adjust=adjust), name="SIGNAL")
        return pd.concat([macd, sig], axis=1)

    # ------------------------------------------------------------------------------------------------ momentum
    @_validated()
    def MOM(ohlc: DataFrame, period: int = 10, column: str = "close") -> Series:
        return pd.Series(ohlc[column].diff(period), name="MOM")

    @_validated()
    def ROC(ohlc: DataFrame, period: int = 12, column: str = "close") -> Series:
        c = ohlc[column]
        return pd.Series(c.diff(period) / c.shift(period) * 100, name="ROC")

    @_validated()
    def VBM(ohlc: DataFrame, roc_period: int = 12, atr_period: int = 26, column: str = "close") -> Series:
        c = ohlc[column]
        return pd.Series((c.diff(roc_period) - c.shift(roc_period)) / TA.ATR(ohlc, atr_period), name="VBM")

    @_validated()
    def RSI(ohlc: DataFrame, period: int = 14, column: str = "close", adjust: bool = True) -> Series:
        return pd.Series(_rsi(ohlc[column], period, adjust), name=f"{period} period RSI")

    @_validated()
    def IFT_RSI(ohlc: DataFrame, column: str = "close", rsi_period: int = 5, wma_period: int = 9) -> Series:
        v1 = pd.Series(0.1 * (TA.RSI(ohlc, rsi_period) - 50), name="v1")  # finta: RSI of close
        v2 = pd.Series(_wma(v1, wma_period), index=v1.index)
        return pd.Series((v2 ** 2 - 1) / (v2 ** 2 + 1), name="IFT_RSI")

    @_validated()
    def SWI(ohlc: DataFrame, period: int = 16) -> Series:
        raise NotImplementedError

    @_validated()
    def DYMI(ohlc: DataFrame, column: str = "close", adjust: bool = True) -> Series:
        sd = _roll(ohlc[column], 5, "std")
        v = sd / _roll(sd, 10, "mean")
        t = 14 / v.round()
        t[t.isna()] = 0
        span = np.clip(t.to_numpy(dtype=float), 5, 30).astype(np.int64)
        close = ohlc["close"]
        out = []
        for i in range(14, len(ohlc)):
            p = int(span[i])
            part = close.iloc[0:i] if i - p < 0 else close.iloc[i - p:i]
            out.append(_rsi(part, p, adjust).to_numpy()[-1])
        return pd.Series(out if out else range(14, len(ohlc)), index=ohlc.index[14:].values)

    @_validated()
    def TR(ohlc: DataFrame) -> Series:
        h, low, prev = ohlc["high"], ohlc["low"], ohlc["close"].shift()
        tr = np.fmax(np.fmax((h - low).abs(), (h - prev).abs()), (prev - low).abs())
        return pd.Series(tr, name="TR")

    @_validated()
    def ATR(ohlc: DataFrame, period: int = 14) -> Series:
        return pd.Series(_roll(TA.TR(ohlc), period, "mean"), name=f"{period} period ATR")

    @_validated()
    def SAR(ohlc: DataFrame, af: int = 0.02, amax: int = 0.2) -> Series:
        high, low = ohlc.high.tolist(), ohlc.low.tolist()
        rising, extreme, step = True, high[0], af
        sar = [low[0] - (ohlc.high - ohlc.low).std()]
        for i in range(1, len(ohlc)):
            was_rising, was_extreme, was_step = rising, extreme, step
            lmin, lmax = min(low[i - 1], low[i]), max(high[i - 1], high[i])
            if was_rising:
                rising = low[i] > sar[-1]
                extreme = max(lmax, was_extreme)
            else:
                rising = high[i] >= sar[-1]
                extreme = min(lmin, was_extreme)
            if rising == was_rising:
                value = sar[-1] + (was_extreme - sar[-1]) * was_step
                step = min(amax, was_step + af)
                if rising:
                    step = step if extreme > was_extreme else was_step
                    value = min(value, lmin)
                else:
                    step = step if extreme < was_extreme else was_step
                    value = max(value, lmax)
            else:
                step = af
                value = extreme
            sar.append(value)
        return pd.Series(sar, index=ohlc.index)

    @_validated()
    def PSAR(ohlc: DataFrame, iaf: int = 0.02, maxaf: int = 0.2) -> DataFrame:
        n = len(ohlc)
        high, low = ohlc.high.tolist(), ohlc.low.tolist()
        psar = ohlc.close.to_numpy(copy=True)
        bull_line = [None] * n
        bull, step, hp, lp = True, iaf, high[0], low[0]
        for i in range(2, n):
            psar[i] = psar[i - 1] + step * ((hp if bull else lp) - psar[i - 1])
            flipped = False
            if bull:
                if low[i] < psar[i]:
                    bull, flipped, psar[i], lp, step = False, True, hp, low[i], iaf
            elif high[i] > psar[i]:
                bull, flipped, psar[i], hp, step = True, True, lp, high[i], iaf
            if not flipped:
                if bull:
                    if high[i] > hp:
                        hp, step = high[i], min(step + iaf, maxaf)
                    for back in (1, 2):
                        if low[i - back] < psar[i]:
                            psar[i] = low[i - back]
                else:
                    if low[i] < lp:
                        lp, step = low[i], min(step + iaf, maxaf)
                    for back in (1, 2):
                        if high[i - back] > psar[i]:
                            psar[i] = high[i - back]
            if bull:
                bull_line[i] = psar[i]
        # finta renames its two lines crosswise and builds the second from the first: both columns hold the
        # rising (bull) line, the falling one is lost
        bull_col = pd.Series(bull_line, name="psarbull", index=ohlc.index)
        return pd.concat([pd.Series(psar, name="psar", index=ohlc.index), bull_col.rename("psarbear"), bull_col],
                         axis=1)

    @_validated()
    def BBANDS(ohlc: DataFrame, period: int = 20, MA: Series = None, column: str = "close",
               std_multiplier: float = 2) -> DataFrame:
        std = _roll(ohlc[column], period, "std")
        if isinstance(MA, pd.Series):
            middle = pd.Series(MA, name="BB_MIDDLE")
        else:
            middle = pd.Series(TA.SMA(ohlc, period), name="BB_MIDDLE")  # finta: SMA of close
        return pd.concat([pd.Series(middle + std_multiplier * std, name="BB_UPPER"), middle,
                          pd.Series(middle - std_multiplier * std, name="BB_LOWER")], axis=1)

    @_validated()
    def MOBO(ohlc: DataFrame, period: int = 10, std_multiplier: float = 0.8, column: str = "close") -> DataFrame:
        return TA.BBANDS(ohlc, period=10, std_multiplier=0.8, column=column)

    @_validated()
    def BBWIDTH(ohlc: DataFrame, period: int = 20, MA: Series = None, column: str = "close") -> Series:
        bb = TA.BBANDS(ohlc, period, MA, column)
        return pd.Series((bb["BB_UPPER"] - bb["BB_LOWER"]) / bb["BB_MIDDLE"], name=f"{period} period BBWITH")

    @_validated()
    def PERCENT_B(ohlc: DataFrame, period: int = 20, MA: Series = None, column: str = "close") -> Series:
        bb = TA.BBANDS(ohlc, period, MA, column)
        return pd.Series((ohlc["close"] - bb["BB_LOWER"]) / (bb["BB_UPPER"] - bb["BB_LOWER"]), name="%b")

    @_validated()
    def KC(ohlc: DataFrame, period: int = 20, atr_period: int = 10, MA: Series = None,
           kc_mult: float = 2) -> DataFrame:
        middle = pd.Series(MA if isinstance(MA, pd.Series) else TA.EMA(ohlc, period), name="KC_MIDDLE")
        atr = TA.ATR(ohlc, atr_period)
        return pd.concat([pd.Series(middle + kc_mult * atr, name="KC_UPPER"),
                          pd.Series(middle - kc_mult * atr, name="KC_LOWER")], axis=1)

    @_validated()
    def DO(ohlc: DataFrame, upper_period: int = 20, lower_period: int = 5) -> DataFrame:
        upper = pd.Series(_roll(ohlc["high"], upper_period, "max"), name="UPPER")
        lower = pd.Series(_roll(ohlc["low"], lower_period, "min"), name="LOWER")
        return pd.concat([lower, pd.Series((upper + lower) / 2, name="MIDDLE"), upper], axis=1)

    @_validated()
    def DMI(ohlc: DataFrame, period: int = 14, adjust: bool = True) -> DataFrame:
        up = ohlc["high"].diff()
        down = -ohlc["low"].diff()
        plus = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=ohlc.index)
        minus = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=ohlc.index)
        atr = TA.ATR(ohlc, period)
        return pd.concat([pd.Series(100 * _ewm(plus / atr, alpha=1 / period, adjust=adjust), name="DI+"),
                          pd.Series(100 * _ewm(minus / atr, alpha=1 / period, adjust=adjust), name="DI-")], axis=1)

    @_validated()
    def ADX(ohlc: DataFrame, period: int = 14, adjust: bool = True) -> Series:
        dmi = TA.DMI(ohlc, period)  # finta: the DI lines with adjust=True
        dx = abs(dmi["DI+"] - dmi["DI-"]) / (dmi["DI+"] + dmi["DI-"])
        return pd.Series(100 * _ewm(dx, alpha=1 / period, adjust=adjust), name=f"{period} period ADX.")

    @_validated()
    def PIVOT(ohlc: DataFrame) -> DataFrame:
        df = ohlc.shift()
        p = pd.Series(TA.TP(df), name="pivot")
        h, low = df["high"], df["low"]
        levels = {"s1": p * 2 - h, "s2": p - (h - low), "s3": low - 2 * (h - p), "s4": low - 3 * (h - p),
                  "r1": p * 2 - low, "r2": p + (h - low), "r3": h + 2 * (p - low), "r4": h + 3 * (p - low)}
        return pd.concat([p] + [pd.Series(v, name=k) for k, v in levels.items()], axis=1)

    @_validated()
    def PIVOT_FIB(ohlc: DataFrame) -> DataFrame:
        df = ohlc.shift()
        p = pd.Series(TA.TP(df), name="pivot")
        rng = df["high"] - df["low"]
        levels = {"s1": p - rng * 0.382, "s2": p - rng * 0.618, "s3": p - rng * 1, "s4": p - rng * 1.382,
                  "r1": p + rng * 0.382, "r2": p + rng * 0.618, "r3": p + rng * 1, "r4": p + rng * 1.382}
        return pd.concat([p] + [pd.Series(v, name=k) for k, v in levels.items()], axis=1)

    @_validated()
    def STOCH(ohlc: DataFrame, period: int = 14) -> Series:
        hh, ll = _roll(ohlc["high"], period, "max"), _roll(ohlc["low"], period, "min")
        return pd.Series((ohlc["close"] - ll) / (hh - ll) * 100, name=f"{period} period STOCH %K")

    @_validated()
    def STOCHD(ohlc: DataFrame, period: int = 3, stoch_period: int = 14) -> Series:
        return pd.Series(_roll(TA.STOCH(ohlc, stoch_period), period, "mean"), name=f"{period} period STOCH %D.")

    @_validated()
    def STOCHRSI(ohlc: DataFrame, rsi_period: int = 14, stoch_period: int = 14) -> Series:
        rsi = TA.RSI(ohlc, rsi_period)
        scaled = (rsi - rsi.min()) / (rsi.max() - rsi.min())  # finta: the whole series' extremes
        return pd.Series(_roll(scaled, stoch_period, "mean"), name=f"{rsi_period} period stochastic RSI.")

    @_validated()
    def WILLIAMS(ohlc: DataFrame, period: int = 14) -> Series:
        hh, ll = _roll(ohlc["high"], period, "max"), _roll(ohlc["low"], period, "min")
        return pd.Series((hh - ohlc["close"]) / (hh - ll), name=f"{period} Williams %R") * -100

    @_validated()
    def UO(ohlc: DataFrame, column: str = "close") -> Series:
        k = _py_min(ohlc["low"].to_numpy(dtype=float), ohlc["close"].shift(1).to_numpy(dtype=float))
        bp = pd.Series(ohlc[column] - k, name="bp")
        tr = TA.TR(ohlc)
        avg = [_roll(bp, p, "sum") / _roll(tr, p, "sum") for p in (7, 14, 28)]
        return pd.Series(100 * (4 * avg[0] + 2 * avg[1] + avg[2]) / (4 + 2 + 1))

    @_validated()
    def AO(ohlc: DataFrame, slow_period: int = 34, fast_period: int = 5) -> Series:
        mid = (ohlc["high"] + ohlc["low"]) / 2
        return pd.Series(_roll(mid, fast_period, "mean") - _roll(mid, slow_period, "mean"), name="AO")

    @_validated()
    def MI(ohlc: DataFrame, period: int = 9, adjust: bool = True) -> Series:
        e1 = _ewm(pd.Series(ohlc["high"] - ohlc["low"], name="range"), span=period, ignore_na=False, adjust=adjust)
        e2 = _ewm(e1, span=period, ignore_na=False, adjust=adjust)
        return pd.Series(_roll(e1 / e2, 25, "sum"), name="Mass Index")

    @_validated()
    def BOP(ohlc: DataFrame) -> Series:
        return pd.Series((ohlc.close - ohlc.open) / (ohlc.high - ohlc.low), name="Balance Of Power")

    @_validated()
    def VORTEX(ohlc: DataFrame, period: int = 14) -> DataFrame:
        plus = (ohlc["high"] - ohlc["low"].shift()).abs()
        minus = (ohlc["low"] - ohlc["high"].shift()).abs()
        tr = _roll(TA.TR(ohlc), period, "sum")
        vip = pd.Series(_roll(plus, period, "sum") / tr, name="VIp").interpolate(method="index")
        vim = pd.Series(_roll(minus, period, "sum") / tr, name="VIm").interpolate(method="index")
        return pd.concat([vim, vip], axis=1)

    @_validated()
    def KST(ohlc: DataFrame, r1: int = 10, r2: int = 15, r3: int = 20, r4: int = 30) -> DataFrame:
        parts = [_roll(TA.ROC(ohlc, r), w, "mean") for r, w in ((r1, 10), (r2, 10), (r3, 10), (r4, 15))]
        k = pd.Series(parts[0] * 1 + parts[1] * 2 + parts[2] * 3 + parts[3] * 4, name="KST")
        return pd.concat([k, pd.Series(_roll(k, 10, "mean"), name="signal")], axis=1)

    @_validated()
    def TSI(ohlc: DataFrame, long: int = 25, short: int = 13, signal: int = 13, column: str = "close",
            adjust: bool = True) -> DataFrame:
        m = ohlc[column].diff()

        def double(x):
            x = _ewm(x, span=long, min_periods=long - 1, adjust=adjust)
            return _ewm(x, span=short, min_periods=short - 1, adjust=adjust)

        tsi = pd.Series(double(m) / double(m.abs()) * 100, name="TSI")
        sig = pd.Series(_ewm(tsi, span=signal, min_periods=signal - 1, adjust=adjust), name="signal")
        return pd.concat([tsi, sig], axis=1)

    @_validated()
    def TP(ohlc: DataFrame) -> Series:
        return pd.Series((ohlc["high"] + ohlc["low"] + ohlc["close"]) / 3, name="TP")

    # ------------------------------------------------------------------------------------------------ volume
    @_validated()
    @_check("ohlcv")
    def ADL(ohlcv: DataFrame) -> Series:
        c, h, low = ohlcv["close"], ohlcv["high"], ohlcv["low"]
        mfm = pd.Series((c - low - (h - c)) / (h - low), name="MFM")
        return pd.Series(mfm * ohlcv["volume"], name="MFV").cumsum()

    @_validated()
    @_check("ohlcv")
    def CHAIKIN(ohlcv: DataFrame, adjust: bool = True) -> Series:
        adl = TA.ADL(ohlcv)
        return pd.Series(_ewm(adl, span=3, min_periods=2, adjust=adjust)
                         - _ewm(adl, span=10, min_periods=9, adjust=adjust))

    @_validated()
    @_check("ohlcv")
    def MFI(ohlc: DataFrame, period: int = 14) -> Series:
        tp = TA.TP(ohlc)
        flow = tp * ohlc["volume"]
        delta = tp.diff()
        pos = pd.Series(np.where(delta > 0, flow, 0.0), index=ohlc.index)
        neg = pd.Series(np.where(delta < 0, flow, 0.0), index=ohlc.index)
        ratio = _roll(pos, period, "sum") / _roll(neg, period, "sum")
        return pd.Series(100 - 100 / (1 + ratio), name=f"{period} period MFI")

    @_validated()
    @_check("ohlcv")
    def OBV(ohlcv: DataFrame, column: str = "close") -> Series:
        c, prev = ohlcv[column], ohlcv[column].shift(1)
        v = ohlcv["volume"].to_numpy(dtype=float)
        step = np.where(c > prev, v, np.where(c < prev, -v, np.nan))
        return pd.Series(step, index=ohlcv.index, name="OBV").cumsum()

    @_validated()
    @_check("ohlcv")
    def WOBV(ohlcv: DataFrame, column: str = "close") -> Series:
        return pd.Series(ohlcv["volume"] * ohlcv[column].diff(), name="WOBV").cumsum()

    @_validated()
    @_check("ohlcv")
    def VZO(ohlc: DataFrame, period: int = 14, column: str = "close", adjust: bool = True) -> Series:
        r = _sign(ohlc[column].diff()) * ohlc["volume"]
        return pd.Series(100 * (_ewm(r, span=period, adjust=adjust) / _ewm(ohlc["volume"], span=period,
                                                                           adjust=adjust)), name="VZO")

    @_validated()
    def PZO(ohlc: DataFrame, period: int = 14, column: str = "close", adjust: bool = True) -> Series:
        r = _sign(ohlc[column].diff()) * ohlc[column]
        cp = pd.Series(_ewm(r, span=period, adjust=adjust))
        return pd.Series(100 * (cp / TA.EMA(ohlc, period)), name=f"{period} period PZO")

    @_validated()
    @_check("ohlcv")
    def EFI(ohlcv: DataFrame, period: int = 13, column: str = "close", adjust: bool = True) -> Series:
        fi = pd.Series(ohlcv[column].diff() * ohlcv["volume"])
        return pd.Series(_ewm(fi, ignore_na=False, span=period, adjust=adjust), name=f"{period} period Force Index")

    @_validated()
    @_check("ohlcv")
    def CFI(ohlcv: DataFrame, column: str = "close", adjust: bool = True) -> Series:
        fi = pd.Series(ohlcv["volume"] * ohlcv[column].diff())
        return pd.Series(_ewm(fi, ignore_na=False, min_periods=9, span=10, adjust=adjust), name="CFI").cumsum()

    @_validated()
    def EBBP(ohlc: DataFrame) -> DataFrame:
        e = TA.EMA(ohlc, 13)
        return pd.concat([pd.Series(ohlc["high"] - e, name="Bull."), pd.Series(ohlc["low"] - e, name="Bear.")],
                         axis=1)

    @_validated()
    @_check("ohlcv")
    def EMV(ohlcv: DataFrame, period: int = 14) -> Series:
        h, low = ohlcv["high"], ohlcv["low"]
        distance = (h + low) / 2 - (h.shift() + low.shift()) / 2
        box = ohlcv["volume"] / 1000000 / (h - low)
        return pd.Series(_roll(pd.Series(distance / box), period, "mean"), name=f"{period} period EMV.")

    @_validated()
    def CCI(ohlc: DataFrame, period: int = 20, constant: float = 0.015) -> Series:
        from ta.utils import _window_apply  # the shared vectorised rolling.apply of the shims

        tp = TA.TP(ohlc)
        mad = _window_apply(tp, period, 0, lambda w: np.abs(w - w.mean(axis=1, keepdims=True)).mean(axis=1))
        mean = tp.rolling(window=period, min_periods=0).mean()
        return pd.Series((tp - mean) / (constant * mad), name=f"{period} period CCI")

    @_validated()
    def COPP(ohlc: DataFrame, adjust: bool = True) -> Series:
        roc = TA.ROC(ohlc, 14) + TA.ROC(ohlc, 11)
        return pd.Series(_ewm(roc, span=10, min_periods=9, adjust=adjust), name="Coppock Curve")

    @staticmethod
    def _buy_sell_power(ohlc, period, adjust):
        sp = ohlc["high"] - ohlc["close"]
        bp = ohlc["close"] - ohlc["low"]
        nv = ohlc["volume"] / _ewm(ohlc["volume"], span=period, adjust=adjust)
        return bp / _ewm(bp, span=period, adjust=adjust) * nv, sp / _ewm(sp, span=period, adjust=adjust) * nv

    @_validated()
    def BASP(ohlc: DataFrame, period: int = 40, adjust: bool = True) -> DataFrame:
        buy, sell = TA._buy_sell_power(ohlc, period, adjust)
        return pd.concat([pd.Series(buy, name="Buy."), pd.Series(sell, name="Sell.")], axis=1)

    @_validated()
    def BASPN(ohlc: DataFrame, period: int = 40, adjust: bool = True) -> DataFrame:
        buy, sell = TA._buy_sell_power(ohlc, period, adjust)
        return pd.concat([pd.Series(_ewm(buy, span=20, adjust=adjust), name="Buy."),
                          pd.Series(_ewm(sell, span=20, adjust=adjust), name="Sell.")], axis=1)

    @_validated()
    def CMO(ohlc: DataFrame, period: int = 9, factor: int = 100, column: str = "close",
            adjust: bool = True) -> DataFrame:
        delta = ohlc[column].diff()
        gain = _ewm(delta.where(~(delta < 0), 0.0), com=period, adjust=adjust)
        loss = _ewm(delta.where(~(delta > 0), 0.0), com=period, adjust=adjust).abs()
        return pd.Series(factor * ((gain - loss) / (gain + loss)), name="CMO")

    @_validated()
    def CHANDELIER(ohlc: DataFrame, short_period: int = 22, long_period: int = 22, k: int = 3) -> DataFrame:
        atr = TA.ATR(ohlc, 22)
        long_ = pd.Series(_roll(ohlc["high"], long_period, "max") - atr * k, name="Long.")
        short = pd.Series(_roll(ohlc["low"], short_period, "min") + atr * k, name="Short.")
        return pd.concat([short, long_], axis=1)

    @_validated()
    def QSTICK(ohlc: DataFrame, period: int = 14) -> Series:
        return pd.Series((ohlc["close"].tail(period) - ohlc["open"].tail(period)) / period,
                         name=f"{period} period QSTICK.")

    @_validated()
    def TMF(ohlcv: DataFrame, period: int = 21) -> Series:
        raise NotImplementedError

    @_validated()
    def WTO(ohlc: DataFrame, channel_lenght: int = 10, average_lenght: int = 21, adjust: bool = True) -> DataFrame:
        ap = TA.TP(ohlc)
        esa = _ewm(ap, span=channel_lenght, adjust=adjust)
        d = _ewm((ap - esa).abs(), span=channel_lenght, adjust=adjust)
        wt1 = pd.Series(_ewm((ap - esa) / (0.015 * d), span=average_lenght, adjust=adjust), name="WT1.")
        return pd.concat([wt1, pd.Series(_roll(wt1, 4, "mean"), name="WT2.")], axis=1)

    @_validated()
    def FISH(ohlc: DataFrame, period: int = 10, adjust: bool = True) -> Series:
        np.seterr(divide="ignore")  # finta switches the warning off for the whole process
        med = (ohlc["high"] + ohlc["low"]) / 2
        low, high = _roll(med, period, "min"), _roll(med, period, "max")
        smooth = _ewm(2 * ((med - low) / (high - low)) - 1, span=5, adjust=adjust).fillna(0)
        return pd.Series(_ewm(np.log((1 + smooth) / (1 - smooth)), span=3, adjust=adjust),
                         name=f"{period} period FISH.")

    @_validated()
    def ICHIMOKU(ohlc: DataFrame, tenkan_period: int = 9, kijun_period: int = 26, senkou_period: int = 52,
                 chikou_period: int = 26) -> DataFrame:
        def mid(p):
            return (_roll(ohlc["high"], p, "max") + _roll(ohlc["low"], p, "min")) / 2

        tenkan = pd.Series(mid(tenkan_period), name="TENKAN")
        kijun = pd.Series(mid(kijun_period), name="KIJUN")
        span_a = pd.Series((tenkan + kijun) / 2, name="senkou_span_a").shift(kijun_period)
        span_b = pd.Series(mid(senkou_period), name="SENKOU").shift(kijun_period)
        chikou = pd.Series(ohlc["close"].shift(-chikou_period), name="CHIKOU")
        return pd.concat([tenkan, kijun, span_a, span_b, chikou], axis=1)

    @_validated()
    def APZ(ohlc: DataFrame, period: int = 21, dev_factor: int = 2, MA: Series = None,
            adjust: bool = True) -> DataFrame:
        if not isinstance(MA, pd.Series):
            MA = TA.DEMA(ohlc, period)
        rng = _ewm(ohlc["high"] - ohlc["low"], span=period, adjust=adjust)
        vol = pd.Series(_ewm(rng, span=period, adjust=adjust), name="vol_val")
        return pd.concat([pd.Series(vol * dev_factor + MA, name="UPPER"),
                          pd.Series(MA - vol * dev_factor, name="LOWER")], axis=1)

    @_validated()
    def SQZMI(ohlc: DataFrame, period: int = 20, MA: Series = None) -> DataFrame:
        bb = TA.BBANDS(ohlc, period=period)  # finta: a given MA is not used
        kc = TA.KC(ohlc, period=period, kc_mult=1.5)
        on = (bb["BB_LOWER"] > kc["KC_LOWER"]) & (bb["BB_UPPER"] < kc["KC_UPPER"])
        return pd.Series(on, name=f"{period} period SQZMI")

    @_validated()
    @_check("ohlcv")
    def VPT(ohlc: DataFrame) -> Series:
        vol = ohlc["volume"] / ((ohlc["high"] - ohlc["low"]) * 100)
        spread = ((ohlc["close"] - ohlc["open"]) * 100 * vol).cumsum()
        return pd.Series(spread + spread, name="VPT")

    @_validated()
    @_check("ohlcv")
    def FVE(ohlc: DataFrame, period: int = 22, factor: int = 0.3) -> Series:
        c, v = ohlc["close"], ohlc["volume"]
        mf = c - (ohlc["high"] + ohlc["low"]) / 2 + TA.TP(ohlc).diff()
        limit = factor * c / 100
        shift = pd.Series(np.where(mf > limit, v, np.where(mf < -limit, -v, 0)), index=ohlc.index)
        return pd.Series(_roll(shift, period, "sum") / _roll(v, period, "mean") / period * 100)

    @_validated()
    def VFI(ohlc: DataFrame, period: int = 130, smoothing_factor: int = 3, factor: int = 0.2, vfactor: int = 2.5,
            adjust: bool = True) -> Series:
        typical = TA.TP(ohlc)
        with np.errstate(divide="ignore", invalid="ignore"):
            inter = np.log(typical).diff()
        cutoff = (factor * _roll(inter, 30, "std") * ohlc["close"]).fillna(0)
        change = typical.diff().fillna(0)
        v = ohlc["volume"]
        mav = _roll(v, period, "mean").shift()
        added = np.where(v > vfactor * mav, vfactor * mav, v)
        sign = np.where(change > cutoff, 1, np.where(change < 0 - cutoff, -1, 0))
        flow = pd.Series(sign * added, index=ohlc.index)
        raw = _roll(flow, period, "sum") / mav
        return pd.Series(_ewm(raw, ignore_na=False, min_periods=smoothing_factor - 1, span=smoothing_factor,
                              adjust=adjust), name="VFI")

    @_validated()
    def MSD(ohlc: DataFrame, period: int = 21, column: str = "close") -> Series:
        return pd.Series(_roll(ohlc[column], period, "std"), name="MSD")

    @staticmethod
    def _stc(macd, k_period, d_period):
        lo, hi = _roll(macd, k_period, "min"), _roll(macd, k_period, "max")
        k = pd.Series((macd - lo) / (hi - lo) * 100)
        return _roll(_roll(k, d_period, "mean"), d_period, "mean")

    @_validated()
    def STC(ohlc: DataFrame, period_fast: int = 23, period_slow: int = 50, k_period: int = 10, d_period: int = 3,
            column: str = "close", adjust: bool = True) -> Series:
        c = ohlc[column]
        macd = pd.Series(_ewm(c, ignore_na=False, span=period_fast, adjust=adjust)
                         - _ewm(c, ignore_na=False, span=period_slow, adjust=adjust), name="MACD")
        return pd.Series(TA._stc(macd, k_period, d_period), name=f"{k_period} period STC")

    @_validated()
    @_check("ohlcv")
    def EVSTC(ohlc: DataFrame, period_fast: int = 12, period_slow: int = 30, k_period: int = 10, d_period: int = 3,
              adjust: bool = True) -> Series:
        macd = TA.EVWMA(ohlc, period_fast) - TA.EVWMA(ohlc, period_slow)
        return pd.Series(TA._stc(macd, k_period, d_period), name=f"{k_period} period EVSTC")

    @_validated()
    def WILLIAMS_FRACTAL(ohlc: DataFrame, period: int = 2) -> DataFrame:
        size = period * 2 + 1

        def marks(s, pick):
            a = s.to_numpy(dtype=float, na_value=np.nan)
            out = np.full(len(a), np.nan)
            if len(a) >= size:
                w = np.lib.stride_tricks.sliding_window_view(a, size)
                full = ~np.isnan(w).any(axis=1)
                hit = (w[:, period] == pick(w, axis=1)).astype(float)
                out[period:len(a) - period] = np.where(full, hit, np.nan)
            return out

        bear = pd.Series(marks(ohlc.high, np.max), index=ohlc.index, name="BearishFractal")
        bull = pd.Series(marks(ohlc.low, np.min), index=ohlc.index, name="BullishFractal")
        return pd.concat([bear, bull], axis=1)

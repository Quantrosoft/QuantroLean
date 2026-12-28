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
"""jqlib.technical_analysis and the cleaners of jqfactor: studies asked for a list of codes and a day, answered by {code: value}

A study ends with the bar of check_date: a day before today whole, today as far as it has come (include_now, else yesterday). The smoothings are
those of the Chinese terminals: EMA starts at the first bar, SMA(x, n, m) = (m x + (n - m) before) / n."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quantrolean_shims.china import CLOSE, HIGH, LOW, OPEN, VOLUME, NoFigures


def bars(security_list, check_date, unit, include_now, least):
    from quantrolean_shims import joinquant_names as jq
    b = jq.RUN[0].board
    day = jq.day_of(check_date)
    if day is not None and day >= pd.Timestamp(b.now) and day.date() >= b.dates[b.s]:
        day = None
    for c in jq.listed_codes(security_list):
        _, rows, _ = jq.bars_of(c, unit, count=least, end=day, now=include_now)
        yield c, rows


def study(least):
    """a function of the bars (n, 5) and its lengths becomes one of codes and a day"""
    def deco(fn):
        import inspect
        names = list(inspect.signature(fn).parameters)[1:]
        default = {n: p.default for n, p in inspect.signature(fn).parameters.items()}

        def ask(security_list, check_date=None, *args, unit="1d", include_now=True, fq_ref_date=None, **kwargs):
            given = {**{n: default[n] for n in names}, **dict(zip(names, args)), **{k: v for k, v in kwargs.items() if k in names}}
            many = least * max([1] + [int(v) for v in given.values() if isinstance(v, (int, np.integer))])
            got = {}
            for c, x in bars(security_list, check_date, unit, include_now, min(many, 600)):
                with np.errstate(all="ignore"):
                    got[c] = fn(x, **given) if len(x) else np.nan
            if not got:         # of no code: as many empty answers as the study has values
                with np.errstate(all="ignore"):
                    first = fn(np.column_stack([np.linspace(10, 11, 400)] * 5), **given)
            else:
                first = next(iter(got.values()))
            if isinstance(first, tuple):
                return tuple({c: v[i] if isinstance(v, tuple) else np.nan for c, v in got.items()} for i in range(len(first)))
            return got
        ask.__name__, ask.study = fn.__name__, True
        return ask
    return deco


def ema(x, n):
    a, out = 2.0 / (n + 1), np.empty(len(x))
    last = x[0] if len(x) else 0.0
    for i, v in enumerate(x):
        last = out[i] = v * a + last * (1 - a)
    return out


def sma(x, n, m=1):
    out, last = np.empty(len(x)), None
    for i, v in enumerate(x):
        last = out[i] = v if last is None else (m * v + (n - m) * last) / n
    return out


def mean(x, n):
    return float(np.mean(x[-n:])) if len(x) >= n else np.nan


def ref(x, n=1):
    return np.concatenate([np.full(min(n, len(x)), np.nan), x[:-n]])


def highest(x, n):
    return pd.Series(x).rolling(n, min_periods=1).max().to_numpy()


def lowest(x, n):
    return pd.Series(x).rolling(n, min_periods=1).min().to_numpy()


def total(x, n):
    return float(np.nansum(x[-n:]))


def true_range(x):
    before = ref(x[:, CLOSE])
    return np.nanmax([x[:, HIGH] - x[:, LOW], np.abs(x[:, HIGH] - before), np.abs(x[:, LOW] - before)], axis=0)


@study(2)
def MA(x, timeperiod=5):  # noqa: N802 - the platform's names
    return mean(x[:, CLOSE], timeperiod)


@study(6)
def EMA(x, timeperiod=30):  # noqa: N802
    return float(ema(x[:, CLOSE], timeperiod)[-1])


EXPMA = EMA


@study(6)
def SMA(x, N=7, M=1):  # noqa: N802, N803
    return float(sma(x[:, CLOSE], N, M)[-1])


@study(8)
def MACD(x, SHORT=12, LONG=26, MID=9):  # noqa: N802, N803
    dif = ema(x[:, CLOSE], SHORT) - ema(x[:, CLOSE], LONG)
    dea = ema(dif, MID)
    return float(dif[-1]), float(dea[-1]), float(2 * (dif[-1] - dea[-1]))


@study(12)
def RSI(x, N1=6):  # noqa: N802, N803
    move = np.diff(x[:, CLOSE])
    return float(sma(np.maximum(move, 0), N1)[-1] / sma(np.abs(move), N1)[-1] * 100) if len(move) else np.nan


@study(10)
def KDJ(x, N=9, M1=3, M2=3):  # noqa: N802, N803
    low, high = lowest(x[:, LOW], N), highest(x[:, HIGH], N)
    rsv = np.nan_to_num((x[:, CLOSE] - low) / (high - low) * 100, nan=50.0)
    k = sma(rsv, M1)
    d = sma(k, M2)
    return float(k[-1]), float(d[-1]), float(3 * k[-1] - 2 * d[-1])


@study(10)
def KD(x, N=9, M1=3, M2=3):  # noqa: N802, N803
    k = sma(np.nan_to_num((x[:, CLOSE] - lowest(x[:, LOW], N)) / (highest(x[:, HIGH], N) - lowest(x[:, LOW], N)) * 100, nan=50.0), M1)
    return float(k[-1]), float(sma(k, M2)[-1])


@study(3)
def ATR(x, timeperiod=14):  # noqa: N802
    tr = true_range(x)
    return float(tr[-1]), mean(tr, timeperiod)


@study(3)
def Bollinger_Bands(x, timeperiod=20, nbdevup=2, nbdevdn=2):  # noqa: N802
    c = x[-timeperiod:, CLOSE]
    m, s = float(np.mean(c)), float(np.std(c))
    return m + nbdevup * s, m, m - nbdevdn * s


BOLL = Bollinger_Bands


@study(3)
def BIAS(x, N1=6, N2=12, N3=24):  # noqa: N802, N803
    c = x[:, CLOSE]
    return tuple((c[-1] / mean(c, n) - 1) * 100 for n in (N1, N2, N3))


@study(3)
def CCI(x, N=14):  # noqa: N802, N803
    t = x[-N:, [HIGH, LOW, CLOSE]].mean(1)
    return float((t[-1] - t.mean()) / (0.015 * np.abs(t - t.mean()).mean()))


@study(3)
def WR(x, N=10, N1=6):  # noqa: N802, N803
    return tuple(float((x[-n:, HIGH].max() - x[-1, CLOSE]) / (x[-n:, HIGH].max() - x[-n:, LOW].min()) * 100) for n in (N, N1))


@study(3)
def MTM(x, timeperiod=12, M=6):  # noqa: N802, N803
    m = x[:, CLOSE] - ref(x[:, CLOSE], timeperiod)
    return float(m[-1]), mean(m, M)


@study(3)
def ROC(x, timeperiod=12):  # noqa: N802
    return float((x[-1, CLOSE] / x[-1 - timeperiod, CLOSE] - 1) * 100) if len(x) > timeperiod else np.nan


@study(3)
def DMA(x, N1=10, N2=50, M=10):  # noqa: N802, N803
    c = pd.Series(x[:, CLOSE])
    dif = (c.rolling(N1).mean() - c.rolling(N2).mean()).to_numpy()
    return float(dif[-1]), mean(dif, M)


@study(3)
def PSY(x, timeperiod=12):  # noqa: N802
    return float(np.mean(np.diff(x[-timeperiod - 1:, CLOSE]) > 0) * 100)


@study(3)
def BRAR(x, N=26):  # noqa: N802, N803
    before = ref(x[:, CLOSE])
    br = total(np.maximum(0, x[:, HIGH] - before), N) / total(np.maximum(0, before - x[:, LOW]), N) * 100
    return float(br), float(total(x[:, HIGH] - x[:, OPEN], N) / total(x[:, OPEN] - x[:, LOW], N) * 100)


@study(3)
def VR(x, N=26):  # noqa: N802, N803
    c, v = np.diff(x[-N - 1:, CLOSE]), x[-N:, VOLUME][-len(x) + 1:]
    up, down, flat = v[c > 0].sum(), v[c < 0].sum(), v[c == 0].sum()
    return float((up + flat / 2) / (down + flat / 2) * 100)


@study(3)
def OBV(x, timeperiod=30):  # noqa: N802
    return float(np.sum(np.sign(np.diff(x[:, CLOSE])) * x[1:, VOLUME]))


@study(3)
def BBI(x, timeperiod1=3, timeperiod2=6, timeperiod3=12, timeperiod4=24):  # noqa: N802
    return float(np.mean([mean(x[:, CLOSE], n) for n in (timeperiod1, timeperiod2, timeperiod3, timeperiod4)]))


@study(8)
def TRIX(x, N=12, M=9):  # noqa: N802, N803
    t = ema(ema(ema(x[:, CLOSE], N), N), N)
    r = (t / ref(t) - 1) * 100
    return float(r[-1]), mean(r, M)


@study(6)
def DMI(x, N=14, MM=6):  # noqa: N802, N803
    up, down = np.diff(x[:, HIGH]), -np.diff(x[:, LOW])
    roll = lambda v: pd.Series(v).rolling(N, min_periods=1).sum().to_numpy()  # noqa: E731
    tr = roll(true_range(x)[1:])
    pdi, mdi = roll(np.where((up > 0) & (up > down), up, 0)) * 100 / tr, roll(np.where((down > 0) & (down > up), down, 0)) * 100 / tr
    adx = pd.Series(np.abs(mdi - pdi) / (mdi + pdi) * 100).rolling(MM, min_periods=1).mean().to_numpy()
    return float(pdi[-1]), float(mdi[-1]), float(adx[-1]), float((adx[-1] + adx[-1 - MM]) / 2) if len(adx) > MM else np.nan


@study(3)
def MFI(x, timeperiod=14):  # noqa: N802
    t = x[:, [HIGH, LOW, CLOSE]].mean(1)
    flow, move = (t * x[:, VOLUME])[1:][-timeperiod:], np.diff(t)[-timeperiod:]
    return float(100 - 100 / (1 + flow[move > 0].sum() / max(flow[move < 0].sum(), 1e-9)))


@study(3)
def VOL(x, M1=5, M2=10):  # noqa: N802, N803
    return float(x[-1, VOLUME]), mean(x[:, VOLUME], M1), mean(x[:, VOLUME], M2)


@study(4)
def CR(x, N=26, M1=10, M2=20, M3=40, M4=60):  # noqa: N802, N803
    mid = ref(x[:, [HIGH, LOW, CLOSE]].mean(1))
    return (float(total(np.maximum(0, x[:, HIGH] - mid), N) / total(np.maximum(0, mid - x[:, LOW]), N) * 100),)


# jqfactor
def winsorize(data, scale=None, range=None, qrange=None, inclusive=True, inf2nan=True, axis=1):  # noqa: A002 - its name there
    lo, hi = qrange or (0.05, 0.95) if scale is None else (None, None)

    def one(v):
        if scale is not None:
            return v.clip(v.mean() - scale * v.std(), v.mean() + scale * v.std())
        return v.clip(v.quantile(lo), v.quantile(hi))
    return each(data, one, axis)


def winsorize_med(data, scale=3, inclusive=True, inf2nan=True, axis=1):
    def one(v):
        middle = v.median()
        far = (v - middle).abs().median() * scale * 1.4826
        return v.clip(middle - far, middle + far)
    return each(data, one, axis)


def standardlize(data, inf2nan=True, axis=1):
    return each(data, lambda v: (v - v.mean()) / v.std(), axis)


def each(data, one, axis):
    data = data.replace([np.inf, -np.inf], np.nan)
    return one(data) if isinstance(data, pd.Series) else data.apply(one, axis=axis)


CLEANERS = {f.__name__: f for f in (winsorize, winsorize_med, standardlize)}


class Factor:
    """a factor of the strategy: calc(data) with data[field] a table of days x codes"""
    name, max_window, dependencies = "", 1, ()

    def calc(self, data):
        raise NoFigures("factor " + str(self.name))


def calc_factors(securities, factors, start_date=None, end_date=None, *args, **kwargs):
    from quantrolean_shims import joinquant_names as jq
    b = jq.RUN[0].board
    codes, out = jq.listed_codes(securities), {}
    last = b.at(jq.day_of(end_date).date()) if end_date is not None else b.s
    first = b.at(jq.day_of(start_date).date()) if start_date is not None else last
    for f in factors:
        rows = {}
        for s in range(max(first, 0), min(last, b.s) + 1):
            day = pd.Timestamp(b.dates[s])
            rows[day] = f.calc(jq.aligned(codes, "1d", list(f.dependencies), count=int(f.max_window), end=day, now=True))
        out[f.name] = pd.DataFrame(rows).T
    return out

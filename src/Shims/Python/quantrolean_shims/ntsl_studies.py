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
"""ntsl_studies.py: the indicators of NTSL over all bars at once (numpy), named as the language names them.

STUDIES[name](m, line, *numbers) -> array; m is the market (ntsl_market.Market: arrays O H L C V Q, day numbers, volume). OVER[name](x, n) the
functions of any series. Values before an indicator has its bars are 0, as the language gives them.
[AVERAGES] the kinds of average a study takes: 0 arithmetic, 1 exponential, 2 Welles Wilder, 3 weighted, 4 that of the ADX (Wilder's).
[KNOWN-THEN] TopBottomDetector draws its tops and bottoms back on past bars; here a bar only knows the turns that were complete by then."""
from __future__ import annotations

import numpy as np
import pandas as pd


def clean(x):
    return np.nan_to_num(np.asarray(x, float), nan=0.0, posinf=0.0, neginf=0.0)


def shifted(x, n):
    n = int(n)
    if not isinstance(x, np.ndarray):
        return x
    if n <= 0:
        return x if n == 0 else np.r_[x[-n:], np.zeros(-n)]
    return np.r_[np.zeros(min(n, len(x))), x[:-n]] if n < len(x) else np.zeros(len(x))


def ratios(a, b):
    with np.errstate(all="ignore"):
        return clean(np.asarray(a, float) / b)


def mean(x, n):
    n = max(int(n), 1)
    x = np.asarray(x, float)
    return clean(pd.Series(x).rolling(n).mean().to_numpy())


def ema(x, n):
    return pd.Series(np.asarray(x, float)).ewm(alpha=2.0 / (max(int(n), 1) + 1), adjust=False).mean().to_numpy()


def wilder(x, n):
    return pd.Series(np.asarray(x, float)).ewm(alpha=1.0 / max(int(n), 1), adjust=False).mean().to_numpy()


def weighted(x, n):
    n = max(int(n), 1)
    w = np.arange(1, n + 1, dtype=float)
    x = np.asarray(x, float)
    out = np.zeros(len(x))
    if len(x) >= n:
        out[n - 1:] = np.convolve(x, w[::-1], "valid") / w.sum()
    return out


def average(x, n, kind=0):
    return (mean, ema, wilder, weighted, wilder)[int(kind) if 0 <= int(kind) <= 4 else 0](x, n)


def highest(x, n):
    return clean(pd.Series(np.asarray(x, float)).rolling(max(int(n), 1)).max().to_numpy())


def lowest(x, n):
    return clean(pd.Series(np.asarray(x, float)).rolling(max(int(n), 1)).min().to_numpy())


def total(x, n):
    return clean(pd.Series(np.asarray(x, float)).rolling(max(int(n), 1)).sum().to_numpy())


def deviation(x, n):
    return clean(np.sqrt(np.maximum(pd.Series(np.asarray(x, float)).rolling(max(int(n), 1)).var(ddof=0).to_numpy(), 0.0)))


def bars_since(x, n, how):
    n = max(int(n), 1)
    w = np.lib.stride_tricks.sliding_window_view(np.asarray(x, float), n)[:, ::-1]
    return np.r_[np.zeros(min(n - 1, len(x))), how(w, axis=1).astype(float)]


def true_range(m):
    c1 = np.r_[m.nO[:1], m.nC[:-1]]
    return np.maximum(m.nH, c1) - np.minimum(m.nL, c1)


def rsi(x, n, kind=0):
    d = np.diff(np.asarray(x, float), prepend=x[0])
    f = mean if int(kind) == 1 else wilder
    up, down = f(np.maximum(d, 0.0), n), f(np.maximum(-d, 0.0), n)
    return clean(ratios(100.0 * up, up + down))


def raw_stochastic(m, n, x=None):
    hi, lo = highest(m.nH if x is None else x, n), lowest(m.nL if x is None else x, n)
    return ratios(100.0 * ((m.nC if x is None else x) - lo), hi - lo)


def hilo(m, line, n=4):
    hi, lo = shifted(mean(m.nH, n), 1), shifted(mean(m.nL, n), 1)
    way = np.where(m.nC > hi, 1.0, np.where(m.nC < lo, -1.0, 0.0))
    way = pd.Series(np.where(way == 0, np.nan, way)).ffill().fillna(1.0).to_numpy()
    return np.where(way > 0, 1.0, 0.0) if int(line) == 1 else np.where(way > 0, lo, hi)


def stop_atr(m, line, dev=2.0, n=20, kind=0):
    band, c = (float(dev) * average(true_range(m), n, kind)).tolist(), m.C
    out, flag, way, stop = [0.0] * len(c), [0.0] * len(c), 1, 0.0
    for i, x in enumerate(c):
        if way > 0:
            stop = max(stop, x - band[i])
            if x < stop:
                way, stop = -1, x + band[i]
        else:
            stop = min(stop, x + band[i])
            if x > stop:
                way, stop = 1, x - band[i]
        out[i], flag[i] = stop, float(way < 0)
    return np.array(flag if int(line) == 1 else out)


def directional(m, n):
    up, down = np.diff(m.nH, prepend=m.nH[0]), -np.diff(m.nL, prepend=m.nL[0])
    tr = wilder(true_range(m), n)
    return ratios(100 * wilder(np.where((up > down) & (up > 0), up, 0.0), n), tr), ratios(100 * wilder(np.where((down > up) & (down > 0), down, 0.0), n), tr)


def adx(m, line, n=14, avg=None):
    p, q = directional(m, n)
    return wilder(ratios(100 * np.abs(p - q), p + q), avg or n)


def sar(m, line, factor=0.02, limit=0.2):
    h, lo = m.H, m.L
    out, way, af, top, s = [0.0] * len(h), 1, float(factor), h[0], lo[0]
    for i in range(1, len(h)):
        s += af * (top - s)
        if way > 0:
            s = min(s, lo[i - 1], lo[max(i - 2, 0)])
            if lo[i] < s:
                way, s, top, af = -1, top, lo[i], float(factor)
            elif h[i] > top:
                top, af = h[i], min(af + float(factor), float(limit))
        else:
            s = max(s, h[i - 1], h[max(i - 2, 0)])
            if h[i] > s:
                way, s, top, af = 1, top, h[i], float(factor)
            elif lo[i] < top:
                top, af = lo[i], min(af + float(factor), float(limit))
        out[i] = s
    return np.array(out)


def turns(m, line, n=4):
    """[KNOWN-THEN] the last top or bottom: the extreme of n bars on both sides, known n bars after it"""
    n = max(int(n), 1)
    w = 2 * n + 1
    top = shifted(m.nH, n) == highest(m.nH, w)
    low = shifted(m.nL, n) == lowest(m.nL, w)
    x = np.where(top, shifted(m.nH, n), np.where(low, shifted(m.nL, n), np.nan))
    x[:w] = np.nan
    return clean(pd.Series(x).ffill().to_numpy())


def vwap(m, line=0, kind=1):
    price, v = (m.nH + m.nL + m.nC) / 3, np.maximum(m.nQ, 1e-9)
    if int(kind) == 0:
        return price
    group = {2: m.week, 3: m.month}.get(int(kind), m.day_number)
    f = pd.DataFrame({"a": price * v, "b": v}).groupby(group).cumsum()
    return clean((f["a"] / f["b"]).to_numpy())


def kama(m, line, n=9, fast=2, slow=30):
    c, n = m.nC, max(int(n), 1)
    way, path = np.abs(c - shifted(c, n)), total(np.abs(np.diff(c, prepend=c[0])), n)
    k = (ratios(way, path) * (2 / (fast + 1) - 2 / (slow + 1)) + 2 / (slow + 1)) ** 2
    out, x = [], c[0]
    for a, b in zip(k.tolist(), c.tolist()):
        x += a * (b - x)
        out.append(x)
    return np.array(out)


def regression(m, line, n=20, use_up=True, up=2.0, use_low=True, low=2.0):
    n = max(int(n), 2)
    w, x = weighted(m.nC, n), mean(m.nC, n)
    mid = 3 * w - 2 * x
    if int(line) == 0:
        return mid
    r = np.sqrt(np.maximum(deviation(m.nC, n) ** 2 - ((w - x) * 6 / (n - 1)) ** 2 * (n * n - 1) / 12, 0.0))
    return mid + float(up) * r if int(line) == 1 else mid - float(low) * r


def heikin(m, line, n=1, kind=0):
    o, h, lo, c = (average(x, n, kind) if int(n) > 1 else x for x in (m.nO, m.nH, m.nL, m.nC))
    close = (o + h + lo + c) / 4
    first, x = [], (o[0] + c[0]) / 2
    for a in np.r_[x, close[:-1]].tolist():
        x = (x + a) / 2
        first.append(x)
    opened = np.array(first)
    return (opened, close, np.maximum(np.maximum(h, opened), close), np.minimum(np.minimum(lo, opened), close))[int(line) % 4]


def pivot(m, line, normal=True, three=False):
    o, h, lo, c = (m.of_day(k, 1) for k in "OHLC")
    p = (h + lo + c) / 3 if normal else (o + h + lo + c) / 4
    r1, s1, r2, s2 = 2 * p - lo, 2 * p - h, p + h - lo, p - h + lo
    order = [p, h + 2 * (p - lo), lo - 2 * (h - p), r2, s2, r1, s1] if three else [p, r2, s2, r1, s1]
    return order[int(line)] if int(line) < len(order) else p


def ichimoku(m, line, a=9, b=26, c=52):
    def mid(n):
        return (highest(m.nH, n) + lowest(m.nL, n)) / 2
    k = int(line)
    return mid(a) if k == 0 else mid(b) if k == 1 else m.nC if k == 2 else shifted((mid(a) + mid(b)) / 2, b) if k == 3 else shifted(mid(c), b)


def tilson(m, line, factor=0.7, n=9):
    v, e = float(factor), [m.nC]
    for _ in range(6):
        e.append(ema(e[-1], n))
    return -v ** 3 * e[6] + (3 * v * v + 3 * v ** 3) * e[5] + (-6 * v * v - 3 * v - 3 * v ** 3) * e[4] + (1 + 3 * v + v ** 3 + 3 * v * v) * e[3]


def flow(m):
    return np.cumsum(np.sign(np.diff(m.nC, prepend=m.nC[0])) * m.nQ)


def spread_volume(m):
    return ratios((m.nC - m.nL) - (m.nH - m.nC), m.nH - m.nL) * m.nQ


def money_flow(m, line, n=14):
    p = (m.nH + m.nL + m.nC) / 3
    d = np.diff(p, prepend=p[0])
    up, down = total(np.where(d > 0, p * m.nQ, 0.0), n), total(np.where(d < 0, p * m.nQ, 0.0), n)
    return ratios(100 * up, up + down)


def ultimate(m, line, a=7, b=14, c=28):
    c1 = np.r_[m.nC[:1], m.nC[:-1]]
    bp, tr = m.nC - np.minimum(m.nL, c1), np.maximum(m.nH, c1) - np.minimum(m.nL, c1)
    return 100 * (4 * ratios(total(bp, a), total(tr, a)) + 2 * ratios(total(bp, b), total(tr, b)) + ratios(total(bp, c), total(tr, c))) / 7


def trix(m, n, kind):
    x = m.nC
    for _ in range(3):
        x = average(x, n, kind)
    return x


def macd(m, line, long=26, short=12, signal=9):
    x = ema(m.nC, short) - ema(m.nC, long)
    return x - ema(x, signal) if int(line) == 1 else x


def bands(m, line, dev=2.0, n=20, kind=0):
    x, d = average(m.nC, n, kind), float(dev) * deviation(m.nC, n)
    return x - d if int(line) == 1 else x + d


def keltner(m, line, dev=2.0, n=20, kind=0):
    x, d = average((m.nH + m.nL + m.nC) / 3, n, kind), float(dev) * average(true_range(m), n, kind)
    return x - d if int(line) == 1 else x + d


def donchian(m, line, n=20):
    h, lo = highest(m.nH, n), lowest(m.nL, n)
    return ((h + lo) / 2, h, lo)[int(line) % 3]


def slow(m, line, n=14, avg=3, kind=0):
    x = average(raw_stochastic(m, n), avg, kind)
    return average(x, avg, kind) if int(line) == 1 else x


def cci(m, line, n=14):
    p = (m.nH + m.nL + m.nC) / 3
    a, n = mean(p, n), max(int(n), 1)
    w = np.lib.stride_tricks.sliding_window_view(p, n)
    d = np.r_[np.zeros(n - 1), np.concatenate([np.abs(w[k:k + 20000] - a[n - 1 + k:n - 1 + k + 20000, None]).mean(1) for k in range(0, len(w), 20000)])]
    return ratios(p - a, 0.015 * d)


def aroon(m, line, n=14):
    n = int(n)
    up = 100.0 * (n - bars_since(m.nH, n + 1, np.argmax)) / n
    down = 100.0 * (n - bars_since(m.nL, n + 1, np.argmin)) / n
    return down if int(line) == 1 else up


PRICES = ("nC", "nO", "nH", "nL")
STUDIES = {
    "sma": lambda m, line, n=9, price=0, kind=0: average(getattr(m, PRICES[int(price) % 4]), n, kind),
    "ema": lambda m, line, n=9, price=0: ema(getattr(m, PRICES[int(price) % 4]), n),
    "ifr": lambda m, line, n=14: rsi(m.nC, n), "rsi": lambda m, line, n=14, kind=0: rsi(m.nC, n, kind),
    "macd": macd, "bollingerbands": bands, "keltnerch": keltner, "donchianch": donchian, "hiloactivator": hilo, "stopatr": stop_atr,
    "bollingerbandw": lambda m, line, dev=2.0, n=20, kind=0: ratios(2 * float(dev) * deviation(m.nC, n), average(m.nC, n, kind)),
    "bollingerbperc": lambda m, line, dev=2.0, n=20, kind=0: ratios(m.nC - bands(m, 1, dev, n, kind), 2 * float(dev) * deviation(m.nC, n)),
    "avgtruerange": lambda m, line, n=14, kind=0: average(true_range(m), n, kind), "truerange": lambda m, line: true_range(m),
    "truehigh": lambda m, line: np.maximum(m.nH, np.r_[m.nH[:1], m.nC[:-1]]), "truelow": lambda m, line: np.minimum(m.nL, np.r_[m.nL[:1], m.nC[:-1]]),
    "adx": adx, "dipdim": lambda m, line, n=14: directional(m, n)[int(line) % 2], "vwap": vwap, "vwapdate": lambda m, line, *a: vwap(m, 0, 1),
    "vwapweekly": lambda m, line, *a: vwap(m, 0, 2), "vwapmonthly": lambda m, line, *a: vwap(m, 0, 3),
    "faststochastic": lambda m, line, n=14, avg=1, kind=0: average(raw_stochastic(m, n), 3, kind) if int(line) == 1 else average(raw_stochastic(m, n), avg, kind),
    "slowstochastic": slow, "fullstochastic": slow, "cci": cci, "parabolicsar": sar, "topbottomdetector": turns,
    "momentum": lambda m, line, n=10, avg=1, kind=0: average(m.nC - shifted(m.nC, n), avg, kind),
    "roc": lambda m, line, n=10, avg=1, kind=0: average(100 * ratios(m.nC - shifted(m.nC, n), shifted(m.nC, n)), avg, kind),
    "hullmovingaverage": lambda m, line, n=9: weighted(2 * weighted(m.nC, max(int(n) // 2, 1)) - weighted(m.nC, n), max(int(round(int(n) ** 0.5)), 1)),
    "trix": lambda m, line, n=9, kind=1: 100 * ratios(trix(m, n, kind) - shifted(trix(m, n, kind), 1), shifted(trix(m, n, kind), 1)),
    "trixm": lambda m, line, n=9, kind=1: trix(m, n, kind) - shifted(trix(m, n, kind), 1),
    "obv": lambda m, line: flow(m), "obvavg": lambda m, line, n=9, kind=0: average(flow(m), n, kind), "linearregressionchannel": regression, "heikinashi": heikin,
    "priorcote": lambda m, line, kind=0: m.of_day("COHLC"[int(kind) % 5], 1), "pivot": pivot, "opendaily": lambda m, line, n=0: m.of_day("O", int(n)),
    "williams": lambda m, line, n=14: raw_stochastic(m, n) - 100, "percentr": lambda m, line, n=14: raw_stochastic(m, n), "moneyflowindex": money_flow,
    "mfi": lambda m, line: ratios(m.nH - m.nL, m.nQ), "adaptivemovingaverage": kama, "quantityvol": lambda m, line, *a: m.nQ, "financialvol": lambda m, line, *a: m.nV,
    "ichimokucloud": ichimoku, "envelope": lambda m, line, dev=1.0, n=20, kind=0: average(m.nC, n, kind) * (1 + float(dev) / 100 * (0, 1, -1)[int(line) % 3]),
    "didiindex": lambda m, line, n=8, kind=0, n1=3, k1=0, n2=20, k2=0: ratios(average(m.nC, (n1, n2)[int(line) % 2], (k1, k2)[int(line) % 2]), average(m.nC, n, kind)),
    "fastwma": lambda m, line, n=9: weighted(m.nC, n), "aroonlin": aroon, "aroonosc": lambda m, line, n=14: aroon(m, 0, n) - aroon(m, 1, n),
    "chaikinosc": lambda m, line, long=10, short=3: ema(np.cumsum(spread_volume(m)), short) - ema(np.cumsum(spread_volume(m)), long),
    "accudistr": lambda m, line: np.cumsum(spread_volume(m)), "tilson": tilson,
    "vwma": lambda m, line, n=9: ratios(total(m.nC * m.nQ, n), total(m.nQ, n)), "rsistochastic": lambda m, line, n=14: raw_stochastic(m, 10, rsi(m.nC, n)),
    "ultiosci": ultimate, "ultimateoscillator": ultimate, "priceosc": lambda m, line, a=12, ka=1, b=26, kb=1: average(m.nC, a, ka) - average(m.nC, b, kb),
    "avgseparation": lambda m, line, n=20, kind=0: m.nC - average(m.nC, n, kind),
    "bearpower": lambda m, line, n=13, kind=1, avg=1: average(m.nL - average(m.nC, n, kind), avg, kind), "bullpower": lambda m, line, n=13, kind=1, avg=1: average(m.nH - average(m.nC, n, kind), avg, kind),
    "forceindex": lambda m, line, n=13, kind=1: average(np.diff(m.nC, prepend=m.nC[0]) * m.nQ, n, kind),
    "histvolatility": lambda m, line, n=20, kind=0: 100 * 252 ** 0.5 * deviation(np.diff(np.log(np.maximum(m.nC, 1e-9)), prepend=0.0), n),
    "highestvolume": lambda m, line, n=20: highest(m.nQ, n), "alltimehigh": lambda m, line: np.maximum.accumulate(m.nH), "alltimelow": lambda m, line: np.minimum.accumulate(m.nL),
    "volumeroc": lambda m, line, n=10: 100 * ratios(m.nQ - shifted(m.nQ, n), shifted(m.nQ, n)), "chaikinmoneyflow": lambda m, line, n=20: ratios(total(spread_volume(m), n), total(m.nQ, n)),
    "fastk": lambda m, line, n=14: raw_stochastic(m, n), "fastd": lambda m, line, n=14: mean(raw_stochastic(m, n), 3), "slowk": lambda m, line, n=14: mean(raw_stochastic(m, n), 3),
    "slowd": lambda m, line, n=14: mean(mean(raw_stochastic(m, n), 3), 3),
    # [BY-SIDE] what the buyers and the sellers traded at market, and the number of trades (ntsl_market.py Market.sides_of)
    "agressionvolbuy": lambda m, line: m.side("buy"), "agressionvolsell": lambda m, line: m.side("sell"), "agressionvolbalance": lambda m, line: m.side("buy") - m.side("sell"),
    "trades": lambda m, line: m.side("trades")}

OVER = {"media": lambda x, n: mean(x, n), "mediaexp": lambda x, n: ema(x, n), "xaverage": lambda x, n: ema(x, n), "waverage": lambda x, n: weighted(x, n), "highest": highest, "lowest": lowest,
        "highestbar": lambda x, n: bars_since(x, n, np.argmax), "lowestbar": lambda x, n: bars_since(x, n, np.argmin), "summation": total, "stddevs": deviation,
        "triaverage": lambda x, n: mean(mean(x, (int(n) + 2) // 2), (int(n) + 1) // 2), "midpoint": lambda x, n: (highest(x, n) + lowest(x, n)) / 2,
        "rateofchange": lambda x, n: 100 * ratios(x - shifted(x, n), shifted(x, n)), "percentchange": lambda x, n: ratios(x - shifted(x, n), shifted(x, n)), "wellessum": lambda x, n: wilder(x, n) * n,
        "harmonicmean": lambda x, n: ratios(1.0, mean(ratios(1.0, x), n)), "cum": lambda x, n: np.cumsum(x), "ulcerindex": lambda x, n: np.sqrt(mean((100 * ratios(x - highest(x, n), highest(x, n))) ** 2, n))}

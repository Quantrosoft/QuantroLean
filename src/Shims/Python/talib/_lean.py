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
"""TA-Lib functions computed with Lean's indicators (QuantConnect.Indicators through quantrolean_shims.lean).

Every function returns TA-Lib's outputs for inputs that start at their first defined bar (the caller cuts leading
NaNs): NaN for TA-Lib's lookback, Lean's values after it. Where Lean starts an indicator differently from TA-Lib
(the seed window of an average, the first true range), the TA-Lib start is rebuilt from Lean's building blocks:

  ATR / NATR   Lean TrueRange from the second bar (TA-Lib skips the first bar's range), Lean WilderMovingAverage
  MACD / APO / PPO / MACDEXT / MACDFIX   the fast average is fed from bar (slow lookback - fast lookback), so its
               seed window ends where the slow one's does, as in TA-Lib; the signal is a Lean average of the MACD line
  STOCH / STOCHF / STOCHRSI   fast %K from Lean Maximum / Minimum (of the prices, or of Lean RSI), then Lean
               averages of the chosen MA type
  BBANDS       Lean average of the chosen MA type +- nbdev x Lean StandardDeviation (separate up / down widths)
  T3           six chained Lean EMAs with Tillson's coefficients (Lean's T3MovingAverage starts earlier)
  PLUS_DM / MINUS_DM / PLUS_DI / MINUS_DI / DX / ADX / ADXR   the per-bar directional movement, smoothed with Lean
               WilderMovingAverage fed a leading 0 (TA-Lib's first sum covers bars 1..n-1); ADX = Lean
               WilderMovingAverage of DX (Lean's AverageDirectionalIndex starts its sums one bar differently)
  LINEARREG_INTERCEPT   Lean Intercept + Slope (TA-Lib numbers the window's bars 0..n-1, Lean 1..n)
  CDLSTICKSANDWICH   own formula (stick_sandwich below: Lean's warm-up of that pattern differs from TA-Lib)

Measured (BTCUSD 1h, 17411 bars, against the shim's own TA-Lib formulas in talib._core): same first bar and at most
1e-10 of the series' mean size for every function here, except STDDEV / VAR (Lean computes in decimal: up to 3e-6
of the mean, where TA-Lib's double sums cancel).
Against TA-Lib's own output in Lean's test data: all 61 CDL patterns of spy_candle_patterns.txt equal, SAR
and SAREXT (five parameter sets, spy_sarext.txt) within 2e-13.

Functions not listed in IMPLS stay with the shim's own formulas (talib._core): CORREL / BETA (Lean's pair indicators
need symbols with exchange hours), the Hilbert-transform cycle functions (Lean's HilbertTransform gives other values
than HT_PHASOR), HT_TRENDLINE, MAMA (Lean's MESA follows TA-Lib on moving prices but not after a flat stretch, where
TA-Lib's double rounding decides; talib._hilbert is bit-equal), MININDEX / MAXINDEX (Lean's Maximum / Minimum take the newest
of equal values), price transforms and the math operators."""

import math

import numpy as np

from quantrolean_shims import lean as L

NAN = np.nan


def _I():
    return L.indicators()


def _mask(a, lb):
    a = np.array(a, dtype=float)
    a[:max(0, lb)] = NAN
    return a


def _from(fn, x, start):
    """run fn on x[start:] and pad the front with NaN"""
    out = np.full(len(x), NAN)
    if start < len(x):
        out[start:] = fn(x[start:])
    return out


def _vals(ind, x, outputs=None):
    return L.run_values(ind, x, outputs=outputs)


def _bars(ind, o, h, l_, c, v=None, outputs=None):
    return L.run_bars(ind, o, h, l_, c, v, outputs=outputs)


def _hlc(ind, h, l_, c, v=None, outputs=None):
    """bar indicator from high / low / close (open = close: no TA-Lib function of these inputs reads the open)"""
    return L.run_bars(ind, c, h, l_, c, v, outputs=outputs)


# ---------------------------------------------------------------- moving averages
MA_LOOKBACK = {0: lambda n: n - 1, 1: lambda n: n - 1, 2: lambda n: n - 1, 3: lambda n: 2 * (n - 1),
               4: lambda n: 3 * (n - 1), 5: lambda n: n - 1, 6: lambda n: n, 7: lambda n: 32, 8: lambda n: 6 * (n - 1)}


def _ma_ind(n, matype):
    I = _I()
    matype = int(matype)
    if matype == 0:
        return I.SimpleMovingAverage(n)
    if matype == 1:
        return I.ExponentialMovingAverage(n)
    if matype == 2:
        return I.LinearWeightedMovingAverage(n)
    if matype == 3:
        return I.DoubleExponentialMovingAverage(n)
    if matype == 4:
        return I.TripleExponentialMovingAverage(n)
    if matype == 5:
        return I.TriangularMovingAverage(n)
    if matype == 6:
        return I.KaufmanAdaptiveMovingAverage(n)
    if matype == 7:
        return I.MesaAdaptiveMovingAverage()
    if matype == 8:
        return I.T3MovingAverage(n, L.dec(0.7))
    raise ValueError(f"unknown MA type {matype}")


def ma(x, n=30, matype=0):
    if int(n) == 1 and int(matype) != 7:
        return np.array(x, dtype=float)
    return _mask(_vals(_ma_ind(int(n), matype), x), MA_LOOKBACK[int(matype)](int(n)))


def sma(x, n=30):
    return ma(x, n, 0)


def ema(x, n=30):
    return ma(x, n, 1)


def wma(x, n=30):
    return ma(x, n, 2)


def dema(x, n=30):
    return ma(x, n, 3)


def tema(x, n=30):
    return ma(x, n, 4)


def trima(x, n=30):
    return ma(x, n, 5)


def kama(x, n=30):
    return ma(x, n, 6)


def t3(x, n=5, vfactor=0.7):
    """TA-Lib's T3: six chained Lean EMAs, each seeded with the SMA of the first n values of the one before (Lean's
    T3MovingAverage chains three GD stages, which start earlier), combined with Tillson's coefficients"""
    n = int(n)
    v = float(vfactor)
    es = []
    cur, start = np.asarray(x, float), 0
    for _ in range(6):
        cur = _from(lambda y: _vals(_I().ExponentialMovingAverage(n), y), cur, start)
        start += n - 1
        es.append(cur)
    c1 = -v ** 3
    c2 = 3 * v * v + 3 * v ** 3
    c3 = -6 * v * v - 3 * v - 3 * v ** 3
    c4 = 1 + 3 * v + v ** 3 + 3 * v * v
    return _mask(c1 * es[5] + c2 * es[4] + c3 * es[3] + c4 * es[2], 6 * (n - 1))


def mama(x, fastlimit=0.5, slowlimit=0.05):
    """Lean's MAMA reads (high + low) / 2 of a bar: fed bars with high = low = the value"""
    x = np.asarray(x, float)
    m, f = _bars(_I().MesaAdaptiveMovingAverage(L.dec(fastlimit), L.dec(slowlimit)), x, x, x, x,
                 outputs=("", "Fama"))
    return _mask(m, 32), _mask(f, 32)


# ---------------------------------------------------------------- momentum
def rsi(x, n=14):
    I = _I()
    return _mask(_vals(I.RelativeStrengthIndex(int(n), I.MovingAverageType.Wilders), x), int(n))


def cmo(x, n=14):
    return _mask(_vals(_I().ChandeMomentumOscillator(int(n)), x), int(n))


def mom(x, n=10):
    return _mask(_vals(_I().Momentum(int(n)), x), int(n))


def roc(x, n=10):
    return _mask(_vals(_I().RateOfChangePercent(int(n)), x), int(n))


def rocp(x, n=10):
    return _mask(_vals(_I().RateOfChange(int(n)), x), int(n))


def rocr(x, n=10):
    return _mask(_vals(_I().RateOfChangeRatio(int(n)), x), int(n))


def rocr100(x, n=10):
    return rocr(x, n) * 100


def trix(x, n=30):
    return _mask(_vals(_I().Trix(int(n)), x), 3 * (int(n) - 1) + 1)


def _aligned_ma(x, n, matype, total_lb):
    """an average whose seed window ends at bar total_lb (TA-Lib's sub-average start)"""
    start = total_lb - MA_LOOKBACK[int(matype)](int(n))
    return _from(lambda y: ma(y, n, matype), x, max(0, start))


def _po(x, fast, slow, matype, pct):
    fast, slow = int(fast), int(slow)
    if slow < fast:
        fast, slow = slow, fast
    lb = MA_LOOKBACK[int(matype)](slow)
    f = _aligned_ma(x, fast, matype, lb)
    s = ma(x, slow, matype)
    out = (f - s) / s * 100 if pct else f - s
    return _mask(out, lb)


def apo(x, fast=12, slow=26, matype=0):
    return _po(x, fast, slow, matype, False)


def ppo(x, fast=12, slow=26, matype=0):
    return _po(x, fast, slow, matype, True)


def _macd(x, fast, fm, slow, sm, signal, gm, fast_ma=None, slow_ma=None):
    fast, slow, signal = int(fast), int(slow), int(signal)
    if slow < fast:
        fast, slow = slow, fast
        fm, sm = sm, fm
    lb_slow = MA_LOOKBACK[int(sm)](slow)
    total = lb_slow + MA_LOOKBACK[int(gm)](signal)
    f = fast_ma(x) if fast_ma else _aligned_ma(x, fast, fm, lb_slow)
    s = slow_ma(x) if slow_ma else ma(x, slow, sm)
    line = f - s
    sig = _from(lambda y: ma(y, signal, gm), line, lb_slow)
    line, sig = _mask(line, total), _mask(sig, total)
    return line, sig, line - sig


def macd(x, fast=12, slow=26, signal=9):
    return _macd(x, fast, 1, slow, 1, signal, 1)


def macdext(x, fast=12, fm=0, slow=26, sm=0, signal=9, gm=0):
    return _macd(x, fast, fm, slow, sm, signal, gm)


def macdfix(x, signal=9):
    """MACD with TA-Lib's fixed smoothing factors 0.15 / 0.075 for the 12 / 26 averages"""
    I = _I()
    lb_slow = 25
    f = _from(lambda y: _vals(I.ExponentialMovingAverage(12, L.dec(0.15)), y), x, lb_slow - 11)
    s = _vals(I.ExponentialMovingAverage(26, L.dec(0.075)), x)
    return _macd(x, 12, 1, 26, 1, signal, 1, fast_ma=lambda _: f, slow_ma=lambda _: s)


# ---------------------------------------------------------------- oscillators
def _fastk(h, l_, c, n):
    """TA-Lib fast %K: 100 x (close - lowest low) / (highest high - lowest low), 0 when the range is 0"""
    I = _I()
    hh = _vals(I.Maximum(int(n)), h)
    ll = _vals(I.Minimum(int(n)), l_)
    rng = hh - ll
    with np.errstate(invalid="ignore", divide="ignore"):
        k = np.where(rng > 0, 100 * (c - ll) / np.where(rng > 0, rng, 1), 0.0)
    return _mask(k, int(n) - 1)


def stochf(h, l_, c, fastk=5, fastd=3, fastd_matype=0):
    k = _fastk(h, l_, c, fastk)
    lb_k = int(fastk) - 1
    d = _from(lambda y: ma(y, fastd, fastd_matype), k, lb_k)
    total = lb_k + MA_LOOKBACK[int(fastd_matype)](int(fastd))
    return _mask(k, total), _mask(d, total)


def stoch(h, l_, c, fastk=5, slowk=3, slowk_matype=0, slowd=3, slowd_matype=0):
    k = _fastk(h, l_, c, fastk)
    lb1 = int(fastk) - 1
    sk = _from(lambda y: ma(y, slowk, slowk_matype), k, lb1)
    lb2 = lb1 + MA_LOOKBACK[int(slowk_matype)](int(slowk))
    sd = _from(lambda y: ma(y, slowd, slowd_matype), sk, lb2)
    total = lb2 + MA_LOOKBACK[int(slowd_matype)](int(slowd))
    return _mask(sk, total), _mask(sd, total)


def stochrsi(x, n=14, fastk=5, fastd=3, fastd_matype=0):
    r = rsi(x, n)
    rr = _from(lambda y: _fastk(y, y, y, fastk), r, int(n))
    lb_k = int(n) + int(fastk) - 1
    d = _from(lambda y: ma(y, fastd, fastd_matype), rr, lb_k)
    total = lb_k + MA_LOOKBACK[int(fastd_matype)](int(fastd))
    return _mask(rr, total), _mask(d, total)


def willr(h, l_, c, n=14):
    return _mask(_hlc(_I().WilliamsPercentR(int(n)), h, l_, c), int(n) - 1)


def ultosc(h, l_, c, p1=7, p2=14, p3=28):
    return _mask(_hlc(_I().UltimateOscillator(int(p1), int(p2), int(p3)), h, l_, c), max(int(p1), int(p2), int(p3)))


def cci(h, l_, c, n=14):
    return _mask(_hlc(_I().CommodityChannelIndex(int(n)), h, l_, c), int(n) - 1)


def mfi(h, l_, c, v, n=14):
    return _mask(_hlc(_I().MoneyFlowIndex(int(n)), h, l_, c, v), int(n))


def bop(o, h, l_, c):
    return _bars(_I().BalanceOfPower(), o, h, l_, c)


def aroon(h, l_, n=14):
    up, down = _hlc(_I().AroonOscillator(int(n), int(n)), h, l_, (h + l_) / 2, outputs=("AroonUp", "AroonDown"))
    return _mask(down, int(n)), _mask(up, int(n))


def aroonosc(h, l_, n=14):
    return _mask(_hlc(_I().AroonOscillator(int(n), int(n)), h, l_, (h + l_) / 2), int(n))


# ---------------------------------------------------------------- volatility
def trange(h, l_, c):
    return _mask(_hlc(_I().TrueRange(), h, l_, c), 1)


def atr(h, l_, c, n=14):
    tr = trange(h, l_, c)
    return _mask(_from(lambda y: _vals(_I().WilderMovingAverage(int(n)), y), tr, 1), int(n))


def natr(h, l_, c, n=14):
    return atr(h, l_, c, n) / c * 100


def stddev(x, n=5, nbdev=1.0):
    return _mask(_vals(_I().StandardDeviation(int(n)), x), int(n) - 1) * nbdev


def var(x, n=5, nbdev=1.0):
    return _mask(_vals(_I().Variance(int(n)), x), int(n) - 1)


def bbands(x, n=5, up=2.0, dn=2.0, matype=0):
    mid = ma(x, n, matype)
    sd = stddev(x, n, 1.0)
    lb = max(int(n) - 1, MA_LOOKBACK[int(matype)](int(n)))
    return _mask(mid + up * sd, lb), _mask(mid, lb), _mask(mid - dn * sd, lb)


# ---------------------------------------------------------------- directional movement
def _raw_dm(h, l_):
    """one bar's directional movement (Lean keeps its own per-bar values private): +DM is the rise of the high when
    it beats the fall of the low and is positive, -DM the other way round; bar 0 has none"""
    up = np.r_[NAN, np.diff(h)]
    dn = np.r_[NAN, -np.diff(l_)]
    p = np.where((up > dn) & (up > 0), up, 0.0)
    m = np.where((dn > up) & (dn > 0), dn, 0.0)
    return p, m


def _wilder_avg(a, n):
    """TA-Lib's smoothed sum of the DM / TR family divided by n: Lean WilderMovingAverage fed with a 0 followed by
    bars 1.. (its SMA seed over n values is then the sum of bars 1..n-1 over n, TA-Lib's first sum); value from bar
    n-1 on"""
    a = np.asarray(a, float)
    if len(a) < 2:
        return np.full(len(a), NAN)
    out = _vals(_I().WilderMovingAverage(int(n)), np.r_[0.0, a[1:]])
    return _mask(out, int(n) - 1)


def _di(h, l_, c, n):
    p, m = _raw_dm(h, l_)
    tr = np.r_[NAN, trange(h, l_, c)[1:]]
    sp, sm, st = _wilder_avg(p, n), _wilder_avg(m, n), _wilder_avg(tr, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        pdi = np.where(st != 0, 100 * sp / st, 0.0)
        mdi = np.where(st != 0, 100 * sm / st, 0.0)
    pdi[np.isnan(st)] = NAN
    mdi[np.isnan(st)] = NAN
    return _mask(pdi, int(n)), _mask(mdi, int(n))


def plus_dm(h, l_, n=14):
    n = int(n)
    if n <= 1:
        return _raw_dm(h, l_)[0]
    return _wilder_avg(_raw_dm(h, l_)[0], n) * n


def minus_dm(h, l_, n=14):
    n = int(n)
    if n <= 1:
        return _raw_dm(h, l_)[1]
    return _wilder_avg(_raw_dm(h, l_)[1], n) * n


def plus_di(h, l_, c, n=14):
    return _di(h, l_, c, n)[0]


def minus_di(h, l_, c, n=14):
    return _di(h, l_, c, n)[1]


def dx(h, l_, c, n=14):
    p, m = _di(h, l_, c, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        d = np.where(p + m != 0, 100 * np.abs(p - m) / (p + m), 0.0)
    return _mask(d, int(n))


def adx(h, l_, c, n=14):
    """TA-Lib's ADX: the mean of the first n DX values, then Wilder smoothing = Lean WilderMovingAverage of DX"""
    n = int(n)
    d = dx(h, l_, c, n)
    return _mask(_from(lambda y: _vals(_I().WilderMovingAverage(n), y), d, n), 2 * n - 1)


def adxr(h, l_, c, n=14):
    n = int(n)
    a = adx(h, l_, c, n)
    return _mask((a + np.r_[np.full(n - 1, NAN), a[:len(a) - (n - 1)]]) / 2, 3 * n - 2)


def sar(h, l_, acceleration=0.02, maximum=0.2):
    I = _I()
    s = _hlc(I.ParabolicStopAndReverse(L.dec(acceleration), L.dec(acceleration), L.dec(maximum)), h, l_, (h + l_) / 2)
    return _mask(s, 1)


def sarext(h, l_, startvalue=0.0, offsetonreverse=0.0, accelerationinitlong=0.02, accelerationlong=0.02,
           accelerationmaxlong=0.2, accelerationinitshort=0.02, accelerationshort=0.02, accelerationmaxshort=0.2):
    """Lean's ParabolicStopAndReverseExtended (negative while short, as TA-Lib); TA-Lib's parameters by name"""
    d = L.dec
    ind = _I().ParabolicStopAndReverseExtended(
        d(startvalue), d(offsetonreverse), d(accelerationinitshort), d(accelerationshort), d(accelerationmaxshort),
        d(accelerationinitlong), d(accelerationlong), d(accelerationmaxlong))
    return _mask(_hlc(ind, h, l_, (h + l_) / 2), 1)


def accbands(h, l_, c, n=20):
    """Lean's AccelerationBands with TA-Lib's width 4 and SMA"""
    up, mid, lo = _hlc(_I().AccelerationBands(int(n), L.dec(4.0)), h, l_, c,
                       outputs=("UpperBand", "MiddleBand", "LowerBand"))
    return _mask(up, int(n) - 1), _mask(mid, int(n) - 1), _mask(lo, int(n) - 1)


def avgdev(x, n=14):
    return _mask(_vals(_I().MeanAbsoluteDeviation(int(n)), x), int(n) - 1)


def imi(o, c, n=14):
    """Intraday Momentum Index (not in Lean): 100 x Lean Sum of the up bodies / (Lean Sum of the up + down bodies)"""
    n = int(n)
    up = np.where(c > o, c - o, 0.0)
    dn = np.where(c > o, 0.0, o - c)
    su = _vals(_I().Sum(n), up)
    sd = _vals(_I().Sum(n), dn)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(su + sd != 0, 100 * su / (su + sd), 0.0)
    return _mask(out, n - 1)


def mavp(x, periods, minperiod=2, maxperiod=30, matype=0):
    """moving average with a period per bar (clamped to minperiod..maxperiod): the Lean average of that period"""
    minp, maxp = int(minperiod), int(maxperiod)
    p = np.clip(np.nan_to_num(np.asarray(periods, float), nan=minp).astype(int), minp, maxp)
    out = np.full(len(x), NAN)
    for q in np.unique(p):
        sel = p == q
        out[sel] = ma(x, int(q), matype)[sel]
    return _mask(out, MA_LOOKBACK[int(matype)](maxp))


# ---------------------------------------------------------------- volume
def obv(c, v):
    return _bars(_I().OnBalanceVolume(), c, c, c, c, v)


def ad(h, l_, c, v):
    return _hlc(_I().AccumulationDistribution(), h, l_, c, v)


def _ema_first_seed(x, n):
    """an EMA that starts at the first value (TA-Lib's ADOSC): Lean EMA fed n-1 copies of the first value before the
    series, so its SMA seed is that value"""
    n = int(n)
    x = np.asarray(x, float)
    if n <= 1 or not len(x):
        return x.copy()
    return _vals(_I().ExponentialMovingAverage(n), np.r_[np.full(n - 1, x[0]), x])[n - 1:]


def adosc(h, l_, c, v, fast=3, slow=10):
    """Lean AccumulationDistribution, then two first-value-seeded Lean EMAs (Lean's AccumulationDistributionOscillator
    seeds its EMAs with an SMA: different from TA-Lib in the first ~90 bars of 3 / 10)"""
    a = ad(h, l_, c, v)
    return _mask(_ema_first_seed(a, fast) - _ema_first_seed(a, slow), max(int(fast), int(slow)) - 1)


# ---------------------------------------------------------------- statistics
def _lsma(x, n, out):
    return _mask(_vals(_I().LeastSquaresMovingAverage(int(n)), x, outputs=(out,))[0], int(n) - 1)


def linearreg(x, n=14):
    return _lsma(x, n, "")


def linearreg_slope(x, n=14):
    return _lsma(x, n, "Slope")


def linearreg_intercept(x, n=14):
    """TA-Lib numbers the window's bars 0..n-1, Lean 1..n (fitted value = Intercept + Slope x n): TA-Lib's intercept
    is Lean's plus one slope"""
    return _lsma(x, n, "Intercept") + _lsma(x, n, "Slope")


def linearreg_angle(x, n=14):
    return np.arctan(linearreg_slope(x, n)) * 180.0 / math.pi


def tsf(x, n=14):
    return _mask(_vals(_I().TimeSeriesForecast(int(n)), x), int(n) - 1)


def hma(x, n=30):
    """TA-Lib's HMA: WMA(2 x WMA(n / 2) - WMA(n), int(sqrt(n))) with both periods rounded down, from three Lean
    LinearWeightedMovingAverage (Lean's HullMovingAverage rounds them to the nearest integer)"""
    n = int(n)
    half, root = n // 2, int(math.sqrt(n))
    if half < 1:
        return np.full(len(x), NAN)
    diff = 2 * wma(x, half) - wma(x, n)
    out = diff if root <= 1 else _from(lambda y: wma(y, root), diff, n - 1)
    return _mask(out, (n - 1) + (root - 1))


def tmin(x, n=30):
    return _mask(_vals(_I().Minimum(int(n)), x), int(n) - 1)


def tmax(x, n=30):
    return _mask(_vals(_I().Maximum(int(n)), x), int(n) - 1)


def tsum(x, n=30):
    return _mask(_vals(_I().Sum(int(n)), x), int(n) - 1)


def midpoint(x, n=14):
    return _mask(_vals(_I().MidPoint(int(n)), x), int(n) - 1)


def midprice(h, l_, n=14):
    return _mask(_hlc(_I().MidPrice(int(n)), h, l_, (h + l_) / 2), int(n) - 1)


# ---------------------------------------------------------------- candlestick patterns
CANDLES = {"CDL2CROWS": "TwoCrows", "CDL3BLACKCROWS": "ThreeBlackCrows", "CDL3INSIDE": "ThreeInside",
           "CDL3LINESTRIKE": "ThreeLineStrike", "CDL3OUTSIDE": "ThreeOutside", "CDL3STARSINSOUTH": "ThreeStarsInSouth",
           "CDL3WHITESOLDIERS": "ThreeWhiteSoldiers", "CDLABANDONEDBABY": "AbandonedBaby",
           "CDLADVANCEBLOCK": "AdvanceBlock", "CDLBELTHOLD": "BeltHold", "CDLBREAKAWAY": "Breakaway",
           "CDLCLOSINGMARUBOZU": "ClosingMarubozu", "CDLCONCEALBABYSWALL": "ConcealedBabySwallow",
           "CDLCOUNTERATTACK": "Counterattack", "CDLDARKCLOUDCOVER": "DarkCloudCover", "CDLDOJI": "Doji",
           "CDLDOJISTAR": "DojiStar", "CDLDRAGONFLYDOJI": "DragonflyDoji", "CDLENGULFING": "Engulfing",
           "CDLEVENINGDOJISTAR": "EveningDojiStar", "CDLEVENINGSTAR": "EveningStar",
           "CDLGAPSIDESIDEWHITE": "GapSideBySideWhite", "CDLGRAVESTONEDOJI": "GravestoneDoji", "CDLHAMMER": "Hammer",
           "CDLHANGINGMAN": "HangingMan", "CDLHARAMI": "Harami", "CDLHARAMICROSS": "HaramiCross",
           "CDLHIGHWAVE": "HighWaveCandle", "CDLHIKKAKE": "Hikkake", "CDLHIKKAKEMOD": "HikkakeModified",
           "CDLHOMINGPIGEON": "HomingPigeon", "CDLIDENTICAL3CROWS": "IdenticalThreeCrows", "CDLINNECK": "InNeck",
           "CDLINVERTEDHAMMER": "InvertedHammer", "CDLKICKING": "Kicking", "CDLKICKINGBYLENGTH": "KickingByLength",
           "CDLLADDERBOTTOM": "LadderBottom", "CDLLONGLEGGEDDOJI": "LongLeggedDoji", "CDLLONGLINE": "LongLineCandle",
           "CDLMARUBOZU": "Marubozu", "CDLMATCHINGLOW": "MatchingLow", "CDLMATHOLD": "MatHold",
           "CDLMORNINGDOJISTAR": "MorningDojiStar", "CDLMORNINGSTAR": "MorningStar", "CDLONNECK": "OnNeck",
           "CDLPIERCING": "Piercing", "CDLRICKSHAWMAN": "RickshawMan", "CDLRISEFALL3METHODS": "RiseFallThreeMethods",
           "CDLSEPARATINGLINES": "SeparatingLines", "CDLSHOOTINGSTAR": "ShootingStar", "CDLSHORTLINE": "ShortLineCandle",
           "CDLSPINNINGTOP": "SpinningTop", "CDLSTALLEDPATTERN": "StalledPattern", "CDLSTICKSANDWICH": "StickSandwich",
           "CDLTAKURI": "Takuri", "CDLTASUKIGAP": "TasukiGap", "CDLTHRUSTING": "Thrusting", "CDLTRISTAR": "Tristar",
           "CDLUNIQUE3RIVER": "UniqueThreeRiver", "CDLUPSIDEGAP2CROWS": "UpsideGapTwoCrows",
           "CDLXSIDEGAP3METHODS": "UpDownGapThreeMethods"}
PENETRATION = {"CDLABANDONEDBABY": 0.3, "CDLDARKCLOUDCOVER": 0.5, "CDLEVENINGDOJISTAR": 0.3, "CDLEVENINGSTAR": 0.3,
               "CDLMATHOLD": 0.5, "CDLMORNINGDOJISTAR": 0.3, "CDLMORNINGSTAR": 0.3}


def _candle(cls_name, with_pen):
    def f(o, h, l_, c, *pen):
        _I()
        import QuantConnect.Indicators.CandlestickPatterns as P  # noqa: N812
        cls = getattr(P, cls_name)
        ind = cls(L.dec(pen[0])) if (with_pen and pen and pen[0] is not None) else cls()
        vals, ready = L.run_bars(ind, o, h, l_, c, None, ready=True)
        return np.where(ready, vals * 100, 0.0)
    f.__name__ = cls_name
    return f


IMPLS = {"SMA": sma, "EMA": ema, "WMA": wma, "DEMA": dema, "TEMA": tema, "TRIMA": trima, "KAMA": kama, "T3": t3,
         "MA": ma, "RSI": rsi, "CMO": cmo, "MOM": mom, "ROC": roc, "ROCP": rocp, "ROCR": rocr,
         "ROCR100": rocr100, "TRIX": trix, "MACD": macd, "MACDEXT": macdext, "MACDFIX": macdfix, "APO": apo,
         "PPO": ppo, "STOCH": stoch, "STOCHF": stochf, "STOCHRSI": stochrsi, "WILLR": willr, "ULTOSC": ultosc,
         "CCI": cci, "MFI": mfi, "BOP": bop, "AROON": aroon, "AROONOSC": aroonosc, "TRANGE": trange, "ATR": atr,
         "NATR": natr, "STDDEV": stddev, "VAR": var, "BBANDS": bbands, "PLUS_DI": plus_di, "MINUS_DI": minus_di,
         "DX": dx, "ADX": adx, "ADXR": adxr, "SAR": sar, "OBV": obv, "AD": ad, "LINEARREG": linearreg,
         "LINEARREG_SLOPE": linearreg_slope, "LINEARREG_INTERCEPT": linearreg_intercept,
         "LINEARREG_ANGLE": linearreg_angle, "TSF": tsf, "MIN": tmin, "MAX": tmax, "SUM": tsum,
         "MIDPOINT": midpoint, "MIDPRICE": midprice, "PLUS_DM": plus_dm, "MINUS_DM": minus_dm, "SAREXT": sarext,
         "ACCBANDS": accbands, "AVGDEV": avgdev, "IMI": imi, "MAVP": mavp, "ADOSC": adosc, "MINMAX": lambda x, n=30: (tmin(x, n), tmax(x, n)),
         "HMA": hma}
# functions TA-Lib has that the shim's own formula table (talib._api) did not list: inputs, parameters, outputs
NEW = {"SAREXT": (["high", "low"], [("startvalue", 0.0), ("offsetonreverse", 0.0), ("accelerationinitlong", 0.02),
                                    ("accelerationlong", 0.02), ("accelerationmaxlong", 0.2),
                                    ("accelerationinitshort", 0.02), ("accelerationshort", 0.02),
                                    ("accelerationmaxshort", 0.2)], ["real"]),
       "ACCBANDS": (["high", "low", "close"], [("timeperiod", 20)], ["upperband", "middleband", "lowerband"]),
       "AVGDEV": (["close"], [("timeperiod", 14)], ["real"]),
       "IMI": (["open", "close"], [("timeperiod", 14)], ["real"]),
       "MAVP": (["close", "periods"], [("minperiod", 2), ("maxperiod", 30), ("matype", 0)], ["real"]),
       "HMA": (["close"], [("timeperiod", 30)], ["real"])}
for _name, _cls in CANDLES.items():
    IMPLS[_name] = _candle(_cls, _name in PENETRATION)


def stick_sandwich(o, h, l_, c):
    """CDLSTICKSANDWICH after TA-Lib's definition: black, white with its low above the first close, black closing
    within Equal (5-bar high-low average x 0.05 before the first bar) of the first close. Not Lean's StickSandwich:
    during warm-up it sums the BodyLong range instead of the Equal range (StickSandwich.cs ComputeNextValue), an
    offset that stays in its rolling total; against TA-Lib's output in Lean's spy_candle_patterns.txt it misses
    one of the two hits, this definition hits both."""
    from talib import _candles as K
    b = K.C(o, h, l_, c)
    c2, eq = K.sh(c, 2), b.at("Equal", 2)
    black, white = c < o, c > o
    cond = (K.sh(black, 2).astype(bool) & K.sh(white, 1).astype(bool) & black & (K.sh(l_, 1) > c2)
            & (c <= c2 + eq) & (c >= c2 - eq))
    out = np.where(cond, 100.0, 0.0)
    out[:7] = 0.0
    return out


IMPLS["CDLSTICKSANDWICH"] = stick_sandwich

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
"""The table of the TA-Lib shim's functions (inputs, parameters with defaults, outputs) and the two call forms:
the function form `talib.RSI(close, timeperiod=14)` (numpy in -> numpy out, a pandas Series in -> Series out, a tuple
for several outputs) and the abstract form `talib.abstract.RSI(dataframe, timeperiod=14, price='close')` (a DataFrame
or dict with open / high / low / close / volume in -> a Series, or a DataFrame named by the outputs).

Leading NaNs: the calculation starts at the first bar where every input is defined and the result is padded back with
NaN, as TA-Lib's Python binding does. A function of the TA-Lib catalogue this shim does not implement raises
`NotImplementedError("talib.<NAME> ...")`, so a run names the gap instead of computing something else."""
from __future__ import annotations

import numbers

import numpy as np

from . import _candles as K
from . import _core as T
from . import _exact as X

P = {"open", "high", "low", "close", "volume"}


def _f(n):
    return n


def _ma_period(n):
    return n


# name: (inputs, [(param, default)], outputs, impl(inputs..., params...) -> array or tuple)
FUNCS = {
    "SMA": (["close"], [("timeperiod", 30)], ["real"], X.sma),
    "EMA": (["close"], [("timeperiod", 30)], ["real"], T.ema),
    "WMA": (["close"], [("timeperiod", 30)], ["real"], T.wma),
    "DEMA": (["close"], [("timeperiod", 30)], ["real"], T.dema),
    "TEMA": (["close"], [("timeperiod", 30)], ["real"], T.tema),
    "TRIMA": (["close"], [("timeperiod", 30)], ["real"], T.trima),
    "KAMA": (["close"], [("timeperiod", 30)], ["real"], T.kama),
    "T3": (["close"], [("timeperiod", 5), ("vfactor", 0.7)], ["real"], T.t3),
    "MA": (["close"], [("timeperiod", 30), ("matype", 0)], ["real"], T.ma),
    "MAMA": (["close"], [("fastlimit", 0.5), ("slowlimit", 0.05)], ["mama", "fama"], T.mama),
    "RSI": (["close"], [("timeperiod", 14)], ["real"], T.rsi),
    "CMO": (["close"], [("timeperiod", 14)], ["real"], T.cmo),
    "MOM": (["close"], [("timeperiod", 10)], ["real"], T.mom),
    "ROC": (["close"], [("timeperiod", 10)], ["real"], T.roc),
    "ROCP": (["close"], [("timeperiod", 10)], ["real"], T.rocp),
    "ROCR": (["close"], [("timeperiod", 10)], ["real"], T.rocr),
    "ROCR100": (["close"], [("timeperiod", 10)], ["real"], lambda x, n: T.rocr(x, n) * 100),
    "TRIX": (["close"], [("timeperiod", 30)], ["real"], T.trix),
    "MACD": (["close"], [("fastperiod", 12), ("slowperiod", 26), ("signalperiod", 9)],
             ["macd", "macdsignal", "macdhist"], T.macd),
    "MACDEXT": (["close"], [("fastperiod", 12), ("fastmatype", 0), ("slowperiod", 26), ("slowmatype", 0),
                            ("signalperiod", 9), ("signalmatype", 0)], ["macd", "macdsignal", "macdhist"],
                lambda x, f, fm, s, sm, g, gm: T.macd_ext(x, f, s, g, lambda a, n: T.ma(a, n, fm),
                                                          lambda a, n: T.ma(a, n, sm), lambda a, n: T.ma(a, n, gm))),
    "MACDFIX": (["close"], [("signalperiod", 9)], ["macd", "macdsignal", "macdhist"], T.macdfix),
    "APO": (["close"], [("fastperiod", 12), ("slowperiod", 26), ("matype", 0)], ["real"], T.apo),
    "PPO": (["close"], [("fastperiod", 12), ("slowperiod", 26), ("matype", 0)], ["real"], T.ppo),
    "STOCH": (["high", "low", "close"], [("fastk_period", 5), ("slowk_period", 3), ("slowk_matype", 0),
                                         ("slowd_period", 3), ("slowd_matype", 0)], ["slowk", "slowd"], T.stoch),
    "STOCHF": (["high", "low", "close"], [("fastk_period", 5), ("fastd_period", 3), ("fastd_matype", 0)],
               ["fastk", "fastd"], T.stochf),
    "STOCHRSI": (["close"], [("timeperiod", 14), ("fastk_period", 5), ("fastd_period", 3), ("fastd_matype", 0)],
                 ["fastk", "fastd"], T.stochrsi),
    "WILLR": (["high", "low", "close"], [("timeperiod", 14)], ["real"], T.willr),
    "ULTOSC": (["high", "low", "close"], [("timeperiod1", 7), ("timeperiod2", 14), ("timeperiod3", 28)], ["real"],
               X.ultosc),
    "CCI": (["high", "low", "close"], [("timeperiod", 14)], ["real"], X.cci),
    "MFI": (["high", "low", "close", "volume"], [("timeperiod", 14)], ["real"], X.mfi),
    "BOP": (["open", "high", "low", "close"], [], ["real"], T.bop),
    "AROON": (["high", "low"], [("timeperiod", 14)], ["aroondown", "aroonup"], T.aroon),
    "AROONOSC": (["high", "low"], [("timeperiod", 14)], ["real"], T.aroonosc),
    "TRANGE": (["high", "low", "close"], [], ["real"], T.trange),
    "ATR": (["high", "low", "close"], [("timeperiod", 14)], ["real"], T.atr),
    "NATR": (["high", "low", "close"], [("timeperiod", 14)], ["real"], T.natr),
    "STDDEV": (["close"], [("timeperiod", 5), ("nbdev", 1.0)], ["real"], lambda x, n, nb: X.stddev(x, n, nb)),
    "VAR": (["close"], [("timeperiod", 5), ("nbdev", 1.0)], ["real"], lambda x, n, nb: X.var(x, n)),
    "BBANDS": (["close"], [("timeperiod", 5), ("nbdevup", 2.0), ("nbdevdn", 2.0), ("matype", 0)],
               ["upperband", "middleband", "lowerband"],
               lambda x, n, up, dn, mt=0: X.bbands(x, n, up, dn) if int(mt) == 0 else
               X.bbands(x, n, up, dn, FUNCS["MA"][3](x, n, mt))),
    "PLUS_DM": (["high", "low"], [("timeperiod", 14)], ["real"], T.plus_dm),
    "MINUS_DM": (["high", "low"], [("timeperiod", 14)], ["real"], T.minus_dm),
    "PLUS_DI": (["high", "low", "close"], [("timeperiod", 14)], ["real"], T.plus_di),
    "MINUS_DI": (["high", "low", "close"], [("timeperiod", 14)], ["real"], T.minus_di),
    "DX": (["high", "low", "close"], [("timeperiod", 14)], ["real"], T.dx),
    "ADX": (["high", "low", "close"], [("timeperiod", 14)], ["real"], T.adx),
    "ADXR": (["high", "low", "close"], [("timeperiod", 14)], ["real"], T.adxr),
    "SAR": (["high", "low"], [("acceleration", 0.02), ("maximum", 0.2)], ["real"], T.sar),
    "SAREXT": (["high", "low"], [("startvalue", 0.0), ("offsetonreverse", 0.0), ("accelerationinitlong", 0.02),
                                ("accelerationlong", 0.02), ("accelerationmaxlong", 0.2), ("accelerationinitshort", 0.02),
                                ("accelerationshort", 0.02), ("accelerationmaxshort", 0.2)], ["real"], T.sarext),
    "OBV": (["close", "volume"], [], ["real"], T.obv),
    "AD": (["high", "low", "close", "volume"], [], ["real"], T.ad),
    "ADOSC": (["high", "low", "close", "volume"], [("fastperiod", 3), ("slowperiod", 10)], ["real"], T.adosc),
    "LINEARREG": (["close"], [("timeperiod", 14)], ["real"], T.linearreg),
    "LINEARREG_SLOPE": (["close"], [("timeperiod", 14)], ["real"], T.linearreg_slope),
    "LINEARREG_INTERCEPT": (["close"], [("timeperiod", 14)], ["real"], T.linearreg_intercept),
    "LINEARREG_ANGLE": (["close"], [("timeperiod", 14)], ["real"], T.linearreg_angle),
    "TSF": (["close"], [("timeperiod", 14)], ["real"], T.tsf),
    "MIN": (["close"], [("timeperiod", 30)], ["real"], X.tmin),
    "MAX": (["close"], [("timeperiod", 30)], ["real"], X.tmax),
    "SUM": (["close"], [("timeperiod", 30)], ["real"], X.tsum),
    "MINMAX": (["close"], [("timeperiod", 30)], ["min", "max"], X.minmax),
    "MININDEX": (["close"], [("timeperiod", 30)], ["integer"], X.minindex),
    "MAXINDEX": (["close"], [("timeperiod", 30)], ["integer"], X.maxindex),
    "MINMAXINDEX": (["close"], [("timeperiod", 30)], ["minidx", "maxidx"], X.minmaxindex),
    "MIDPOINT": (["close"], [("timeperiod", 14)], ["real"], X.midpoint),
    "MIDPRICE": (["high", "low"], [("timeperiod", 14)], ["real"], X.midprice),
    "CORREL": (["high", "low"], [("timeperiod", 30)], ["real"], X.correl),
    "BETA": (["high", "low"], [("timeperiod", 5)], ["real"], T.beta),
    "TYPPRICE": (["high", "low", "close"], [], ["real"], lambda h, l_, c: (h + l_ + c) / 3),
    "AVGPRICE": (["open", "high", "low", "close"], [], ["real"], lambda o, h, l_, c: (h + l_ + c + o) / 4),
    "MEDPRICE": (["high", "low"], [], ["real"], lambda h, l_: (h + l_) / 2),
    "WCLPRICE": (["high", "low", "close"], [], ["real"], lambda h, l_, c: (h + l_ + 2 * c) / 4),
    "HT_SINE": (["close"], [], ["sine", "leadsine"], T.ht_sine),
    "HT_TRENDLINE": (["close"], [], ["real"], T.ht_trendline),
    "HT_DCPERIOD": (["close"], [], ["real"], T.ht_dcperiod),
    "HT_DCPHASE": (["close"], [], ["real"], T.ht_dcphase),
    "HT_PHASOR": (["close"], [], ["inphase", "quadrature"], T.ht_phasor),
    "HT_TRENDMODE": (["close"], [], ["integer"], T.ht_trendmode),
}
# math transforms and operators
for _n, _fn in {"SQRT": np.sqrt, "LN": np.log, "LOG10": np.log10, "EXP": np.exp, "CEIL": np.ceil, "FLOOR": np.floor,
                "SIN": np.sin, "COS": np.cos, "TAN": np.tan, "ASIN": np.arcsin, "ACOS": np.arccos, "ATAN": np.arctan,
                "SINH": np.sinh, "COSH": np.cosh, "TANH": np.tanh}.items():
    FUNCS[_n] = (["close"], [], ["real"], (lambda g: lambda x: g(x))(_fn))
for _n, _fn in {"ADD": np.add, "SUB": np.subtract, "MULT": np.multiply, "DIV": np.divide}.items():
    FUNCS[_n] = (["high", "low"], [], ["real"], (lambda g: lambda a, b: g(a, b))(_fn))
for _n, _fn in K.PATTERNS.items():
    pen = K.WITH_PENETRATION.get(_n)
    FUNCS[_n] = (["open", "high", "low", "close"], [("penetration", pen)] if pen is not None else [], ["integer"], _fn)

# the rest of TA-Lib's catalogue: names a bot may call that the shim does not compute yet
MISSING = ["CDL2CROWS", "CDL3STARSINSOUTH", "CDLABANDONEDBABY", "CDLADVANCEBLOCK", "CDLBELTHOLD", "CDLBREAKAWAY",
           "CDLCLOSINGMARUBOZU", "CDLCONCEALBABYSWALL", "CDLCOUNTERATTACK", "CDLDOJISTAR", "CDLGAPSIDESIDEWHITE",
           "CDLHIGHWAVE", "CDLHIKKAKE", "CDLHIKKAKEMOD", "CDLHOMINGPIGEON", "CDLIDENTICAL3CROWS", "CDLINNECK",
           "CDLKICKING", "CDLKICKINGBYLENGTH", "CDLLADDERBOTTOM", "CDLLONGLEGGEDDOJI", "CDLLONGLINE", "CDLMARUBOZU",
           "CDLMATCHINGLOW", "CDLMATHOLD", "CDLONNECK", "CDLRICKSHAWMAN", "CDLRISEFALL3METHODS", "CDLSEPARATINGLINES",
           "CDLSHORTLINE", "CDLSTALLEDPATTERN", "CDLSTICKSANDWICH", "CDLTAKURI", "CDLTASUKIGAP", "CDLTHRUSTING",
           "CDLTRISTAR", "CDLUNIQUE3RIVER", "CDLUPSIDEGAP2CROWS", "CDLXSIDEGAP3METHODS", "MAVP", "ACCBANDS", "IMI",
           "AVGDEV", "SAREXT"]

# Lean first: where Lean's indicators compute a function (talib._lean), they replace the shim's own formula above;
# the own formulas stay for what Lean lacks (CORREL, BETA, the HT_* cycle functions, price transforms, math)
from . import _lean as LN  # noqa: E402

OWN = {}  # the replaced own formulas, kept for comparisons

# These stay with the shim's TA-Lib-exact formulas (measured against TA-Lib 0.6.7): Lean's StandardDeviation /
# Variance sum in decimal (up to 3e-6 of the mean apart from TA-Lib's double sums, and none of TA-Lib's rounding
# noise on a flat stretch, which decides whether a close touches a band there); Lean's CCI, MFI, UltimateOscillator
# and RateOfChangeRatio lack TA-Lib's zero rules (flat stretch: CCI -66.67 instead of 0, ROCR 0 instead of 1; tiny
# prices: MFI not 0 under a money flow of 1); Lean's HikkakeModified marks other bars on plain data. The candle
# patterns of talib._candles stay too: Lean's patterns know no +-80 grade (engulfing, harami) and decide equal edges
# otherwise (an unchanged bar, a shadow exactly twice the body) - on EURUSD/BTCUSD 1h 1 to 185 bars per pattern.
# Lean's ParabolicStopAndReverse turns on other bars than TA-Lib (EURUSD 5m: 80 of 149220 bars; SAR, SAREXT).
# The averages, oscillators, directional movement and regression functions below stay with the shim's formulas too:
# they compute in TA-Lib's double arithmetic (talib._exact: running sums, its order of operations, its 1e-14 zero
# rule) and agree with TA-Lib 0.6.7 to the last bit on random walks, coarse prices and a 60-bar flat stretch, where
# Lean's decimal results differ in the last bits on 5 to 60 % of the bars (STOCHRSI on the flat stretch by 100).
# Such a bit decides a cross: one strategy's RSI -> stochastic -> SMA -> MOM chain changed the sign of MOM on 136 of
# 120000 bars, and its trade list from the 268th trade on. Lean stays where it gives TA-Lib's bits: MAX, MIN,
# MINMAX, MOM, OBV, ROCP, TRANGE, BOP and its candle patterns that agree.
TALIB_ARITHMETIC = {"AD", "ADOSC", "ADX", "ADXR", "APO", "AROON", "AROONOSC", "ATR", "CMO", "DEMA", "DX", "EMA", "KAMA",
                    "LINEARREG", "LINEARREG_ANGLE", "LINEARREG_INTERCEPT", "LINEARREG_SLOPE", "MA", "MACD", "MACDEXT",
                    "MACDFIX", "MIDPOINT", "MIDPRICE", "MINUS_DI", "MINUS_DM", "NATR", "PLUS_DI", "PLUS_DM", "PPO",
                    "ROC", "RSI", "SMA", "STOCH", "STOCHF", "STOCHRSI", "SUM", "T3", "TEMA", "TRIMA", "TRIX", "TSF",
                    "WILLR", "WMA"}
EXACT_FIRST = ({"STDDEV", "VAR", "BBANDS", "CCI", "MFI", "ULTOSC", "ROCR", "ROCR100", "SAR", "SAREXT"}
               | set(K.PATTERNS) | TALIB_ARITHMETIC)
for _n, _fn in LN.IMPLS.items():
    if _n in EXACT_FIRST:
        continue
    if _n in FUNCS:
        OWN[_n] = FUNCS[_n][3]
        FUNCS[_n] = FUNCS[_n][:3] + (_fn,)
    elif _n in LN.NEW:
        FUNCS[_n] = LN.NEW[_n] + (_fn,)
    elif _n.startswith("CDL"):
        _pen = LN.PENETRATION.get(_n)
        FUNCS[_n] = (["open", "high", "low", "close"], [("penetration", _pen)] if _pen is not None else [],
                     ["integer"], _fn)
MISSING = [m for m in MISSING if m not in FUNCS]

GROUPS = {
    "Overlap Studies": ["ACCBANDS", "BBANDS", "DEMA", "EMA", "HMA", "HT_TRENDLINE", "KAMA", "MA", "MAMA", "MAVP",
                        "MIDPOINT", "MIDPRICE", "SAR", "SAREXT", "SMA", "T3", "TEMA", "TRIMA", "WMA"],
    "Momentum Indicators": ["ADX", "ADXR", "APO", "AROON", "AROONOSC", "BOP", "CCI", "CMO", "DX", "IMI", "MACD",
                            "MACDEXT", "MACDFIX", "MFI", "MINUS_DI", "MINUS_DM", "MOM", "PLUS_DI", "PLUS_DM", "PPO", "ROC",
                            "ROCP", "ROCR", "ROCR100", "RSI", "STOCH", "STOCHF", "STOCHRSI", "TRIX", "ULTOSC", "WILLR"],
    "Volume Indicators": ["AD", "ADOSC", "OBV"],
    "Volatility Indicators": ["ATR", "NATR", "TRANGE"],
    "Price Transform": ["AVGPRICE", "MEDPRICE", "TYPPRICE", "WCLPRICE"],
    "Cycle Indicators": ["HT_DCPERIOD", "HT_DCPHASE", "HT_PHASOR", "HT_SINE", "HT_TRENDMODE"],
    "Pattern Recognition": sorted([n for n in FUNCS if n.startswith("CDL")] + [m for m in MISSING if m.startswith("CDL")]),
    "Statistic Functions": ["AVGDEV", "BETA", "CORREL", "LINEARREG", "LINEARREG_ANGLE", "LINEARREG_INTERCEPT",
                            "LINEARREG_SLOPE", "STDDEV", "TSF", "VAR"],
    "Math Transform": ["ACOS", "ASIN", "ATAN", "CEIL", "COS", "COSH", "EXP", "FLOOR", "LN", "LOG10", "SIN", "SINH",
                       "SQRT", "TAN", "TANH"],
    "Math Operators": ["ADD", "DIV", "MAX", "MAXINDEX", "MIN", "MININDEX", "MINMAX", "MULT", "SUB", "SUM"],
}


def caller_error(exc: BaseException) -> BaseException:
    """mark an exception as the caller's mistake (wrong input), not a gap of the shim; TA-Lib refuses the same
    input with the same exception type"""
    exc.ql_caller_error = True
    return exc


def _as_array(a, arg="real"):
    import pandas as pd
    if isinstance(a, pd.Series):
        return a.to_numpy(dtype=float, na_value=np.nan), a.index
    if a is None or np.isscalar(a) or np.ndim(a) != 1:
        raise caller_error(TypeError(f"Argument '{arg}' has incorrect type (expected numpy.ndarray, got "
                                     f"{type(a).__name__})"))
    arr = np.asarray(a, dtype=float)
    return arr, None


def decimal_safe(arrays) -> bool:
    """Lean's indicators compute in .NET decimal (28 places after the point, at most about 7.9e28): inputs below
    1e-6 (e.g. prices of coins quoted in BTC, near-zero oscillator values) lose digits there, inputs above 1e10
    (large volumes) overflow in sums of squares; such data takes the shim's own double formulas (measured:
    maximum / minimum over values around 1e-15 came back exact in 26 of 4991 windows, around 1 in all)."""
    for a in arrays:
        v = np.abs(a[np.isfinite(a) & (a != 0)])
        if v.size and (float(v.min()) < 1e-6 or float(v.max()) > 1e10):
            return False
    return True


INDEX_OUTPUTS = {"MININDEX", "MAXINDEX", "MINMAXINDEX"}


def compute(name, arrays, params):
    """arrays: list of float64 arrays (one per input); params: list of values -> list of output arrays"""
    inputs, pdefs, outputs, impl = FUNCS[name]
    params = _param_values(pdefs, params) + list(params[len(pdefs):])
    L = len(arrays[0])
    ok = np.ones(L, dtype=bool)
    for a in arrays:
        ok &= ~np.isnan(a)
    first = int(np.argmax(ok)) if ok.any() else L
    # a gap inside the data: Lean's indicators carry a NaN on to the end of the series, TA-Lib's loops keep a NaN
    # in the bars whose window or chain it reaches; the shim's own formulas (talib._core) do the latter. The same
    # formulas take data that decimal cannot hold (decimal_safe).
    if first < L and name in OWN and (not ok[first:].all() or not decimal_safe(arrays)):
        impl = OWN[name]
    res = impl(*[a[first:] for a in arrays], *params) if first < L else None
    res = res if isinstance(res, tuple) else (res,)
    if name in INDEX_OUTPUTS and res[0] is not None:
        res = tuple(r + first for r in res)  # TA-Lib's binding counts indices from the start of the series
    outs = []
    for k in range(len(outputs)):
        o = np.full(L, np.nan)
        if res[0] is not None:
            o[first:] = res[k]
        if outputs[k] == "integer" or name in INDEX_OUTPUTS:
            o = np.nan_to_num(o).astype(np.int32)  # TA-Lib's binding returns int32
        outs.append(o)
    return outs


def _bind(name, args, kwargs, n_inputs):
    _, pdefs, _, _ = FUNCS[name]
    vals = [d for _, d in pdefs]
    names = [p for p, _ in pdefs]
    for i, v in enumerate(args[:len(vals)]):
        vals[i] = v
    for k, v in kwargs.items():
        if k in names:
            vals[names.index(k)] = v
    return _param_values(pdefs, vals)


def _param_values(pdefs, vals):
    # integer parameters become integers (a float is cut, as TA-Lib's binding does), the rest stay as given; a value
    # that is no real number stops the call with the binding's TypeError (timeperiod=None: "an integer is required",
    # nbdevup=None: "must be real number, not NoneType")
    out = []
    for v, (_, d) in zip(vals, pdefs):
        if isinstance(d, (int, float)) and not isinstance(d, bool) and not isinstance(v, numbers.Real):
            if isinstance(d, int):
                raise TypeError("an integer is required")
            raise TypeError(f"must be real number, not {type(v).__name__}")
        out.append(int(v) if isinstance(d, int) and not isinstance(d, bool) else v)
    return out


def function_form(name):
    if name in MISSING:
        def missing(*a, **k):
            raise NotImplementedError(f"talib.{name} is not implemented by the QuantroLean TA-Lib shim")
        missing.__name__ = name
        return missing
    inputs, pdefs, outputs, _ = FUNCS[name]
    known = {p for p, _ in pdefs}

    def f(*args, **kwargs):
        arrays, index = [], None
        for a, p in zip(args[:len(inputs)], inputs):
            arr, idx = _as_array(a, p if len(inputs) > 1 else "real")
            arrays.append(arr)
            index = index if index is not None else idx
        if len(arrays) < len(inputs):
            if len(inputs) == 1 and inputs[0] not in kwargs and "real" in kwargs:   # the library's own name of a single input
                kwargs[inputs[0]] = kwargs.pop("real")
            for p in inputs[len(arrays):]:
                if p in kwargs:
                    arr, idx = _as_array(kwargs.pop(p), p)
                    arrays.append(arr)
                    index = index if index is not None else idx
        if len(arrays) != len(inputs):
            raise caller_error(TypeError(f"talib.{name} needs {len(inputs)} input arrays ({', '.join(inputs)})"))
        line = None
        for k in [k for k in kwargs if k not in known]:
            from quantrolean_shims import slips     # [AUTHOR-SLIPS] which=1: this line of BBANDS, MACD ...
            if k in ("which", "index", "output") and (kwargs[k] in range(len(outputs)) or kwargs[k] in outputs) \
                    and len(outputs) > 1 and slips.on():
                slips.note(f"talib.{name}({k}=)")
                line = kwargs.pop(k)
                line = outputs.index(line) if line in outputs else line
            else:
                raise caller_error(TypeError(f"{name}() got an unexpected keyword argument '{k}'"))
        if len(args) > len(inputs) + len(pdefs):
            raise caller_error(TypeError(f"{name}() takes at most {len(inputs) + len(pdefs)} positional arguments ({len(args)} given)"))
        params = _bind(name, list(args[len(inputs):]), kwargs, len(inputs))
        outs = compute(name, arrays, params)
        if line is not None:
            outs = [outs[line]]
        if index is not None:
            import pandas as pd
            outs = [pd.Series(o, index=index) for o in outs]
        return outs[0] if len(outs) == 1 else tuple(outs)
    f.__name__ = name
    return f

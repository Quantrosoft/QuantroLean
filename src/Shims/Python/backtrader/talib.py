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
"""bt.talib: every TA-Lib function as an indicator, computed by QuantroLean's TA-Lib shim.

`bt.talib.RSI(self.data.close, timeperiod=14)`, `bt.talib.ATR(self.data.high, self.data.low, self.data.close)`.
The lines are the function's outputs (real, macd/macdsignal/macdhist, upperband/middleband/lowerband, integer
...), the parameters its parameters. A feed given where several price inputs are needed supplies them by name
(high, low, close ...). The minimum period is TA-Lib's lookback plus one."""
from __future__ import annotations

import numpy as np

from ._core import _aligned
from .indicator import Indicator
from .lineiterator import as_data, clock_of

try:
    from talib import _api as _ta
except ImportError:  # pragma: no cover - the TA-Lib shim ships next to this package
    _ta = None

_LOOKBACK_CACHE = {}


def _probe_series(n=1200):
    rng = np.random.default_rng(7)
    close = 100.0 + np.cumsum(rng.normal(0, 1, n))
    high = close + rng.uniform(0.1, 1.0, n)
    low = close - rng.uniform(0.1, 1.0, n)
    opn = close + rng.uniform(-0.5, 0.5, n)
    vol = rng.uniform(100, 1000, n)
    return {"open": opn, "high": high, "low": low, "close": close, "volume": vol, "real": close,
            "real0": close, "real1": high, "periods": np.full(n, 10.0)}


def _lookback(name, params):
    key = (name, tuple(params))
    if key not in _LOOKBACK_CACHE:
        inputs = _ta.FUNCS[name][0]
        probe = _probe_series()
        arrays = [probe.get(i, probe["close"]) for i in inputs]
        try:
            outs = _ta.compute(name, arrays, params)
            first = min((int(np.argmax(np.isfinite(o))) if np.isfinite(o).any() else len(o)) for o in outs)
        except Exception:  # noqa: BLE001 - an unusual parameter set: no lookback
            first = 0
        _LOOKBACK_CACHE[key] = first
    return _LOOKBACK_CACHE[key]


class _TALibIndicator(Indicator):
    _ql_name = None

    def _ql_pre_init(self, args, kwargs):
        args, kwargs = super()._ql_pre_init(args, kwargs)
        inputs = _ta.FUNCS[self._ql_name][0]
        if self.datas and len(self.datas) < len(inputs):
            feed = self.datas[0]
            names = getattr(feed.lines, "_names", [])
            if all(i in names for i in inputs):
                self.datas = [as_data(getattr(feed.lines, i)) for i in inputs]
        return args, kwargs

    def __init__(self, *args, **kwargs):
        given = self.p._getkwargs()                           # values in the order TA-Lib takes them
        params = [given.get(k, d) for k, d in _ta.FUNCS[self._ql_name][1]]
        self._ql_params = params
        mp = _lookback(self._ql_name, params) + 1
        base = max([d._minperiod for d in self.datas] + [1])
        for ln in self.lines:
            ln._minperiod = max(ln._minperiod, base + mp - 1)
        self._ql_mp = max(ln._minperiod for ln in self.lines)

    def _ql_vec(self):
        clock = self.lines[0].clock
        arrays = [np.asarray(_aligned(d.lines[0], clock), dtype=float) for d in self.datas]
        outs = _ta.compute(self._ql_name, arrays, self._ql_params)
        for ln, out in zip(self.lines, outs):
            ln.arr[:] = np.asarray(out, dtype=float)
        if self._ql_name.startswith("CDL"):
            # the plot line of a candle pattern: the grade / 100 at 2 % above the bar's high, 0 without a pattern
            high = arrays[_ta.FUNCS[self._ql_name][0].index("high")]
            self.lines._candleplot.arr[:] = np.asarray(outs[0], dtype=float) / 100.0 * high * 1.02


def _make(name):
    inputs, pdefs, outputs, _ = _ta.FUNCS[name]
    params = tuple((k, v) for k, v in dict(pdefs).items())
    lines = tuple(outputs) + (("_candleplot",) if name.startswith("CDL") else ())
    cls = type(name, (_TALibIndicator,), {"__module__": __name__, "_ql_name": name, "_mindatas": len(inputs),
                                         "lines": lines, "params": params})
    return cls


__all__ = []
if _ta is not None:
    for _n in list(_ta.FUNCS):
        globals()[_n] = _make(_n)
        __all__.append(_n)

MA_Type = type("MA_Type", (), {"SMA": 0, "EMA": 1, "WMA": 2, "DEMA": 3, "TEMA": 4, "TRIMA": 5, "KAMA": 6, "MAMA": 7,
                               "T3": 8})
_ = clock_of

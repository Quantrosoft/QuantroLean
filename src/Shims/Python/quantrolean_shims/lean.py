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
"""The bridge to Lean's indicators (QuantConnect.Indicators) for the Python shims.

Inside Lean's Python runtime the .NET side is already there; standalone, pythonnet starts .NET from the runtime
config of the LeanSeries build (src/Shims/Python/LeanSeries/bin/<Configuration>) or from QUANTROLEAN_LEANSERIES.

    from quantrolean_shims import lean
    I = lean.indicators()                      # the QuantConnect.Indicators namespace
    rsi = lean.run_values(I.RelativeStrengthIndex(14, I.MovingAverageType.Wilders), close)
    up, mid, low = lean.run_values(I.BollingerBands(20, 2.0), close, outputs=("UpperBand", "MiddleBand", "LowerBand"))
    atr = lean.run_bars(I.AverageTrueRange(14), open_, high, low, close, volume)

Each run returns float arrays of the input's length with NaN where Lean's indicator (or the named sub-indicator) is
not ready yet; ready=False returns the raw values with a readiness array instead."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np

_state = {"I": None, "series": None}


def _bin_folder() -> Path:
    env = os.environ.get("QUANTROLEAN_LEANSERIES")
    if env:
        return Path(env)
    here = Path(__file__).resolve().parent.parent / "LeanSeries" / "bin"
    for cfg in ("Release", "Debug"):
        if (here / cfg / "QuantroLean.LeanSeries.dll").exists():
            return here / cfg
    raise RuntimeError("LeanSeries is not built: dotnet build src/Shims/Python/LeanSeries -c Release")


def _load():
    if _state["series"] is not None:
        return
    folder = _bin_folder()
    if "clr" not in sys.modules:  # standalone: start .NET 10 (inside Lean the runtime is already loaded)
        try:
            from pythonnet import get_runtime_info, load
            if get_runtime_info() is None:
                load("coreclr", runtime_config=str(folder / "QuantroLean.LeanSeries.runtimeconfig.json"))
        except ImportError:
            pass
    import clr
    clr.AddReference(str(folder / "QuantroLean.LeanSeries.dll"))
    clr.AddReference(str(folder / "QuantConnect.Common.dll"))
    clr.AddReference(str(folder / "QuantConnect.Indicators.dll"))
    import QuantConnect.Indicators as I  # noqa: N812
    from QuantroLean.Shims.Python import LeanSeries
    _state["I"] = I
    _state["series"] = LeanSeries


def dec(x):
    """a Python number as System.Decimal (Lean's indicator parameters are decimals)"""
    _load()
    from System import Decimal
    return Decimal.Parse(repr(float(x)), __import__("System").Globalization.CultureInfo.InvariantCulture)


def indicators():
    """the QuantConnect.Indicators namespace (classes and MovingAverageType)"""
    _load()
    return _state["I"]


def _f64(x, n=None) -> np.ndarray:
    a = np.ascontiguousarray(np.asarray(x, dtype=np.float64))
    if n is not None and len(a) != n:
        raise ValueError("all inputs must have the same length")
    return a


def _times(times, n, period_s) -> np.ndarray:
    if times is None:
        return np.ascontiguousarray(np.arange(n, dtype=np.int64) * max(1, int(period_s)) + 946684800)
    t = np.asarray(times)
    if np.issubdtype(t.dtype, np.datetime64):
        t = t.astype("datetime64[s]").astype(np.int64)
    return np.ascontiguousarray(t.astype(np.int64))


def _run(indicator, kind, cols, outputs, times, period_s, ready):
    _load()
    from System import Array, String
    n = len(cols[3])
    t = _times(times, n, period_s)
    outs = list(outputs) if outputs else [""]
    res = np.empty(2 * len(outs) * n, dtype=np.float64)
    ptr = [0 if c is None else c.ctypes.data for c in cols]
    net_outs = Array[String](outs)
    _state["series"].Run(indicator, kind, int(period_s), n, t.ctypes.data, ptr[0], ptr[1], ptr[2], ptr[3], ptr[4],
                         net_outs, res.ctypes.data)
    k = len(outs)
    vals = res[:k * n].reshape(k, n)
    rdy = res[k * n:].reshape(k, n) > 0.5
    if ready:
        return [(vals[j].copy(), rdy[j].copy()) for j in range(k)] if outputs else (vals[0].copy(), rdy[0].copy())
    out = [np.where(rdy[j], vals[j], np.nan) for j in range(k)]
    return out if outputs else out[0]


def run_values(indicator, values, outputs=None, times=None, period_s=60, ready=False):
    """feed one value per step"""
    v = _f64(values)
    return _run(indicator, 0, [None, None, None, v, None], outputs, times, period_s, ready)


def run_bars(indicator, open_, high, low, close, volume=None, outputs=None, times=None, period_s=60, ready=False):
    """feed one TradeBar per step"""
    c = _f64(close)
    n = len(c)
    cols = [_f64(open_, n), _f64(high, n), _f64(low, n), c, None if volume is None else _f64(volume, n)]
    return _run(indicator, 1, cols, outputs, times, period_s, ready)

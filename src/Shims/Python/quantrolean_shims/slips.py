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
"""[AUTHOR-SLIPS] names a strategy file reads that its library does not have, where only one thing can be meant.

Generated and hand-written files that never ran in the original stop at names such as self.data.Volume.rolling(20) (the
array of backtesting.py has no pandas methods), self.position.entry_price, talib.VORTEX or
`from backtesting.lib import crossunder`. A worker that calls use(<the author's file and folders>) gets the meant value for
the names listed here, and used() says which ones. Without that call, and for everybody else who reads the name (numpy,
pandas, a library), the name is missing as in the original.

A file that runs in the original keeps its way: hasattr(x, "rolling") and getattr(x, "rolling", None) still say no, only a
plain x.rolling (or an import) in the author's own code is answered - there the original raises.

Not guessed: a name with more than one common meaning (historical volatility: of a day or of a year?), an attribute the
author forgot to set, a data column the author had (funding rates, liquidations)."""
from __future__ import annotations

import dis
import os
import re
import sys

_files: tuple = ()
_used: dict = {}
_ops: dict = {}
_ours: dict = {}
_frame = None
READ = ("LOAD_ATTR", "LOAD_METHOD", "IMPORT_FROM")


class _Kept:
    def __iter__(self):
        return iter((sys.getrefcount(self), 0))


_UNKEPT, _ = _Kept()        # the references of an object that is unpacked where it is made


def use(*paths) -> None:
    """the author's file and the folders of his modules; no path: off"""
    global _files
    _files = tuple(os.path.normcase(os.path.abspath(p)) for p in paths if p)
    _ours.clear()
    _used.clear()


def on() -> bool:
    return bool(_files)


def used() -> dict:
    """the names answered so far and how often"""
    return dict(sorted(_used.items()))


def note(what: str) -> None:
    _used[what] = _used.get(what, 0) + 1


def asked(what: str, ops: tuple = READ, depth: int = 2) -> bool:
    """does the author's own code do this here (read an attribute, unless `ops` names other instructions)? depth: whose
    code, 2 = the caller of the function that asks"""
    if not _files:
        return False
    frame = sys._getframe(depth)
    code = frame.f_code
    ours = _ours.get(code.co_filename)
    if ours is None:
        name = os.path.normcase(os.path.abspath(code.co_filename))
        ours = _ours[code.co_filename] = any(name == p or name.startswith(p + os.sep) for p in _files)
    if not ours:
        return False
    op = _ops.get((code, frame.f_lasti))
    if op is None:
        op = _ops[code, frame.f_lasti] = dis.opname[code.co_code[frame.f_lasti]]
    if op not in ops:
        return False
    note(what)
    return True


# --- functions talib and pandas_ta do not have ---------------------------------------------------------------------------

def _series(x):
    import numpy as np
    import pandas as pd
    if isinstance(x, pd.Series):
        return x.astype(float)
    index = getattr(x, "_opts", {}).get("index")
    x = np.asarray(x, dtype=float)
    return pd.Series(x, index=index[:len(x)] if index is not None and len(index) >= len(x) else None)


def _first(x, named: dict):
    """the series, also when the call names it (volume=..., close=...)"""
    return _series(x if x is not None else next(v for v in named.values() if hasattr(v, "__len__")))


def _rank(x, length):
    """the share of the `length` values before that are not above this one, 0 to 100 (Pine's ta.percentrank)"""
    length = int(length)
    return (x.rolling(length + 1).rank(method="max") - 1) / length * 100


def percentile(x=None, length=100, percentile=None, q=None, name=None, **named):
    """the rolling percentile; without a level the place of the value among the last ones, 0 to 100"""
    x, level = _first(x, named), percentile if percentile is not None else q
    if level is None:
        return _rank(x, length)
    return x.rolling(int(length)).quantile(level if level <= 1 else level / 100)


def percentrank(x=None, length=100, name=None, **named):
    return _rank(_first(x, named), length)


def highest(x=None, length=14, name=None, **named):
    return _first(x, named).rolling(int(length)).max()


def lowest(x=None, length=14, name=None, **named):
    return _first(x, named).rolling(int(length)).min()


def heikin_ashi(open_=None, high=None, low=None, close=None, **named):
    import pandas_ta
    return pandas_ta.ha(_series(named.get("open", open_)), _series(high), _series(low), _series(close))


def force_index(close, volume, length=13, **named):
    import pandas_ta
    return pandas_ta.efi(_series(close), _series(volume), length=int(named.get("timeperiod", length)))


def choppiness(high, low, close, length=14, **named):
    import pandas_ta
    return pandas_ta.chop(_series(high), _series(low), _series(close), length=int(length))


def vi(high, low, close, length=14, **named):
    import pandas_ta
    return pandas_ta.vortex(_series(high), _series(low), _series(close), length=int(length))


PANDAS_TA = {"percentile": percentile, "pctile": percentile, "percentrank": percentrank, "percentile_rank": percentrank, "highest": highest,
             "lowest": lowest, "heikin_ashi": heikin_ashi, "force_index": force_index, "fi": force_index, "choppiness": choppiness,
             "ci": choppiness, "vi": vi}


def VORTEX(high, low, close, timeperiod=14, which=None):
    d = vi(high, low, close, timeperiod)
    both = d.iloc[:, 0].to_numpy(), d.iloc[:, 1].to_numpy()
    return both if which is None else both[which]


def CMF(high, low, close, volume, timeperiod=20):
    import pandas_ta
    return pandas_ta.cmf(_series(high), _series(low), _series(close), _series(volume), length=int(timeperiod)).to_numpy()


def MEDIAN(real, timeperiod=30):
    return _series(real).rolling(int(timeperiod)).median().to_numpy()


def FORCEINDEX(close, volume, timeperiod=13):
    return force_index(close, volume, timeperiod).to_numpy()


def RMA(real, timeperiod=14):
    import pandas_ta
    return pandas_ta.rma(_series(real), length=int(timeperiod)).to_numpy()


TALIB = {"VORTEX": VORTEX, "CMF": CMF, "MEDIAN": MEDIAN, "FORCEINDEX": FORCEINDEX, "FORCE": FORCEINDEX, "RMA": RMA}


# --- column names of a pandas_ta result ----------------------------------------------------------------------------------

_VORTEX = re.compile(r"(?:VORTICS|VORTIC|VORTEX|VORT|VTX|VI)(.*)")
_LINE = {**dict.fromkeys(("", "P", "+", "PLUS", "PT", "L", "U", "UP", "POS"), "VTXP"),
         **dict.fromkeys(("M", "-", "MINUS", "MN", "S", "D", "DN", "DOWN", "N", "NEG"), "VTXM")}


def _letters(name: str) -> str:
    """BBU_20_2.0 -> BBU, VTX_14+ -> VTX+: a column's name without the settings behind it"""
    return re.sub(r"[_ ]*-?[0-9][0-9.]*|_", "", name).upper()


def column(columns, name):
    """the column of a result that the author means: the same name with the settings written differently or left out, in other
    letters, or the vortex lines under one of their usual names; None when that is not exactly one"""
    if not isinstance(name, str):
        return None
    want = _letters(name)
    have = [c for c in columns if isinstance(c, str) and _letters(c) == want]
    if len(have) > 1:
        have = [c for c in have if _letters_exact(c) == _letters_exact(name)]
    if not have:
        m = _VORTEX.fullmatch(want)
        line = _LINE.get(m[1]) if m else None
        have = [c for c in columns if line and isinstance(c, str) and _letters(c) == line]
    return have[0] if len(have) == 1 else None


def _letters_exact(name: str) -> str:
    return re.sub(r"[_ ]*-?[0-9][0-9.]*|_", "", name)


def named_frame():
    """a DataFrame that finds a column under the name the author means; what is made from it is a plain DataFrame"""
    global _frame
    if _frame is None:
        import pandas as pd

        class DataFrame(pd.DataFrame):
            @property
            def _constructor(self):
                return pd.DataFrame

            def __iter__(self):
                # plus, minus = pandas_ta.vortex(...): the names of the columns of a frame nobody keeps; the author means the columns
                if sys.getrefcount(self) <= _UNKEPT and asked("the columns of a result", ("UNPACK_SEQUENCE",)):
                    return iter([super(DataFrame, self).__getitem__(c) for c in self.columns])
                return super().__iter__()

            def __getitem__(self, key):
                try:
                    return super().__getitem__(key)
                except KeyError:
                    names = [k if k in self.columns else column(self.columns, k) for k in (key if isinstance(key, list) else [key])]
                    if None in names:
                        raise
                    note(f"column {key}")
                    return super().__getitem__(names if isinstance(key, list) else names[0])

            def __getattr__(self, name):
                try:
                    return super().__getattr__(name)
                except AttributeError:
                    real = None if name.startswith("_") else column(self.columns, name)
                    if real is None or not asked(f"column {name}"):
                        raise
                    return super().__getitem__(real)

        _frame = DataFrame
    return _frame


def function(library: str, table: dict, name: str):
    """for the __getattr__ of a library's module: the function the author means, else the original's error"""
    if name in table and asked(f"{library}.{name}", depth=3):
        return table[name]
    raise AttributeError(f"module '{library}' has no attribute '{name}'")

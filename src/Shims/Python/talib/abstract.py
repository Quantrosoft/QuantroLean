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
"""The abstract form of the TA-Lib shim: `abstract.RSI(dataframe, timeperiod=14)`.

The first argument is a pandas DataFrame or a dict of arrays with the price columns (open, high, low, close,
volume); `price='high'` (one input) or `price0=` / `price1=` (two inputs) choose other columns. A single array or
Series as first argument is taken as the one input of a one-input function (or the first of several arrays).
Positional arguments after the data are the parameters in TA-Lib's order (surplus ones are ignored). Output, as
TA-Lib's: for a DataFrame a Series with its index, a DataFrame named by the outputs for several outputs; for a dict
or for price arrays / Series given one by one a numpy array, a list of arrays for several outputs (strategies unpack
`macd, signal, hist = abstract.MACD(df['close'])`).

The module-level functions (abstract.EMA ...) keep the inputs of their last call that had all of them; a call with no
inputs (none, or None for each) runs on those again, with its own parameters and the output form of that call - as
TA-Lib's abstract functions do (a strategy passing a None by mistake still gets numbers). A partial input set, or no
inputs before any full call, is an error. Function(name) objects keep nothing."""
from __future__ import annotations

import numpy as np

from . import _api


def _is_frame(x):
    import pandas as pd
    return isinstance(x, (pd.DataFrame, dict))


class Function:
    def __init__(self, name, *args, **kwargs):
        self.__name = name.upper()
        if self.__name not in _api.FUNCS and self.__name not in _api.MISSING:
            e = Exception(f"{name} not supported by TA-LIB.")
            e.ql_caller_error = True  # TA-Lib itself refuses the name the same way
            raise e
        self.__args, self.__kwargs = args, kwargs
        self._ql_memory = None      # the dict of the module-level function: its last full inputs

    @property
    def info(self):
        inputs, pdefs, outputs, _ = _api.FUNCS[self.__name]
        return {"name": self.__name, "input_names": {"prices": inputs}, "parameters": dict(pdefs),
                "output_names": outputs}

    @property
    def input_names(self):
        return self.info["input_names"]

    @property
    def output_names(self):
        return _api.FUNCS[self.__name][2]

    @property
    def parameters(self):
        return dict(_api.FUNCS[self.__name][1])

    def __call__(self, *args, **kwargs):
        name = self.__name
        if name in _api.MISSING:
            raise NotImplementedError(f"talib.abstract.{name} is not implemented by the QuantroLean TA-Lib shim")
        inputs, pdefs, outputs, _ = _api.FUNCS[name]
        args = list(self.__args) + list(args)
        kw = dict(self.__kwargs)
        kw.update(kwargs)
        index = None
        as_numpy = False
        if args and _is_frame(args[0]):
            data = args.pop(0)
            import pandas as pd
            if isinstance(data, pd.DataFrame):
                index = data.index
            else:
                as_numpy = True
            cols = list(inputs)
            if len(inputs) == 1:
                cols = [kw.pop("price", "close")]
            elif inputs == ["high", "low"] and name in ("CORREL", "BETA", "ADD", "SUB", "MULT", "DIV"):
                cols = [kw.pop("price0", "high"), kw.pop("price1", "low")]
            else:
                prices = kw.pop("prices", None)
                if prices:
                    cols = list(prices)
            arrays = []
            for c in cols:
                if c not in data:
                    raise KeyError(f"talib.abstract.{name}: input column '{c}' is missing")
                v = data[c]
                arrays.append(v.to_numpy(dtype=float, na_value=np.nan) if hasattr(v, "to_numpy")
                              else np.asarray(v, dtype=float))
        else:
            # Price series given one by one (ndarrays or pandas Series): TA-Lib keeps them in a dict and returns
            # plain ndarrays, a list of them for several outputs - only a DataFrame input gives indexed pandas back.
            arrays = []
            while args and len(arrays) < len(inputs) and args[0] is not None and not np.isscalar(args[0]):
                arr, _idx = _api._as_array(args.pop(0))
                arrays.append(arr)
            as_numpy = True
            nones = 0
            while not arrays and nones < len(inputs) and args and args[0] is None:
                args.pop(0)
                nones += 1
            remembered = self._ql_memory.get("last") if self._ql_memory is not None else None
            if not arrays and nones in (0, len(inputs)) and remembered is not None:
                arrays, index, as_numpy = remembered
            elif len(arrays) != len(inputs):
                if args and args[0] is None:
                    args.pop(0)
                raise _api.caller_error(TypeError(f"Not enough price arguments: expected {len(inputs)} "
                                                  f"({', '.join(inputs)})"))
        for k in ("price", "prices", "price0", "price1"):
            kw.pop(k, None)
        params = _api._bind(name, args, kw, len(inputs))
        outs = _api.compute(name, arrays, params)
        if self._ql_memory is not None:
            self._ql_memory["last"] = (arrays, index, as_numpy)
        if as_numpy or index is None:
            return outs[0] if len(outs) == 1 else list(outs)
        import pandas as pd
        if len(outs) == 1:
            return pd.Series(outs[0], index=index)
        return pd.DataFrame({o: v for o, v in zip(outputs, outs)}, index=index)

    run = __call__


def _make(name):
    memory = {}

    def f(*args, **kwargs):
        fn = Function(name)
        fn._ql_memory = memory
        return fn(*args, **kwargs)
    f.__name__ = name
    return f


for _name in list(_api.FUNCS) + _api.MISSING:
    globals()[_name] = _make(_name)
__TA_FUNCTION_NAMES__ = sorted(list(_api.FUNCS) + _api.MISSING)


def __getattr__(name):
    e = AttributeError(f"module 'talib.abstract' has no attribute '{name}'")
    e.ql_caller_error = True  # no TA-Lib function of that name: TA-Lib raises the same
    raise e

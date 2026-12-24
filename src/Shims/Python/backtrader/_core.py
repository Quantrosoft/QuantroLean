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
"""The core of QuantroLean's backtrader: parameters, lines and the objects built on them.

Model (own design, same behaviour as backtrader's default preload + runonce mode):
- every data feed is loaded completely before the strategies are created; each feed has a Clock (its bars and the
  index of the bar being processed). A line is a numpy array over its clock: line[0] is the value at the clock's
  index, line[-1] the one before, len(line) the number of bars processed so far. Reading before the first bar or
  past the last raises IndexError.
- objects created while a strategy or an indicator is being built (stage 1) are registered in creation order;
  arithmetic and comparisons between lines in stage 1 create new lines (line operations). Before the first bar
  every registered object is computed over all bars, in creation order, so each one finds its inputs complete:
  built-in indicators with numpy, user indicators by running their next() (or once()) bar by bar.
- while the strategy runs (stage 2) the same operators work on the current values and return plain numbers.
- an object's minimum period is the number of bars it needs before its first value; the strategy's next() starts
  when every indicator it created has reached its own."""
from __future__ import annotations

import array as _pyarray
import datetime as _dt
import functools
import math
import operator
import sys

import numpy as np

NAN = float("nan")


class _Ctx:
    stage = 1
    owners: list = []
    registry: list = []
    clocks: list = []
    datas: list = []
    run_clock = None
    cerebro = None
    strategy = None
    frozen = False        # the strategies of a vectorised run are stepping (see _ql_freeze)
    preload = True        # backtrader preloads the datas of this run (so their lines hold all bars in __init__)
    runonce = True        # backtrader runs this run vectorised (so the buffers of indicators hold all bars)
    opening = False       # before the broker sees a new bar: cheat-on-open calls and cheat timers [OPEN-READ]


def _reset_ctx():
    _Ctx.stage = 1
    _Ctx.runonce = True
    _Ctx.owners = []
    _Ctx.registry = []


class _FutureReads:
    """[FUTURE-READ] the reads of a run that landed behind the bar they were made at: backtrader reads array[idx + ago],
    so on a line that holds every bar a positive ago reads ahead, and a position before the first bar counts from the
    end of the series (see LineBuffer._i) - a value the strategy could not know live (19.12.2026: a fixed grid built on its
    60th bar from high[-1] .. high[-60] took its top from the last bar of the test window, 115 of 115 trades depend
    on it). The engine reads the same; the runner reports the count so a result built on future bars is known as
    such. Kept for the whole Cerebro.run (every combination of it), reset by the runner before each run.

    [OPEN-READ] in the cheat-on-open calls and the cheat timers the feeds already show the new bar, of which only the
    open and the stamp are known: a read of its high, low, close, volume, open interest or of a line the script fed
    itself is counted by line in `opening` (24.12.2026: a signal computed from each bar's close, read in next_open and
    filled at the open of that bar, won 720 of 791 trades)."""
    reads = 0
    positions: set = set()
    first = ""
    opening: dict = {}


def future_reads_reset():
    _FutureReads.reads = 0
    _FutureReads.positions = set()
    _FutureReads.first = ""
    _FutureReads.opening = {}
    _Ctx.opening = False      # a run that ended inside such a call


def future_reads() -> dict:
    """the future reads since the last reset: count, the number of distinct bars they were made at (-1 = while the
    strategies were built) and the first of them; an empty dict when there was none"""
    if not _FutureReads.reads:
        return {}
    return {"reads": _FutureReads.reads, "bars": len(_FutureReads.positions), "first": _FutureReads.first}


def opening_reads() -> dict:
    """the reads since the last reset of a bar that was only opening: {line name: count} [OPEN-READ]"""
    return dict(_FutureReads.opening)


def engine_close(data) -> float:
    """data.close[0] for the engine's own use - the creation price of an order, a size, the account's value: backtrader
    takes the running bar's close there too; it is not a read of the strategy [OPEN-READ]"""
    was, _Ctx.opening = _Ctx.opening, False
    try:
        return data.close[0]
    finally:
        _Ctx.opening = was


def _note_opening_read(line):
    name = line._name or type(line).__name__
    if name not in ("open", "datetime"):
        _FutureReads.opening[name] = _FutureReads.opening.get(name, 0) + 1


def _note_future_read(line, at: int, landed: int, how: str):
    _FutureReads.reads += 1
    _FutureReads.positions.add(at)
    if not _FutureReads.first:
        _FutureReads.first = f"{line._name or type(line).__name__} {how} at bar {at} read bar {landed}"


def _owner():
    return _Ctx.owners[-1] if _Ctx.owners else None


# ---------------------------------------------------------------------------------------------- dates
def date2num(dt, tz=None, naive=True):
    if isinstance(dt, _dt.date) and not isinstance(dt, _dt.datetime):
        dt = _dt.datetime(dt.year, dt.month, dt.day)
    if dt.tzinfo is not None:
        dt = dt.astimezone(_dt.timezone.utc).replace(tzinfo=None)
    rv = float(dt.toordinal())
    rv += (dt.hour / 24.0 + dt.minute / 1440.0 + dt.second / 86400.0 + dt.microsecond / 86400000000.0)
    return rv


def num2date(x, tz=None, naive=True):
    """the day number back to a datetime: hours, minutes, seconds peeled off the day fraction in turn"""
    x = float(x)
    ix = int(x)
    d0 = _dt.datetime.fromordinal(ix)
    rem = x - ix
    hour, rem = divmod(24.0 * rem, 1)
    minute, rem = divmod(60.0 * rem, 1)
    second, rem = divmod(60.0 * rem, 1)
    us = int(1e6 * rem)
    carry = 0
    if us < 10:                                    # float noise within 10 us of a whole second snaps to it
        us = 0
    elif us > 999990:
        us, carry = 0, 1
    d = _dt.datetime(d0.year, d0.month, d0.day, int(hour), int(minute), int(second), us)
    if carry:
        d += _dt.timedelta(seconds=1)
    if tz is not None:
        d = d.replace(tzinfo=_dt.timezone.utc).astimezone(tz)
        if naive:
            d = d.replace(tzinfo=None)
    return d


def num2time(x, tz=None, naive=True):
    return num2date(x, tz, naive).time()


def time2num(t):
    return (t.hour * 3600 + t.minute * 60 + t.second + t.microsecond / 1e6) / 86400.0


# ---------------------------------------------------------------------------------------------- parameters
class _hybrid:
    """a method that works on the parameters class (defaults) and on an instance (current values)"""

    def __init__(self, f):
        self.f = f

    def __get__(self, obj, cls):
        target = obj if obj is not None else cls
        return lambda *a, **k: self.f(target, *a, **k)


class ParamsBase:
    _items: tuple = ()

    def __init__(self, **kwargs):
        for k, v in self._items:
            setattr(self, k, kwargs.pop(k, v))
        for k, v in kwargs.items():
            setattr(self, k, v)

    @_hybrid
    def _getitems(self):
        return tuple((k, getattr(self, k)) for k, _ in self._items)

    @_hybrid
    def _getkeys(self):
        return tuple(k for k, _ in self._items)

    @_hybrid
    def _getvalues(self):
        return tuple(getattr(self, k) for k, _ in self._items)

    @_hybrid
    def _getpairs(self):
        from collections import OrderedDict
        return OrderedDict((k, getattr(self, k)) for k, _ in self._items)

    @_hybrid
    def _getkwargs(self):
        return dict((k, getattr(self, k)) for k, _ in self._items)

    @classmethod
    def _getdefaults(cls):
        return tuple(v for _, v in cls._items)

    @_hybrid
    def _get(self, name, default=None):
        return getattr(self, name, default)

    def isdefault(self, pname):
        return getattr(self, pname) == dict(self._items).get(pname)

    def notdefault(self, pname):
        return not self.isdefault(pname)

    def __iter__(self):
        return iter(self._getkeys())

    def __getitem__(self, k):
        return getattr(self, k)

    def __contains__(self, k):
        return k in self._getkeys()

    def __repr__(self):
        return f"{type(self).__name__}({', '.join(f'{k}={v!r}' for k, v in self._getitems())})"


def _param_items(decl):
    if decl is None:
        return []
    if isinstance(decl, type) and issubclass(decl, ParamsBase):
        return list(decl._items)
    if isinstance(decl, dict):
        return list(decl.items())
    out = []
    for x in decl:
        if isinstance(x, (tuple, list)):
            out.append((x[0], x[1] if len(x) > 1 else None))
        else:
            out.append((x, None))
    return out


def _merge_items(base, own):
    d = dict(base)
    order = [k for k, _ in base]
    for k, v in own:
        if k not in d:
            order.append(k)
        d[k] = v
    return tuple((k, d[k]) for k in order)


def _line_names(decl):
    if decl is None:
        return ()
    if isinstance(decl, str):
        return (decl,)
    if isinstance(decl, Lines):
        return tuple(decl._names)
    return tuple(decl)


# Built-in indicators and observers whose backtrader __init__ takes any arguments (it is LineSeries'); every other
# one takes none beyond its params, so the arguments left after the datas, and unknown keywords, are a TypeError
# there (backtrader hands them on to __init__(self)).
_INIT_TAKES_ANY = {"Indicator", "IndicatorBase", "MovingAverageBase", "Accum", "CumSum", "CumulativeSum",
                   "NonZeroDifference", "NZD", "Observer", "Broker", "BuySell", "Cash", "CashValue", "DataTrades",
                   "FundShareValue", "FundShares", "FundVal", "FundValue", "Value"}
# the class that error names, when the __init__ is that of another built-in (moving-average envelopes and
# oscillators name their average's class)
_INIT_OWNER = {
    **dict.fromkeys(("AllN", "AnyN", "Average", "CointN", "FindFirstIndex", "FindFirstIndexHighest",
                     "FindFirstIndexLowest", "FindLastIndex", "FindLastIndexHighest", "FindLastIndexLowest", "Highest",
                     "Lowest", "LaguerreFilter", "LaguerreRSI", "OLS_BetaN", "OLS_Slope_InterceptN", "OperationN",
                     "ParabolicSAR", "SumN"), "PeriodN"),
    **dict.fromkeys(("ApplyN", "PercentRank"), "BaseApplyN"),
    **dict.fromkeys(("AroonUpDown", "AroonUpDownOscillator"), "AroonUp"),
    **dict.fromkeys(("CrossDown", "CrossUp"), "_CrossBase"),
    **dict.fromkeys(("RSI_EMA", "RSI_SMA", "RSI_Safe", "RelativeMomentumIndex"), "RelativeStrengthIndex"),
    "AverageWeighted": "WeightedAverage", "DirectionalMovement": "AverageDirectionalMovementIndexRating",
    "DirectionalMovementIndex": "AverageDirectionalMovementIndex", "Envelope": "_EnvelopeBase",
    "PercentagePriceOscillatorShort": "PercentagePriceOscillator", "PriceOscillator": "_PriceOscBase",
}


def _is_builtin(k):
    m = getattr(k, "__module__", "") or ""
    return (m == "backtrader" or m.startswith("backtrader.")) and not m.startswith("backtrader.talib")


def _init_owner_name(name):
    if name in _INIT_OWNER:
        return _INIT_OWNER[name]
    for suffix in ("Envelope", "Oscillator"):
        if name.endswith(suffix) and name != suffix:
            from . import indicators
            base = getattr(indicators, name[:-len(suffix)], None)
            if isinstance(base, type):
                return base.__name__
    return name


# built-in analyzers with their own backtrader __init__(self) (the class it names); the others have none, so the
# arguments reach object.__init__: "<class>() takes no arguments"
_AN_INIT_OWNER = {"Calmar": "Calmar", "PeriodStats": "PeriodStats", "PyFolio": "PyFolio", "SharpeRatio": "SharpeRatio",
                  "SharpeRatio_A": "SharpeRatio", "VWR": "VWR", "VariabilityWeightedReturn": "VWR"}


def _check_builtin_init(cls, args, kwargs):
    """the TypeError backtrader raises when a built-in indicator, observer or analyzer (or a subclass of one
    without its own __init__) gets arguments its __init__ does not take"""
    kind = getattr(cls, "_ql_kind", None)
    if not args and not kwargs or kind not in ("ind", "obs", "an"):
        return
    if kind == "an":
        own = next((k for k in cls.__mro__ if "__init__" in k.__dict__), None)
        if own is None or not _is_builtin(own):
            return
        bi = next(k for k in cls.__mro__ if _is_builtin(k))
        owner = _AN_INIT_OWNER.get(bi.__name__)
        if owner is None:
            raise TypeError(f"{cls.__name__}() takes no arguments")
        if args:
            raise TypeError(f"{owner}.__init__() takes 1 positional argument but {len(args) + 1} were given")
        raise TypeError(f"{owner}.__init__() got an unexpected keyword argument '{next(iter(kwargs))}'")
    own = next((k for k in cls.__mro__ if "__init__" in k.__dict__), None)
    if own is None or not _is_builtin(own):
        return                                   # the file's own __init__ takes what it declares
    import inspect
    try:
        kinds = {p.kind for p in inspect.signature(own.__dict__["__init__"]).parameters.values()}
    except (TypeError, ValueError):
        return
    if kinds - {inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD} or len(inspect.signature(own.__dict__["__init__"]).parameters) > 3:
        return                                   # a built-in with a real signature (ReduceN's function): Python checks
    named = [p for p in inspect.signature(own.__dict__["__init__"]).parameters.values()
             if p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD]
    if len(named) > 1:
        return
    bi = next(k for k in cls.__mro__ if _is_builtin(k))
    if bi.__name__ in _INIT_TAKES_ANY:
        return
    owner = _init_owner_name(bi.__name__)
    if args:
        raise TypeError(f"{owner}.__init__() takes 1 positional argument but {len(args) + 1} were given")
    raise TypeError(f"{owner}.__init__() got an unexpected keyword argument '{next(iter(kwargs))}'")


def _import_packages(cls):
    """a class's `packages` and `frompackages` imported into its module when an object of it is made, as backtrader
    does: ('numpy', 'np') or 'math' binds the module under the alias (a dotted name without an alias binds its top
    package); ('pykalman', [('KalmanFilter', 'KF')]) binds a name of a package, in the modules of the class's direct
    bases as well. A package that is not installed fails here with ModuleNotFoundError, as there."""
    packs, fpacks = getattr(cls, "packages", ()), getattr(cls, "frompackages", ())
    if not packs and not fpacks:
        return
    import sys
    mod = sys.modules.get(cls.__module__)
    for p in packs:
        name, alias = (p if isinstance(p, (tuple, list)) else (p, p))
        top = __import__(name)
        parts = name.split(".")
        if name == alias and len(parts) > 1:
            setattr(mod, top.__name__, top)
        else:
            for part in parts[1:]:
                top = getattr(top, part)
            setattr(mod, alias, top)
    for p, names in fpacks:
        for fp in ((names,) if isinstance(names, str) else names):
            fp, falias = (fp if isinstance(fp, (tuple, list)) else (fp, fp))
            value = getattr(__import__(p, fromlist=[str(fp)]), fp)
            setattr(mod, falias, value)
            for b in cls.__bases__:
                setattr(sys.modules[b.__module__], falias, value)


def _alias_classes(cls, aliases):
    """a class declared with `alias` gets, as in backtrader (MetaLineSeries), one subclass per alias in its own module,
    so a script's DCH() works after `alias = ('DCH',)`; the shim's own classes bind their aliases themselves"""
    if isinstance(aliases, str):
        aliases = (aliases,)
    mod = sys.modules.get(cls.__module__)
    if mod is None or not aliases or cls.__module__.split(".")[0] in ("backtrader", "quantrolean_shims"):
        return
    for alias in aliases:
        newdct = {"__doc__": cls.__doc__, "__module__": cls.__module__, "aliased": cls.__name__}
        if not isinstance(alias, str):
            newdct["plotinfo"] = dict(plotname=alias[1])
            alias = alias[0]
        setattr(mod, alias, type(str(alias), (cls,), newdct))


class MetaParams(type):
    def __new__(mcs, name, bases, dct):
        own = dct.pop("params", None)
        own_lines = dct.pop("lines", None) if "lines" in dct and not isinstance(dct.get("lines"), property) else None
        # linesoverride: the class's lines replace its bases' (in its own order: a data's line 0, the one an
        # indicator reads, is then the first one it names), as backtrader's Lines._derive does
        override = bool(dct.pop("linesoverride", False))
        alias = dct.get("alias", ())
        new_packs, new_fpacks = tuple(dct.pop("packages", ())), tuple(dct.pop("frompackages", ()))
        cls = super().__new__(mcs, name, bases, dct)
        packs, fpacks = tuple(getattr(cls, "packages", ())), tuple(getattr(cls, "frompackages", ()))
        for b in bases[1:]:
            packs += tuple(getattr(b, "packages", ()))
            fpacks += tuple(getattr(b, "frompackages", ()))
        cls.packages, cls.frompackages = packs + new_packs, fpacks + new_fpacks
        base_items = ()
        base_lines = ()
        for b in bases:
            p = getattr(b, "params", None)
            if isinstance(p, type) and issubclass(p, ParamsBase):
                base_items = _merge_items(base_items, p._items)
            elif isinstance(p, (tuple, list, dict)):  # a plain mixin's params declaration counts, as in backtrader
                base_items = _merge_items(base_items, _param_items(p))
            bl = getattr(b, "_ql_lines", None)
            if bl and not override:
                base_lines = base_lines + tuple(n for n in bl if n not in base_lines)
        items = _merge_items(base_items, _param_items(own))
        pcls = type(f"{name}Params", (ParamsBase,), {"_items": items, **{k: v for k, v in items}})
        cls.params = pcls
        names = base_lines + tuple(n for n in _line_names(own_lines) if n not in base_lines)
        cls._ql_lines = names
        if isinstance(alias, str):
            cls.alias = (alias,)
        v = dct.get("plotinfo")
        if isinstance(v, dict):
            cls.plotinfo = PlotInfo(**v)
        cls.plotlines = _plotlines_for(cls, dct.get("plotlines"))
        _alias_classes(cls, dct.get("alias", ()))
        return cls

    def __call__(cls, *args, **kwargs):
        _import_packages(cls)
        keys = cls.params._getkeys()
        pkw = {k: kwargs.pop(k) for k in list(kwargs) if k in keys}
        plot = {k: kwargs.pop(k) for k in list(kwargs) if k in PLOT_KEYS}
        obj = cls.__new__(cls)
        obj.params = obj.p = cls.params(**pkw)
        if plot or "plotinfo" in cls.__dict__:
            pi = PlotInfo(**getattr(cls, "plotinfo", PlotInfo()).__dict__)
            pi.__dict__.update(plot)
            object.__setattr__(obj, "plotinfo", pi)
        # an indicator or observer created while the strategy runs (in next): built as in __init__ (lines, not
        # values), owned by the running strategy, then computed over all bars at once
        nested = _Ctx.stage == 2 and getattr(cls, "_ql_kind", None) in ("ind", "obs")
        if nested:
            saved = (_Ctx.registry, _Ctx.owners)
            _Ctx.stage, _Ctx.registry = 1, []
            _Ctx.owners = list(_Ctx.owners) or ([_Ctx.strategy] if _Ctx.strategy is not None else [])
        try:
            pre = getattr(obj, "_ql_pre_init", None)       # absent on classes made with with_metaclass(MetaParams, .)
            if pre is not None:
                args, kwargs = pre(args, kwargs)
            _check_builtin_init(cls, args, kwargs)
            try:
                obj.__init__(*args, **kwargs)
            finally:
                post = getattr(obj, "_ql_post_init", None)
                if post is not None:
                    post()
        finally:
            if nested:
                made = _Ctx.registry
                _Ctx.registry, _Ctx.owners = saved
                _Ctx.stage = 2
                for o in made:
                    o._ql_compute()
        return obj


PLOT_KEYS = {"plot", "plotmaster", "legendloc", "plotskip", "plotname", "subplot", "plotabove", "plotlinelabels",
             "plotlinevalues", "plotvaluetags", "plotymargin", "plotyhlines", "plotyticks", "plothlines", "plotforce",
             "plotylimited", "plotlines", "plotinfo"}


class PlotInfo:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def _get(self, k, default=None):
        return self.__dict__.get(k, default)

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return None

    def _getitems(self):
        return tuple(self.__dict__.items())


def _plotlines_for(cls, own):
    """a class's plotlines: the base class's entries, its own (dicts become PlotInfo) and an empty entry for each of
    its lines, each class with copies of its own (self.sma.plotlines.sma.color = 'blue' works as in backtrader)"""
    base = next((b.__dict__["plotlines"] for b in cls.__mro__[1:] if isinstance(b.__dict__.get("plotlines"), PlotInfo)),
                None)
    items = {}
    if base is not None:
        for k, v in base.__dict__.items():
            items[k] = PlotInfo(**v.__dict__) if isinstance(v, PlotInfo) else v
    if isinstance(own, PlotInfo):
        own = own.__dict__
    for k, v in (own if isinstance(own, dict) else {}).items():
        if isinstance(v, dict):
            prev = items.get(k)
            merged = dict(prev.__dict__) if isinstance(prev, PlotInfo) else {}
            merged.update(v)
            items[k] = PlotInfo(**merged)
        else:
            items[k] = v
    for name in getattr(cls, "_ql_lines", ()) or ():
        items.setdefault(name, PlotInfo())
    return PlotInfo(**items)


class MetaBase(metaclass=MetaParams):
    def _ql_pre_init(self, args, kwargs):
        return args, kwargs

    def _ql_post_init(self):
        pass


# ---------------------------------------------------------------------------------------------- clock and lines
class Clock:
    """the bars of one timeline and the index of the bar being processed (-1 before the first). `lead` > 0 only
    in the cheat-on-open phase: the feed's own lines already show the new bar (idx + lead) while everything
    computed from them still stands on the previous one (idx)."""

    def __init__(self, dt: np.ndarray):
        self.dt = np.asarray(dt, dtype=float)
        self.length = len(self.dt)
        self.idx = -1
        self.lead = 0


def _is_line(x):
    return isinstance(x, LineRoot)


def _as_line(x):
    if isinstance(x, LineBuffer):
        return x
    if isinstance(x, LineSeries):
        return x.lines[0]
    raise TypeError(f"not a line: {type(x).__name__}")


def _aligned(line, clock):
    """the values of `line` on `clock`: the same array if the line lives there, else the last value at or before
    each bar of `clock` (lines of another timeline, e.g. a second data feed or a resampled one)"""
    if line.clock is clock:
        return line.arr
    if line.clock.length == clock.length and np.array_equal(line.clock.dt, clock.dt):
        return line.arr                    # the same bars (also when stamps repeat, as fill bars of a filter do)
    pos = np.searchsorted(line.clock.dt, clock.dt, side="right") - 1
    out = np.full(clock.length, np.nan)
    ok = pos >= 0
    out[ok] = line.arr[pos[ok]]
    return out


class LineRoot:
    """operators: in stage 1 they build line operations, in stage 2 they work on the current values"""

    def _cur(self):
        return self[0]

    def _op(self, other, fn, r=False):
        if _Ctx.stage == 2:
            a = self._cur()
            b = other._cur() if _is_line(other) else other
            return fn(b, a) if r else fn(a, b)
        return LinesOperation(fn, (other, self) if r else (self, other))

    def __add__(self, o): return self._op(o, operator.add)
    def __radd__(self, o): return self._op(o, operator.add, True)
    def __sub__(self, o): return self._op(o, operator.sub)
    def __rsub__(self, o): return self._op(o, operator.sub, True)
    def __mul__(self, o): return self._op(o, operator.mul)
    def __rmul__(self, o): return self._op(o, operator.mul, True)
    def __truediv__(self, o): return self._op(o, _div)
    def __rtruediv__(self, o): return self._op(o, _div, True)
    def __floordiv__(self, o): return self._op(o, operator.floordiv)
    def __rfloordiv__(self, o): return self._op(o, operator.floordiv, True)
    def __mod__(self, o): return self._op(o, operator.mod)
    def __rmod__(self, o): return self._op(o, operator.mod, True)
    def __pow__(self, o): return self._op(o, operator.pow)
    def __rpow__(self, o): return self._op(o, operator.pow, True)
    def __lt__(self, o): return self._op(o, operator.lt)
    def __le__(self, o): return self._op(o, operator.le)
    def __gt__(self, o): return self._op(o, operator.gt)
    def __ge__(self, o): return self._op(o, operator.ge)

    def __eq__(self, o):
        return self._op(o, operator.eq)

    def __ne__(self, o):
        return self._op(o, operator.ne)

    __hash__ = object.__hash__

    def __neg__(self):
        return -self._cur() if _Ctx.stage == 2 else LineOwnOperation(operator.neg, (self,))

    def __pos__(self):
        return self._cur() if _Ctx.stage == 2 else self

    def __abs__(self):
        return abs(self._cur()) if _Ctx.stage == 2 else LineOwnOperation(abs, (self,))

    def __bool__(self):
        """the truth of the current value while the strategies step; before that backtrader's bool(line) makes an
        operation, which Python refuses: `if a > b:` or `a > b and c < d` in __init__ is a TypeError there"""
        if _Ctx.stage == 2:
            return bool(self._cur())
        raise TypeError("__bool__ should return bool, returned LineOwnOperation")

    # no __float__, __int__, __round__ or __index__, as in backtrader: '%.2f' % line, math.log(line), float(line),
    # int(line) and round(line) are TypeErrors there (a strategy reads a value with line[0])


def _div(a, b):
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.true_divide(a, b)
    return a / b


class LineBuffer(LineRoot):
    def __init__(self, clock: Clock, arr=None, minperiod: int = 1, name: str = ""):
        self.clock = clock
        self.arr = np.full(clock.length, np.nan) if arr is None else arr
        self._minperiod = minperiod
        self._name = name
        self.plotinfo = PlotInfo()

    # -- reading and writing
    def _i(self, ago):
        """the array position of `ago`. As in backtrader (its buffers read array[idx + ago]), a position before the
        first bar counts from the end of the series: close[-1] on the first bar, or close[0] in __init__, reads the
        last bar of the data - strategies written against backtrader run on that (the quickstart's
        `dataclose[0] < dataclose[-1]` does on its first bar). Past the end, or more than the whole series back,
        is an IndexError - and so is any read of a line that is still empty while the strategies are built: an
        indicator's or an operation's (backtrader computes them after __init__), or a data's that backtrader does
        not preload (see _ql_filled). backtrader's buffer is the whole series only when it was filled in advance
        (see _ql_whole); else it holds the bars up to now, so a read ahead is an IndexError and a position before
        the first bar counts from now."""
        i = self._pos() + int(ago)
        n = self.arr.shape[0] if self._ql_whole() else self._pos() + 1
        if i >= n or i < -n or self._ql_empty():
            raise IndexError("array index out of range")
        return i if i >= 0 else n + i

    def _ql_whole(self):
        """whether backtrader's buffer of this line holds every bar while the strategies step: an indicator's or an
        operation's in a vectorised run (it fills them before the strategies step)"""
        return _Ctx.runonce

    def _ql_filled(self):
        """whether backtrader's buffer of this line holds its values while the strategies are built: only a data's,
        when the run preloads"""
        return False

    def _ql_empty(self):
        return _Ctx.stage == 1 and self.clock.idx < 0 and not self._ql_filled()

    def __getitem__(self, ago):
        if isinstance(ago, slice):     # backtrader adds ago to its index: a slice is a TypeError there (use get())
            raise TypeError("unsupported operand type(s) for +: 'int' and 'slice'")
        i = self._i(ago)
        at = self._pos()
        if i > at:   # behind the bar read at: ago > 0, or a position before the first bar [FUTURE-READ]
            _note_future_read(self, at, i, f"[{int(ago)}]")
        elif _Ctx.opening and i > self.clock.idx:   # the new bar, before it has traded [OPEN-READ]
            _note_opening_read(self)
        return float(self.arr[i])

    def __setitem__(self, ago, value):
        try:
            i = self._i(ago)
        except IndexError:
            raise IndexError("array assignment index out of range") from None  # array.array's words
        self.arr[i] = value

    def _pos(self):
        """the position the line is read at: its clock's (an indicator's inner line in a vectorised run: see
        _ql_freeze)"""
        return self.clock.idx

    def __len__(self):
        return self._pos() + 1

    def _ql_forward(self, c):
        """what iterating a backtrader line yields (it has no __iter__, so Python and numpy read line[0], line[1] ...
        until an IndexError): the values from the current bar to the end of the data; before the first bar
        (__init__) the last value comes first, then the whole series. Measured on backtrader 1.9.78.123."""
        a = self.arr
        n = a.shape[0]
        if c >= 0:
            return a[c:].copy()
        if self._ql_empty():
            return a[:0].copy()
        return np.concatenate([a[max(c, -n):], a]) if n else a[:0].copy()

    def __iter__(self):
        return iter(self._ql_forward(self._pos()).tolist())

    def __array__(self, dtype=None, copy=None):
        out = self._ql_forward(self._pos())
        return out if dtype is None else out.astype(dtype)

    def set(self, value, ago=0):
        self[ago] = value

    def get(self, ago=0, size=1):
        """backtrader's LineBuffer.get: an array('d') of the buffer from idx + ago - size + 1 to idx + ago, sliced
        with Python's rules (a start before the first bar counts from the buffer's end; see _i for the buffer)"""
        i = self._pos() + int(ago)
        n = self.arr.shape[0] if self._ql_whole() else max(self._pos() + 1, 0)
        out = self.arr[:n][i - int(size) + 1:i + 1]
        if i + 1 < 0 and len(out) and n + i > self._pos():   # a slice counted from the end [FUTURE-READ]
            _note_future_read(self, self._pos(), n + i, f".get({int(ago)}, {int(size)})")
        elif _Ctx.opening and i > self.clock.idx and len(out):   # [OPEN-READ]
            _note_opening_read(self)
        return _pyarray.array("d", out.tolist())

    def getzero(self, idx=0, size=1):
        return self.arr[idx:idx + size].tolist()

    def buflen(self):
        return self.clock.length

    def get_idx(self):
        return self._pos()

    idx = property(get_idx)  # an attribute in backtrader (self.datetime.idx % 31)

    @property
    def array(self):
        return self.arr

    @property
    def lines(self):
        return Lines([self], [self._name or "line"])

    def __call__(self, ago=None, size=None):
        if ago is None or isinstance(ago, LineRoot):
            return self if _Ctx.stage == 2 else _couple(self, ago)
        if _Ctx.stage == 2:
            return self[ago] if size is None else self.get(ago, size)
        return (_LineDelay if int(ago) <= 0 else _LineForward)(self, int(ago))

    # -- minimum period
    def setminperiod(self, minperiod):
        self._minperiod = minperiod

    def updateminperiod(self, minperiod):
        self._minperiod = max(self._minperiod, minperiod)

    def addminperiod(self, minperiod):
        self._minperiod += minperiod - 1

    def incminperiod(self, minperiod):
        self._minperiod += minperiod

    # -- date and time of a datetime line
    def datetime(self, ago=0, tz=None, naive=True):
        return num2date(self[ago], tz, naive)

    def date(self, ago=0, tz=None, naive=True):
        return num2date(self[ago], tz, naive).date()

    def time(self, ago=0, tz=None, naive=True):
        return num2date(self[ago], tz, naive).time()

    def dt(self, ago=0):
        return math.trunc(self[ago])

    def tm(self, ago=0):
        x = self[ago]
        return x - math.trunc(x)

    def tm_raw(self, ago=0):
        return self.tm(ago)

    def num2date(self, x=None, tz=None, naive=True):
        return num2date(self[0] if x is None else x, tz, naive)

    def _ql_compute(self):
        pass

    def __repr__(self):
        return f"<line {self._name} len={len(self)}>"


class FeedLineBuffer(LineBuffer):
    """a line of a data feed: it reads at idx + lead of its clock (see Clock)"""

    def _pos(self):
        return self.clock.idx + self.clock.lead

    def _ql_filled(self):
        return _Ctx.preload

    def _ql_whole(self):
        """a data's buffer holds every bar when backtrader preloads it"""
        return _Ctx.preload

    def __len__(self):
        return self._pos() + 1

    def __iter__(self):
        return iter(self._ql_forward(self._pos()).tolist())

    def __array__(self, dtype=None, copy=None):
        out = self._ql_forward(self._pos())
        return out if dtype is None else out.astype(dtype)

    def get_idx(self):
        return self._pos()

    idx = property(get_idx)


class LineOp(LineBuffer):
    """the result of an operator between lines (and numbers) in stage 1"""

    def __init__(self, fn, operands):
        first = next(o for o in operands if _is_line(o))
        clock = _as_line(first).clock
        super().__init__(clock)
        self.fn = fn
        self.operands = [(_as_line(o) if _is_line(o) else o) for o in operands]
        self._minperiod = max(o._minperiod for o in self.operands if isinstance(o, LineBuffer))
        self._ql_natmp = self._minperiod                # its own: binding it to a longer indicator keeps it
        _register(self)

    def _ql_compute(self):
        self._ql_operand_check()
        vals = [(_aligned(o, self.clock) if isinstance(o, LineBuffer) else o) for o in self.operands]
        with np.errstate(all="ignore"):
            if self.fn is abs:
                r = np.abs(vals[0])
            elif self.fn in (operator.lt, operator.le, operator.gt, operator.ge, operator.eq, operator.ne):
                r = self.fn(vals[0], vals[1]).astype(float)
            else:
                r = self.fn(*vals)
        self._ql_zero_check(vals)
        r = np.asarray(r, dtype=float)
        if r.ndim == 0:
            r = np.full(self.clock.length, float(r))
        if self._ql_natmp > 1:
            r[:self._ql_natmp - 1] = np.nan
        self.arr[:] = r

    def _ql_operand_check(self):
        """backtrader computes an operation bar by bar on Python floats: an operand that is no number (the array of
        past values `line.get()` gives in __init__, a string, None) fails on the first bar computed with Python's
        TypeError ('>' not supported between instances of 'float' and 'array.array')"""
        if len(self.operands) != 2 or self.clock.length < max(self._ql_natmp, 1):
            return
        if all(isinstance(o, (LineBuffer, int, float, np.number, np.ndarray)) for o in self.operands):
            return
        self.fn(*[(1.0 if isinstance(o, LineBuffer) else o) for o in self.operands])

    def _ql_zero_check(self, vals):
        """backtrader computes an operation bar by bar on Python floats from its minimum period on (linebuffer.py
        _once_op / next): a zero divisor there (or zero to a negative power) stops the run with ZeroDivisionError.
        The first such bar is computed the same way here, which raises the same error."""
        if self.fn not in (_div, operator.floordiv, operator.mod, operator.pow) or len(vals) != 2:
            return
        n = self.clock.length
        a, b = (np.broadcast_to(np.asarray(v, dtype=float), (n,)) for v in vals)
        start = max(self._ql_natmp - 1, 0)
        bad = (a[start:] == 0) & (b[start:] < 0) if self.fn is operator.pow else b[start:] == 0
        hit = np.flatnonzero(bad)
        if len(hit):
            i = start + int(hit[0])
            x, y = ((float(v[i]) if np.ndim(w) else w) for v, w in ((a, vals[0]), (b, vals[1])))
            self.fn(x, y)


# backtrader's names for an operator's result (they show in a strategy's TypeErrors: math.log(a / b) is "must be
# real number, not LinesOperation")
class LinesOperation(LineOp):
    """a line with a line or a number: line + 1, a / b, a > b"""


class LineOwnOperation(LineOp):
    """one line: -line, abs(line)"""


class LineDelay(LineBuffer):
    """line(-n): the line n bars ago (line(+n): n bars ahead, as backtrader allows on preloaded data)

    line(+n) as in backtrader: its minimum period is n when n exceeds the line's own, and in the vectorised mode the
    first step of backtrader's pass writes n bars back from bar n - 1, i.e. into the last element - so when n is at
    least the line's minimum period the last bar holds the line's value at bar n - 1 (Ichimoku's chikou span on the
    last bar is the close of bar 25)."""

    def __init__(self, line, ago):
        line = _as_line(line)
        super().__init__(line.clock)
        self.src, self.ago = line, ago
        if ago <= 0:
            self._minperiod = line._minperiod - ago
        else:
            self._minperiod = ago if ago > line._minperiod else line._minperiod
        _register(self)

    def _ql_compute(self):
        n, a = self.clock.length, self.ago
        out = np.full(n, np.nan)
        if a <= 0:
            out[-a:] = self.src.arr[:n + a] if a else self.src.arr
        else:
            out[:n - a] = self.src.arr[a:]
            if _ql_runonce() and a >= self.src._minperiod and n >= a:
                out[-1] = self.src.arr[a - 1]
        self.arr[:] = out


class _LineDelay(LineDelay):
    """line(-n) under backtrader's name for it"""


class _LineForward(LineDelay):
    """line(+n) under backtrader's name for it"""


class LineFunc(LineBuffer):
    """a function applied element-wise over several lines: And, Or, If, Max, Min, Sum, Cmp, DivByZero ..."""

    def __init__(self, fn, *args, scalar=None):
        lines = [a for a in args if _is_line(a)]
        if lines:
            clock = _as_line(lines[0]).clock
        else:  # only numbers (bt.And(True, False)): a constant line on the clock of the object being built
            clock = _owner_clock()
            if clock is None:
                raise TypeError("needs at least one line")
        super().__init__(clock)
        self.fn, self.scalar = fn, scalar
        self.args = [(_as_line(a) if _is_line(a) else a) for a in args]
        self._minperiod = max([a._minperiod for a in self.args if isinstance(a, LineBuffer)] + [1])
        self._ql_natmp = self._minperiod
        _register(self)

    def _ql_compute(self):
        vals = [(_aligned(a, self.clock) if isinstance(a, LineBuffer) else a) for a in self.args]
        with np.errstate(all="ignore"):
            r = self.fn(*vals)
        try:
            r = np.asarray(r, dtype=float)
        except ValueError:
            # backtrader writes each value into its float array: a string chosen there (bt.If(c, 'Unknown', x)) is
            # a TypeError
            bad = next((a for a in self.args if isinstance(a, (str, bytes))), None)
            if bad is None:
                raise
            raise TypeError(f"must be real number, not {type(bad).__name__}") from None
        if r.ndim == 0:
            r = np.full(self.clock.length, float(r))
        if self._ql_natmp > 1:
            r[:self._ql_natmp - 1] = np.nan
        self.arr[:] = r


def _owner_clock():
    """the clock of the first data of the strategy / indicator under construction, None outside one"""
    for owner in reversed(_Ctx.owners):
        datas = getattr(owner, "__dict__", {}).get("datas")
        if datas:
            return _as_line(datas[0].lines[0]).clock
    return None


def _ql_runonce() -> bool:
    """True while the run is in backtrader's vectorised mode (Cerebro._dorunonce)"""
    return bool(getattr(_Ctx.cerebro, "_dorunonce", False))


class _CoupledLine(LineBuffer):
    """a line of a coupler made while the run was vectorised: NaN, as backtrader's coupler (whose next() never runs in
    that mode), unless something switches the run to next mode later (a Heikin-Ashi indicator) - then it reads its
    source line"""

    def __init__(self, src):
        self._src = src
        super().__init__(src.clock, minperiod=src._minperiod, name=getattr(src, "_name", ""))

    @property
    def arr(self):
        return self._nan if _ql_runonce() else self._src.arr

    @arr.setter
    def arr(self, value):
        self._nan = value


def _frozen_pos(line):
    return -1 if _Ctx.frozen else line.clock.idx


def _ql_freeze(strats):
    """backtrader's vectorised mode (runonce) computes every indicator once over the whole series, then steps the
    datas and, per strategy, only its own indicators and line operations; the objects inside an indicator (an
    indicator or a line operation it built) stay where that computation left them - before the first bar, which
    backtrader's buffers read from the end. A strategy reading such an object (self.ind.inner[0]) therefore reads the
    last value of the series on every bar (measured on backtrader 1.9.78.123). Those lines are read so while the
    strategies step (_Ctx.frozen); an inner object that is also one of the indicator's own lines stays current."""
    live, inner = set(), []

    def own(x):
        return [x] if isinstance(x, LineBuffer) else list(getattr(x, "lines", ()))

    def walk(obj):
        for c in getattr(obj, "_ql_children", ()):
            if c is obj:
                continue
            inner.extend(own(c))
            walk(c)

    for st in strats:
        for c in getattr(st, "_ql_children", ()):
            if getattr(c, "_ql_kind", "") == "obs":
                continue
            live.update(id(x) for x in own(c))
            walk(c)
    for ln in inner:
        if id(ln) not in live and not isinstance(ln, FeedLineBuffer):
            ln._pos = functools.partial(_frozen_pos, ln)


class _ClockedLine(LineBuffer):
    """a coupler's line on a clock other than its source's: in next mode the source's last value at or before each
    bar of that clock (backtrader's coupler takes the source's value whenever the source has grown), in vectorised
    mode NaN (see _couple)"""

    def __init__(self, src, clock):
        super().__init__(clock, minperiod=src._minperiod, name=getattr(src, "_name", ""))
        self._src = src
        _register(self)

    def _ql_compute(self):
        self.arr[:] = np.nan if _ql_runonce() else _aligned(self._src, self.clock)


def _coupler_clock(obj, clock_obj=None):
    """the clock backtrader's coupler runs on (lineiterator.LinesCoupler): the one given (ind(data0)); for a single
    line, and for a data feed, the owner's; for an indicator its data's - and when that data is a resampled copy of
    another data of the run (backtrader resamples a clone of a data it already has, and the coupler takes the
    clone's .data) that other data's"""
    if clock_obj is not None:
        return _as_line(clock_obj).clock
    if isinstance(obj, LineBuffer) or getattr(obj, "_ql_feed", False):
        return _owner_clock()
    datas = getattr(obj, "__dict__", {}).get("datas") or []
    d0 = datas[0] if datas else None
    if getattr(d0, "_ql_resampled", False) and any(d0.data is x for x in _Ctx.datas):
        return _as_line(d0.data.lines[0]).clock
    return None


def _couple(obj, clock_obj=None):
    """backtrader's LinesCoupler (ind(), data.close(), ind(data0)): the object on the coupler's clock (_coupler_clock).
    backtrader computes couplers only in next mode - runonce=False, exactbars, a resampled, replayed or live data, a
    Heikin-Ashi indicator - and in its default vectorised mode leaves them NaN from the first bar to the last (its
    source says so: "Will only work when runonce=False"). On its source's own clock the coupler is the object itself
    in next mode and an object with the same lines, all NaN, in vectorised mode; on another clock its lines are
    _ClockedLine."""
    target = _coupler_clock(obj, clock_obj)
    if isinstance(obj, LineBuffer):
        if target is not None and target is not obj.clock:
            return _ClockedLine(obj, target)
        return _CoupledLine(obj) if _ql_runonce() else obj
    lines = list(obj.lines)
    other = target is not None and any(ln.clock is not target for ln in lines)
    if not other and not _ql_runonce():
        return obj
    names = list(obj.lines.getlinealiases())
    cp = object.__new__(_CoupledSeries)
    object.__setattr__(cp, "lines", Lines([_ClockedLine(ln, target) if other else _CoupledLine(ln) for ln in lines],
                                          names))
    object.__setattr__(cp, "l", cp.lines)
    for k in ("p", "params", "plotinfo", "plotlines"):
        if hasattr(obj, k):
            object.__setattr__(cp, k, getattr(obj, k))
    return cp


def _now(x):
    return x._cur() if _is_line(x) else x


def And(*args):
    if _Ctx.stage == 2:
        return all(bool(_now(a)) for a in args)
    return LineFunc(lambda *v: np.logical_and.reduce(np.broadcast_arrays(*[np.asarray(x, dtype=float) != 0 for x in v])),
                    *args)


def Or(*args):
    if _Ctx.stage == 2:
        return any(bool(_now(a)) for a in args)
    return LineFunc(lambda *v: np.logical_or.reduce(np.broadcast_arrays(*[np.asarray(x, dtype=float) != 0 for x in v])),
                    *args)


def If(cond, a, b):
    if _Ctx.stage == 2:
        return _now(a) if _now(cond) else _now(b)
    return LineFunc(lambda c, x, y: np.where(np.asarray(c, dtype=float) != 0, x, y), cond, a, b)


def Max(*args):
    if _Ctx.stage == 2:
        return max(_now(a) for a in args)
    return LineFunc(lambda *v: np.maximum.reduce(np.broadcast_arrays(*[np.asarray(x, dtype=float) for x in v])),
                    *args)


def Min(*args):
    if _Ctx.stage == 2:
        return min(_now(a) for a in args)
    return LineFunc(lambda *v: np.minimum.reduce(np.broadcast_arrays(*[np.asarray(x, dtype=float) for x in v])),
                    *args)


def Sum(*args):
    if _Ctx.stage == 2:
        return math.fsum(_now(a) for a in args)
    return LineFunc(lambda *v: sum(np.asarray(x, dtype=float) for x in v), *args)


def Any(*args):
    return Or(*args)


def All(*args):
    return And(*args)


def Cmp(a, b):
    if _Ctx.stage == 2:
        x, y = _now(a), _now(b)
        return (x > y) - (x < y)
    return LineFunc(lambda x, y: np.sign(np.asarray(x, dtype=float) - y), a, b)


def CmpEx(a, b, r1, r2, r3):
    if _Ctx.stage == 2:
        x, y = _now(a), _now(b)
        return _now(r1) if x < y else (_now(r2) if x == y else _now(r3))
    return LineFunc(lambda x, y, p, q, s: np.where(x < y, p, np.where(x == y, q, s)), a, b, r1, r2, r3)


def DivByZero(x, y, zero=0.0):
    if _Ctx.stage == 2:
        b = _now(y)
        return _now(x) / b if b else zero
    return LineFunc(lambda p, q: np.where(np.asarray(q, dtype=float) != 0, _div(p, q), zero), x, y)


def DivZeroByZero(x, y, single=float("inf"), dual=0.0):
    if _Ctx.stage == 2:
        a, b = _now(x), _now(y)
        return a / b if b else (dual if not a else single)
    return LineFunc(lambda p, q: np.where(np.asarray(q, dtype=float) != 0, _div(p, q),
                                          np.where(np.asarray(p, dtype=float) == 0, dual, single)), x, y)


def Logic(*args):
    return And(*args)


def _register(obj):
    if _Ctx.stage == 2:
        obj._ql_compute()
        return
    _Ctx.registry.append(obj)
    own = _owner()
    if own is not None:
        own._ql_children.append(obj)


LineBuffer._ql_compute_all = LineBuffer._ql_compute


def _bind_line(old, value):
    """the line an assignment `lines.x = value` leaves: a copy of value (backtrader binds value to the object's own
    line, lineseries.py LineAlias.__set__, so what next() writes into the line stays there - a Supertrend that starts
    as `lines.st = data.close` and is overwritten bar by bar leaves the close alone), with the longer of the two
    minimum periods when the line already had one (its data's, or one added before the assignment), as the binding
    keeps it in the line and leaves value's own"""
    new = _as_line(value)
    if old is new:
        return new
    cp = LineDelay(new, 0)
    if old is not None and old._minperiod > cp._minperiod:
        cp._minperiod = old._minperiod
    return cp


class Lines:
    """the lines of a LineSeries by name and position; assigning a line binds the name to it"""

    def __init__(self, lines, names):
        object.__setattr__(self, "_lines", list(lines))
        object.__setattr__(self, "_names", list(names))

    def __getattr__(self, name):
        names = object.__getattribute__(self, "_names")
        if name in names:
            return object.__getattribute__(self, "_lines")[names.index(name)]
        if name.startswith("line") and name[4:].isdigit():
            return object.__getattribute__(self, "_lines")[int(name[4:])]
        raise AttributeError(f"no line named {name}")

    def __setattr__(self, name, value):
        names = self._names
        if name in names:
            i = names.index(name)
            if _is_line(value):
                self._lines[i] = _bind_line(self._lines[i], value)
            else:
                self._lines[i].arr[:] = value
            return
        object.__setattr__(self, name, value)

    def __getitem__(self, i):
        return self._lines[i]

    def __setitem__(self, i, value):
        self._lines[i] = _bind_line(self._lines[i], value)

    def __len__(self):
        return len(self._lines)

    def __iter__(self):
        return iter(self._lines)

    def getlinealiases(self):
        return tuple(self._names)

    def getlinealias(self, i):
        return self._names[i]

    def size(self):
        return len(self._lines)

    def fullsize(self):
        return len(self._lines)

    def itersize(self):
        return iter(self._lines)


class LineSeries(MetaBase, LineRoot):
    """an object with lines: data feeds, indicators, strategies, observers"""
    plotinfo = PlotInfo()
    plotlines = PlotInfo()
    alias = ()

    def _ql_make_lines(self, clock):
        names = list(self._ql_lines)
        object.__setattr__(self, "lines", Lines([LineBuffer(clock, name=n) for n in names], names))
        self.l = self.lines

    @property
    def line(self):
        return self.lines[0]

    def __getattr__(self, name):
        if name.startswith("__") or name in ("lines", "l"):
            raise AttributeError(name)
        try:
            lines = object.__getattribute__(self, "lines")
        except AttributeError:
            raise AttributeError(name) from None
        if name in lines._names:
            return getattr(lines, name)
        if name.startswith("line") and name[4:].isdigit():
            return lines[int(name[4:])]
        own = lines.__dict__  # anything else a strategy set on its lines (self.lines.TR = {}) reads as self.TR
        if name in own:
            return own[name]
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def __setattr__(self, name, value):
        # backtrader binds only through its Lines class (self.lines.x = ..., LineAlias.__set__); on an indicator or
        # strategy self.x = ... is a plain attribute even when x names one of its lines - the line stays unset and
        # self.x reads the object assigned. The shim's own classes bind either way.
        lines = self.__dict__.get("lines")
        if lines is not None and name in lines._names and _is_line(value) and \
                type(self).__module__.split(".")[0] in ("backtrader", "quantrolean_shims"):
            setattr(lines, name, value)
            return
        object.__setattr__(self, name, value)

    def _cur(self):
        return self.lines[0][0]

    def __getitem__(self, ago):
        return self.lines[0][ago]

    def __setitem__(self, ago, value):
        self.lines[0][ago] = value

    def __len__(self):
        return len(self.lines[0])

    def __call__(self, ago=None, line=-1):
        """ago None or a line object: this object (line -1) or one of its lines (index or name) coupled to the
        owner's clock (see _couple); a number: line (0 for -1) delayed by ago bars"""
        if ago is None or isinstance(ago, LineRoot):
            target = self if line == -1 else (getattr(self.lines, line) if isinstance(line, str) else self.lines[line])
            return target if _Ctx.stage == 2 else _couple(target, ago)
        return (getattr(self.lines, line) if isinstance(line, str) else self.lines[max(line, 0)])(ago)

    @property
    def array(self):
        return self.lines[0].arr

    def get(self, ago=0, size=1):
        return self.lines[0].get(ago, size)

    def buflen(self):
        return self.lines[0].buflen()

    def size(self):
        return len(self.lines)

    def fullsize(self):
        return len(self.lines)

    def getlinealiases(self):
        return self.lines.getlinealiases()

    @property
    def _minperiod(self):
        return max((ln._minperiod for ln in self.lines), default=1)

    def setminperiod(self, minperiod):
        for ln in self.lines:
            ln._minperiod = minperiod

    def updateminperiod(self, minperiod):
        for ln in self.lines:
            ln._minperiod = max(ln._minperiod, minperiod)

    def addminperiod(self, minperiod):
        for ln in self.lines:
            ln._minperiod += minperiod - 1

    def incminperiod(self, minperiod):
        for ln in self.lines:
            ln._minperiod += minperiod


class _CoupledSeries(LineSeries):
    """the coupler of a multi-line object made while the run was vectorised (see _couple)"""


# ---------------------------------------------------------------------------------------------- data access
_DATA_LINE = {"close", "low", "high", "open", "volume", "openinterest", "datetime"}


class DataAccessMixin:
    """self.data, self.datas, self.data0, self.data_close, self.data1_high, self.dnames ..."""

    def _ql_data_attr(self, name):
        datas = self.__dict__.get("datas")
        if datas is None:
            raise AttributeError(name)
        if name == "data":
            return datas[0] if datas else None
        if name.startswith("data"):
            rest = name[4:]
            if rest.isdigit():
                i = int(rest)
                if i < len(datas):
                    return datas[i]
                raise AttributeError(name)
            head, sep, line = rest.partition("_")
            if sep and (head == "" or head.isdigit()):
                i = int(head) if head else 0
                if i < len(datas):
                    # backtrader sets data_<alias> / data_<n> for the data's lines only (lineiterator.py
                    # dopreinit): another name is missing on the object itself
                    d = datas[i]
                    lines = d.lines
                    if line.isdigit() and int(line) < len(lines):
                        return lines[int(line)]
                    if line in lines.getlinealiases():
                        return getattr(lines, line)
        raise AttributeError(name)


class DotDict(dict):
    """a dict whose keys are also attributes; a missing one is a KeyError, as in backtrader (so hasattr does not
    catch it either)"""

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return self[k]


def _compute_registry(registry):
    for obj in registry:
        obj._ql_compute()

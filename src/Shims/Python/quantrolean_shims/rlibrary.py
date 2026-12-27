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
"""The functions trading scripts in R call: R's own, time series (xts, zoo), prices (quantmod) and indicators (TTR).

Own code after the packages' public manual pages and the published formulas of the indicators. What only draws, prints, installs
or tests is in `rlang.SILENT` and answers NULL. Nothing here opens a file or a connection."""
from __future__ import annotations

import math
import re

import numpy as np

from .rlang import (DAY, FALSE, SILENT, TABLE, TRUE, Builtin, Closure, Env, L, Lang, RError, V, Call, Const, Sym, as_num, as_text, bound, chars, class_of, deparse, deparse_value, fn, frame, is_xts, join, lgl,
                    matrix, names_of, num, one_num, one_text, rows_at, series, stamp, subset, text_of, truth)

SILENT.update("""library require requireNamespace print cat message warning plot lines points abline legend title par layout pdf png jpeg svg dev.off dev.new dev.list
 graphics.off text axis box grid mtext hist barplot boxplot barChart chartSeries chart_Series candleChart lineChart addSMA addEMA addBBands addMACD addRSI addTA addADX addCCI addVo addATR
 addStoch addSAR addROC addLines addPoints add_TA add_SMA add_EMA add_BBands add_MACD add_RSI add_Vo add_ADX zoomChart zoom_Chart reChart chartTheme chart_theme chart.Posn chart.ME plot.ME
 chart.Reconcile chart.TimeSeries chart.CumReturns chart.Bar chart.Drawdown chart.RiskReturnScatter chart.RelativePerformance chart.Boxplot chart.Histogram charts.PerformanceSummary
 chart.forward chart.forward.training chart.Spread chart.Posn.Dygraph plot.zoo plot.xts plot_ly xyplot ggplot aes hPlot beanplot filled.contour textplot kable View str help browser install.packages
 install_github install_packages update.packages installed.packages Sys.setenv Sys.setlocale Sys.sleep setwd dir.create file.remove unlink gc options set.seed flush.console sourceCpp write.csv write.table write.zoo
 save saveRDS save.image dput sink registerDoMC registerDoParallel registerDoSEQ stopCluster makeCluster makePSOCKcluster setSymbolLookup setSymbolLookup.FI saveSymbols.days download.file
 Quandl.api_key setDefaults rstudioapi closeAllConnections warnings traceback debug undebug trace theme_set loadNamespace attachNamespace detach attach progress setTxtProgressBar txtProgressBar close checkBlotterUpdate
 adf.test kpss.test pp.test Box.test shapiro.test table.Drawdowns table.CalendarReturns table.AnnualizedReturns table.Stats table.Arbitrary table.DownsideRisk rug mosaicplot dygraph dyRangeSelector
 indexFormat<- tzone<- indexTZ<- tformat<- tclass<- indexClass<- Encoding quit q""".split())


def flat(x):
    """the plain columns of a value: rows x columns"""
    if isinstance(x, L):
        return np.column_stack([as_num(q) for q in x.v]) if len(x) else np.empty((0, 0))
    if x is None:
        raise RError("NULL where a series is needed")
    v = as_num(x)
    return V(v, "d", x.a).table() if x.dim else v.reshape(-1, 1)


def like(x, out, cols=None):
    """a result with the times of x"""
    out = np.asarray(out, float)
    if is_xts(x) and len(out) == len(x.index):
        return series(x.index, out, cols)
    if out.ndim == 1 or out.shape[1] == 1 and not cols:
        return num(out.ravel())
    return matrix(out, cols)


def one_col(x):
    m = flat(x)
    if m.shape[1] != 1:
        raise RError("ncol(x) > 1: a univariate series is needed")
    return m[:, 0]


def whole(n, default=None):
    v = one_num(n, default)
    if v is None or v != v:
        raise RError("invalid 'n'")
    return int(v)


# --- making and asking -------------------------------------------------------------------------------------------------------------

@fn("list(...)", "alist")
def _list(r, env, dots=()):
    ns = [k or "" for k, _ in dots]
    return L([v for _, v in dots], ns if any(ns) else None)


@fn("c(...)", "combine")
def _c(r, env, dots=()):
    parts = []
    for k, v in dots:
        if k and isinstance(v, V) and not is_xts(v):
            v = V(v.v, v.k, {**v.a, "names": [k] if len(v) == 1 else [f"{k}{i + 1}" for i in range(len(v))]})
        elif k and isinstance(v, (L, Closure, Builtin, Lang)):
            v = L([v], [k]) if not isinstance(v, L) else L(v.v, [f"{k}.{n}" if n else k for n in v.names or [""] * len(v)])
        parts.append(v)
    if parts and all(is_xts(p) for p in parts):
        return bound(parts, False)
    return join([V(p.v, p.k, {k: w for k, w in p.a.items() if k in ("names", "class", "levels")}) if isinstance(p, V) else p for p in parts])


@fn("vector(mode=, length=)")
def _vector(r, env, mode=None, length=None):
    n, m = whole(length, 0), one_text(mode, "logical")
    return L([None] * n) if m == "list" else chars([""] * n) if m == "character" else V(np.zeros(n), "l" if m == "logical" else "d")


for _name, _kind in (("numeric", "d"), ("double", "d"), ("integer", "i"), ("logical", "l"), ("character", "s")):
    TABLE[_name] = Builtin(_name, ["length="], lambda r, env, length=None, _k=_kind: chars([""] * whole(length, 0)) if _k == "s" else V(np.zeros(whole(length, 0)), _k))


@fn("length(x)", "nlevels")
def _length(r, env, x):
    return num(len(x) if isinstance(x, (V, L)) else 0 if x is None else len(x.vars) if isinstance(x, Env) else 1, "i")


@fn("lengths(x)")
def _lengths(r, env, x):
    return num([len(q) if isinstance(q, (V, L)) else 0 if q is None else 1 for q in x.v], "i")


@fn("names(x)", "ls.str")
def _names(r, env, x):
    n = names_of(x)
    return chars(["" if q is None else q for q in n]) if n else None


OHLC = {"open": "o", "high": "h", "low": "l", "close": "c", "volume": "v", "adjusted": "a", "adj close": "a", "adj.close": "a", "vol": "v", "last": "c", "price": "c"}


def renamed(x, names):
    """[RENAMED-PRICES] a table of prices whose columns are named anew: the author's file had them in another order, so every name gets the
    prices it says; None where the names agree with the columns"""
    def fields(q):
        q = [str(c or "").lower().strip() for c in q]
        return [OHLC.get(c) or OHLC.get(c.rpartition(".")[2]) for c in q]
    have = x.names if isinstance(x, L) else x.a.get("cols") if is_xts(x) else None
    if not have or not names:
        return None
    is_, want = fields(have), fields(names)
    if len({"o", "h", "l", "c"} & set(is_)) < 4 or len({"o", "h", "l", "c"} & set(want)) < 3 or len(have) == len(names) and all(a == b or a is None or b is None or b not in is_ or {a, b} == {"c", "a"} for a, b in zip(is_, want)):
        return None
    at = [is_.index(w) if w in is_ else next((i for i, h in enumerate(have) if w is None and is_[i] is None and re.search("date|time|stamp|gmt", str(n).lower())), None) for n, w in zip(names, want)]
    if isinstance(x, L):
        none = V(np.full(len(x.v[0]), np.nan), "d")
        return L([x.v[i] if i is not None else none for i in at], names, dict(x.a))
    m = x.table()
    m = np.column_stack([m[:, i] if i is not None else np.full(len(m), np.nan) for i in at])
    return V(m.T.ravel(), x.k, {**x.a, "dim": m.shape, "cols": names})


@fn("names<-(x, value)", "setNames")
def _set_names(r, env, x, value):
    n = list(as_text(value)) if value is not None else None
    if (y := renamed(x, n)) is not None:
        return y
    if isinstance(x, L):
        return L(x.v, n + [None] * (len(x) - len(n)) if n else None, dict(x.a))
    return V(x.v, x.k, {**x.a, ("cols" if is_xts(x) else "names"): n})


@fn("colnames(x, ...)")
def _colnames(r, env, x, dots=()):
    n = x.names if isinstance(x, L) else x.a.get("cols") if isinstance(x, V) else None
    return chars(n) if n else None


@fn("colnames<-(x, value)")
def _set_colnames(r, env, x, value):
    if isinstance(x, L):
        return _set_names(r, env, x, value)
    n = list(as_text(value)) if value is not None else None
    if (y := renamed(x, n)) is not None:
        return y
    if n and x.dim and len(n) != x.dim[1]:
        raise RError("length of 'dimnames' not equal to array extent")
    return V(x.v, x.k, {**x.a, "cols": n})


@fn("rownames(x, ...)", "row.names")
def _rownames(r, env, x, dots=()):
    n = x.a.get("rows") if isinstance(x, (V, L)) else None
    return chars(n) if n else None


@fn("rownames<-(x, value)", "row.names<-")
def _set_rownames(r, env, x, value):
    a = {**x.a, "rows": list(as_text(value)) if value is not None else None}
    return L(x.v, x.names, a) if isinstance(x, L) else V(x.v, x.k, a)


@fn("dimnames(x)")
def _dimnames(r, env, x):
    return L([_rownames(r, env, x), _colnames(r, env, x)])


@fn("dimnames<-(x, value)")
def _set_dimnames(r, env, x, value):
    return V(x.v, x.k, {**x.a, "rows": list(as_text(value.v[0])) if value and value.v[0] is not None else None, "cols": list(as_text(value.v[1])) if value and value.v[1] is not None else None})


def shape(x):
    if isinstance(x, L):
        return (len(x.v[0]) if x.v and isinstance(x.v[0], (V, L)) else 0, len(x)) if x.frame else None
    return x.dim if isinstance(x, V) else None


@fn("dim(x)")
def _dim(r, env, x):
    d = shape(x)
    return num(d, "i") if d else None


@fn("dim<-(x, value)")
def _set_dim(r, env, x, value):
    return V(x.v, x.k, {"dim": tuple(int(q) for q in value.v)} if value is not None else {})


@fn("nrow(x)")
def _nrow(r, env, x):
    d = shape(x)
    return num(d[0], "i") if d else None


@fn("ncol(x)")
def _ncol(r, env, x):
    d = shape(x)
    return num(d[1], "i") if d else None


@fn("NROW(x)")
def _nrow2(r, env, x):
    d = shape(x)
    return num(d[0] if d else 0 if x is None else len(x), "i")


@fn("NCOL(x)")
def _ncol2(r, env, x):
    d = shape(x)
    return num(d[1] if d else 1, "i")


@fn("class(x)", "oldClass", "tclass", "indexClass")
def _class(r, env, x):
    return chars(class_of(x))


@fn("class<-(x, value)", "oldClass<-")
def _set_class(r, env, x, value):
    c = list(as_text(value)) if value is not None else None
    if isinstance(x, Env):
        x.a["class"] = c
        return x
    if isinstance(x, L):
        return L(x.v, x.names, {**x.a, "class": c or []})
    if c and c[0] in ("numeric", "character", "logical", "integer"):
        return V(as_text(x) if c[0] == "character" else as_num(x), {"numeric": "d", "character": "s", "logical": "l", "integer": "i"}[c[0]], {k: w for k, w in x.a.items() if k != "class"})
    return V(x.v, x.k, {**x.a, "class": c or []})


@fn("unclass(x)")
def _unclass(r, env, x):
    return L(x.v, x.names) if isinstance(x, L) else V(x.v, x.k, {k: w for k, w in x.a.items() if k not in ("class", "levels")}) if isinstance(x, V) else x


@fn("inherits(x, what, which=)", "is")
def _inherits(r, env, x, what, which=None):
    return lgl(any(q in class_of(x) for q in as_text(what)))


@fn("attr(x, which, exact=)")
def _attr(r, env, x, which, exact=None):
    w = one_text(which)
    if w == "names":
        return _names(r, env, x)
    if w == "class":
        return chars(class_of(x))
    q = (x.a.get("own") or {}).get(w) if isinstance(x, (V, L, Closure, Env)) else None
    return q


@fn("attr<-(x, which, value)")
def _set_attr(r, env, x, which, value):
    w = one_text(which)
    if w in ("names", "class", "dim", "dimnames"):
        return r.call(TABLE[w + "<-"], [(None, x), ("value", value)], env)
    own = {**(x.a.get("own") or {}), w: value}
    if isinstance(x, (Closure, Env)):
        x.a["own"] = own
        return x
    return L(x.v, x.names, {**x.a, "own": own}) if isinstance(x, L) else V(x.v, x.k, {**x.a, "own": own})


@fn("structure(.Data, ...)")
def _structure(r, env, _Data, dots=()):
    x = _Data
    for k, v in dots:
        x = _set_attr(r, env, x, chars([k]), v)
    return x


@fn("attributes(x)")
def _attributes(r, env, x):
    own = (x.a.get("own") or {}) if isinstance(x, (V, L)) else {}
    return L(own.values(), own.keys()) if own else None


@fn("attributes<-(x, value)")
def _set_attributes(r, env, x, value):
    return x


def _tests():
    def is_(name, f):
        TABLE[name] = Builtin(name, ["x", "..."], lambda r, env, x, dots=(): lgl(bool(f(x))))
    is_("is.null", lambda x: x is None)
    is_("is.function", lambda x: isinstance(x, (Closure, Builtin)))
    is_("is.list", lambda x: isinstance(x, L))
    is_("is.vector", lambda x: isinstance(x, (V, L)) and not (isinstance(x, V) and x.dim))
    is_("is.atomic", lambda x: isinstance(x, V))
    is_("is.character", lambda x: isinstance(x, V) and x.k == "s")
    is_("is.numeric", lambda x: isinstance(x, V) and x.k in "id" and "levels" not in x.a)
    is_("is.logical", lambda x: isinstance(x, V) and x.k == "l")
    is_("is.integer", lambda x: isinstance(x, V) and x.k == "i")
    is_("is.data.frame", lambda x: isinstance(x, L) and x.frame)
    is_("is.matrix", lambda x: isinstance(x, V) and x.dim is not None)
    is_("is.environment", lambda x: isinstance(x, Env))
    is_("is.factor", lambda x: isinstance(x, V) and "levels" in x.a)
    is_("is.xts", is_xts)
    is_("is.zoo", is_xts)
    is_("is.timeBased", lambda x: isinstance(x, V) and x.a.get("class", [""])[0] in ("Date", "POSIXct"))
    is_("timeBased", lambda x: isinstance(x, V) and x.a.get("class", [""])[0] in ("Date", "POSIXct"))
    is_("is.name", lambda x: isinstance(x, Lang) and isinstance(x.node, Sym))
    is_("is.call", lambda x: isinstance(x, Lang) and isinstance(x.node, Call))
    is_("isTRUE", lambda x: isinstance(x, V) and x.k == "l" and len(x) == 1 and x.v[0] == 1)
    is_("isFALSE", lambda x: isinstance(x, V) and x.k == "l" and len(x) == 1 and x.v[0] == 0)
    is_("is.strategy", lambda x: isinstance(x, Env) and "strategy" in x.a.get("class", ()))
    is_("file.exists", lambda x: True)
    is_("dir.exists", lambda x: True)
    is_("interactive", lambda x: False)
    TABLE["interactive"] = Builtin("interactive", ["..."], lambda r, env, dots=(): FALSE)


_tests()


@fn("is.na(x)", "is.nan")
def _is_na(r, env, x):
    if x is None:
        return V(np.empty(0), "l")
    if isinstance(x, L):
        if x.frame:
            return matrix(np.column_stack([_is_na(r, env, q).v for q in x.v]), x.names, None, "l")
        return lgl([isinstance(q, V) and len(q) == 1 and (q.v[0] is None or q.v[0] != q.v[0]) for q in x.v])
    if not isinstance(x, V):
        return FALSE
    v = np.array([q is None for q in x.v], float) if x.k == "s" else np.isnan(x.v).astype(float)
    return V(v, "l", {k: w for k, w in x.a.items() if k not in ("levels",) and not (k == "class" and x.index is None)})


@fn("is.na<-(x, value)")
def _set_is_na(r, env, x, value):
    from .rlang import assign_at
    return assign_at(x, [value], lgl(math.nan))


@fn("is.finite(x)")
def _is_finite(r, env, x):
    return V(np.isfinite(as_num(x)).astype(float), "l", {k: w for k, w in x.a.items() if k not in ("levels", "class") or x.index is not None})


@fn("is.infinite(x)")
def _is_infinite(r, env, x):
    return V(np.isinf(as_num(x)).astype(float), "l", {k: w for k, w in x.a.items() if k not in ("levels", "class") or x.index is not None})


@fn("anyNA(x, ...)")
def _any_na(r, env, x, dots=()):
    return lgl(bool((_is_na(r, env, x).v == 1).any()))


# --- turning one thing into another ------------------------------------------------------------------------------------------------

@fn("as.numeric(x, ...)", "as.double")
def _as_numeric(r, env, x=None, dots=()):
    return num(as_num(x).copy())


@fn("as.integer(x, ...)")
def _as_integer(r, env, x=None, dots=()):
    return num(np.trunc(as_num(x)), "i")


@fn("as.character(x, ...)")
def _as_character(r, env, x=None, dots=()):
    if isinstance(x, Lang) and isinstance(x.node, Call):
        return chars([deparse(x.node.fn), *(deparse(v) for _, v in x.node.args)])
    return chars(as_text(x))


@fn("as.logical(x, ...)")
def _as_logical(r, env, x=None, dots=()):
    if x is not None and x.k == "s":
        return lgl([{"TRUE": 1.0, "true": 1.0, "T": 1.0, "FALSE": 0.0, "false": 0.0, "F": 0.0}.get(q, math.nan) for q in x.v])
    v = as_num(x)
    return lgl(np.where(np.isnan(v), np.nan, (v != 0).astype(float)))


@fn("as.vector(x, mode=)", "drop", "as.array")
def _as_vector(r, env, x, mode=None):
    if one_text(mode) == "list":
        return _as_list(r, env, x)
    return V(x.v if "levels" not in x.a else as_text(x), x.k if "levels" not in x.a else "s") if isinstance(x, V) else x


@fn("as.name(x)", "as.symbol")
def _as_name(r, env, x):
    return Lang(Sym(one_text(x)))


@fn("as.function(x, ...)")
def _as_function(r, env, x, dots=()):
    return x


@fn("call(name, ...)", "as.call")
def _call(r, env, name, dots=()):
    if isinstance(name, L):
        return Lang(Call(name.v[0].node if isinstance(name.v[0], Lang) else Const(name.v[0]), [(k or None, v.node if isinstance(v, Lang) else Const(v)) for k, v in list(zip(name.names or [None] * len(name), name.v))[1:]]))
    return Lang(Call(Sym(one_text(name)), [(k, v.node if isinstance(v, Lang) else Const(v)) for k, v in dots]))


@fn("as.list(x, ...)")
def _as_list(r, env, x=None, dots=()):
    if isinstance(x, L):
        return L(x.v, x.names)
    if isinstance(x, Env):
        return L(x.vars.values(), x.vars.keys())
    if x is None:
        return L()
    if is_xts(x):
        return L([subset(x, [V(np.zeros(0), "d"), num(i + 1.0)]) if False else series(x.index, x.table()[:, i], [x.a["cols"][i]] if x.a.get("cols") else None, x.k) for i in range(x.dim[1])], x.a.get("cols"))
    a = {k: w for k, w in x.a.items() if k in ("class", "levels")}
    return L([V(x.v[i:i + 1], x.k, dict(a)) for i in range(len(x))], x.a.get("names"))


@fn("unlist(x, recursive=, use.names=)")
def _unlist(r, env, x=None, recursive=None, use_names=None):
    if not isinstance(x, L):
        return x

    def leaves(q, name):
        if isinstance(q, L):
            for i, v in enumerate(q.v):
                n = (q.names or [None] * len(q))[i]
                yield from leaves(v, f"{name}.{n}" if name and n else n or (f"{name}{i + 1}" if name and len(q) > 1 else name))
        elif q is not None:
            yield name, q
    parts = list(leaves(x, None))
    if any(not isinstance(q, V) for _, q in parts):
        return L([q for _, q in parts], [n or "" for n, _ in parts])
    out = join([V(as_text(q) if "levels" in q.a else q.v, "s" if "levels" in q.a else q.k, {"class": q.a["class"]} if q.a.get("class", [""])[0] in ("Date", "POSIXct") else {}) for _, q in parts])
    if out is not None and use_names is None and any(n for n, _ in parts):
        ns = []
        for n, q in parts:
            own = q.a.get("names")
            ns += [f"{n}.{o}" if n and o else n or o or "" for o in own] if own else [n or ""] if len(q) == 1 else [f"{n}{i + 1}" if n else "" for i in range(len(q))]
        out = V(out.v, out.k, {**out.a, "names": ns})
    return out


@fn("data.frame(..., stringsAsFactors=, check.names=, row.names=, check.rows=)", "tibble", "as_tibble", "data_frame", "as.data.table", "data.table")
def _data_frame(r, env, dots=(), stringsAsFactors=None, check_names=None, row_names=None, check_rows=None):
    out, rows = {}, None
    for k, v in dots:
        if isinstance(v, L):
            for n, q in zip(v.names or [f"V{i + 1}" for i in range(len(v))], v.v):
                out[n if n not in out else f"{n}.{len(out)}"] = q
            rows = rows or v.a.get("rows")
        elif isinstance(v, V) and v.dim:
            m = v.table()
            for i in range(m.shape[1]):
                out[(v.a["cols"][i] if v.a.get("cols") else k if k and m.shape[1] == 1 else f"{k + '.' if k else 'X'}{i + 1}")] = V(m[:, i], v.k)
            rows = rows or v.a.get("rows") or (list(as_text(index_of(v))) if is_xts(v) else None)
        elif v is not None:
            out[k or f"V{len(out) + 1}"] = v if isinstance(v, V) else chars([deparse_value(v)])
    n = max((len(v) for v in out.values()), default=0)
    out = {k: v if len(v) == n or not len(v) else V(np.resize(v.v, n), v.k, {q: w for q, w in v.a.items() if q != "names"}) for k, v in out.items()}
    return frame(out, list(as_text(row_names)) if row_names is not None and row_names.k == "s" else rows if rows and len(rows) == n else None)


@fn("as.data.frame(x, ...)")
def _as_data_frame(r, env, x, dots=()):
    return x if isinstance(x, L) and x.frame else _data_frame(r, env, [(None, x)])


@fn("matrix(data=, nrow=, ncol=, byrow=, dimnames=)")
def _matrix(r, env, data=None, nrow=None, ncol=None, byrow=None, dimnames=None):
    d = data if data is not None else lgl(math.nan)
    if isinstance(d, L):
        d = _unlist(r, env, d)
    n, k = one_num(nrow), one_num(ncol)
    if n is None and k is None:
        n, k = len(d), 1
    elif n is None:
        n = math.ceil(len(d) / k)
    elif k is None:
        k = math.ceil(len(d) / n)
    n, k = int(n), int(k)
    v = np.resize(d.v, n * k) if len(d) else np.full(n * k, np.nan)
    m = v.reshape(n, k) if truth(byrow) else v.reshape(k, n).T
    rows, cols = (None, None) if dimnames is None else (list(as_text(q)) if q is not None else None for q in dimnames.v)
    return matrix(m, cols, rows, d.k)


@fn("as.matrix(x, ...)", "data.matrix")
def _as_matrix(r, env, x, dots=()):
    if isinstance(x, L):
        s = any(q.k == "s" for q in x.v)
        return matrix(np.column_stack([as_text(q) if s else as_num(q) for q in x.v]), x.names, x.a.get("rows"), "s" if s else "d")
    if x.dim:
        return V(x.v, x.k, {"dim": x.dim, "cols": x.a.get("cols"), "rows": x.a.get("rows")})
    return matrix(x.v.reshape(-1, 1), None, x.a.get("names"), x.k)


@fn("t(x)")
def _t(r, env, x):
    m = _as_matrix(r, env, x)
    if isinstance(x, V) and not x.dim:
        return matrix(m.table().T, x.a.get("names"), None, x.k)
    return matrix(m.table().T, m.a.get("rows"), m.a.get("cols"), m.k)


@fn("diag(x, ...)")
def _diag(r, env, x, dots=()):
    return num(np.diag(x.table())) if x.dim else matrix(np.eye(whole(x)) if len(x) == 1 else np.diag(x.v))


@fn("solve(a, b=)")
def _solve(r, env, a, b=None):
    return matrix(np.linalg.inv(flat(a))) if b is None else num(np.linalg.solve(flat(a), flat(b)).ravel())


@fn("cbind(..., deparse.level=, all=, fill=)", "merge", "merge.xts", "merge.zoo", "cbind.xts", "bind_cols")
def _cbind(r, env, dots=(), deparse_level=None, all=None, fill=None):
    names = [k for k, _ in dots]
    parts = [v for _, v in dots]
    if parts and isinstance(parts[0], L) and not parts[0].frame:
        names, parts = list(parts[0].names or [None] * len(parts[0])) + names[1:], parts[0].v + parts[1:]
    keep = [i for i, k in enumerate(names) if k not in ("join", "suffixes", "retside", "by")]
    how = next((one_text(p) for k, p in zip(names, parts) if k == "join"), "outer")
    if all is not None and (as_num(all) == 0).all():
        how = "inner"
    elif all is not None and len(all) > 1 and all.v[0] == 1 and all.v[1] == 0:
        how = "left"
    if how == "left" and len(keep) > 1 and is_xts(parts[keep[0]]):
        a = parts[keep[0]]
        rest = [rows_at(p, np.flatnonzero(np.isin(p.index, a.index))) if is_xts(p) else p for p in (parts[i] for i in keep[1:])]
        return bound([a, *rest], True, [names[i] for i in keep])
    return bound([parts[i] for i in keep], True, [names[i] for i in keep], how)


@fn("rbind(..., deparse.level=, stringsAsFactors=)", "rbind.xts", "bind_rows", "rbind.data.frame")
def _rbind(r, env, dots=(), deparse_level=None, stringsAsFactors=None):
    return bound([v for _, v in dots], False, [k for k, _ in dots])


@fn("expand.grid(...)")
def _expand_grid(r, env, dots=()):
    items = [(k, v) for k, v in dots if isinstance(v, V)] if not (dots and isinstance(dots[0][1], L)) else list(zip(dots[0][1].names, dots[0][1].v))
    n, out, step = int(np.prod([len(v) for _, v in items])), {}, 1
    for i, (k, v) in enumerate(items):
        out[k or f"Var{i + 1}"] = V(np.resize(np.repeat(v.v, step), n), v.k)
        step *= len(v)
    return frame(out)


# --- sequences and choices ---------------------------------------------------------------------------------------------------------

@fn("rep(x, times=, each=, length.out=, ...)", "rep_len", "rep.int")
def _rep(r, env, x, times=None, each=None, length_out=None, dots=()):
    if isinstance(x, L):
        return L(x.v * whole(times, 1), None)
    v = np.repeat(x.v, whole(each)) if each is not None else x.v
    if length_out is not None:
        v = np.resize(v, whole(length_out))
    elif times is not None:
        t = as_num(times).astype(int)
        v = np.repeat(v, t) if len(t) > 1 else np.tile(v, t[0])
    return V(v, x.k, {k: w for k, w in x.a.items() if k in ("class", "levels")})


STEP = {"day": DAY, "days": DAY, "week": 7 * DAY, "weeks": 7 * DAY, "hour": 3600, "hours": 3600, "min": 60, "mins": 60, "sec": 1, "secs": 1}


@fn("seq(from=, to=, by=, length.out=, along.with=, ...)", "seq.int", "seq.Date")
def _seq(r, env, from_=None, to=None, by=None, length_out=None, along_with=None, dots=(), **kw):
    a = kw.get("from", from_)
    if along_with is not None:
        return num(np.arange(1.0, len(along_with) + 1), "i")
    cls = a.a.get("class") if isinstance(a, V) and a.a.get("class") else None
    if cls and by is not None and by.k == "s":
        m = re.match(r"(-?\d+)?\s*(\w+)", by.v[0])
        q, u = int(m[1] or 1), m[2]
        unit = DAY if cls[0] == "Date" else 1
        x0, x1 = a.v[0] * unit, one_num(to, math.inf) * unit
        n = whole(length_out, 10 ** 6)
        if u in STEP:
            out = x0 + np.arange(min(n, int((x1 - x0) // (q * STEP[u])) + 1 if x1 < math.inf else n)) * q * STEP[u]
        else:
            months = q * {"month": 1, "months": 1, "quarter": 3, "year": 12, "years": 12}[u]
            d = np.datetime64(int(x0), "s")
            base, day = d.astype("M8[M]"), (d.astype("M8[D]") - d.astype("M8[M]").astype("M8[D]"))
            out = []
            while len(out) < n:
                s = float((base + len(out) * months).astype("M8[D]").__add__(day).astype("M8[s]").astype(np.int64))
                if s > x1:
                    break
                out.append(s)
        return V(np.array(out, float) / unit, "d", {"class": cls})
    if a is not None and to is None and by is None and length_out is None:
        n = whole(a) if len(a) == 1 else len(a)
        return num(np.arange(1.0, n + 1), "i")
    x0 = one_num(a)
    n = whole(length_out) if length_out is not None else None
    if n is not None:
        if by is not None:
            out = (x0 if x0 is not None else 1.0) + np.arange(n) * one_num(by)
        elif to is not None:
            out = np.linspace(x0 if x0 is not None else one_num(to) - n + 1, one_num(to), n)
        else:
            out = (x0 if x0 is not None else 1.0) + np.arange(n)
    else:
        x0, x1 = 1.0 if x0 is None else x0, one_num(to, 1.0)
        s = one_num(by) if by is not None else (1.0 if x1 >= x0 else -1.0)
        if s == 0 or (x1 - x0) / s < 0:
            raise RError("wrong sign in 'by' argument")
        out = x0 + np.arange(int(math.floor((x1 - x0) / s + 1e-10)) + 1) * s
    return V(out, "i" if a is None or a.k == "i" and (by is None or by.k == "i") else "d", {"class": cls} if cls else {})


TABLE["seq_len"] = Builtin("seq_len", ["length.out"], lambda r, env, length_out: num(np.arange(1.0, whole(length_out) + 1), "i"))
TABLE["seq_along"] = Builtin("seq_along", ["x"], lambda r, env, x: num(np.arange(1.0, (len(x) if x is not None else 0) + 1), "i"))


@fn("rev(x)")
def _rev(r, env, x):
    if isinstance(x, L):
        return L(x.v[::-1], x.names[::-1] if x.names else None)
    return V(x.v[::-1], x.k, {"class": x.a["class"]} if x.a.get("class") and not x.dim else {})


def ranked(v, down=False):
    if v.dtype == object:
        i = sorted((j for j in range(len(v)) if v[j] is not None), key=lambda j: v[j], reverse=down)
        return np.array(i + [j for j in range(len(v)) if v[j] is None], int)
    n = np.isnan(v)
    i = np.flatnonzero(~n)
    return np.concatenate([i[np.argsort(-v[i] if down else v[i], kind="stable")], np.flatnonzero(n)])


@fn("order(..., decreasing=, na.last=, method=)")
def _order(r, env, dots=(), decreasing=None, na_last=None, method=None):
    down = truth(decreasing)
    i = np.arange(len(dots[0][1]))
    for _, x in reversed(dots):
        v = as_text(x) if x.k == "s" else x.v
        i = i[ranked(v[i], down)]
    return num(i + 1.0, "i")


@fn("sort(x, decreasing=, na.last=, ...)")
def _sort(r, env, x, decreasing=None, na_last=None, dots=()):
    v = x.v
    i = ranked(v, truth(decreasing))
    i = i[[q is not None and q == q for q in v[i]]] if len(i) else i
    a = {k: w for k, w in x.a.items() if k in ("class", "levels")}
    if x.a.get("names"):
        a["names"] = [x.a["names"][q] for q in i]
    return V(v[i], x.k, a)


@fn("rank(x, ...)")
def _rank(r, env, x, dots=()):
    v = as_num(x)
    s = np.sort(v[~np.isnan(v)])
    return V((np.searchsorted(s, v, "left") + 1 + np.searchsorted(s, v, "right")) / 2, "d", {k: w for k, w in x.a.items() if k in ("names", "dim", "index", "cols", "class")})


@fn("unique(x, ...)")
def _unique(r, env, x, dots=()):
    if x is None or isinstance(x, L):
        return x
    seen, out = set(), []
    for i, q in enumerate(x.v):
        k = q if q is None or q == q else "nan"
        if k not in seen:
            seen.add(k)
            out.append(i)
    return V(x.v[out], x.k, {k: w for k, w in x.a.items() if k in ("class", "levels") and x.index is None})


@fn("duplicated(x, ...)")
def _duplicated(r, env, x, dots=()):
    seen, out = set(), []
    for q in x.v:
        out.append(float(q in seen))
        seen.add(q)
    return lgl(out)


@fn("which(x, arr.ind=, useNames=)")
def _which(r, env, x, arr_ind=None, useNames=None):
    v = as_num(x)
    i = np.flatnonzero((v == v) & (v != 0))
    ns = x.a.get("names") if isinstance(x, V) else None
    return V(i + 1.0, "i", {"names": [ns[q] for q in i]} if ns else {})


@fn("which.max(x)")
def _which_max(r, env, x):
    v = as_num(x)
    if not len(v) or np.isnan(v).all():
        return num(np.empty(0), "i")
    i = int(np.nanargmax(v))
    ns = x.a.get("names") if isinstance(x, V) else x.names
    return V(np.array([i + 1.0]), "i", {"names": [ns[i]]} if ns else {})


@fn("which.min(x)")
def _which_min(r, env, x):
    return _which_max(r, env, V(-as_num(x), "d", x.a))


@fn("match(x, table, nomatch=, ...)")
def _match(r, env, x, table, nomatch=None, dots=()):
    at = {q: i + 1.0 for i, q in reversed(list(enumerate(as_text(table))))}
    return num([at.get(q, one_num(nomatch, math.nan)) for q in as_text(x)], "i")


for _name, _op in (("union", lambda a, b: list(dict.fromkeys([*a, *b]))), ("intersect", lambda a, b: [q for q in dict.fromkeys(a) if q in set(b)]), ("setdiff", lambda a, b: [q for q in dict.fromkeys(a) if q not in set(b)])):
    def _set(r, env, x=None, y=None, _f=_op):
        s = "s" in (getattr(x, "k", ""), getattr(y, "k", ""))
        a, b = ((as_text(q) if s else as_num(q)) for q in (x, y))
        out = _f(list(a), list(b))
        return chars(out) if s else num(out)
    TABLE[_name] = Builtin(_name, ["x", "y"], _set)


@fn("ifelse(test, yes, no)", "if_else")
def _ifelse(r, env, test, yes, no):
    c = as_num(test)
    yes, no = (lgl(math.nan) if q is None else q for q in (yes, no))
    s = "s" in (yes.k, no.k)
    y, n = (np.resize(as_text(q) if s else q.v, len(c)) if len(q) else np.full(len(c), np.nan) for q in (yes, no))
    out = np.where(c == 1, y, n) if not s else np.array([a if q == 1 else b for q, a, b in zip(c, y, n)], object)
    out[np.isnan(c)] = None if s else np.nan
    return V(out if s else out.astype(float), "s" if s else yes.k if yes.k == no.k else "d", {k: w for k, w in test.a.items() if k != "levels"})


@fn("head(x, n=, ...)", "first")
def _head(r, env, x, n=None, dots=()):
    return ends(x, n, True)


@fn("tail(x, n=, ...)", "last")
def _tail(r, env, x, n=None, dots=()):
    return ends(x, n, False)


def ends(x, n, front, default=6):
    if x is None:
        return None
    size = shape(x)[0] if shape(x) else len(x)
    if n is not None and n.k == "s":
        m = re.match(r"(-?\d+)?\s*(\w+)", n.v[0])
        k, ep = int(m[1] or 1), period_ends(x.index, m[2])
        cut = ep[-1 - k] if not front and len(ep) > k else 0
        i = np.arange(cut, size) if not front else np.arange(0, ep[min(k, len(ep) - 1)])
    else:
        k = whole(n, default)
        k = max(size + k, 0) if k < 0 else min(k, size)
        i = np.arange(k) if front else np.arange(size - k, size)
    if shape(x):
        return rows_at(x, i) if isinstance(x, V) else subset(x, [num(i + 1.0), _missing()], False)
    return subset(x, [num(i + 1.0)])


def _missing():
    from .rlang import MISSING
    return MISSING


for _name, _front in (("first", True), ("last", False)):    # one row unless said otherwise
    TABLE[_name] = Builtin(_name, ["x", "n=", "..."], lambda r, env, x, n=None, dots=(), _f=_front: ends(x, n, _f, 1))


# --- numbers -----------------------------------------------------------------------------------------------------------------------

def _maths():
    def each(name, f, others=()):
        def g(r, env, x, dots=()):
            if isinstance(x, L):
                return L([g(r, env, q) for q in x.v], x.names, dict(x.a))
            with np.errstate(all="ignore"):
                return V(f(as_num(x)), "d", {k: w for k, w in x.a.items() if k not in ("levels", "class") or x.index is not None})
        for n in (name, *others):
            TABLE[n] = Builtin(n, ["x", "..."], g)
    for n in ("abs", "sqrt", "exp", "sign", "floor", "log10", "log2", "sin", "cos", "tan", "sinh", "cosh", "tanh", "log1p", "expm1", "trunc"):
        each(n, getattr(np, n))
    each("ceiling", np.ceil)
    for n in ("asin", "acos", "atan"):
        each(n, getattr(np, "arc" + n[1:]))

    def running(name, f):
        def g(r, env, x):
            m = flat(x)
            return V(f(m, axis=0).T.ravel(), "d", {k: w for k, w in x.a.items() if k not in ("levels", "names")})
        TABLE[name] = Builtin(name, ["x"], g)
    for n, f in (("cumsum", np.cumsum), ("cumprod", np.cumprod), ("cummax", np.maximum.accumulate), ("cummin", np.minimum.accumulate)):
        running(n, f)

    def over(name, f, empty):
        def g(r, env, dots=(), na_rm=None):
            parts = [v for _, v in dots if v is not None]
            if parts and all(isinstance(p, V) and p.k == "s" for p in parts):
                v = [q for p in parts for q in p.v if q is not None]
                return chars([min(v) if name == "min" else max(v)])
            v = np.concatenate([as_num(p).ravel() for p in parts] or [np.empty(0)])
            v = v[~np.isnan(v)] if truth(na_rm) else v
            cls = parts[0].a.get("class") if parts and isinstance(parts[0], V) and name in ("min", "max") else None
            return V(np.array([f(v) if len(v) else empty]), "d", {"class": cls} if cls and cls[0] in ("Date", "POSIXct") else {})
        TABLE[name] = Builtin(name, ["...", "na.rm="], g)
    for n, f, e in (("sum", np.sum, 0.0), ("prod", np.prod, 1.0), ("max", np.max, -math.inf), ("min", np.min, math.inf)):
        over(n, f, e)

    def stat(name, f):
        def g(r, env, x, na_rm=None, dots=()):
            v = as_num(x).ravel()
            v = v[~np.isnan(v)] if truth(na_rm) else v
            return num(f(v) if len(v) else math.nan)
        TABLE[name] = Builtin(name, ["x", "na.rm=", "..."], g)
    stat("mean", np.mean)
    stat("median", np.median)
    stat("sd", lambda v: np.std(v, ddof=1) if len(v) > 1 else math.nan)
    stat("mad", lambda v: 1.4826 * np.median(np.abs(v - np.median(v))))

    def rows(name, f, axis):
        def g(r, env, x, na_rm=None, dims=None):
            m = flat(x)
            ns = names_of(x) if axis == 0 else None
            with np.errstate(all="ignore"):
                out = f(m, axis) if not truth(na_rm) else (np.nansum if f is np.sum else np.nanmean)(m, axis)
            return V(out, "d", {"names": ns} if ns else {})
        TABLE[name] = Builtin(name, ["x", "na.rm=", "dims="], g)
    for n, f, a in (("rowSums", np.sum, 1), ("rowMeans", np.mean, 1), ("colSums", np.sum, 0), ("colMeans", np.mean, 0)):
        rows(n, f, a)


_maths()


@fn("log(x, base=)")
def _log(r, env, x, base=None):
    with np.errstate(all="ignore"):
        v = np.log(as_num(x))
    return V(v / math.log(one_num(base)) if base is not None else v, "d", {k: w for k, w in x.a.items() if k != "levels"} if isinstance(x, V) else {})


@fn("round(x, digits=)", "signif", "zapsmall")
def _round(r, env, x, digits=None):
    if isinstance(x, L):
        return L([_round(r, env, q, digits) if q.k != "s" else q for q in x.v], x.names, dict(x.a))
    return V(np.round(as_num(x), whole(digits, 0)), "d", {k: w for k, w in x.a.items() if k != "levels"})


@fn("range(..., na.rm=)")
def _range(r, env, dots=(), na_rm=None):
    v = np.concatenate([as_num(p) for _, p in dots])
    v = v[~np.isnan(v)] if truth(na_rm) else v
    return V(np.array([v.min(), v.max()]), "d", {"class": dots[0][1].a["class"]} if isinstance(dots[0][1], V) and dots[0][1].a.get("class", [""])[0] in ("Date", "POSIXct") else {})


def _pairwise(name, f):
    def g(r, env, dots=(), na_rm=None):
        out = dots[0][1]
        v = as_num(out)
        a = {k: w for k, w in out.a.items() if k != "levels"}
        for _, q in dots[1:]:
            w = as_num(q)
            n = max(len(v), len(w))
            if len(w) > len(v):
                a = q.a
            v, w = np.resize(v, n), np.resize(w, n)
            v = (np.fmax if f is np.maximum else np.fmin)(v, w) if truth(na_rm) else f(v, w)
        return V(v, "d", a)
    TABLE[name] = Builtin(name, ["...", "na.rm="], g)


_pairwise("pmax", np.maximum)
_pairwise("pmin", np.minimum)


@fn("any(..., na.rm=)")
def _any(r, env, dots=(), na_rm=None):
    return lgl(any(bool(((v := as_num(p)) == v)[v != 0].any()) for _, p in dots if p is not None))


@fn("all(..., na.rm=)")
def _all(r, env, dots=(), na_rm=None):
    return lgl(all(bool((as_num(p) != 0).all()) for _, p in dots if p is not None))


@fn("var(x, y=, na.rm=, ...)", "cov")
def _var(r, env, x, y=None, na_rm=None, dots=()):
    a = flat(x)
    if y is not None:
        b = flat(y)
        ok = ~(np.isnan(a[:, 0]) | np.isnan(b[:, 0])) if truth(na_rm) else slice(None)
        return num(np.cov(a[ok, 0], b[ok, 0])[0, 1])
    v = a[:, 0][~np.isnan(a[:, 0])] if truth(na_rm) else a[:, 0]
    return num(np.var(v, ddof=1)) if a.shape[1] == 1 else matrix(np.cov(a.T), names_of(x), names_of(x))


@fn("cor(x, y=, use=, ...)")
def _cor(r, env, x, y=None, use=None, dots=()):
    a = flat(x)
    if y is not None:
        b = flat(y)
        ok = ~(np.isnan(a[:, 0]) | np.isnan(b[:, 0])) if use is not None else slice(None)
        return num(np.corrcoef(a[ok, 0], b[ok, 0])[0, 1])
    a = a[~np.isnan(a).any(1)] if use is not None else a
    return matrix(np.atleast_2d(np.corrcoef(a.T)), names_of(x), names_of(x))


@fn("quantile(x, probs=, na.rm=, names=, type=, ...)")
def _quantile(r, env, x, probs=None, na_rm=None, names=None, type=None, dots=()):
    v = as_num(x)
    v = v[~np.isnan(v)]
    p = as_num(probs) if probs is not None else np.array([0, .25, .5, .75, 1])
    return V(np.quantile(v, p) if len(v) else np.full(len(p), np.nan), "d", {"names": [text_of(100 * q) + "%" for q in p]})


@fn("scale(x, center=, scale=)")
def _scale(r, env, x, center=None, scale=None):
    m = flat(x)
    m = m - np.nanmean(m, 0) if truth(center, True) else m
    return V((m / np.nanstd(m, 0, ddof=1) if truth(scale, True) else m).T.ravel(), "d", x.a)


@fn("rnorm(n, mean=, sd=)")
def _rnorm(r, env, n, mean=None, sd=None):
    return num(r.rng.normal(one_num(mean, 0.0), one_num(sd, 1.0), whole(n) if len(n) == 1 else len(n)))


@fn("runif(n, min=, max=)")
def _runif(r, env, n, min=None, max=None):
    return num(r.rng.uniform(one_num(min, 0.0), one_num(max, 1.0), whole(n)))


@fn("sample(x, size=, replace=, prob=)", "sample.int")
def _sample(r, env, x, size=None, replace=None, prob=None):
    x = num(np.arange(1.0, x.v[0] + 1), "i") if len(x) == 1 and x.k != "s" else x
    return V(x.v[r.rng.choice(len(x), whole(size, len(x)), truth(replace), prob.v / prob.v.sum() if prob is not None else None)], x.k)


@fn("lm(formula, data=, ...)")
def _lm(r, env, formula, data=None, dots=()):
    e = Env(env)
    if isinstance(data, L):
        e.vars.update(zip(data.names, data.v))
    elif data is not None:
        e.vars.update({c: subset(data, [_missing(), chars([c])]) for c in names_of(data) or ()})
    node = formula.node
    y, terms, one = flat(r.ev(node.args[0][1], e))[:, 0], [], [True]

    def add(n):
        if isinstance(n, Call) and isinstance(n.fn, Sym) and n.fn.name in "+-" and len(n.args) == 2:
            add(n.args[0][1])
            if n.fn.name == "+":
                add(n.args[1][1])
            else:
                one[0] = False
        elif isinstance(n, Const):
            one[0] = one_num(n.value) != 0
        else:
            m = flat(r.ev(n, e))
            terms.extend((deparse(n), m[:, i]) for i in range(m.shape[1]))
    add(node.args[1][1])
    x = np.column_stack([np.ones(len(y))] * one[0] + [q for _, q in terms])
    ok = ~(np.isnan(y) | np.isnan(x).any(1))
    b = np.linalg.lstsq(x[ok], y[ok], rcond=None)[0]
    ns = ["(Intercept)"] * one[0] + [k for k, _ in terms]
    return L([V(b, "d", {"names": ns}), num(y[ok] - x[ok] @ b), num(x[ok] @ b)], ["coefficients", "residuals", "fitted.values"], {"class": ["lm"]})


@fn("coef(object, ...)", "coefficients")
def _coef(r, env, object, dots=()):
    return object.get("coefficients")


@fn("residuals(object, ...)", "resid")
def _residuals(r, env, object, dots=()):
    return object.get("residuals")


# --- functions over many -----------------------------------------------------------------------------------------------------------

def items(x):
    return x.v if isinstance(x, L) else [] if x is None else _as_list(None, None, x).v


@fn("lapply(X, FUN, ...)", "mclapply", "parLapply", "map")
def _lapply(r, env, X, FUN, dots=()):
    names = names_of(X) or (list(X.v) if isinstance(X, V) and X.k == "s" and False else None)
    return L([r.call(FUN, [(None, q), *dots], env) for q in items(X)], names)


@fn("sapply(X, FUN, ..., simplify=, USE.NAMES=)", "vapply", "map_dbl")
def _sapply(r, env, X, FUN, dots=(), simplify=None, USE_NAMES=None):
    out = [r.call(FUN, [(None, q), *(d for d in dots if d[0] != "FUN.VALUE")], env) for q in items(X)]
    names = names_of(X) or (list(X.v) if isinstance(X, V) and X.k == "s" else None)
    return simple(out, names, simplify)


def simple(out, names, simplify=None):
    if simplify is not None and not truth(simplify, True) or not out or any(not isinstance(q, V) for q in out):
        return L(out, names)
    n = {len(q) for q in out}
    if n == {1}:
        j = join([V(q.v, q.k) for q in out])
        return V(j.v, j.k, {"names": names} if names else {})
    if len(n) == 1:
        s = any(q.k == "s" for q in out)
        return matrix(np.column_stack([as_text(q) if s else q.v for q in out]), names, out[0].a.get("names"), "s" if s else "d")
    return L(out, names)


@fn("mapply(FUN, ..., MoreArgs=, SIMPLIFY=)", "Map", "map2")
def _mapply(r, env, FUN, dots=(), MoreArgs=None, SIMPLIFY=None):
    cols = [(k, items(v)) for k, v in dots]
    n = max((len(v) for _, v in cols), default=0)
    return simple([r.call(FUN, [(k, v[i % len(v)]) for k, v in cols], env) for i in range(n)], names_of(dots[0][1]) if dots else None, SIMPLIFY)


@fn("Reduce(f, x, init=, accumulate=, right=)", "reduce")
def _reduce(r, env, f, x, init=None, accumulate=None, right=None):
    q = items(x)
    if init is not None:
        q = [init, *q]
    if not q:
        return None
    out, steps = q[0], [q[0]]
    for w in q[1:]:
        out = r.call(f, [(None, out), (None, w)], env)
        steps.append(out)
    return simple(steps, None) if truth(accumulate) else out


@fn("Filter(f, x)")
def _filter(r, env, f, x):
    return subset(x, [num([i + 1.0 for i, q in enumerate(items(x)) if truth(r.call(f, [(None, q)], env))])])


@fn("apply(X, MARGIN, FUN, ...)")
def _apply(r, env, X, MARGIN, FUN, dots=()):
    m = X if isinstance(X, V) else _as_matrix(r, env, X)
    t, by_row = m.table(), one_num(MARGIN) == 1
    cols, rows = m.a.get("cols"), m.a.get("rows")
    out = [r.call(FUN, [(None, V(q, m.k, {"names": list(cols if by_row else rows)} if (cols if by_row else rows) else {})), *dots], env) for q in (t if by_row else t.T)]
    return simple(out, rows if by_row else cols)


@fn("tapply(X, INDEX, FUN, ...)")
def _tapply(r, env, X, INDEX, FUN, dots=()):
    k = as_text(INDEX if isinstance(INDEX, V) else INDEX.v[0])
    keys = sorted(set(k))
    return simple([r.call(FUN, [(None, V(X.v[k == q], X.k)), *dots], env) for q in keys], keys)


@fn("Recall(...)", "Vectorize", "compiler::cmpfun", "cmpfun")
def _same(r, env, dots=()):
    return dots[0][1]


@fn("formals(fun, ...)", "args")
def _formals(r, env, fun=None, dots=()):
    if isinstance(fun, V):
        fun = r.function(fun.v[0], env)
    if isinstance(fun, Closure):
        return L([Lang(d) if d is not None else chars([""]) for _, d in fun.params], [p for p, _ in fun.params])
    return L([None] * len(fun.formals), [p.rstrip("=") for p in fun.formals])


@fn("hasArg(name)", special=True)
def _has_arg(r, env, n):
    q = n.args[0][1]
    name = q.name if isinstance(q, Sym) else one_text(q.value)
    e = env.find("...")
    return lgl(name in env.a.get("given", ()) or any(k == name for k, _ in (e.vars["..."] if e else ())))


@fn("nchar(x, ...)")
def _nchar(r, env, x, dots=()):
    return num([len(q or "NA") for q in as_text(x)], "i")


# --- texts -------------------------------------------------------------------------------------------------------------------------

def glued(parts, sep, collapse):
    parts = [as_text(p) for p in parts if p is not None]
    parts = [p for p in parts if len(p)]
    n = max((len(p) for p in parts), default=0)
    out = [sep.join("NA" if p[i % len(p)] is None else str(p[i % len(p)]) for p in parts) for i in range(n)]
    return chars([one_text(collapse).join(out)]) if collapse is not None else chars(out)


@fn("paste(..., sep=, collapse=)")
def _paste(r, env, dots=(), sep=None, collapse=None):
    return glued([v for _, v in dots], one_text(sep, " "), collapse)


@fn("paste0(..., collapse=)")
def _paste0(r, env, dots=(), collapse=None):
    return glued([v for _, v in dots], "", collapse)


@fn("file.path(...)")
def _file_path(r, env, dots=()):
    return glued([v for _, v in dots], "/", None)


@fn("toString(x, ...)")
def _to_string(r, env, x, dots=()):
    return glued([x], "", chars([", "]))


def regex(p, fixed=None, ignore=None):
    s = one_text(p)
    if truth(fixed):
        return re.compile(re.escape(s))
    for k, w in (("[:alpha:]", "a-zA-Z"), ("[:digit:]", "0-9"), ("[:alnum:]", "a-zA-Z0-9"), ("[:space:]", " \t\r\n"), ("[:punct:]", "!-/:-@\\[-`{-~"), ("[:upper:]", "A-Z"), ("[:lower:]", "a-z"), ("[:blank:]", " \t")):
        s = s.replace(k, w)
    try:
        return re.compile(s, re.I if truth(ignore) else 0)
    except re.error as e:
        raise RError(f"invalid regular expression '{s}': {e}")


@fn("gsub(pattern, replacement, x, ignore.case=, perl=, fixed=, useBytes=)", "str_replace_all")
def _gsub(r, env, pattern, replacement, x, ignore_case=None, perl=None, fixed=None, useBytes=None, count=0):
    p, w = regex(pattern, fixed, ignore_case), one_text(replacement)
    f = (lambda m: w) if truth(fixed) else (lambda m: re.sub(r"\\(\d)", lambda g: m[int(g[1])] or "", w))
    return chars([None if q is None else p.sub(f, q, count=count) for q in as_text(x)])


TABLE["sub"] = Builtin("sub", TABLE["gsub"].formals, lambda r, env, **kw: _gsub(r, env, count=1, **kw))


@fn("grepl(pattern, x, ignore.case=, perl=, fixed=, useBytes=)")
def _grepl(r, env, pattern, x, ignore_case=None, perl=None, fixed=None, useBytes=None):
    p = regex(pattern, fixed, ignore_case)
    return lgl([float(q is not None and p.search(q) is not None) for q in as_text(x)])


@fn("grep(pattern, x, ignore.case=, perl=, value=, fixed=, useBytes=, invert=)")
def _grep(r, env, pattern, x, ignore_case=None, perl=None, value=None, fixed=None, useBytes=None, invert=None):
    p, t = regex(pattern, fixed, ignore_case), as_text(x)
    i = [j for j, q in enumerate(t) if (q is not None and p.search(q) is not None) != truth(invert)]
    return chars([t[j] for j in i]) if truth(value) else num([j + 1.0 for j in i], "i")


@fn("strsplit(x, split=, fixed=, perl=, useBytes=)")
def _strsplit(r, env, x, split=None, fixed=None, perl=None, useBytes=None):
    s = one_text(split, "")
    return L([chars(list(q) if s == "" else [w for i, w in enumerate(regex(split, fixed).split(q)) if w or i]) for q in as_text(x)], x.a.get("names"))


@fn("substr(x, start, stop)", "substring", "str_sub")
def _substr(r, env, x, start, stop=None, last=None):
    a, b = as_num(start), as_num(stop) if stop is not None else np.array([1e6])
    t = as_text(x)
    n = max(len(t), len(a), len(b))
    return chars([t[i % len(t)][max(int(a[i % len(a)]) - 1, 0):int(b[i % len(b)])] for i in range(n)])


TABLE["substring"] = Builtin("substring", ["x", "start", "stop="], TABLE["substr"].f)
for _name, _f in (("toupper", str.upper), ("tolower", str.lower), ("trimws", str.strip), ("make.names", lambda s: re.sub(r"[^\w.]", ".", s)), ("basename", lambda s: s.rsplit("/", 1)[-1]), ("dirname", lambda s: s.rsplit("/", 1)[0] if "/" in s else "."),
                  ("shQuote", lambda s: f"'{s}'"), ("noquote", lambda s: s), ("normalizePath", lambda s: s), ("path.expand", lambda s: s)):
    TABLE[_name] = Builtin(_name, ["x", "..."], lambda r, env, x, dots=(), _g=_f: chars([None if q is None else _g(q) for q in as_text(x)]))


@fn("startsWith(x, prefix)")
def _starts_with(r, env, x, prefix):
    return lgl([q.startswith(one_text(prefix)) for q in as_text(x)])


@fn("sprintf(fmt, ...)", "gettextf")
def _sprintf(r, env, fmt, dots=()):
    n = max([len(fmt), *(len(v) for _, v in dots)]) if dots else len(fmt)
    out = []
    for i in range(n):
        args = [(v.v[i % len(v)] if v.k != "l" else as_text(v)[i % len(v)]) if v.a.get("class", [""])[0] not in ("Date", "POSIXct") else as_text(v)[i % len(v)] for _, v in dots]
        f, k = fmt.v[i % len(fmt)], iter(args)

        def one(m):
            if m[0] == "%%":
                return "%"
            a = next(k, "")
            if m[2] in "di":
                return ("%" + m[1] + "d") % int(a) if not isinstance(a, str) else a
            return ("%" + m[1] + "s") % (text_of(a) if isinstance(a, float) else a) if m[2] == "s" else ("%" + m[1] + m[2]) % float(a)
        out.append(re.sub(r"%([-+ 0#]*\d*(?:\.\d+)?)([a-zA-Z%])", one, f))
    return chars(out)


def written(t, form):
    """a time in strftime's words"""
    import datetime as dt
    return (dt.datetime(1970, 1, 1) + dt.timedelta(seconds=float(t))).strftime(form)


def times_of(x):
    """seconds UTC of dates, times and written dates"""
    c = x.a.get("class", [""])[0] if isinstance(x, V) else ""
    return x.v * DAY if c == "Date" else np.array([stamp(q) for q in as_text(x)]) if x.k == "s" or "levels" in x.a else x.v


@fn("format(x, format=, ..., nsmall=, digits=, big.mark=, tz=)", "formatC", "prettyNum", "strftime", "format.Date")
def _format(r, env, x, format=None, dots=(), nsmall=None, digits=None, big_mark=None, tz=None):
    if isinstance(x, V) and (x.a.get("class", [""])[0] in ("Date", "POSIXct") or format is not None and x.k == "s"):
        return chars([None if t != t else written(t, one_text(format, "%Y-%m-%d"))for t in times_of(x)]) if format is not None else chars(as_text(x))
    if nsmall is not None and isinstance(x, V) and x.k != "s":
        return chars([f"{q:.{whole(nsmall)}f}" for q in x.v])
    return chars(as_text(x))


# --- dates -------------------------------------------------------------------------------------------------------------------------

NOW = [float(np.datetime64("2026-12-01", "s").astype(np.int64))]    # the end of the bars at hand, set by the worker

TABLE["Sys.Date"] = Builtin("Sys.Date", [], lambda r, env: V(np.array([NOW[0] // DAY]), "d", {"class": ["Date"]}))
TABLE["Sys.time"] = Builtin("Sys.time", [], lambda r, env: V(np.array([NOW[0]]), "d", {"class": ["POSIXct", "POSIXt"]}))
TABLE["now"], TABLE["today"] = TABLE["Sys.time"], TABLE["Sys.Date"]
TABLE["Sys.timezone"] = Builtin("Sys.timezone", ["..."], lambda r, env, dots=(): chars(["UTC"]))
TABLE["Sys.getenv"] = Builtin("Sys.getenv", ["..."], lambda r, env, dots=(): chars([""]))
TABLE["getwd"] = TABLE["tempdir"] = TABLE["path.package"] = Builtin("getwd", ["..."], lambda r, env, dots=(): chars(["."]))
TABLE["proc.time"] = Builtin("proc.time", [], lambda r, env: num([0.0, 0.0, 0.0]))
TABLE["detectCores"] = TABLE["getDoParWorkers"] = Builtin("detectCores", ["..."], lambda r, env, dots=(): num(1, "i"))
TABLE["nlevels"] = Builtin("nlevels", ["x"], lambda r, env, x: num(len(x.a.get("levels", ())), "i"))


FORM = {"%Y": r"(?P<Y>\d{4})", "%y": r"(?P<y>\d{2})", "%m": r"(?P<m>\d{1,2})", "%d": r"(?P<d>\d{1,2})", "%H": r"(?P<H>\d{1,2})", "%M": r"(?P<M>\d{1,2})", "%S": r"(?P<S>\d{1,2})", "%b": r"(?P<b>[A-Za-z]{3})", "%B": r"(?P<B>[A-Za-z]+)"}


def read_time(s, form):
    if form is None:
        return stamp(s)
    if s is None:
        return math.nan
    p = re.escape(form.replace("%F", "%Y-%m-%d").replace("%T", "%H:%M:%S")).replace("\\%", "%")
    for k, w in FORM.items():
        p = p.replace(k, w)
    m = re.match(p, s)
    if not m:
        return math.nan
    g = m.groupdict()
    y = int(g["Y"]) if g.get("Y") else 1900 + int(g.get("y") or 70) + (100 if int(g.get("y") or 70) < 69 else 0)
    name = (g.get("b") or g.get("B") or "").lower()[:3]
    mo = "jan feb mar apr may jun jul aug sep oct nov dec".split().index(name) + 1 if name else int(g.get("m") or 1)
    return stamp(f"{y:04d}-{mo:02d}-{int(g.get('d') or 1):02d} {int(g.get('H') or 0):02d}:{int(g.get('M') or 0):02d}:{int(g.get('S') or 0):02d}")


@fn("as.Date(x, format=, tryFormats=, origin=, tz=, ...)", "ymd", "as_date", "as.yearmon", "as.yearqtr")
def _as_date(r, env, x, format=None, tryFormats=None, origin=None, tz=None, dots=()):
    if x is None:
        return None
    c = x.a.get("class", [""])[0] if isinstance(x, V) else ""
    if isinstance(x, V) and (x.k == "s" or "levels" in x.a):
        f = one_text(format)
        s = np.array([read_time(q, f) for q in as_text(x)], float)
        if len(s) == 1 and s[0] != s[0]:
            raise RError("character string is not in a standard unambiguous format")
    elif c == "Date":
        return x
    else:
        s = x.v if c == "POSIXct" else x.v * DAY + (times_of(origin)[0] if origin is not None else 0.0)
    return V(np.floor(s / DAY), "d", {"class": ["Date"]})


@fn("as.POSIXct(x, tz=, format=, origin=, ...)", "as.POSIXlt", "strptime", "ymd_hms", "as_datetime", "ymd_hm")
def _as_time(r, env, x, tz=None, format=None, origin=None, dots=()):
    if isinstance(x, V) and tz is not None and format is None and "%" in one_text(tz, ""):
        format = tz     # strptime(x, format)
    s = np.array([read_time(q, one_text(format)) for q in as_text(x)], float) if x.k == "s" or "levels" in x.a else times_of(x) + (times_of(origin)[0] if origin is not None else 0.0)
    return V(s, "d", {"class": ["POSIXct", "POSIXt"]})


@fn("ISOdate(year, month, day, hour=, min=, sec=, tz=)", "ISOdatetime")
def _iso(r, env, year, month, day, hour=None, min=None, sec=None, tz=None):
    return V(np.array([stamp(f"{whole(year):04d}-{whole(month):02d}-{whole(day):02d} {whole(hour, 12):02d}:{whole(min, 0):02d}:{whole(sec, 0):02d}")]), "d", {"class": ["POSIXct", "POSIXt"]})


@fn("difftime(time1, time2, tz=, units=)")
def _difftime(r, env, time1, time2, tz=None, units=None):
    d = times_of(time1) - times_of(time2)
    return num(d / {"secs": 1, "mins": 60, "hours": 3600, "weeks": 7 * DAY}.get(one_text(units, "days"), DAY))


def _calendar():
    names = np.array(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], object)
    months = "January February March April May June July August September October November December".split()

    def add(name, f, text=False):
        def g(r, env, x, dots=()):
            t = x.index.astype(float) if is_xts(x) else times_of(x)
            q = f(t.astype("int64").astype("M8[s]"))
            return chars(q) if text else num(q)
        TABLE[name] = Builtin(name, ["x", "..."], g)

    def part(d, big, small):
        return (d.astype(f"M8[{small}]") - d.astype(f"M8[{big}]").astype(f"M8[{small}]")).astype(float)

    def week(d):
        return (d.astype("M8[D]").astype("int64") + 3) % 7
    add("weekdays", lambda d: names[week(d)], True)
    add("months", lambda d: [months[int(q)] for q in part(d, "Y", "M")], True)
    add("month", lambda d: part(d, "Y", "M") + 1)
    add("year", lambda d: d.astype("M8[Y]").astype(float) + 1970)
    add("day", lambda d: part(d, "M", "D") + 1)
    add("mday", lambda d: part(d, "M", "D") + 1)
    add("wday", lambda d: (week(d) + 1.0) % 7 + 1)
    add("yday", lambda d: part(d, "Y", "D") + 1)
    add("hour", lambda d: part(d, "D", "h"))
    add("minute", lambda d: part(d, "h", "m"))
    add(".indexwday", lambda d: (week(d) + 1.0) % 7)
    add(".indexhour", lambda d: part(d, "D", "h"))
    add(".indexmin", lambda d: part(d, "h", "m"))
    add(".indexmon", lambda d: part(d, "Y", "M"))
    add(".indexmday", lambda d: part(d, "M", "D") + 1)
    add(".indexyear", lambda d: d.astype("M8[Y]").astype(float) + 70)
    add(".indexyday", lambda d: part(d, "Y", "D"))


_calendar()


# --- time series -------------------------------------------------------------------------------------------------------------------

def index_of(x):
    t = x.index.astype(float)
    if not len(t) or (t % DAY == 0).all():
        return V(np.floor(t / DAY), "d", {"class": ["Date"]})
    return V(t, "d", {"class": ["POSIXct", "POSIXt"]})


@fn("index(x, ...)", "time", ".index")
def _index_of(r, env, x, dots=()):
    if is_xts(x):
        return index_of(x)
    return num(np.arange(1.0, (shape(x)[0] if shape(x) else len(x)) + 1), "i")


TABLE[".index"] = Builtin(".index", ["x"], lambda r, env, x: num(x.index.astype(float)))


@fn("index<-(x, value)", "time<-", ".index<-")
def _set_index(r, env, x, value):
    return V(x.v, x.k, {**x.a, "index": times_of(value).astype(np.int64)})


@fn("start(x, ...)")
def _start(r, env, x, dots=()):
    return subset(index_of(x), [num(1.0)])


@fn("end(x, ...)")
def _end(r, env, x, dots=()):
    return subset(index_of(x), [num(float(len(x.index)))])


@fn("coredata(x, ...)")
def _coredata(r, env, x, dots=()):
    return matrix(x.table(), x.a.get("cols"), None, x.k) if is_xts(x) else x


@fn("coredata<-(x, value)")
def _set_coredata(r, env, x, value):
    return V(np.resize(value.v, len(x.v)), value.k, x.a)


@fn("xts(x=, order.by=, ...)", "zoo", ".xts")
def _xts(r, env, x=None, order_by=None, dots=()):
    if order_by is None:
        if is_xts(x):
            return x
        raise RError("order.by requires an appropriate time-based object")
    t = order_by.index if is_xts(order_by) else times_of(order_by).astype(np.int64)
    if x is None:
        return series(t, np.full((len(t), 1), np.nan))
    m = _as_matrix(r, env, x)
    v = m.table()
    if len(v) != len(t):
        v = np.resize(v, (len(t), v.shape[1]))
    i = np.argsort(t, kind="stable")
    return series(t[i], v[i], m.a.get("cols"), m.k)


@fn("as.xts(x, ..., order.by=, dateFormat=)", "as.zoo", "try.xts", "tk_xts", "as.zoo.data.frame")
def _as_xts(r, env, x, dots=(), order_by=None, dateFormat=None):
    if is_xts(x):
        return x
    if order_by is not None:
        return _xts(r, env, x, order_by)
    if isinstance(x, L) and x.frame:
        for i, q in enumerate(x.v):
            if q.a.get("class", [""])[0] in ("Date", "POSIXct") or q.k == "s" and len(q) and stamp(q.v[0]) == stamp(q.v[0]):
                rest = [j for j in range(len(x)) if j != i and x.v[j].k != "s"]
                return _xts(r, env, L([x.v[j] for j in rest], [x.names[j] for j in rest], x.a), q)
    rows = x.a.get("rows") or x.a.get("names")
    if rows and stamp(rows[0]) == stamp(rows[0]):
        return _xts(r, env, x, chars(rows))
    raise RError("cannot be made a time series: no dates")


@fn("reclass(x, match.to=)")
def _reclass(r, env, x, match_to=None):
    return like(match_to, flat(x), x.a.get("cols")) if is_xts(match_to) and not is_xts(x) else x


def shifted(m, k):
    out = np.full(m.shape, np.nan)
    if k >= 0:
        out[k:] = m[:len(m) - k] if k < len(m) else m[:0]
    else:
        out[:k] = m[-k:]
    return out


@fn("lag(x, k=, na.pad=, ...)", "Lag", "lag.xts", "shift")
def _lag(r, env, x, k=None, na_pad=None, dots=()):
    ks = as_num(k).astype(int) if k is not None else np.array([1])
    m = flat(x)
    out = np.hstack([shifted(m, q) for q in ks])
    ns = [f"Lag.{q}" for q in ks] if len(ks) > 1 or not (isinstance(x, V) and x.a.get("cols")) else x.a["cols"]
    y = like(x, out, ns)
    return V(y.v, x.k if x.k != "s" else "d", y.a)


TABLE["Next"] = Builtin("Next", ["x", "k="], lambda r, env, x, k=None: like(x, shifted(flat(x), -whole(k, 1)), ["Next"]))


@fn("diff(x, lag=, differences=, arithmetic=, na.pad=, log=, ...)", "diff.xts")
def _diff(r, env, x, lag=None, differences=None, arithmetic=None, na_pad=None, log=None, dots=()):
    k = whole(lag, 1)
    m = np.log(flat(x)) if truth(log) else flat(x)
    for _ in range(whole(differences, 1)):
        m = m - shifted(m, k)
    if is_xts(x):
        return series(x.index, m, x.a.get("cols"))
    out = m[k * whole(differences, 1):]
    return num(out.ravel()) if not x.dim else matrix(out, x.a.get("cols"))


def carried(m, back=False):
    m = m[::-1] if back else m
    i = np.where(np.isnan(m), 0, np.arange(len(m))[:, None])
    np.maximum.accumulate(i, 0, out=i)
    out = np.take_along_axis(m, i, 0) if len(m) else m
    return out[::-1] if back else out


@fn("na.locf(object, na.rm=, fromLast=, ...)", "na_locf", "na.locf0")
def _na_locf(r, env, object, na_rm=None, fromLast=None, dots=()):
    if isinstance(object, L):
        return L([_na_locf(r, env, q, FALSE, fromLast) for q in object.v], object.names, dict(object.a))
    out = carried(flat(object), truth(fromLast))
    y = V(out.T.ravel(), object.k, object.a)
    return _na_omit(r, env, y) if truth(na_rm, not is_xts(object)) and np.isnan(out).any() else y


@fn("na.approx(object, na.rm=, ...)", "na.spline", "na.interpolation")
def _na_approx(r, env, object, na_rm=None, dots=()):
    m, n = flat(object).copy(), np.arange(len(flat(object)))
    for j in range(m.shape[1]):
        ok = ~np.isnan(m[:, j])
        if ok.any():
            m[:, j] = np.interp(n, n[ok], m[ok, j], np.nan, np.nan)
    return V(m.T.ravel(), "d", object.a)


@fn("na.omit(object, ...)", "na.trim", "drop_na")
def _na_omit(r, env, object, dots=()):
    x = object
    if isinstance(x, L):
        n = len(x.v[0]) if x.v else 0
        bad = np.zeros(n, bool)
        for q in x.v:
            bad |= _is_na(r, env, q).v == 1
        return subset(x, [lgl(~bad), _missing()], False)
    if x is None:
        return None
    if x.dim:
        m = x.table()
        ok = np.array([all(q is not None for q in w) for w in m]) if x.k == "s" else ~np.isnan(m).any(1)
        return rows_at(x, np.flatnonzero(ok))
    return subset(x, [lgl(1 - _is_na(r, env, x).v)])


@fn("na.fill(object, fill, ...)", "replace_na")
def _na_fill(r, env, object, fill, dots=()):
    return V(np.where(np.isnan(object.v), one_num(fill.v[0] if isinstance(fill, L) else fill), object.v), object.k, object.a)


@fn("complete.cases(...)")
def _complete(r, env, dots=()):
    ok = None
    for _, x in dots:
        m = np.column_stack([_is_na(r, env, q).v for q in x.v]) if isinstance(x, L) else V(_is_na(r, env, x).v, "l", {"dim": x.dim} if x.dim else {}).table()
        ok = (m == 0).all(1) if ok is None else ok & (m == 0).all(1)
    return lgl(ok)


UNITS = {"us": 1, "ms": 1, "secs": 1, "seconds": 1, "sec": 1, "mins": 60, "minutes": 60, "min": 60, "minute": 60, "hours": 3600, "hour": 3600, "days": DAY, "day": DAY, "daily": DAY}


def period_ends(t, on, k=1):
    """[0, last row of every period ...] as xts counts them"""
    n = len(t)
    if not n:
        return np.array([0])
    d = t.astype("M8[s]")
    on = on.lower().rstrip("s") if on.lower().rstrip("s") in ("week", "month", "quarter", "year") else on.lower()
    if on in UNITS:
        g = t // (UNITS[on] * k)
    elif on in ("week", "weekly"):
        g = (t // DAY + 3) // 7 // k
    else:
        m = d.astype("M8[M]").astype(np.int64)
        size = {"month": 1, "monthly": 1, "quarter": 3, "quarterly": 3, "year": 12, "yearly": 12}.get(on)
        if size is None:
            raise RError(f"unsupported period: {on}")
        g = m // (size * k)
    return np.concatenate([[0], np.flatnonzero(np.diff(g)) + 1, [n]])


@fn("endpoints(x, on=, k=)")
def _endpoints(r, env, x, on=None, k=None):
    return num(period_ends(x.index if is_xts(x) else times_of(x).astype(np.int64), one_text(on, "months"), whole(k, 1)).astype(float), "i")


FIELDS = ("Open", "High", "Low", "Close", "Volume", "Adjusted")


def field(x, name, need=True):
    """the number of the column a price is in, by its name"""
    cols = x.a.get("cols") if isinstance(x, V) else x.names
    for i, c in enumerate(cols or ()):
        if c is not None and re.search(name, c, re.I):
            return i
    if need:
        raise RError(f"subscript out of bounds: no column name containing \"{name}\"")
    return None


def ohlc(x, need="hlc"):
    """high, low, close (or any of open ... volume) of a price series by name, else by place"""
    m = flat(x)
    out = []
    for i, c in enumerate(need):
        name = {"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"}[c]
        j = field(x, name, False) if names_of(x) else None
        if j is None:
            j = i if m.shape[1] >= len(need) else 0
        out.append(m[:, j])
    return out


def periods(x, on, k=1, name=None, last_time=True):
    """to.period(): open, high, low, close of the longer bars"""
    ep = period_ends(x.index, on, k)
    a, b = ep[:-1], ep[1:]
    m = flat(x)
    cols = x.a.get("cols") or []
    o, h, lo, c, v, ad = (field(x, q, False) for q in FIELDS)
    if None in (h, lo, c):
        o = h = lo = c = 0
        v = ad = None
    fresh = [m[a, o if o is not None else c], np.fmax.reduceat(m[:, h], a), np.fmin.reduceat(m[:, lo], a), m[b - 1, c]]
    names = ["Open", "High", "Low", "Close"]
    if v is not None:
        fresh.append(np.add.reduceat(m[:, v], a))
        names.append("Volume")
    if ad is not None:
        fresh.append(m[b - 1, ad])
        names.append("Adjusted")
    pre = name or (cols[c].rsplit(".", 1)[0] if cols and "." in (cols[c] or "") else "x")
    return series(x.index[b - 1], np.column_stack(fresh), [f"{pre}.{q}" for q in names])


@fn("to.period(x, period=, k=, indexAt=, name=, OHLC=, ...)")
def _to_period(r, env, x, period=None, k=None, indexAt=None, name=None, OHLC=None, dots=()):
    return periods(x, one_text(period, "months"), whole(k, 1), one_text(name))


for _name, _on, _k in (("to.daily", "days", 1), ("to.weekly", "weeks", 1), ("to.monthly", "months", 1), ("to.quarterly", "quarters", 1), ("to.yearly", "years", 1), ("to.hourly", "hours", 1), ("to.minutes", "minutes", 1),
                       ("to.minutes3", "minutes", 3), ("to.minutes5", "minutes", 5), ("to.minutes10", "minutes", 10), ("to.minutes15", "minutes", 15), ("to.minutes30", "minutes", 30)):
    TABLE[_name] = Builtin(_name, ["x", "k=", "name=", "..."], lambda r, env, x, k=None, name=None, dots=(), _o=_on, _n=_k: periods(x, _o, whole(k, _n), one_text(name)))


@fn("period.apply(x, INDEX, FUN, ...)")
def _period_apply(r, env, x, INDEX, FUN, dots=()):
    ep = as_num(INDEX).astype(int)
    out = [flat(r.call(FUN, [(None, rows_at(x, np.arange(a, b))), *dots], env)).ravel() for a, b in zip(ep[:-1], ep[1:]) if b > a]
    at = [b - 1 for a, b in zip(ep[:-1], ep[1:]) if b > a]
    return series(x.index[at], np.array(out).reshape(len(at), -1), x.a.get("cols") if x.dim[1] == (len(out[0]) if out else 0) else None)


for _name, _on in (("daily", "days"), ("weekly", "weeks"), ("monthly", "months"), ("quarterly", "quarters"), ("yearly", "years")):
    TABLE["apply." + _name] = Builtin("apply." + _name, ["x", "FUN", "..."], lambda r, env, x, FUN, dots=(), _o=_on: _period_apply(r, env, x, num(period_ends(x.index, _o).astype(float)), FUN, dots))


@fn("split(x, f=, ...)", "split.xts")
def _split(r, env, x, f=None, dots=()):
    if is_xts(x):
        ep = period_ends(x.index, one_text(f, "months"))
        return L([rows_at(x, np.arange(a, b)) for a, b in zip(ep[:-1], ep[1:])])
    k = as_text(f)
    keys = list(dict.fromkeys(sorted(q for q in k if q is not None)))
    return L([subset(x, [lgl(k == q)] if isinstance(x, V) else [lgl(k == q), _missing()]) for q in keys], keys)


@fn("align.time(x, n=, ...)")
def _align_time(r, env, x, n=None, dots=()):
    s = whole(n, 60)
    return V(x.v, x.k, {**x.a, "index": (x.index // s + 1) * s})


@fn("window(x, start=, end=, ...)")
def _window(r, env, x, start=None, end=None, dots=()):
    a, b = times_of(start)[0] if start is not None else -math.inf, times_of(end)[0] if end is not None else math.inf
    i = np.flatnonzero((x.index >= a) & (x.index <= b))
    return rows_at(x, i) if len(i) else x   # [OUTSIDE-WINDOW]


@fn("periodicity(x, ...)")
def _periodicity(r, env, x, dots=()):
    d = np.median(np.diff(x.index)) if len(x.index) > 1 else DAY
    s = "minute" if d < 3600 else "hourly" if d < DAY else "daily" if d < 5 * DAY else "weekly" if d < 20 * DAY else "monthly" if d < 80 * DAY else "quarterly"
    return L([num(d / {"minute": 60, "hourly": 3600}.get(s, DAY)), chars([{"minute": "mins", "hourly": "hours"}.get(s, "days")]), chars([s]), _start(r, env, x), _end(r, env, x), chars([s.rstrip("ly") if s != "daily" else "day"])],
             ["difftime", "units", "scale", "start", "end", "label"], {"class": ["periodicity"]})


for _name in ("make.index.unique", "indexTZ", "tzone", "indexFormat", "is.regular", "make.time.unique"):
    TABLE[_name] = Builtin(_name, ["x", "..."], lambda r, env, x, dots=(): x)


# --- moving windows ----------------------------------------------------------------------------------------------------------------

def begin(v):
    """where a series begins; values missing later on are an error, as the indicators have it"""
    ok = np.flatnonzero(~np.isnan(v))
    if not len(ok):
        raise RError("not enough non-NA values")
    if np.isnan(v[ok[0]:]).any():
        raise RError("Series contains non-leading NAs")
    return ok[0]


def moving(v, n, f):
    """f over windows of n values, NA before the first"""
    out = np.full(len(v), np.nan)
    b = begin(v)
    if n < 1 or n > len(v) - b:
        raise RError("n = %d is outside valid range: [1, %d]" % (n, len(v) - b))
    w = np.lib.stride_tricks.sliding_window_view(v[b:], n)
    out[b + n - 1:] = np.concatenate([f(w[i:i + 20000]) for i in range(0, len(w), 20000)])
    return out


def total(v, n):
    out = np.full(len(v), np.nan)
    b = begin(v)
    if n < 1 or n > len(v) - b:
        raise RError("n = %d is outside valid range: [1, %d]" % (n, len(v) - b))
    s = np.concatenate([[0.0], np.cumsum(v[b:])])
    out[b + n - 1:] = s[n:] - s[:-n]
    return out


def sma(v, n):
    return total(v, n) / n


def ema(v, n, wilder=False, ratio=None):
    """exponential average that begins with the plain one"""
    k = ratio if ratio is not None else 1.0 / n if wilder else 2.0 / (n + 1)
    out, b = np.full(len(v), np.nan), begin(v)
    if n > len(v) - b:
        raise RError("n = %d is outside valid range: [1, %d]" % (n, len(v) - b))
    e = float(np.mean(v[b:b + n]))
    out[b + n - 1] = e
    q = v.tolist()
    for i in range(b + n, len(q)):
        e += k * (q[i] - e)
        out[i] = e
    return out


def deviation(v, n, sample=True):
    return moving(v, n, lambda w: np.std(w, 1, ddof=1 if sample else 0))


def highest(v, n):
    return moving(v, n, lambda w: w.max(1))


def lowest(v, n):
    return moving(v, n, lambda w: w.min(1))


def _windows():
    def add(name, f, title=None, two=False):
        def g(r, env, x, y=None, n=None, cumulative=None, sample=None, dots=()):
            m, k = flat(x), whole(n, 10)
            if truth(cumulative):
                c = {"runSum": np.cumsum, "runMax": np.maximum.accumulate, "runMin": np.minimum.accumulate, "runMean": lambda q: np.cumsum(q) / np.arange(1, len(q) + 1)}.get(name)
                if c is None:
                    raise RError(f"{name} cumulative")
                b = begin(m[:, 0])
                out = np.concatenate([np.full(b, np.nan), c(m[b:, 0])])
            else:
                out = f(m[:, 0], k, truth(sample, True))
            return like(x, out.reshape(-1, 1), [title] if title else None)
        TABLE[name] = Builtin(name, ["x", "n=", "cumulative=", "sample=", "..."], g)
    add("runSum", lambda v, n, s: total(v, n))
    add("runMean", lambda v, n, s: sma(v, n))
    add("runMax", lambda v, n, s: highest(v, n))
    add("runMin", lambda v, n, s: lowest(v, n))
    add("runSD", deviation)
    add("runVar", lambda v, n, s: deviation(v, n, s) ** 2)
    add("runMedian", lambda v, n, s: moving(v, n, lambda w: np.median(w, 1)))
    add("runMAD", lambda v, n, s: 1.4826 * moving(v, n, lambda w: np.median(np.abs(w - np.median(w, 1)[:, None]), 1)))
    add("wilderSum", lambda v, n, s: wilder_sum(v, n))
    add("rollmean", lambda v, n, s: sma(v, n))
    add("rollmeanr", lambda v, n, s: sma(v, n))


def wilder_sum(v, n):
    out, b = np.full(len(v), np.nan), begin(v)
    e = float(np.sum(v[b:b + n]))
    out[b + n - 1] = e
    for i in range(b + n, len(v)):
        e = v[i] + e * (n - 1) / n
        out[i] = e
    return out


_windows()


@fn("runPercentRank(x, n=, cumulative=, exact.multiplier=)")
def _percent_rank(r, env, x, n=None, cumulative=None, exact_multiplier=None):
    v, k, e = one_col(x), whole(n, 260), one_num(exact_multiplier, 0.5)
    if truth(cumulative):
        out, b = np.full(len(v), np.nan), begin(v)
        for i in range(b + k - 1, len(v)):
            w = v[b:i + 1]
            out[i] = ((w < v[i]).sum() + e * (w == v[i]).sum()) / len(w)
    else:
        out = moving(v, k, lambda w: ((w < w[:, -1:]).sum(1) + e * (w == w[:, -1:]).sum(1)) / k)
    return like(x, out.reshape(-1, 1))


def _two_windows(name, f):
    def g(r, env, x, y, n=None, dots=()):
        a, b, k = one_col(x), one_col(y), whole(n, 10)
        if is_xts(x) and is_xts(y) and len(a) != len(b):
            from .rlang import align
            x, y = align(x, y)
            a, b = one_col(x), one_col(y)
        s = max(begin(a), begin(b))
        out = np.full(len(a), np.nan)
        p, q = (np.lib.stride_tricks.sliding_window_view(w[s:], k) for w in (a, b))
        out[s + k - 1:] = f(p, q)
        return like(x, out.reshape(-1, 1))
    TABLE[name] = Builtin(name, ["x", "y", "n=", "..."], g)


def _cross(p, q):
    return ((p - p.mean(1)[:, None]) * (q - q.mean(1)[:, None])).sum(1) / (p.shape[1] - 1)


_two_windows("runCov", _cross)
with np.errstate(all="ignore"):
    _two_windows("runCor", lambda p, q: _cross(p, q) / (np.std(p, 1, ddof=1) * np.std(q, 1, ddof=1)))


@fn("rollapply(data, width, FUN, ..., by=, by.column=, fill=, align=, na.pad=, partial=)", "rollapplyr", "roll_apply")
def _rollapply(r, env, data, width, FUN, dots=(), by=None, by_column=None, fill=None, align=None, na_pad=None, partial=None):
    if one_text(align, "right") == "left":
        raise RError("a window aligned left reads bars that are still to come")
    w, m = whole(width), flat(data)
    split, rows = truth(by_column, True), []
    for i in range(w - 1, len(m)):
        if split:
            rows.append([flat(r.call(FUN, [(None, num(m[i - w + 1:i + 1, j])), *dots], env)).ravel()[0] for j in range(m.shape[1])])
        else:
            rows.append(flat(r.call(FUN, [(None, rows_at(data, np.arange(i - w + 1, i + 1))), *dots], env)).ravel())
    out = np.full((len(m), len(rows[0]) if rows else 1), np.nan)
    if rows:
        out[w - 1:] = rows
    return like(data, out, data.a.get("cols") if out.shape[1] == m.shape[1] and isinstance(data, V) else None)


@fn("roll_scale(x, width, ...)")
def _roll_scale(r, env, x, width, dots=()):
    m, k = flat(x), whole(width)
    return like(x, np.column_stack([(m[:, j] - sma(m[:, j], k)) / deviation(m[:, j], k) for j in range(m.shape[1])]), names_of(x))


# --- indicators --------------------------------------------------------------------------------------------------------------------

def average(r, env, v, n, kind, more=(), wilder=False):
    """the moving average an indicator is told to use: a function, its name, or a list of both and arguments"""
    more = [(k, q) for k, q in more if k in ("wilder", "ratio", "n", "v", "wts")]
    if isinstance(kind, L):
        own = dict(zip(kind.names or [], kind.v))
        f = next(q for k, q in zip(kind.names or [None] * len(kind), kind.v) if not k or k == "maType")
        args = [(k, q) for k, q in own.items() if k and k != "maType"]
        return average(r, env, v, own.get("n", n), f, args)
    if kind is None:
        return ema(v, whole(n if isinstance(n, V) else num(n)), wilder)
    if isinstance(kind, V) and kind.v[0] in ("SMA", "EMA") and not more:
        return (sma if kind.v[0] == "SMA" else ema)(v, whole(n if isinstance(n, V) else num(n)))
    f = r.function(kind.v[0], env) if isinstance(kind, V) else kind
    return flat(r.call(f, [(None, num(v)), ("n", n if isinstance(n, V) else num(n)), *[q for q in more if q[0] != "n"]], env))[:, 0]


@fn("SMA(x, n=, ...)")
def _sma(r, env, x, n=None, dots=()):
    return like(x, sma(one_col(x), whole(n, 10)).reshape(-1, 1), ["SMA"])


@fn("EMA(x, n=, wilder=, ratio=, ...)")
def _ema(r, env, x, n=None, wilder=None, ratio=None, dots=()):
    q = one_num(ratio)
    return like(x, ema(one_col(x), whole(n, 10) if n is not None or q is None else int(2 / q - 1), truth(wilder), q).reshape(-1, 1), ["EMA"])


@fn("DEMA(x, n=, v=, wilder=, ratio=)")
def _dema(r, env, x, n=None, v=None, wilder=None, ratio=None):
    k, f = whole(n, 10), one_num(v, 1.0)
    a = ema(one_col(x), k, truth(wilder))
    return like(x, ((1 + f) * a - f * ema(a, k, truth(wilder))).reshape(-1, 1), ["DEMA"])


def wma(v, n, w=None):
    w = np.arange(1.0, n + 1) if w is None else w
    return moving(v, n, lambda q: q @ w / w.sum())


@fn("WMA(x, n=, wts=, ...)")
def _wma(r, env, x, n=None, wts=None, dots=()):
    k = whole(n, 10)
    return like(x, wma(one_col(x), k, as_num(wts) if wts is not None else None).reshape(-1, 1), ["WMA"])


@fn("HMA(x, n=, ...)")
def _hma(r, env, x, n=None, dots=()):
    k, v = whole(n, 20), one_col(x)
    return like(x, wma(2 * wma(v, k // 2) - wma(v, k), int(math.sqrt(k))).reshape(-1, 1), ["HMA"])


@fn("ZLEMA(x, n=, ratio=, ...)")
def _zlema(r, env, x, n=None, ratio=None, dots=()):
    k, v = whole(n, 10), one_col(x)
    lag, f = (k - 1) // 2, one_num(ratio, 2.0 / (k + 1))
    out, b = np.full(len(v), np.nan), begin(v)
    e = v[b:b + k].mean()
    out[b + k - 1] = e
    for i in range(b + k, len(v)):
        e = f * (2 * v[i] - v[i - lag]) + (1 - f) * e
        out[i] = e
    return like(x, out.reshape(-1, 1), ["ZLEMA"])


@fn("VWMA(price, volume, n=, ...)", "VWAP")
def _vwma(r, env, price, volume, n=None, dots=()):
    p, v, k = one_col(price), one_col(volume), whole(n, 10)
    return like(price, (total(p * v, k) / total(v, k)).reshape(-1, 1), ["VWAP"])


@fn("EVWMA(price, volume, n=, ...)")
def _evwma(r, env, price, volume, n=None, dots=()):
    p, v, k = one_col(price), one_col(volume), whole(n, 10)
    s, out = total(v, k), np.full(len(p), np.nan)
    b = begin(s)
    out[b] = p[b]
    for i in range(b + 1, len(p)):
        out[i] = ((s[i] - v[i]) * out[i - 1] + v[i] * p[i]) / s[i]
    return like(price, out.reshape(-1, 1), ["EVWMA"])


@fn("ALMA(x, n=, offset=, sigma=, ...)")
def _alma(r, env, x, n=None, offset=None, sigma=None, dots=()):
    k = whole(n, 9)
    m, s = math.floor(one_num(offset, 0.85) * (k - 1)), k / one_num(sigma, 6.0)
    return like(x, wma(one_col(x), k, np.exp(-((np.arange(k) - m) ** 2) / (2 * s * s))).reshape(-1, 1), ["ALMA"])


@fn("ROC(x, n=, type=, na.pad=)")
def _roc(r, env, x, n=None, type=None, na_pad=None):
    m = flat(x)
    q = m / shifted(m, whole(n, 1))
    return like(x, np.log(q) if one_text(type, "continuous") == "continuous" else q - 1, names_of(x))


@fn("momentum(x, n=, na.pad=)")
def _momentum(r, env, x, n=None, na_pad=None):
    m = flat(x)
    return like(x, m - shifted(m, whole(n, 1)), names_of(x))


@fn("RSI(price, n=, maType=, ...)")
def _rsi(r, env, price, n=None, maType=None, dots=()):
    v, k = one_col(price), n if n is not None else num(14.0)
    d = np.diff(v, prepend=np.nan)
    up, dn = np.where(d > 0, d, 0.0 * d), np.where(d < 0, -d, 0.0 * d)
    if isinstance(maType, L) and maType.v and isinstance(maType.v[0], L):
        a, b = average(r, env, up, k, maType.v[0]), average(r, env, dn, k, maType.v[1])
    else:
        a, b = (average(r, env, q, k, maType, dots, True) for q in (up, dn))
    return like(price, (100 * a / np.where(a + b == 0, np.nan, a + b)).reshape(-1, 1), ["rsi"]) if ((a + b) != 0).all() else like(price, np.where(a + b == 0, 50.0, 100 * a / np.where(a + b == 0, 1.0, a + b)).reshape(-1, 1), ["rsi"])


@fn("MACD(x, nFast=, nSlow=, nSig=, maType=, percent=, histogram=, ...)")
def _macd(r, env, x, nFast=None, nSlow=None, nSig=None, maType=None, percent=None, histogram=None, dots=()):
    v = one_col(x)
    kinds = maType.v if isinstance(maType, L) and maType.v and isinstance(maType.v[0], L) else [maType] * 3
    f, s = average(r, env, v, nFast or num(12.0), kinds[0], dots), average(r, env, v, nSlow or num(26.0), kinds[1], dots)
    m = 100 * (f / s - 1) if truth(percent, True) else f - s
    g = average(r, env, m, nSig or num(9.0), kinds[2], dots)
    return like(x, np.column_stack([m, g, m - g][:3 if truth(histogram) else 2]), ["macd", "signal", "histogram"][:3 if truth(histogram) else 2])


@fn("TRIX(price, n=, nSig=, maType=, percent=, ...)")
def _trix(r, env, price, n=None, nSig=None, maType=None, percent=None, dots=()):
    v, k = one_col(price), n or num(20.0)
    for _ in range(3):
        v = average(r, env, v, k, maType, dots)
    p = np.concatenate([[np.nan], v[:-1]])
    t = 100 * (v / p - 1) if truth(percent, True) else v - p
    return like(price, np.column_stack([t, average(r, env, t, nSig or num(9.0), maType, dots)]), ["TRIX", "signal"])


@fn("BBands(HLC, n=, maType=, sd=, ...)")
def _bbands(r, env, HLC, n=None, maType=None, sd=None, dots=()):
    m, k = flat(HLC), whole(n, 20)
    v = m.mean(1) if m.shape[1] == 3 else sum(ohlc(HLC)) / 3 if m.shape[1] > 3 else m[:, 0]
    a = average(r, env, v, num(k), maType if maType is not None else chars(["SMA"]), dots)
    d = one_num(sd, 2.0) * deviation(v, k, False)
    with np.errstate(all="ignore"):
        return like(HLC, np.column_stack([a - d, a, a + d, (v - a + d) / (2 * d)]), ["dn", "mavg", "up", "pctB"])


def true_range(h, lo, c):
    p = np.concatenate([[np.nan], c[:-1]])
    th, tl = np.where(np.isnan(p), np.nan, np.maximum(h, p)), np.where(np.isnan(p), np.nan, np.minimum(lo, p))
    return th - tl, th, tl


@fn("TR(HLC)")
def _tr(r, env, HLC):
    return like(HLC, np.column_stack(true_range(*ohlc(HLC))), ["tr", "trueHigh", "trueLow"])


@fn("ATR(HLC, n=, maType=, ...)")
def _atr(r, env, HLC, n=None, maType=None, dots=()):
    t, th, tl = true_range(*ohlc(HLC))
    return like(HLC, np.column_stack([t, average(r, env, t, n or num(14.0), maType, dots, True), th, tl]), ["tr", "atr", "trueHigh", "trueLow"])


@fn("lagATR(HLC, n=, maType=, lag=, ...)")
def _lag_atr(r, env, HLC, n=None, maType=None, lag=None, dots=()):
    a = _atr(r, env, HLC, n, maType, dots).table()[:, 1:2]
    return like(HLC, shifted(a, whole(lag, 1)), ["atr"])


@fn("ADX(HLC, n=, maType=, ...)")
def _adx(r, env, HLC, n=None, maType=None, dots=()):
    h, lo, c = ohlc(HLC)
    k = whole(n, 14)
    up, dn = np.diff(h, prepend=np.nan), -np.diff(lo, prepend=np.nan)
    plus, minus = np.where((up > dn) & (up > 0), up, 0.0 * up), np.where((dn > up) & (dn > 0), dn, 0.0 * dn)
    t = wilder_sum(true_range(h, lo, c)[0], k)
    p, m = 100 * wilder_sum(plus, k) / t, 100 * wilder_sum(minus, k) / t
    with np.errstate(all="ignore"):
        dx = np.where(p + m == 0, 0.0 * p, 100 * np.abs(p - m) / (p + m))
    return like(HLC, np.column_stack([p, m, dx, average(r, env, dx, num(k), maType, dots, True)]), ["DIp", "DIn", "DX", "ADX"])


@fn("stoch(HLC, nFastK=, nFastD=, nSlowD=, maType=, bounded=, smooth=, ...)", "stochastics", "stochastic")
def _stoch(r, env, HLC, nFastK=None, nFastD=None, nSlowD=None, maType=None, bounded=None, smooth=None, dots=()):
    h, lo, c = ohlc(HLC) if flat(HLC).shape[1] > 1 else [flat(HLC)[:, 0]] * 3
    k, s = whole(nFastK, 14), chars(["SMA"])
    hh, ll = highest(h, k), lowest(lo, k)
    if not truth(bounded, True):
        hh, ll = (np.concatenate([[np.nan], q[:-1]]) for q in (hh, ll))
    a, b = c - ll, hh - ll
    q = whole(smooth, 1)
    if q > 1:
        a, b = total(a, q), total(b, q)
    with np.errstate(all="ignore"):
        f = np.where(b == 0, 0.5, a / b)
    f[np.isnan(b)] = np.nan
    kinds = maType.v if isinstance(maType, L) and maType.v and isinstance(maType.v[0], L) else [maType if maType is not None else s] * 2
    d = average(r, env, f, nFastD or num(3.0), kinds[0], dots)
    return like(HLC, np.column_stack([f, d, average(r, env, d, nSlowD or num(3.0), kinds[-1], dots)]), ["fastK", "fastD", "slowD"])


@fn("SMI(HLC, n=, nFast=, nSlow=, nSig=, maType=, bounded=, ...)")
def _smi(r, env, HLC, n=None, nFast=None, nSlow=None, nSig=None, maType=None, bounded=None, dots=()):
    h, lo, c = ohlc(HLC)
    k = whole(n, 13)
    hh, ll = highest(h, k), lowest(lo, k)
    a, b = c - (hh + ll) / 2, hh - ll
    for q in (nSlow or num(25.0), nFast or num(2.0)):
        a, b = average(r, env, a, q, maType, dots), average(r, env, b, q, maType, dots)
    s = 100 * a / (b / 2)
    return like(HLC, np.column_stack([s, average(r, env, s, nSig or num(9.0), maType, dots)]), ["SMI", "signal"])


@fn("WPR(HLC, n=)")
def _wpr(r, env, HLC, n=None):
    h, lo, c = ohlc(HLC) if flat(HLC).shape[1] > 1 else [flat(HLC)[:, 0]] * 3
    hh, ll = highest(h, whole(n, 14)), lowest(lo, whole(n, 14))
    with np.errstate(all="ignore"):
        return like(HLC, np.where(hh == ll, 0.5, (hh - c) / (hh - ll)).reshape(-1, 1))


@fn("CCI(HLC, n=, maType=, c=, ...)")
def _cci(r, env, HLC, n=None, maType=None, c=None, dots=()):
    m, k = flat(HLC), whole(n, 20)
    v = sum(ohlc(HLC)) / 3 if m.shape[1] >= 3 else m[:, 0]
    a = average(r, env, v, num(k), maType if maType is not None else chars(["SMA"]), dots)
    d = moving(v, k, lambda w: np.abs(w - w.mean(1)[:, None]).mean(1))
    with np.errstate(all="ignore"):
        return like(HLC, ((v - a) / (one_num(c, 0.015) * d)).reshape(-1, 1), ["cci"])


@fn("CMO(x, n=)")
def _cmo(r, env, x, n=None):
    d = np.diff(one_col(x), prepend=np.nan)
    a, b = total(np.where(d > 0, d, 0 * d), whole(n, 14)), total(np.where(d < 0, -d, 0 * d), whole(n, 14))
    return like(x, (100 * (a - b) / (a + b)).reshape(-1, 1), ["cmo"])


def close_place(h, lo, c):
    with np.errstate(all="ignore"):
        return np.where(h == lo, 0.0, ((c - lo) - (h - c)) / (h - lo))


@fn("CLV(HLC)")
def _clv(r, env, HLC):
    return like(HLC, close_place(*ohlc(HLC)).reshape(-1, 1), ["clv"])


@fn("CMF(HLC, volume, n=)")
def _cmf(r, env, HLC, volume, n=None):
    v, k = one_col(volume), whole(n, 20)
    return like(HLC, (total(close_place(*ohlc(HLC)) * v, k) / total(v, k)).reshape(-1, 1), ["cmf"])


@fn("chaikinAD(HLC, volume)")
def _chaikin_ad(r, env, HLC, volume):
    return like(HLC, np.cumsum(close_place(*ohlc(HLC)) * one_col(volume)).reshape(-1, 1), ["ad"])


@fn("OBV(price, volume)")
def _obv(r, env, price, volume):
    d = np.sign(np.diff(one_col(price), prepend=np.nan))
    v = one_col(volume)
    return like(price, np.cumsum(np.where(np.isnan(d), v, d * v)).reshape(-1, 1), ["obv"])


@fn("MFI(HLC, volume, n=)")
def _mfi(r, env, HLC, volume, n=None):
    p = sum(ohlc(HLC)) / 3 if flat(HLC).shape[1] >= 3 else flat(HLC)[:, 0]
    f, d, k = p * one_col(volume), np.diff(p, prepend=np.nan), whole(n, 14)
    a, b = total(np.where(d > 0, f, 0 * d), k), total(np.where(d < 0, f, 0 * d), k)
    return like(HLC, (100 * a / (a + b)).reshape(-1, 1), ["mfi"])


@fn("aroon(HL, n=)")
def _aroon(r, env, HL, n=None):
    h, lo = ohlc(HL, "hl")
    k = whole(n, 20)
    u = 100 * moving(h, k + 1, lambda w: k - np.argmax(w[:, ::-1], 1).astype(float)) / k
    d = 100 * moving(lo, k + 1, lambda w: k - np.argmin(w[:, ::-1], 1).astype(float)) / k
    return like(HL, np.column_stack([u, d, u - d]), ["aroonUp", "aroonDn", "oscillator"])


@fn("SAR(HL, accel=)")
def _sar(r, env, HL, accel=None):
    h, lo = ohlc(HL, "hl")
    step, most = as_num(accel) if accel is not None else (0.02, 0.2)
    b, out = max(begin(h), begin(lo)), np.full(len(h), np.nan)
    long, af, ep = True, step, h[b]
    s = lo[b] - (h[b] - lo[b])      # one bar's range, not the spread of a series that is still to come
    out[b] = s
    for i in range(b + 1, len(h)):
        s += af * (ep - s)
        if long:
            s = min(s, lo[i - 1], lo[max(i - 2, b)])
            if lo[i] < s:
                long, s, ep, af = False, max(ep, h[i]), lo[i], step
            elif h[i] > ep:
                ep, af = h[i], min(af + step, most)
        else:
            s = max(s, h[i - 1], h[max(i - 2, b)])
            if h[i] > s:
                long, s, ep, af = True, min(ep, lo[i]), h[i], step
            elif lo[i] < ep:
                ep, af = lo[i], min(af + step, most)
        out[i] = s
    return like(HL, out.reshape(-1, 1), ["sar"])


@fn("DonchianChannel(HL, n=, include.lag=)")
def _donchian(r, env, HL, n=None, include_lag=None):
    h, lo = ohlc(HL, "hl") if flat(HL).shape[1] > 1 else [flat(HL)[:, 0]] * 2
    k = whole(n, 10)
    a, b = highest(h, k), lowest(lo, k)
    m = np.column_stack([a, (a + b) / 2, b])
    return like(HL, shifted(m, 1) if truth(include_lag) else m, ["high", "mid", "low"])


@fn("chaikinVolatility(HL, n=, maType=, ...)")
def _chaikin_volatility(r, env, HL, n=None, maType=None, dots=()):
    h, lo = ohlc(HL, "hl")
    a = average(r, env, h - lo, n or num(10.0), maType, dots)
    return like(HL, (a / shifted(a.reshape(-1, 1), whole(n, 10))[:, 0] - 1).reshape(-1, 1))


@fn("volatility(OHLC, n=, calc=, N=, mean0=, ...)")
def _volatility(r, env, OHLC, n=None, calc=None, N=None, mean0=None, dots=()):
    kind, k, y = one_text(calc, "close"), whole(n, 10), one_num(N, 260.0)
    m = flat(OHLC)
    if kind == "close":
        c = m[:, 0] if m.shape[1] == 1 else ohlc(OHLC, "c")[0]
        return like(OHLC, (deviation(np.log(c / np.concatenate([[np.nan], c[:-1]])), k) * math.sqrt(y)).reshape(-1, 1))
    o, h, lo, c = ohlc(OHLC, "ohlc")
    if kind == "parkinson":
        return like(OHLC, np.sqrt(y / (4 * k * math.log(2)) * total(np.log(h / lo) ** 2, k)).reshape(-1, 1))
    if kind == "garman.klass":
        return like(OHLC, np.sqrt(y / k * total(0.5 * np.log(h / lo) ** 2 - (2 * math.log(2) - 1) * np.log(c / o) ** 2, k)).reshape(-1, 1))
    raise RError(f"volatility calc = {kind}")


@fn("DPO(x, n=, maType=, shift=, percent=, ...)")
def _dpo(r, env, x, n=None, maType=None, shift=None, percent=None, dots=()):
    raise RError("DPO centres its average on bars that are still to come")


@fn("ZigZag(HL, ...)", "findPeaks", "findValleys")
def _zigzag(r, env, HL, dots=()):
    raise RError("turning points are known only bars later")


@fn("VHF(price, n=)")
def _vhf(r, env, price, n=None):
    v, k = one_col(price), whole(n, 28)
    return like(price, ((highest(v, k) - lowest(v, k)) / total(np.abs(np.diff(v, prepend=np.nan)), k)).reshape(-1, 1))


@fn("PBands(prices, n=, maType=, sd=, ..., fastn=, centered=, lavg=)")
def _pbands(r, env, prices, n=None, maType=None, sd=None, dots=(), fastn=None, centered=None, lavg=None):
    v, k = one_col(prices), whole(n, 20)
    kind = maType if maType is not None else chars(["SMA"])
    a, d = average(r, env, v, num(k), kind, dots), one_num(sd, 2.0) * deviation(v, k, False)
    return like(prices, np.column_stack([a - d, average(r, env, v, fastn or num(2.0), kind, dots), a + d]), ["dn", "center", "up"])


@fn("FRAMA(HLC, n=, FC=, SC=, triggerLag=, ...)")
def _frama(r, env, HLC, n=None, FC=None, SC=None, triggerLag=None, dots=()):
    """Ehlers' fractal adaptive average with a fastest and a slowest speed"""
    m = flat(HLC)
    h, lo = ohlc(HLC, "hl") if m.shape[1] > 1 else (m[:, 0], m[:, 0])
    k, fc, sc = whole(n, 20) // 2, one_num(FC, 1.0), one_num(SC, 200.0)
    p = (h + lo) / 2
    half = (highest(h, k) - lowest(lo, k)) / k
    full = (highest(h, 2 * k) - lowest(lo, 2 * k)) / (2 * k)
    with np.errstate(all="ignore"):
        d = (np.log(half + shifted(half.reshape(-1, 1), k)[:, 0]) - np.log(full)) / math.log(2)
        a = np.exp(math.log(2 / (sc + 1)) * (d - 1))
        old = (2 - a) / a
        a = np.clip(2 / ((sc - fc) * (old - 1) / (sc - 1) + fc + 1), 2 / (sc + 1), 1)
    out, b = np.full(len(p), np.nan), int(np.flatnonzero(~np.isnan(a))[0])
    e = p[b]
    for i in range(b, len(p)):
        e += (a[i] if a[i] == a[i] else 0.0) * (p[i] - e)
        out[i] = e
    return like(HLC, np.column_stack([out, shifted(out.reshape(-1, 1), whole(triggerLag, 1))[:, 0]]), ["FRAMA", "trigger"])


# --- prices ------------------------------------------------------------------------------------------------------------------------

def _columns():
    def one(name, what):
        def g(r, env, x):
            if isinstance(x, L):
                return x.v[field(x, what)]
            i = field(x, what)
            return series(x.index, x.table()[:, i], [x.a["cols"][i]]) if is_xts(x) else num(x.table()[:, i])
        TABLE[name] = Builtin(name, ["x"], g)
        TABLE["has." + name] = Builtin("has." + name, ["x", "..."], lambda r, env, x, dots=(): lgl(field(x, what, False) is not None))
    for n, w in (("Op", "Open"), ("Hi", "High"), ("Lo", "Low"), ("Cl", "Close"), ("Vo", "Volume"), ("Ad", "Adjusted"), ("Bi", "Bid"), ("As", "Ask")):
        one(n, w)

    def many(name, need):
        def g(r, env, x):
            i = [field(x, q) for q in need]
            return series(x.index, x.table()[:, i], [x.a["cols"][q] for q in i])
        TABLE[name] = Builtin(name, ["x"], g)
    for n, w in (("HLC", FIELDS[1:4]), ("OHLC", FIELDS[:4]), ("OHLCV", FIELDS[:5]), ("HL", FIELDS[1:3]), ("OHLCVA", FIELDS), ("HLCV", FIELDS[1:5])):
        many(n, w)

    def change(name, a, b, back):
        def g(r, env, x):
            m = x.table()
            p, q = m[:, field(x, a)], m[:, field(x, b)]
            return series(x.index, q / (np.concatenate([[np.nan], p[:-1]]) if back else p) - 1, [f"{name}"])
        TABLE[name] = Builtin(name, ["x"], g)
    for n, a, b, k in (("OpCl", "Open", "Close", False), ("ClCl", "Close", "Close", True), ("OpOp", "Open", "Open", True), ("HiCl", "High", "Close", False), ("LoCl", "Low", "Close", False), ("LoHi", "Low", "High", False), ("OpHi", "Open", "High", False), ("OpLo", "Open", "Low", False), ("ClOp", "Close", "Open", True)):
        change(n, a, b, k)
    for n in ("is.OHLC", "is.HLC", "is.OHLCV"):
        TABLE[n] = Builtin(n, ["x"], lambda r, env, x: lgl(all(field(x, q, False) is not None for q in FIELDS[1:4])))
    TABLE["is.BBO"] = Builtin("is.BBO", ["x"], lambda r, env, x: lgl(field(x, "Bid", False) is not None))


_columns()


@fn("getPrice(x, symbol=, prefer=, ...)")
def _get_price(r, env, x, symbol=None, prefer=None, dots=()):
    for name in [one_text(prefer)] if prefer is not None else ["price", "trade", "close"]:
        i = field(x, name, False)
        if i is not None:
            return series(x.index, x.table()[:, i], [x.a["cols"][i]])
    raise RError("subscript out of bounds, no price was discernible from the data")


@fn("Delt(x1, x2=, k=, type=)")
def _delt(r, env, x1, x2=None, k=None, type=None):
    a, n = flat(x1), whole(k, 0 if x2 is not None else 1)
    q = (flat(x2) if x2 is not None else a) / shifted(a, n)
    return like(x1, np.log(q) if one_text(type, "arithmetic") == "log" else q - 1, [f"Delt.{n}.{one_text(type, 'arithmetic')}"])


@fn("periodReturn(x, period=, subset=, type=, leading=, ...)", "dailyReturn", "allReturns")
def _period_return(r, env, x, period=None, subset=None, type=None, leading=None, dots=()):
    on = one_text(period, "daily")
    y = x if on == "daily" else periods(x, on)
    c = flat(y)[:, field(y, "Close", False) or 0]
    o = flat(y)[0, field(y, "Open", False) or 0]
    p = np.concatenate([[o], c[:-1]])
    return series(y.index, np.log(c / p) if one_text(type, "arithmetic") == "log" else c / p - 1, [f"{on}.returns"])


for _name in ("weekly", "monthly", "quarterly", "yearly"):
    TABLE[_name + "Return"] = Builtin(_name + "Return", ["x", "subset=", "type=", "leading=", "..."], lambda r, env, x, dots=(), _p=_name, **kw: _period_return(r, env, x, chars([_p]), **{k: v for k, v in kw.items() if k == "type"}))


@fn("Return.calculate(prices, method=)", "CalculateReturns")
def _returns(r, env, prices, method=None):
    m = flat(prices)
    q = m / shifted(m, 1)
    return like(prices, np.log(q) if one_text(method, "discrete") in ("log", "compound") else q - 1, names_of(prices))


@fn("adjustOHLC(x, ...)")
def _adjust(r, env, x, dots=()):
    return x


@fn("rle(x)")
def _rle(r, env, x):
    v = x.v
    e = np.concatenate([np.flatnonzero(v[1:] != v[:-1]) + 1, [len(v)]]) if len(v) else np.empty(0, int)
    return L([num(np.diff(e, prepend=0), "i"), V(v[e - 1], x.k)], ["lengths", "values"], {"class": ["rle"]})


@fn("factor(x, levels=, labels=, ...)", "as.factor")
def _factor(r, env, x, levels=None, labels=None, dots=()):
    t = as_text(x)
    lv = list(as_text(levels)) if levels is not None else sorted({q for q in t if q is not None})
    at = {q: i + 1.0 for i, q in enumerate(lv)}
    return V(np.array([at.get(q, math.nan) for q in t]), "i", {"levels": list(as_text(labels)) if labels is not None else lv, "class": ["factor"]})


@fn("levels(x)")
def _levels(r, env, x):
    return chars(x.a["levels"]) if "levels" in x.a else None


@fn("identical(x, y, ...)", "all.equal")
def _identical(r, env, x, y=None, dots=()):
    if x is None or y is None:
        return lgl(x is y)
    if isinstance(x, V) and isinstance(y, V):
        return lgl(len(x) == len(y) and bool(all(p == q or p != p and q != q for p, q in zip(as_text(x), as_text(y)))))
    return lgl(deparse_value(x) == deparse_value(y))


@fn("replace(x, list, values)")
def _replace(r, env, x, list, values):
    from .rlang import assign_at
    return assign_at(x, [list], values)


@fn("append(x, values, after=)")
def _append(r, env, x, values, after=None):
    if after is None or one_num(after) >= len(x):
        return join([x, values])
    k = whole(after)
    return join([subset(x, [num(np.arange(1.0, k + 1))]), values, subset(x, [num(np.arange(k + 1.0, len(x) + 1))])])


@fn("modifyList(x, val, ...)")
def _modify_list(r, env, x, val, dots=()):
    out = L(x.v, x.names, dict(x.a))
    for k, v in zip(val.names or (), val.v):
        out.put(k, v)
    return out


@fn("subset(x, subset=, select=, ...)")
def _subset(r, env, x, subset=None, select=None, dots=()):
    from .rlang import MISSING
    from .rlang import subset as cut
    return cut(x, [subset if subset is not None else MISSING, select if select is not None else MISSING], False)


@fn("Negate(f)")
def _negate(r, env, f):
    return Builtin("negated", ["..."], lambda r2, e2, dots=(): r2.call(TABLE["!"], [(None, r2.call(f, dots, e2))], e2))


@fn("nlminb(...)", "optim", "optimize", "auto.arima", "arima", "garch", "ugarchfit", "ugarchspec", "randomForest", "train", "svm", "neuralnet", "predict", "glm", "rpart", "xgboost")
def _models(r, env, dots=()):
    raise RError("a fitted model is not part of this reader")


for _k, _v in {"T": TRUE, "F": FALSE, "pi": num(math.pi), "letters": chars("abcdefghijklmnopqrstuvwxyz"), "LETTERS": chars("ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
               "month.abb": chars("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}.items():
    TABLE[_k] = _v


# --- odds and ends -----------------------------------------------------------------------------------------------------------------

def _moment(power, less):
    def f(r, env, x, na_rm=None, method=None, dots=()):
        """of the standardized values the mean third or fourth power (the packages' method "moment" / "excess")"""
        v = np.asarray(x.v, float)
        v = v[np.isfinite(v)]
        s = v.std() if len(v) else 0.0
        return num(float(np.mean(((v - v.mean()) / s) ** power)) - less if s > 0 else math.nan)
    return f


for _n, _p, _l in (("skewness", 3, 0.0), ("kurtosis", 4, 3.0)):
    TABLE[_n] = Builtin(_n, ["x", "na.rm=", "method=", "..."], _moment(_p, _l))


@fn("cut(x, breaks, labels=, include.lowest=, right=, ...)", "cut.default", ".bincode")
def _cut(r, env, x, breaks, labels=None, include_lowest=None, right=None, dots=()):
    v = np.asarray(x.v, float)
    b = np.sort(np.asarray(breaks.v, float))
    if len(b) == 1:
        lo, hi = np.nanmin(v), np.nanmax(v)
        b = np.linspace(lo, hi, int(b[0]) + 1)
        b[0], b[-1] = lo - (hi - lo) / 1000, hi + (hi - lo) / 1000
    closed = truth(right, True)
    i = np.searchsorted(b, v, "left" if closed else "right").astype(float)
    if truth(include_lowest, False):
        i[v == (b[0] if closed else b[-1])] = 1 if closed else len(b) - 1
    i[(i < 1) | (i > len(b) - 1) | np.isnan(v)] = np.nan
    if labels is not None and labels.k == "l" and not truth(labels):
        return V(i, "i")
    names = as_text(labels) if labels is not None and labels.k != "l" else np.array([f"({text_of(p)},{text_of(q)}]" if closed else f"[{text_of(p)},{text_of(q)})" for p, q in zip(b, b[1:])], object)
    return V(i, "i", {"class": ["factor"], "levels": list(names)})


@fn("length<-(x, value)")
def _set_length(r, env, x, value):
    n = int(one_num(value))
    if isinstance(x, L):
        return L((x.v + [None] * n)[:n], ((x.names or [""] * len(x)) + [""] * n)[:n] if x.names else None, dict(x.a))
    v = x.v[:n]
    return V(np.concatenate([v, np.full(n - len(v), None if x.k == "s" else np.nan, v.dtype)]), x.k)


@fn("diag<-(x, value)")
def _set_diag(r, env, x, value):
    m = x.table().copy()
    i = np.arange(min(m.shape))
    m[i, i] = np.resize(value.v, len(i))
    return V(m.T.ravel(), x.k, dict(x.a))


@fn("filter(x, ...)", "stats::filter", special=True)
def _series_filter(r, env, n):
    """rows of a table, or the linear filter of a series: y = x + a1 y[1] + a2 y[2] ... (recursive), a1 x + a2 x[1] ... (the past alone)"""
    got = [(k, r.ev(q, env)) if i == 0 else (k, q) for i, (k, q) in enumerate(n.args)]
    x = got[0][1]
    if isinstance(x, L):
        return TABLE["subset"].f(r, env, Call(Sym("subset"), [(got[0][0], Const(x)), *got[1:]]))
    a = {k or ("filter", "method", "sides", "circular", "init")[i]: r.ev(q, env) for i, (k, q) in enumerate(got[1:])}
    w = np.asarray(a["filter"].v, float)
    m = flat(x)
    out = np.full(m.shape, np.nan)
    if one_text(a.get("method"), "convolution").startswith("r"):
        for c in range(m.shape[1]):
            past = [0.0] * len(w)
            if a.get("init") is not None:
                past = list(np.resize(a["init"].v, len(w)).astype(float))
            for i, q in enumerate(m[:, c].tolist()):
                y = q + sum(p * z for p, z in zip(w, past))
                out[i, c] = y
                past = [y] + past[:-1]
    elif one_num(a.get("sides"), 2.0) != 1 and len(w) > 1:
        raise RError("filter() on both sides of a bar reads bars that have not come")
    else:
        k = len(w)
        for i in range(k - 1, len(m)):
            out[i] = (m[i - k + 1:i + 1][::-1] * w[:, None]).sum(axis=0)
    return V(out.T.ravel(), "d", {"dim": out.shape} if out.shape[1] > 1 else {})

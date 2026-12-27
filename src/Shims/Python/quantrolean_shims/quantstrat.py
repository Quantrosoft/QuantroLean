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
"""quantstrat's strategies: indicators, signals, rules and orders of an R script, worked out here.

Own code after the package's public manual pages (add.rule, ruleSignal, addOrder, ruleOrderProc, applyRules, osMaxPos, addPosLimit,
rulePctEquity). `World(prices)` belongs to one `rlang.Interp`; `prices` answers `bars(name)`, the prices a script asks for by name.

What the manual says and this file does: rules run in the order risk, orders, rebalance, exit, enter; an order is looked at from the
next bar on; a market order is filled there at the preferred price, the close without one; limit, stoplimit and stoptrailing orders
stand at the preferred price plus the threshold, whose sign follows from the side; a filled order cancels the others of its set and
starts its chain rules.

Where a fill of the original cannot be had, this file is stricter and says so in the result ("stricter"):
[GAP-FILL]      a stop the market opens beyond is filled at the open, not at its price;
[NO-HIGH-FILL]  a market order that prefers the high or the low is filled at the open;
[LONG-BARS]     on bars of a week or more a market order is filled at the next bar's open, not a bar later at its close."""
from __future__ import annotations

import math
import re

import numpy as np

from . import rlibrary
from .rlang import DAY, SILENT, TABLE, Builtin, Call, Closure, Env, L, Lang, RError, Sym, V, as_num, as_text, chars, fn, frame, is_xts, lgl, matrix, num, one_num, one_text, parse, series, store, truth, window
from .rlibrary import field, flat, index_of, period_ends, times_of, whole

SILENT.update("""updatePortf updateAcct updateEndEq tradeStats perTradeStats dailyStats dailyTxnPL dailyEqPL PortfReturns AcctReturns save.strategy load.strategy initSymbol updateStrat updateOrderMatrix
 durationStatistics walk.forward SharpeRatio SharpeRatio.annualized Return.annualized Return.cumulative maxDrawdown SortinoRatio KellyRatio CalmarRatio CAPM.beta CAPM.alpha VaR ES summary search
 estimateParametersHistorically tradeOrderStats tradeQuantiles tradeGraphs mcsim txnsim deflatedSharpe SharpeRatio.haircut haircutSharpe profitHurdle Sys.info exchange_rate checkBlotterUpdate
 fig.width setkey list.files file.info unzip gzcon url here clusterExport clusterEvalQ redenominate post.signal updatePosPL calcPortfAttr""".split())


class Order:
    __slots__ = ("qty", "price", "kind", "side", "gap", "at", "status", "group", "label", "prefer", "until", "rule")

    def __init__(self, qty, price, kind, side, gap, at, group, label, prefer, until, rule):
        self.qty, self.price, self.kind, self.side, self.gap, self.at, self.group, self.label, self.prefer, self.until, self.rule = qty, price, kind, side, gap, at, group, label, prefer, until, rule
        self.status = "open"


class Book:
    """the orders and fills of one symbol in one portfolio"""

    def __init__(self, portfolio, symbol):
        self.portfolio, self.symbol = portfolio, symbol
        self.orders, self.open, self.fills, self.pos, self.cost = [], [], [], 0.0, 0.0     # fills: bar, units, price, at the open, label
        self.limits = []        # (time, max, levels, min, levels)
        self.close = self.times = None


class World:
    def __init__(self, prices, r):
        self.prices, self.r = prices, r
        self.strategies, self.portfolios, self.accounts, self.books, self.instruments = {}, {}, {}, {}, {}
        self.runs, self.errors, self.stricter, self.loaded = [], {}, set(), []
        r.world = self
        r.absent = self.market
        for name in (".GlobalEnv", ".blotter", ".strategy", ".instrument"):
            r.base.vars[name] = r.top if name == ".GlobalEnv" else Env(None)

    def market(self, name):
        """[OWN-MARKETS] prices the author had in a file or a session: the object is called like the market"""
        if not re.fullmatch("[A-Z][A-Z0-9]{2,9}", str(name)) or self.prices.market(name) is None:
            return None
        self.r.top.vars[name] = loaded(self.r, name)
        return self.r.top.vars[name]

    def note(self, e):
        s = str(e)[:200]
        self.errors[s] = self.errors.get(s, 0) + 1

    def book(self, portfolio, symbol) -> Book:
        k = (portfolio, symbol)
        if k not in self.books:
            self.books[k] = Book(portfolio, symbol)
        return self.books[k]

    def equity(self, portfolios, when):
        """start plus what the books of the portfolios have made by a time"""
        out = 0.0
        for p in portfolios:
            for s in self.portfolios.get(p, {}).get("symbols", ()):
                b = self.books.get((p, s))
                if b is None or b.close is None:
                    continue
                i = int(np.searchsorted(b.times, when, "right")) - 1
                if i >= 0:
                    out += sum(-q * x + q * b.close[i] for k, q, x, _, _ in b.fills if k <= i)
        return out


def world(r) -> World:
    return r.world


# --- setting up --------------------------------------------------------------------------------------------------------------------

@fn("strategy(name, ..., assets=, constraints=, store=)")
def _strategy(r, env, name, dots=(), assets=None, constraints=None, store=None):
    n = one_text(name)
    s = Env(None)
    s.vars["name"] = chars([n])
    s.a = {"class": ["strategy"], "indicators": [], "signals": [], "rules": [], "sets": {}, "name": n}
    world(r).strategies[n] = s
    return s


def strat_of(r, x) -> Env:
    if isinstance(x, Env):
        return x
    s = world(r).strategies.get(one_text(x))
    if s is None:
        raise RError(f"object '{one_text(x)}' of type 'strategy' not found")
    return s


@fn("getStrategy(x, envir=)", "get.strategy")
def _get_strategy(r, env, x, envir=None):
    return strat_of(r, x)


TABLE["must.be.strategy"] = Builtin("must.be.strategy", ["x"], lambda r, env, x: strat_of(r, x))


@fn("rm.strat(name, silent=)", "delete.paramset")
def _rm_strat(r, env, name=None, silent=None, dots=()):
    w = world(r)
    for n in as_text(name) if isinstance(name, V) else ():
        w.portfolios.pop(n, None)
        w.accounts.pop(n, None)
        w.strategies.pop(n, None)
        for k in [k for k in w.books if k[0] == n]:
            del w.books[k]


@fn("initPortf(name=, symbols=, initPosQty=, initDate=, currency=, ...)")
def _init_portf(r, env, name=None, symbols=None, initPosQty=None, initDate=None, currency=None, dots=()):
    n = one_text(name, "default")
    world(r).portfolios[n] = {"symbols": list(dict.fromkeys(as_text(symbols) if symbols is not None else ())), "ordered": False}
    r.base.vars[".blotter"].vars["portfolio." + n] = L()
    return chars([n])


@fn("initAcct(name=, portfolios=, initDate=, initEq=, currency=, ...)")
def _init_acct(r, env, name=None, portfolios=None, initDate=None, initEq=None, currency=None, dots=()):
    n = one_text(name, "default")
    world(r).accounts[n] = {"portfolios": list(as_text(portfolios)), "eq": one_num(initEq, 1e5)}
    return chars([n])


@fn("initOrders(portfolio=, symbols=, initDate=, ...)")
def _init_orders(r, env, portfolio=None, symbols=None, initDate=None, dots=()):
    w, n = world(r), one_text(portfolio, "default")
    for k in [k for k in w.books if k[0] == n]:
        limits = w.books[k].limits
        w.books[k] = Book(*k)
        w.books[k].limits = limits


def _instruments():
    def g(r, env, primary_id=None, currency=None, multiplier=None, tick_size=None, identifiers=None, dots=(), _k="stock"):
        for n in as_text(primary_id):
            world(r).instruments[n] = L([chars([n]), currency if currency is not None else chars([n]), multiplier if multiplier is not None else num(1.0), chars([_k])], ["primary_id", "currency", "multiplier", "type"], {"class": [_k, "instrument"]})
        return chars(as_text(primary_id))
    for k in ("stock", "currency", "future", "instrument", "fund", "future_series", "synthetic", "bond", "option"):
        TABLE[k] = Builtin(k, ["primary_id=", "currency=", "multiplier=", "tick_size=", "identifiers=", "..."], lambda r, env, _k=k, **kw: g(r, env, _k=_k, **kw))
    TABLE["getInstrument"] = Builtin("getInstrument", ["x", "..."], lambda r, env, x, dots=(): world(r).instruments.get(one_text(x)))
    TABLE["ls_instruments"] = Builtin("ls_instruments", ["..."], lambda r, env, dots=(): chars(sorted(world(r).instruments)))
    TABLE["is.instrument.name"] = TABLE["is.instrument"] = Builtin("is.instrument", ["x"], lambda r, env, x: lgl(one_text(x) in world(r).instruments))


_instruments()


def clean(name: str) -> str:
    """the object getSymbols makes of a source's name"""
    return name.split(":")[-1].lstrip("^").replace("/", "").replace("=X", "")


def loaded(r, name, date_index=False):
    """[ALL-BARS] the prices of a name: all bars at hand, whatever window the script asked its source for"""
    got = world(r).prices.bars(name)
    if got is None:
        raise RError(f"unable to import \"{name}\": no bars")
    t, m = got
    n = clean(name)
    if n not in world(r).loaded:
        world(r).loaded.append(n)
    return series(t, np.column_stack([m, m[:, 3]]), [f"{n}.{q}" for q in rlibrary.FIELDS])


@fn("getSymbols(Symbols=, env=, reload.Symbols=, verbose=, warnings=, src=, symbol.lookup=, auto.assign=, from=, to=, ...)", "getSymbols.yahoo", "getSymbols.google", "getSymbols.FI", "getSymbols.oanda", "getSymbols.av", "getSymbols.tiingo", "loadSymbols")
def _get_symbols(r, env, Symbols=None, src=None, auto_assign=None, dots=(), **kw):
    src_ = one_text(src, "")
    if src_.upper() == "FRED":
        raise RError("no series of a statistics office here")
    names = list(as_text(Symbols)) if not isinstance(Symbols, L) else [q for v in Symbols.v for q in as_text(v)]
    names = [q.strip() for n in names for q in (n.split(";") if ";" in n else [n])]
    if auto_assign is not None and not truth(auto_assign, True):
        return loaded(r, names[0])
    into = kw.get("env") if isinstance(kw.get("env"), Env) else r.top
    done = []
    for n in names:
        try:
            into.vars[clean(n)] = loaded(r, n)
            done.append(clean(n))
        except RError as e:
            world(r).note(e)
    if not done:
        raise RError("no bars for " + ", ".join(names[:8]))
    return chars(done)


@fn("load(file, envir=, ...)", "attach_file")
def _load(r, env, file, envir=None, dots=()):
    """a file of prices: its market is in its name"""
    n = world(r).prices.named(one_text(file))
    if n is None:
        raise RError(f"cannot open the file '{one_text(file)}'")
    (envir if isinstance(envir, Env) else r.top).vars[n] = loaded(r, n)
    return chars([n])


@fn("source(file, ...)", "sys.source")
def _source(r, env, file, dots=()):
    """another file of the script's repository; one that is not there is passed over, its functions are missed where they are called"""
    name = (one_text(file) or "").replace(chr(92), "/").lower()
    end = "/" + name.rpartition("/")[2]
    hits = [q for q in r.files if ("/" + q).lower().endswith(end)]
    if hits:
        r.run(r.files.pop(max(hits, key=lambda q: (("/" + q).lower().endswith("/" + name.lstrip("./")), -len(q)))))


@fn("readRDS(file)", "tq_get", "Quandl", "Quandl.datatable", "getOandaInstrumentCandles", "binance_klines", "fxhistoricaldata", "get.hist.quote")
def _read_prices(r, env, file, dots=()):
    f = one_text(file)
    return loaded(r, world(r).prices.named(f) or f)


for _n in ("tq_get", "Quandl", "getOandaInstrumentCandles", "binance_klines", "get.hist.quote", "readRDS"):
    TABLE[_n] = Builtin(_n, ["file", "..."], _read_prices)


def in_file(r, file):
    """the prices of a file: of the market its name says, else of the instrument the script has described, else of the main market"""
    w, f = world(r), one_text(file)
    n = w.prices.named(f)
    if n is None:
        n = next((q for q in w.instruments if w.prices.market(q)), w.prices.main)
        w.note(f"no market in the name of the file '{f}': {n}")
    return loaded(r, n)


@fn("read.csv(file, ...)", "read.table", "fread", "read_csv", "read.csv2", "read_excel", "read.xlsx")
def _read_csv(r, env, file, dots=()):
    x = in_file(r, file)
    out = {"Date": chars(as_text(index_of(x)))}
    m = x.table()
    out.update({q: num(m[:, i]) for i, q in enumerate(rlibrary.FIELDS)})
    return frame(out)


@fn("read.zoo(file, ...)", "read_zoo")
def _read_zoo(r, env, file, dots=()):
    if isinstance(file, L):
        return r.call(TABLE["as.xts"], [(None, file)], env)
    x = in_file(r, file)
    return series(x.index, x.table(), rlibrary.FIELDS)


@fn("data(..., package=)", special=True)
def _data(r, env, n):
    for k, x in n.args:
        if k is None and isinstance(x, Sym):
            q = world(r).prices.named(x.name)
            if q is None:
                raise RError(f"data set '{x.name}' not found")
            r.top.vars[x.name] = loaded(r, q)


@fn("system.file(...)")
def _system_file(r, env, dots=()):
    return chars(["/".join(str(one_text(v)) for k, v in dots if k is None)])


# --- describing a strategy ---------------------------------------------------------------------------------------------------------

def _describe():
    def add(kind):
        def g(r, env, strategy, name, arguments=None, parameters=None, label=None, type=None, parent=None, dots=(), enabled=None, indexnum=None, path_dep=None, timespan=None, store=None, storefun=None):
            s = strat_of(r, strategy)
            f = name if isinstance(name, (Closure, Builtin)) else None
            spec = {"name": one_text(name) if f is None else getattr(f, "name", "function"), "f": f, "env": env, "args": arguments if isinstance(arguments, L) else L(), "label": one_text(label) if label is not None else None, "on": truth(enabled, True),
                    "parent": one_text(parent) if parent is not None else None, "span": one_text(timespan) if timespan is not None else None, "more": [(k, v) for k, v in dots if k]}
            if spec["label"] is None:
                spec["label"] = f"{spec['name']}.{'ind' if kind == 'indicators' else 'sig' if kind == 'signals' else 'rule'}"
            if kind == "rules":
                t = one_text(type)
                hits = [q for q in ("risk", "order", "rebalance", "exit", "enter", "chain") if t and q.startswith(t)] or (["enter"] if t in ("entry",) else [])
                if not hits:
                    raise RError(f"You must specify a type for a rule: {t}")
                spec["type"] = hits[0]
                if spec["type"] == "chain" and spec["parent"] is None:
                    raise RError("You must specify the label of the parent rule if ruletype=='chain'")
            q = s.a[kind]
            i = whole(indexnum) - 1 if indexnum is not None else None
            same = [j for j, w in enumerate(q) if kind != "rules" or w["type"] == spec["type"]]
            if i is not None and i < len(same):
                q[same[i]] = spec
            else:
                q.append(spec)
            return s
        return g
    base = ["strategy", "name", "arguments=", "parameters=", "label=", "...", "enabled=", "indexnum=", "store="]
    TABLE["add.indicator"] = Builtin("add.indicator", base, add("indicators"))
    TABLE["add.signal"] = Builtin("add.signal", base, add("signals"))
    TABLE["add.rule"] = Builtin("add.rule", ["strategy", "name", "arguments=", "parameters=", "label=", "type=", "parent=", "...", "enabled=", "indexnum=", "path.dep=", "timespan=", "store=", "storefun="], add("rules"))
    TABLE["add.init"] = Builtin("add.init", base, lambda r, env, strategy, dots=(), **kw: strat_of(r, strategy))


_describe()


@fn("enable.rule(strategy, type=, label=, enabled=, store=)")
def _enable(r, env, strategy, type=None, label=None, enabled=None, store=None):
    s, p = strat_of(r, strategy), one_text(label)
    for q in s.a["rules"]:
        if (type is None or q["type"] in as_text(type)) and (p is None or rlibrary.regex(chars([p])).search(q["label"] or "")):
            q["on"] = truth(enabled, True)
    return s


@fn("add.distribution(strategy, paramset.label, component.type, component.label, variable, weight=, label=, store=)")
def _distribution(r, env, strategy, paramset_label, component_type, component_label, variable, weight=None, label=None, store=None):
    s = strat_of(r, strategy)
    s.a["sets"].setdefault(one_text(paramset_label), []).append((one_text(component_type), one_text(component_label), variable))
    return s


@fn("add.distribution.constraint(strategy, ...)", "add.constraint")
def _constraint(r, env, strategy, dots=()):
    return strat_of(r, strategy)


@fn("addPosLimit(portfolio, symbol, timestamp=, maxpos=, longlevels=, minpos=, shortlevels=)")
def _add_limit(r, env, portfolio, symbol, timestamp=None, maxpos=None, longlevels=None, minpos=None, shortlevels=None):
    m, k = one_num(maxpos), one_num(longlevels, 1.0)
    t = times_of(timestamp)[0] if timestamp is not None and len(timestamp) else -math.inf
    world(r).book(one_text(portfolio), one_text(symbol)).limits.append((t if t == t else -math.inf, m, k, one_num(minpos, -m), one_num(shortlevels, k)))


# --- signals -----------------------------------------------------------------------------------------------------------------------

def columns(names, have) -> list:
    """the places of columns by their names: the name itself, else the end, the beginning, any part of one"""
    out = []
    for n in names:
        n = "" if n is None else str(n)
        hit = [i for i, c in enumerate(have) if c == n] or [i for i, c in enumerate(have) if c.endswith("." + n)] or [i for i, c in enumerate(have) if c.endswith(n)] \
            or [i for i, c in enumerate(have) if c.startswith(n)] or [i for i, c in enumerate(have) if n in c]
        if not hit and n:
            low, (head, _, tail) = [str(c).lower() for c in have], n.partition(".")
            hit = [i for i, c in enumerate(low) if c == n.lower() or c.endswith("." + n.lower())]       # [FIELD-NAMES]
            if not hit and head in ("EMA", "SMA", "WMA", "DEMA", "rsi", "RSI", "X1", "V1"):      # another version named the column of an unnamed indicator otherwise
                hit = [i for i, c in enumerate(have) if c == tail or c.endswith("." + tail)]
        if not hit or not n:
            raise RError(f"no column named '{n}'")
        out.append(hit[0])
    return out


@fn("match.names(match_names, data_names)")
def _match_names(r, env, match_names, data_names):
    return num([i + 1.0 for i in columns(as_text(match_names), list(as_text(data_names)))], "i")


WORDS = {"gt": np.greater, ">": np.greater, "lt": np.less, "<": np.less, "eq": np.equal, "==": np.equal, "=": np.equal, "gte": np.greater_equal, "gteq": np.greater_equal, "ge": np.greater_equal, ">=": np.greater_equal,
         "lte": np.less_equal, "lteq": np.less_equal, "le": np.less_equal, "<=": np.less_equal, "op": np.not_equal, "!=": np.not_equal}


def compared(a, b, how):
    f = WORDS.get(one_text(how, "gt"))
    if f is None:
        raise RError(f"relationship '{one_text(how)}'")
    with np.errstate(all="ignore"):
        return np.where(np.isnan(a) | np.isnan(b), np.nan, f(a, b).astype(float))


def begun(v):
    """TRUE where a condition becomes true, NA elsewhere"""
    d = np.diff(v, prepend=np.nan)
    return np.where(d == 1, 1.0, np.nan)


def signal(data, v, label):
    return V(series(data.index, v).v, "l", {"dim": (len(v), 1), "cols": [one_text(label, "signal")], "index": data.index, "class": ["xts", "zoo"]})


def two(data, cols):
    i = columns(as_text(cols), data.a["cols"])
    m = data.table()
    return [m[:, q] for q in i]


@fn("sigComparison(label, data=, columns, relationship=, offset1=, offset2=, ...)")
def _sig_comparison(r, env, label, data, columns, relationship=None, offset1=None, offset2=None, dots=()):
    a, b = two(data, columns)[:2]
    return signal(data, compared(a + one_num(offset1, 0.0), b + one_num(offset2, 0.0), relationship), label)


@fn("sigCrossover(label, data=, columns, relationship=, offset1=, offset2=, ...)")
def _sig_crossover(r, env, label, data, columns, relationship=None, offset1=None, offset2=None, dots=()):
    a, b = two(data, columns)[:2]
    return signal(data, begun(compared(a + one_num(offset1, 0.0), b + one_num(offset2, 0.0), relationship)), label)


@fn("sigThreshold(label, data=, column, threshold=, relationship=, cross=, ...)")
def _sig_threshold(r, env, label, data, column, threshold=None, relationship=None, cross=None, dots=()):
    v = compared(two(data, column)[0], one_num(threshold, 0.0), relationship)
    return signal(data, begun(v) if truth(cross) else v, label)


@fn("sigAND(label, data=, columns, cross=, ...)")
def _sig_and(r, env, label, data, columns, cross=None, dots=()):
    v = np.array(two(data, columns))
    v = np.where(np.isnan(v).any(0), np.where((v == 0).any(0), 0.0, np.nan), (v != 0).all(0).astype(float))
    return signal(data, begun(v) if truth(cross) else v, label)


@fn("sigPeak(label, data=, column, direction=, ...)")
def _sig_peak(r, env, label, data, column, direction=None, dots=()):
    v = two(data, column)[0] * (1 if one_text(direction, "peak") == "peak" else -1)
    a, b = np.concatenate([[np.nan], v[:-1]]), np.concatenate([[np.nan] * 2, v[:-2]])
    return signal(data, compared(a, b, None) * compared(a, v, None), label)


@fn("sigFormula(label, data=, formula, cross=, ...)")
def _sig_formula(r, env, label, data, formula, cross=None, dots=()):
    e, program = Env(env), parse(one_text(formula))[0]
    have, m = data.a["cols"], data.table()

    def bring(n):
        if isinstance(n, Sym) and n.name not in e.vars:
            try:
                e.vars[n.name] = num(m[:, columns([n.name], have)[0]])
            except RError:
                pass
        elif isinstance(n, Call):
            for _, q in ([] if isinstance(n.fn, Sym) else [(None, n.fn)]) + n.args:
                bring(q)
    out = None
    for _, n in program:
        bring(n)
        out = r.ev(n, e)
    v = np.resize(as_num(out), len(data.index))
    return signal(data, begun(v) if truth(cross) else v, label)


@fn("sigTimestamp(label, data=, timestamp, on=, ...)")
def _sig_timestamp(r, env, label, data, timestamp, on=None, dots=()):
    t = times_of(timestamp)
    unit = DAY if one_text(on, "days").startswith("day") else 1
    return signal(data, np.isin(data.index // unit, np.floor(t / unit)).astype(float), label)


# --- sizes -------------------------------------------------------------------------------------------------------------------------

def position(r, portfolio, symbol, when=None) -> float:
    b = world(r).books.get((one_text(portfolio), one_text(symbol)))
    return b.pos if b is not None else 0.0


@fn("getPosQty(Portfolio, Symbol, Date=, ...)")
def _pos_qty(r, env, Portfolio, Symbol, Date=None, dots=()):
    return num(position(r, Portfolio, Symbol))


@fn("getPosAvgCost(Portfolio, Symbol, Date=)")
def _pos_cost(r, env, Portfolio, Symbol, Date=None):
    b = world(r).books.get((one_text(Portfolio), one_text(Symbol)))
    return num(b.cost if b is not None else 0.0)


@fn("getPos(Portfolio, Symbol, Date=, ...)")
def _pos(r, env, Portfolio, Symbol, Date=None, dots=()):
    b = world(r).book(one_text(Portfolio), one_text(Symbol))
    return matrix([[b.pos, b.cost]], ["Pos.Qty", "Pos.Avg.Cost"])


@fn("getPosLimit(portfolio, symbol, timestamp=)")
def _pos_limit(r, env, portfolio, symbol, timestamp=None):
    b = world(r).book(one_text(portfolio), one_text(symbol))
    t = times_of(timestamp)[0] if timestamp is not None else math.inf
    now = [q for q in b.limits if q[0] <= t] or b.limits[:0]
    return V(np.array(now[-1][1:], float), "d", {"names": ["MaxPos", "LongLevels", "MinPos", "ShortLevels"]}) if now else None


@fn("getEndEq(Account, Date=)")
def _end_eq(r, env, Account, Date=None):
    w = world(r)
    a = w.accounts.get(one_text(Account)) or next(iter(w.accounts.values()), {"eq": 1e5, "portfolios": []})
    t = times_of(Date)[-1] if Date is not None and len(Date) else math.inf
    return num(a["eq"] + w.equity(a["portfolios"], t if t == t else math.inf))


@fn("getAccount(Account, ...)", ".getAccount")
def _get_account(r, env, Account, dots=()):
    return L([L([_end_eq(r, env, Account)], ["End.Eq"])], ["summary"])


def txns(b) -> V:
    m, held = [], 0.0
    for i, q, p, _, _ in b.fills:
        held += q
        m.append((q, p, held))
    return series(b.times[[f[0] for f in b.fills]] if b.fills else np.empty(0, np.int64), np.array(m, float).reshape(-1, 3), ["Txn.Qty", "Txn.Price", "Pos.Qty"])


@fn("getTxns(Portfolio, Symbol=, ...)")
def _get_txns(r, env, Portfolio, Symbol=None, dots=()):
    b = world(r).book(one_text(Portfolio), one_text(Symbol))
    return txns(b) if b.times is not None else None


@fn("getPortfolio(Portfolio, ...)", ".getPortfolio")
def _get_portfolio(r, env, Portfolio, dots=()):
    w, p = world(r), one_text(Portfolio)
    books = {s: b for (q, s), b in w.books.items() if q == p and b.times is not None}
    own = r.base.vars[".blotter"].vars.get("portfolio." + (p or ""))      # what the script has put into it
    own = [(k, v) for k, v in zip(own.names or (), own.v) if k] if isinstance(own, L) else []
    return L([L([L([txns(b)], ["txn"]) for b in books.values()], books.keys()), *[v for _, v in own]], ["symbols", *[k for k, _ in own]])


@fn("getOrderBook(portfolio, ...)")
def _get_order_book(r, env, portfolio, dots=()):
    return L([L()], [one_text(portfolio)])


@fn("updateOrders(portfolio, symbol, ..., side=, orderset=, oldstatus=, newstatus=, ordertype=)")
def _update_orders(r, env, portfolio, symbol, dots=(), side=None, orderset=None, oldstatus=None, newstatus=None, ordertype=None):
    b = world(r).book(one_text(portfolio), one_text(symbol))
    for o in b.open:
        if (side is None or o.side == one_text(side)) and (orderset is None or o.group == one_text(orderset)) and (ordertype is None or o.kind == one_text(ordertype)):
            o.status = one_text(newstatus, "canceled")
    b.open = [o for o in b.open if o.status == "open"]


@fn("getOrders(portfolio, symbol, status=, timespan=, ordertype=, side=, ...)")
def _get_orders(r, env, portfolio, symbol, status=None, timespan=None, ordertype=None, side=None, dots=()):
    b = world(r).book(one_text(portfolio), one_text(symbol))
    o = [q for q in b.open if (side is None or q.side == one_text(side)) and (ordertype is None or q.kind == one_text(ordertype))]
    return matrix(np.array([[text(q.qty), text(q.price), q.kind, q.side, q.status] for q in o], object).reshape(-1, 5), ["Order.Qty", "Order.Price", "Order.Type", "Order.Side", "Order.Status"], None, "s") if o else None


def text(x):
    return x if isinstance(x, str) else as_text(num(x if x is not None else math.nan))[0]


@fn("osNoOp(timestamp=, orderqty=, portfolio=, symbol=, ruletype=, ...)")
def _os_none(r, env, timestamp=None, orderqty=None, portfolio=None, symbol=None, ruletype=None, dots=()):
    if orderqty is not None and orderqty.k == "s" and orderqty.v[0] == "all":
        return num(-position(r, portfolio, symbol))
    return orderqty


@fn("osMaxPos(data=, timestamp=, orderqty=, ordertype=, orderside=, portfolio=, symbol=, ruletype=, digits=, ...)")
def _os_max_pos(r, env, data=None, timestamp=None, orderqty=None, ordertype=None, orderside=None, portfolio=None, symbol=None, ruletype=None, digits=None, dots=()):
    pos, side = position(r, portfolio, symbol), one_text(orderside, "long")
    if orderqty.k == "s":
        return num(-pos)
    q = orderqty.v[0]
    lim = _pos_limit(r, env, portfolio, symbol, timestamp)
    if lim is None:     # [NO-LIMIT] the original ends here: the limit of another book of the script, else one order
        world(r).stricter.add("NO-LIMIT")
        other = next((b.limits[-1] for b in world(r).books.values() if b.limits), None)
        lim = num(list(other[1:]) if other else [abs(q), 1.0, -abs(q), 1.0])
    most, up, least, down = lim.v
    d = whole(digits, 0)
    if side == "long":
        if q > 0:
            q = min(q, round(most / up, d)) if abs(q) > abs(most / up) or q + pos > most else q
            q = min(q, most - pos)
            return num(max(q, 0.0))
        return num(q if q + pos >= 0 else -pos)
    if q < 0:
        q = max(q, round(least / down, d)) if abs(q) > abs(least / down) or q + pos < least else q
        q = max(q, least - pos)
        return num(min(q, 0.0))
    return num(q if q + pos <= 0 else -pos)


def row_price(data, timestamp, prefer):
    i = int(np.searchsorted(data.index, times_of(timestamp)[0], "right")) - 1
    return i, float(data.table()[i, field(data, one_text(prefer, "Open"))])


@fn("osMaxDollar(data, timestamp, orderqty=, ordertype=, orderside=, portfolio=, symbol=, prefer=, tradeSize=, maxSize=, integerQty=, ...)")
def _os_max_dollar(r, env, data, timestamp, orderqty=None, ordertype=None, orderside=None, portfolio=None, symbol=None, prefer=None, tradeSize=None, maxSize=None, integerQty=None, dots=()):
    _, p = row_price(data, timestamp, prefer)
    held, size = position(r, portfolio, symbol) * p, one_num(tradeSize)
    most = one_num(maxSize, size)
    d = max(-abs(size), -abs(most) - held) if one_text(orderside) == "short" else min(abs(size), abs(most) - held)
    q = d / p
    q = math.trunc(q) if truth(integerQty, True) else q
    return num(max(q, 0.0) if one_text(orderside) != "short" else min(q, 0.0))


@fn("osDollarATR(orderside, tradeSize, pctATR, maxPctATR=, data=, timestamp=, symbol=, prefer=, portfolio=, integerQty=, atrMod=, rebal=, ...)")
def _os_dollar_atr(r, env, orderside, tradeSize, pctATR, maxPctATR=None, data=None, timestamp=None, symbol=None, prefer=None, portfolio=None, integerQty=None, atrMod=None, rebal=None, dots=()):
    i, _ = row_price(data, timestamp, prefer)
    name = "atr" + (one_text(atrMod, "") or "")
    j = next((k for k, c in enumerate(data.a["cols"]) if name in c), None)
    if j is None:
        raise RError(f"cannot find an indicator column containing '{name}'")
    a, short = data.table()[i, j], one_text(orderside) == "short"
    if a != a or a == 0:
        return num(0.0)
    size, pct = abs(one_num(tradeSize)), one_num(pctATR)
    room = size * one_num(maxPctATR, pct) - abs(position(r, portfolio, symbol)) * a
    q = max(min(size * pct, room), 0.0) / a
    q = math.floor(q) if truth(integerQty, True) else q
    return num(-q if short else q)


@fn("rulePctEquity(trade.percent=, ..., longlevels=, shortlevels=, digits=, refprice=, portfolio=, account=, symbol=, timestamp=)")
def _pct_equity(r, env, trade_percent=None, dots=(), longlevels=None, shortlevels=None, digits=None, refprice=None, portfolio=None, account=None, symbol=None, timestamp=None):
    w, p = world(r), one_text(portfolio)
    a = w.accounts.get(one_text(account)) if account is not None else next((q for q in w.accounts.values() if p in q["portfolios"]), None)
    e = (a or {"eq": 1e5})["eq"] + w.equity([p], times_of(timestamp)[0])
    q = e * one_num(trade_percent, 0.02)
    q = q / one_num(refprice) if refprice is not None else q
    q = round(q, whole(digits)) if digits is not None else q
    _add_limit(r, env, portfolio, symbol, timestamp, num(q), longlevels, None, shortlevels)


# --- running it --------------------------------------------------------------------------------------------------------------------

def formals_of(f):
    names = [p for p, _ in f.params] if isinstance(f, Closure) else [p.rstrip("=") for p in f.formals]
    return names, "..." in names


def ask(r, env, spec, extra, passed, first=()):
    """the function of an indicator, signal or rule with its arguments, those handed to applyStrategy and those of the engine"""
    f = spec["f"] or r.function(spec["name"], spec["env"])
    names, dots = formals_of(f)
    args = dict(first)
    for k, v in zip(spec["args"].names or [None] * len(spec["args"]), spec["args"].v):
        args[k or f"#{len(args)}"] = r.ev(v.node, env) if isinstance(v, Lang) else v
    args.update({k: v for k, v in passed if k in names})
    args.update({k: v for k, v in extra.items() if k not in args and (dots or k in names)})
    return f, [(None if k[0] == "#" else k, v) for k, v in args.items() if dots or k in names or k[0] == "#" or any(n.startswith(k) for n in names)]


def with_indicators(r, s, data, passed, env):
    for spec in s.a["indicators"]:
        if not spec["on"]:
            continue
        e = Env(env)
        e.vars["mktdata"] = data
        f, args = ask(r, e, spec, {}, passed)
        x = r.call(f, args, e)
        if not isinstance(x, V) or (x.dim or (len(x),))[0] != len(data.index) and not is_xts(x):
            continue
        cols = x.a.get("cols") if x.dim else None
        k = x.dim[1] if x.dim else 1
        cols = [c if c is not None else str(i + 1) for i, c in enumerate(cols)] if cols else [str(i + 1) for i in range(k)] if k > 1 else [spec["label"]]
        cols = cols if cols == [spec["label"]] else [f"{c}.{spec['label']}" for c in cols]
        x = V(x.v, x.k, {**x.a, "cols": cols}) if is_xts(x) else series(data.index, flat(x), cols)
        data = joined(data, x)
    return data


def joined(data, x):
    if len(x.index) != len(data.index) or not np.array_equal(x.index, data.index):
        at = np.searchsorted(x.index, data.index)
        at = np.minimum(at, len(x.index) - 1)
        m = np.where((x.index[at] == data.index)[:, None], flat(x)[at], np.nan)
    else:
        m = flat(x)
    return V(np.concatenate([data.v, m.T.ravel()]), "d", {**data.a, "dim": (data.dim[0], data.dim[1] + m.shape[1]), "cols": list(data.a["cols"]) + list(x.a["cols"])})


def with_signals(r, s, data, passed, env):
    for spec in s.a["signals"]:
        if not spec["on"]:
            continue
        e = Env(env)
        e.vars["mktdata"] = data
        f, args = ask(r, e, spec, {"label": chars([spec["label"]]), "data": data}, passed)
        x = r.call(f, args, e)
        if x is None:
            continue
        k = x.dim[1] if x.dim else 1
        cols = [spec["label"]] if k == 1 else [f"{c}.{spec['label']}" for c in x.a.get("cols") or range(1, k + 1)]
        data = joined(data, V(x.v, x.k, {**x.a, "cols": cols}) if is_xts(x) else series(data.index, flat(x), cols))
    return data


TABLE["applyIndicators"] = Builtin("applyIndicators", ["strategy", "mktdata", "parameters=", "..."], lambda r, env, strategy, mktdata, parameters=None, dots=(): with_indicators(r, strat_of(r, strategy), mktdata, handed(parameters, dots), env))
TABLE["applySignals"] = Builtin("applySignals", ["strategy", "mktdata", "indicators=", "parameters=", "..."], lambda r, env, strategy, mktdata, indicators=None, parameters=None, dots=(): with_signals(r, strat_of(r, strategy), mktdata, handed(parameters, dots), env))


def handed(parameters, dots):
    out = [(k, v) for k, v in dots if k]
    if isinstance(parameters, L):
        out += [(k, v) for k, v in zip(parameters.names or (), parameters.v) if k]
    return out


class Engine:
    """one symbol of one portfolio: the rules and the order book, bar after bar"""

    def __init__(self, r, s, portfolio, symbol, data, passed, env):
        self.r, self.s, self.portfolio, self.symbol, self.data, self.passed, self.env = r, s, portfolio, symbol, data, passed, env
        self.w, self.b = world(r), world(r).book(portfolio, symbol)
        m = self.m = data.table()
        self.cols = data.a["cols"]
        c = next((q for q in (field(data, n, False) for n in ("price", "trade", "close")) if q is not None), None)
        if c is None:
            raise RError("subscript out of bounds, no price was discernible from the data")
        o, h, lo = (field(data, n, False) for n in ("Open", "High", "Low"))
        self.o, self.h, self.lo, self.c = (m[:, q if q is not None else c] for q in (o, h, lo, c))
        self.b.close, self.b.times = carry(self.c), data.index
        self.when = index_of(data)
        d = np.median(np.diff(data.index)) if len(data.index) > 1 else DAY
        self.long_bars = d >= 5 * DAY
        self.n = self.fired = 0
        self.rules = {k: [] for k in ("risk", "rebalance", "exit", "enter", "chain")}
        self.events = np.zeros(len(data.index), bool)
        for spec in s.a["rules"]:
            if not spec["on"] or spec["type"] == "order":
                continue
            q = self.prepare(spec)
            self.rules[spec["type"]].append(q)
            if spec["type"] not in ("chain", "rebalance"):
                self.events |= q["when"]

    def prepare(self, spec):
        """where a rule can fire: the bars on which its signal column holds its value"""
        f = spec["f"] or self.r.function(spec["name"], spec["env"])
        q = {"spec": spec, "f": f, "own": isinstance(f, Closure) or f.f not in (_rule_signal, _rule_revoke)}
        n = len(self.data.index)
        q["when"] = np.ones(n, bool)
        args = {k: v for k, v in zip(spec["args"].names or (), spec["args"].v)}
        if "sigcol" in args:
            e = self.at(0)
            v = {k: self.r.ev(args[k].node, e) if isinstance(args[k], Lang) else args[k] for k in ("sigcol", "sigval") if k in args}
            col = self.m[:, columns(as_text(v["sigcol"])[:1], self.cols)[0]]
            q["when"] = col == one_num(v.get("sigval"), 1.0)
        if spec["span"]:
            inside = np.zeros(n, bool)
            inside[window(self.data, spec["span"])] = True
            q["when"] &= inside
        return q

    def at(self, i):
        e = Env(self.env)
        e.vars.update(mktdata=self.data, timestamp=self.stamp(i), curIndex=num(i + 1.0, "i"), portfolio=chars([self.portfolio]), symbol=chars([self.symbol]))
        return e

    def stamp(self, i):
        return V(self.when.v[i:i + 1], "d", {"class": self.when.a["class"]})

    def fire(self, q, i, chain_price=None):
        spec, e = q["spec"], self.at(i)
        extra = {"mktdata": self.data, "timestamp": e.vars["timestamp"], "portfolio": e.vars["portfolio"], "symbol": e.vars["symbol"], "ruletype": chars([spec["type"]]), "label": chars([spec["label"]]), "curIndex": e.vars["curIndex"]}
        if chain_price is not None:
            extra["chain.price"] = num(chain_price)
        try:
            f, args = ask(self.r, e, spec, extra, self.passed)
            self.fired += 1
            if q["own"]:
                self.r.call(f, args, e)
            else:
                f.f(self.r, e, engine=self, at=i, **{k.replace(".", "_"): v for k, v in args if k})
        except RError as x:
            if getattr(x, "ql_final", False):
                raise
            self.w.note(x)

    def run(self, a=0, b=None):
        self.r.top.vars["mktdata"] = self.data       # the script's own functions name it without being handed it
        last = len(self.data.index) if b is None else b
        hot = np.flatnonzero(self.events)
        i, k = a, int(np.searchsorted(hot, a))
        while i < last:
            if not self.b.open:         # nothing can happen before the next signal
                while k < len(hot) and hot[k] < i:
                    k += 1
                if k >= len(hot) or hot[k] >= last:
                    return
                i = int(hot[k])
            if self.events[i]:
                self.types(i, "risk")
            if self.b.open:
                self.orders(i)
            if self.events[i]:
                self.types(i, "exit")
                self.types(i, "enter")
            i += 1

    def types(self, i, kind):
        for q in self.rules[kind]:
            if q["when"][i]:
                self.fire(q, i)

    def orders(self, i):
        for o in list(self.b.open):
            if o.status != "open" or o.at >= i:
                continue
            if o.until is not None and self.data.index[i] > o.until:
                o.status = "canceled"
                continue
            q = o.qty
            if isinstance(q, str):
                q = -self.b.pos
                if q == 0 or (q > 0) == (o.side == "long"):
                    if o.rule != "chain" or self.b.pos == 0:
                        o.status = "canceled"
                    continue
            p, opened = self.price(o, q, i)
            if p is None or p != p:
                continue
            o.status = "closed"
            if o.qty != "trigger":
                self.fill(i, q, p, opened, o.label)
            if o.group:
                for x in self.b.open:
                    if x is not o and x.group == o.group and x.status == "open":
                        x.status = "canceled"
            for c in self.rules["chain"]:
                if c["spec"]["parent"] == o.label:
                    self.fire(c, i, p)
        self.b.open = [o for o in self.b.open if o.status == "open"]

    def price(self, o, q, i):
        """what an order is filled at on a bar, None if it is not; whether at the bar's open"""
        op, h, lo = self.o[i], self.h[i], self.lo[i]
        if o.kind == "market":
            p = (o.prefer or "").lower()
            if p[:4] in ("high", "low"):
                self.w.stricter.add("NO-HIGH-FILL")
                return op, True
            if self.long_bars and p != "open":
                self.w.stricter.add("LONG-BARS")
                return op, True
            if not p:
                return self.c[i], False
            return self.m[i, field(self.data, o.prefer)], p == "open"
        if o.kind in ("limit", "iceberg"):
            if q > 0 and lo <= o.price or q < 0 and h >= o.price:
                return o.price, False
            return None, False
        if q > 0 and h >= o.price or q < 0 and lo <= o.price:
            beyond = op > o.price if q > 0 else op < o.price
            if beyond:
                self.w.stricter.add("GAP-FILL")
            return (op, True) if beyond else (o.price, False)
        if o.kind == "stoptrailing":
            o.price = min(o.price, lo + o.gap) if q > 0 else max(o.price, h - o.gap)
        return None, False

    def fill(self, i, q, p, opened, label):
        b = self.b
        if b.pos * q >= 0:
            b.cost = (b.cost * abs(b.pos) + p * abs(q)) / (abs(b.pos) + abs(q))
        elif abs(q) > abs(b.pos):
            b.cost = p
        b.pos += q
        if abs(b.pos) < 1e-9:
            b.pos, b.cost = 0.0, 0.0
        b.fills.append((i, float(q), float(p), bool(opened), label))


def carry(c):
    c = c.copy()
    for i in np.flatnonzero(np.isnan(c)):
        c[i] = c[i - 1] if i else 0.0
    return c


@fn("ruleSignal(mktdata=, timestamp=, sigcol=, sigval=, orderqty=, ordertype=, orderside=, orderset=, threshold=, tmult=, replace=, delay=, osFUN=, pricemethod=, portfolio=, symbol=, ..., ruletype=, TxnFees=, prefer=, sethold=, label=, order.price=, chain.price=, time.in.force=)")
def _rule_signal(r, env, engine=None, at=None, **a):
    if engine is None:
        raise RError("ruleSignal outside of a strategy")
    return place(engine, at, a)


@fn("ruleRevoke(mktdata=, timestamp=, sigcol=, sigval=, orderside=, orderset=, portfolio=, symbol=, ruletype=, ...)")
def _rule_revoke(r, env, engine=None, at=None, orderside=None, orderset=None, **a):
    for o in engine.b.open:
        if (orderside is None or o.side == one_text(orderside)) and (orderset is None or o.group == one_text(orderset)):
            o.status = "revoked"
    engine.b.open = [o for o in engine.b.open if o.status == "open"]


def place(g: Engine, i, a):
    """ruleSignal(): the order a signal asks for"""
    b, kind, kindof = g.b, one_text(a.get("ruletype")), one_text(a.get("ordertype"), "market")
    qty = a.get("orderqty")
    word = qty.v[0] if qty is not None and qty.k == "s" else None
    q = one_num(qty, 0.0) if word is None else word
    if word is not None and word not in ("all", "trigger"):
        raise RError(f"orderqty '{word}'")
    side = one_text(a.get("orderside")) if a.get("orderside") is not None else None
    if side is None:
        side = "long" if b.pos > 0 else "short" if b.pos < 0 else ("long" if word or q > 0 else "short") if kind != "exit" else "short" if not word and q > 0 else "long"
    if word:
        if not (kind in ("exit", "risk") or kind == "chain"):
            raise RError("orderqty 'all'/'trigger' would produce nonsense, maybe use osMaxPos instead?")
        if kind != "chain" and (b.pos == 0 or (b.pos > 0) != (side == "long")):
            return
    sizer = a.get("osFUN")
    if sizer is not None and not (word and kind == "chain"):
        f = g.r.function(one_text(sizer), g.env) if isinstance(sizer, V) else sizer
        names, dots = formals_of(f)
        own = {"strategy": g.s, "data": g.data, "timestamp": a["timestamp"], "orderqty": qty if qty is not None else num(0.0), "ordertype": chars([kindof]), "orderside": chars([side]), "portfolio": chars([g.portfolio]), "symbol": chars([g.symbol]),
               "ruletype": chars([kind])}
        own |= {k: v for k, v in g.passed}
        more = {k: v for k, v in a.items() if k not in ("dots", "mktdata", "osFUN")}
        spec = next((x["spec"] for t in g.rules.values() for x in t if x["spec"]["label"] == one_text(a.get("label")) and x["spec"]["type"] == kind), None)
        if spec is not None:        # under the names the script wrote, dots and all
            more |= {k: a[k.replace(".", "_")] if k.replace(".", "_") in a else (g.r.ev(v.node, g.at(i)) if isinstance(v, Lang) else v) for k, v in zip(spec["args"].names or (), spec["args"].v) if k and k != "osFUN"}
        args = {**more, **own}
        x = g.r.call(f, [(k, v) for k, v in args.items() if k in names or dots and "_" not in k], g.at(i))
        if x is None:
            return
        if x.k == "s":
            word = x.v[0]
        else:
            q, word = float(x.v[0]) if len(x) else 0.0, None if x.k != "s" else word
    if word:
        q = -b.pos if kindof == "market" and kind != "chain" else word
    if not isinstance(q, str) and (q != q or q == 0):
        return
    buys = (side == "short") if isinstance(q, str) else q > 0
    prefer = one_text(a.get("prefer")) if a.get("prefer") is not None else None
    if a.get("order_price") is not None:
        p = one_num(a["order_price"])
    elif a.get("chain_price") is not None:
        p = one_num(a["chain_price"])
    elif prefer:
        p = g.m[i, field(g.data, prefer)]
    else:
        p = g.c[i]
    if p is None or p != p:
        return
    gap = a.get("threshold")
    if gap is not None and gap.k == "s":
        col = g.m[:, columns(gap.v[:1], g.cols)[0]]
        gap = num(col[i])
    gap = one_num(gap) if gap is not None else None
    if gap is not None and kindof != "market":
        if gap != gap:
            return
        gap = abs(gap * p) if truth(a.get("tmult")) else abs(gap)
        up = buys if kindof in ("stoplimit", "stoptrailing") else not buys
        p = p + gap if up else p - gap
    group = one_text(a.get("orderset")) if a.get("orderset") is not None else None
    until = a.get("time_in_force")
    until = None if until is None or until.k == "s" and until.v[0] in ("", "GTC") else times_of(until)[0] if until.k == "s" or until.a.get("class") else g.data.index[i] + until.v[0]
    if truth(a.get("replace"), True):
        for o in b.open:
            if o.at < i and (o.kind == kindof and o.side == side or group is not None and o.group == group):
                o.status = "replaced"
        b.open = [o for o in b.open if o.status == "open"]
    o = Order(q, p, kindof, side, gap or 0.0, i, group, one_text(a.get("label"), ""), prefer, until, kind)
    b.open.append(o)
    g.n += 1


@fn("addOrder(portfolio, symbol, timestamp, qty, price, ordertype, side, threshold=, orderset=, status=, statustimestamp=, prefer=, delay=, tmult=, replace=, return=, ..., TxnFees=, label=, time.in.force=)")
def _add_order(r, env, portfolio, symbol, timestamp, qty, price, ordertype, side, threshold=None, orderset=None, prefer=None, tmult=None, replace=None, label=None, dots=(), time_in_force=None, **kw):
    b = world(r).book(one_text(portfolio), one_text(symbol))
    g = b.engine if hasattr(b, "engine") else None
    if g is None:
        raise RError("addOrder outside of a strategy")
    i = int(np.searchsorted(g.data.index, times_of(timestamp)[0], "right")) - 1
    place(g, i, {"timestamp": timestamp, "orderqty": qty, "ordertype": ordertype, "orderside": side, "threshold": threshold, "orderset": orderset, "prefer": prefer, "tmult": tmult, "replace": replace, "label": label, "order_price": price,
                 "time_in_force": time_in_force, "ruletype": chars(["exit" if qty.k == "s" else "enter"])})


@fn("addTxn(Portfolio, Symbol, TxnDate, TxnQty, TxnPrice, ...)")
def _add_txn(r, env, Portfolio, Symbol, TxnDate, TxnQty, TxnPrice, dots=()):
    """[OWN-BOOKING] a script that books its trades itself, without orders"""
    w = world(r)
    p, s = one_text(Portfolio), one_text(Symbol)
    b = w.book(p, s)
    if b.close is None:
        x = r.get(s, env)
        b.close, b.times = carry(flat(x)[:, field(x, "Close", False) or 0]), x.index
        w.runs.append({"strategy": "addTxn", "portfolio": p, "books": {}, "orders": 0, "fired": 0, "booked": True})
    run = next(q for q in w.runs if q.get("booked") and q["portfolio"] == p)
    run["books"][s] = b
    q, x = as_num(TxnQty), as_num(TxnPrice)
    for k, t in enumerate(times_of(TxnDate)):
        i = int(np.searchsorted(b.times, t, "right")) - 1
        if i >= 0 and q[k % len(q)] != 0:
            b.pos += q[k % len(q)]
            b.fills.append((i, float(q[k % len(q)]), float(x[k % len(x)]), False, ""))


def apply_strategy(r, env, s, portfolios, mktdata, passed, symbols=None, by_period=False):
    w = world(r)
    if len(w.runs) >= 40:
        raise RError("enough runs of one script")
    for p in portfolios:
        have = list(symbols) if symbols is not None else w.portfolios.get(p, {}).get("symbols", [])
        if p not in w.portfolios:
            raise RError(f"Portfolio {p} not found, use initPortf() to create a new portfolio")
        engines = []
        for q in have:
            try:
                if mktdata is None and env.find(q) is None:      # its prices were in a file that is not here
                    r.top.vars[q] = loaded(r, q)
                data = mktdata if mktdata is not None else r.get(q, env)
                if not is_xts(data):
                    raise RError(f"{q} is no time series")
                e = Env(env)
                e.vars.update(symbol=chars([q]), portfolio=chars([p]), strategy=s)
                data = with_signals(r, s, with_indicators(r, s, data, passed, e), passed, e)
                g = Engine(r, s, p, q, data, passed, e)
                g.b.engine = g
                engines.append(g)
                if not by_period:
                    g.run()
            except (RError, ValueError, IndexError, TypeError, KeyError, AttributeError) as x:
                if getattr(x, "ql_final", False):
                    raise
                w.note(x if isinstance(x, RError) else f"{type(x).__name__}: {x}")
        if by_period and engines:
            rebalanced(engines, by_period)
        w.runs.append({"strategy": s.a["name"], "portfolio": p, "books": {g.symbol: g.b for g in engines}, "orders": sum(g.n for g in engines), "fired": sum(g.fired for g in engines), "wanted": len(have),
                       "signals": int(sum(int(q["when"].sum()) for g in engines for k in ("enter", "exit", "risk") for q in g.rules[k] if q["spec"]["args"].names))})
        for g in engines:
            g.data = g.m = None


def rebalanced(engines, on):
    """applyStrategy.rebalancing: every period begins with the rebalance rules of all symbols"""
    ends = sorted({int(t) for g in engines for t in g.data.index[period_ends(g.data.index, on)[1:] - 1]})
    at = {g.symbol: 0 for g in engines}
    for t in ends:
        for g in engines:
            a, b = at[g.symbol], int(np.searchsorted(g.data.index, t, "right"))
            if b <= a:
                continue
            for q in g.rules["rebalance"]:
                e = g.at
                g.at = lambda i, e=e, g=g: curious(e(i), g.stamp(i))
                g.fire(q, max(a - 1, 0))
                g.at = e
            g.run(a, b)
            at[g.symbol] = b


def curious(e, when):
    e.vars["curIndex"] = when
    return e


@fn("applyStrategy(strategy, portfolios=, mktdata=, parameters=, ..., debug=, symbols=, initStrat=, updateStrat=, initBySymbol=, gc=, delorders=, verbose=)")
def _apply_strategy(r, env, strategy, portfolios=None, mktdata=None, parameters=None, dots=(), debug=None, symbols=None, **kw):
    s = strat_of(r, strategy)
    apply_strategy(r, env, s, list(as_text(portfolios)) if portfolios is not None else [s.a["name"]], mktdata, handed(parameters, dots), as_text(symbols) if symbols is not None else None)


@fn("applyStrategy.rebalancing(strategy, portfolios=, mktdata=, parameters=, ..., debug=, symbols=, initStrat=, updateStrat=, verbose=)")
def _apply_rebalancing(r, env, strategy, portfolios=None, mktdata=None, parameters=None, dots=(), debug=None, symbols=None, **kw):
    s = strat_of(r, strategy)
    on = "months"
    for q in s.a["rules"]:
        if q["type"] == "rebalance" and q["args"].get("rebalance_on") is not None:
            on = one_text(q["args"].get("rebalance_on"))
    apply_strategy(r, env, s, list(as_text(portfolios)) if portfolios is not None else [s.a["name"]], mktdata, handed(parameters, dots), as_text(symbols) if symbols is not None else None, on)


@fn("apply.paramset(strategy.st, paramset.label, portfolio.st, account.st, ...)")
def _apply_paramset(r, env, strategy_st, paramset_label, portfolio_st, account_st=None, dots=()):
    """[PARAMSETS] a search over parameters: here one run, the strategy as written, or with the middle of every distribution"""
    s = strat_of(r, strategy_st)
    s.a["asked"] = (one_text(paramset_label), one_text(portfolio_st), env)


def middle(s, label):
    """the strategy with the middle value of every distribution of a set in place"""
    for kind, name, variable in s.a["sets"].get(label, ()):
        for spec in s.a["rules" if kind in ("enter", "exit", "chain", "risk", "order", "rebalance") else kind + "s"]:
            if spec["label"] == name:
                args = L(spec["args"].v, spec["args"].names or [])
                for k, v in zip(variable.names, variable.v):
                    x = v.v[(len(v) - 1) // 2]
                    args.put(k, V(np.array([x]), v.k) if isinstance(v, V) and v.k != "s" else chars([x]) if isinstance(v, V) else x)
                spec["args"] = args


def finish(r):
    """what a script describes and never runs: a search over parameters, a strategy whose last line is elsewhere"""
    w = world(r)
    ran = {q["strategy"] for q in w.runs if any(b.fills for b in q["books"].values())}
    for n, s in list(w.strategies.items()):
        if n in ran or not s.a["rules"]:
            continue
        label, p, env = s.a.get("asked") or (None, None, r.top)
        p = p if p in w.portfolios else n if n in w.portfolios else next(iter(w.portfolios), None)
        if p is None or not w.portfolios[p]["symbols"]:
            p = p or n
            w.portfolios[p] = {"symbols": [q for q in w.loaded if is_xts(r.top.vars.get(q))], "ordered": True}
        for how in ("as written", "middle") if s.a["sets"] else ("as written",):
            for k in [k for k in w.books if k[0] == p]:
                limits = w.books[k].limits
                w.books[k] = Book(*k)
                w.books[k].limits = limits
            if how == "middle":
                middle(s, label or next(iter(s.a["sets"])))
            before = len(w.runs)
            try:
                apply_strategy(r, env, s, [p], None, [])
            except RError as e:
                if getattr(e, "ql_final", False):
                    raise
                w.note(e)
            for q in w.runs[before:]:
                q["applied_here"] = how
            if any(b.fills for q in w.runs[before:] for b in q["books"].values()):
                break


def uncalled(r):
    """[UNCALLED] a strategy inside a function nobody calls: it is called with prices for what has no default"""
    w = world(r)
    symbol = w.loaded[0] if w.loaded else clean(w.prices.main)
    if symbol not in r.top.vars:
        r.top.vars[symbol] = loaded(r, symbol)
    x = r.top.vars[symbol]

    def uses(n, name):
        if isinstance(n, Call):
            return isinstance(n.fn, Sym) and n.fn.name == name or uses(n.fn, name) or any(uses(q, name) for _, q in n.args)
        return False
    for name, f in list(r.top.vars.items()):
        if not isinstance(f, Closure) or not (uses(f.body, "applyStrategy") or uses(f.body, "add.rule")):
            continue
        args = []
        for p, d in f.params:
            low = p.lower()
            if d is not None and "symbol" not in low or p == "...":
                if isinstance(d, (Call, Sym)) or d is None or p == "...":
                    continue
                continue
            if "symbol" in low or "ticker" in low or low in ("sym", "stock", "instrument"):
                args.append((p, chars([symbol])))
            elif "strat" in low or "name" in low or "portf" in low or "acc" in low:
                args.append((p, chars([name])))
            elif any(q in low for q in ("date", "start", "from")):
                args.append((p, chars(["1990-01-01"])))
            elif any(q in low for q in ("eq", "capital", "size", "cash")):
                args.append((p, num(1e5)))
            elif low in ("n", "period", "len", "length", "lookback") or low.startswith("n"):
                args.append((p, num(20.0)))
            else:
                args.append((p, x))
                r.top.vars[p] = x
        try:
            r.call(f, args, r.top)
        except (RError, ValueError, IndexError, TypeError, KeyError, AttributeError) as e:
            if getattr(e, "ql_final", False):
                raise
            w.note(e if isinstance(e, RError) else f"{type(e).__name__}: {e}")
        if any(b.fills for q in w.runs for b in q["books"].values()):
            return


@fn("%dopar%(it, body)", "%do%", special=True)
def _dopar(r, env, n):
    it = r.ev(n.args[0][1], env)
    out = []
    for i in range(max((len(v) for v in it.v), default=0)):
        e = Env(env)
        for k, v in zip(it.names, it.v):
            e.vars[k] = v.v[i] if isinstance(v, L) else V(v.v[i:i + 1], v.k)
        out.append(r.ev(n.args[1][1], e))
    return L(out)


@fn("foreach(...)")
def _foreach(r, env, dots=()):
    q = [(k, v) for k, v in dots if k and k[0] != "."]
    return L([v for _, v in q], [k for k, _ in q])


@fn("%<>%(x, f)", special=True)
def _pipe_into(r, env, n):
    store(r, env, n.args[0][1], TABLE["%>%"].f(r, env, n))


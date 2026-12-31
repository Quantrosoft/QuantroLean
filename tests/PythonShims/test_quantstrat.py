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
"""R scripts for quantstrat: the language against answers known from its manual, every indicator against a plain reckoning bar by bar, no
indicator knows a bar that has not come, the orders of a strategy against a reckoning by hand, the worker on a folder of bars."""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
sys.path.insert(0, str(ROOT))
from quantrolean_shims import quantstrat as Q  # noqa: E402
from quantrolean_shims import rlang as R  # noqa: E402
from quantrolean_shims import rlibrary  # noqa: E402

FAILS = []
nan = float("nan")
DAY = 86400


def check(name, ok, said=""):
    print("ok  " if ok else "FAIL", name, "" if ok else str(said)[:600])
    if not ok:
        FAILS.append(name)


def same(a, b, tol=1e-9):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return a.shape == b.shape and bool(np.all((np.isnan(a) & np.isnan(b)) | (np.abs(a - b) <= tol * np.maximum(1, np.maximum(np.abs(a), np.abs(b))))))


def bars(n=700, seed=4, seconds=DAY, start=1514764800):
    r = np.random.default_rng(seed)
    c = np.round(100 * np.exp(np.cumsum(r.normal(0, 0.012, n))), 2)
    o = np.round(np.concatenate([[100.0], c[:-1]]) + r.normal(0, 0.3, n), 2)
    h, low = np.round(np.maximum(o, c) + np.abs(r.normal(0, 0.5, n)), 2), np.round(np.minimum(o, c) - np.abs(r.normal(0, 0.5, n)), 2)
    return start + seconds * np.arange(n), np.column_stack([o, h, low, c, np.round(r.uniform(50, 500, n))])


class Prices:
    main = "AAA"

    def __init__(self, data):
        self.data = data

    def bars(self, name):
        return self.data.get(Q.clean(name))

    def named(self, written):
        return next((k for k in self.data if k in (written or "")), None)


def session(data=None):
    r = R.Interp()
    return r, Q.World(Prices(data or {}), r)


def value(text):
    r, _ = session()
    out = r.run(text)
    if r.skipped:
        return f"skipped {r.skipped}"
    return R.deparse_value(out)


# --- the language ------------------------------------------------------------------------------------------------------------------
for text, want in [
        ("-2^2", "-4"), ("2^-1", "0.5"), ("-1:3", "c(-1, 0, 1, 2, 3)"), ("5 %/% 2 + 5 %% 3", "4"), ("!TRUE & FALSE", "FALSE"), ("1:3 * 2", "c(2, 4, 6)"), ("c(1, NA, 3) > 2", "c(FALSE, NA, TRUE)"),
        ("x <- 5; y = x + 1; y -> z; z", "6"), ("f <- function(a, b = a * 2) a + b; f(3)", "9"), ("f <- function(x, ...) sum(..., x); f(1, 2, 3)", "6"), ("(function(x) x + 1)(2)", "3"), ("(\\(x) x * 2)(4)", "8"),
        ("if (FALSE) 1 else if (TRUE) 2 else 3", "2"), ("s <- 0; for (i in 1:10) { if (i == 3) next; if (i > 5) break; s <- s + i }; s", "12"), ("i <- 0; while (TRUE) { i <- i + 1; if (i >= 4) break }; i", "4"),
        ("x <- c(a = 1, b = 2); x[['b']]", "2"), ("x <- list(a = 1, b = list(c = 5)); x$b$c", "5"), ("x <- 1:5; x[-1]", "c(2, 3, 4, 5)"), ("x <- 1:5; x[x > 2]", "c(3, 4, 5)"), ("x <- 1:3; x[5] <- 9; x", "c(1, 2, 3, NA, 9)"),
        ("x <- list(); x$a <- 3; x[['b']] <- 4; names(x)", 'c("a", "b")'), ("x <- 1:3; names(x) <- c('a', 'b', 'c'); x['b']", "2"), ("x <- c(1, 2); names(x)[2] <- 'q'; names(x)", 'c("", "q")'),
        ("m <- matrix(1:6, nrow = 2); m[2, 3]", "6"), ("m <- matrix(1:6, nrow = 2, byrow = TRUE); m[2, ]", "c(4, 5, 6)"), ("dim(rbind(1:3, 4:6))", "c(2, 3)"), ("paste('a', 1:2, sep = '-')", 'c("a-1", "a-2")'), ("paste0('x', 1:3, collapse = '+')", '"x1+x2+x3"'),
        ("sprintf('%05.2f|%d|%s', 3.14159, 7L, 'q')", '"03.14|7|q"'), ("gsub('[aeiou]', '_', 'quant')", '"q__nt"'), ("sub('(a)(b)', '\\\\2\\\\1', 'xabab')", '"xbaab"'), ("sapply(1:3, function(i) i^2)", "c(1, 4, 9)"),
        ("Reduce(`+`, 1:4)", "10"), ("do.call('sum', list(1, 2, 3))", "6"), ("switch('b', a = 1, b = 2, 3)", "2"), ("switch('z', a = 1, 3)", "3"), ("is.null(NULL) && !is.na(3)", "TRUE"), ("ifelse(c(1, 5) > 3, 'hi', 'lo')", 'c("lo", "hi")'),
        ("seq(0, 1, by = 0.25)", "c(0, 0.25, 0.5, 0.75, 1)"), ("rep(c('a', 'b'), times = c(2, 1))", 'c("a", "a", "b")'), ("rev(sort(c(3, 1, 2)))", "c(3, 2, 1)"), ("which(c(F, T, T))", "c(2, 3)"), ("cumsum(1:4)", "c(1, 3, 6, 10)"),
        ("round(sd(c(1, 2, 3, 4)), 4)", "1.291"), ("as.character(as.Date('2020-02-28') + 2)", '"2020-03-01"'), ("format(as.Date('2020-03-01'), '%Y/%m')", '"2020/03"'), ("as.numeric(as.Date('2020-03-01') - as.Date('2020-02-01'))", "29"),
        ("weekdays(as.Date('2026-12-27'))", '"Sunday"'), ("f <- function(x) UseMethod('f'); f.default <- function(x) 1; f.foo <- function(x) 2; f(structure(3, class = 'foo'))", "2"), ("tryCatch(stop('no'), error = function(e) 'caught')", '"caught"'),
        ("x <- c(1, 2); f <- function() x <<- 9; f(); x", "9"), ("eval(parse(text = '1 + 2'))", "3"), ("a <- quote(b + 1); b <- 2; eval(a)", "3"), ("c(1, 2) %in% c(2, 5)", "c(FALSE, TRUE)"), ("c(4, 9) %>% sqrt %>% sum", "5"),
        ("x <- data.frame(a = 1:3, b = c('u', 'v', 'w')); x[x$a > 1, 'b']", 'c("v", "w")'), ("nrow(na.omit(data.frame(a = c(1, NA, 3))))", "2"), ("unlist(lapply(split(1:4, c('p', 'q', 'p', 'q')), sum))", "c(4, 6)"),
        ("x <- c(1, NA, 3, 4); x[x > 2] <- 0; x", "c(1, NA, 0, 0)"), ("x <- c(1, NA, 1); x[x > 2] <- 9; x", "c(1, NA, 1)"), ("levels(cut(c(1, 5, 9), c(0, 3, 10)))", 'c("(0,3]", "(3,10]")'),
        ("f <- function(n) round(1.2345, digits = n); g <- function(...) f(...); f(2)", "1.23"), ("h <- function(y) paste('a', sep = sep); h(1)", '"a"'), ("round(kurtosis(c(1, 2, 3, 4, 10)), 3)", "-0.212"),
        ("filter(c(1, 2, 3), 0.5, method = 'recursive')", "c(1, 2.5, 4.25)"), ("filter(1:4, c(1, 1), sides = 1)", "c(NA, 3, 5, 7)"),
        ("f <- function(n) if (n < 2) 1 else n * f(n - 1); f(5)", "120"), ("x <- 3; {x <- x + 1\n x}", "4"), ("f <- function(a) {\n  a +\n    1\n}\nf(1)", "2"), ("'%+%' <- function(a, b) paste0(a, b); 'x' %+% 'y'", '"xy"')]:
    got = value(text)
    check(f"R: {text[:70]!r}", got == want, f"{got} instead of {want}")
r, _ = session()
r.run("a <- 1\nb <- nothing_here + 1\nc1 <- a + 1")
check("a statement that fails is skipped, the next ones run", r.top.vars["c1"].v[0] == 2 and len(r.skipped) == 1 and "nothing_here" in r.skipped[0][1], r.skipped)
r.limit = 0.0
try:
    r.run("while (TRUE) 1")
    check("a script without an end is ended", False)
except R.RError as e:
    check("a script without an end is ended", getattr(e, "ql_final", False), e)

# --- time series -------------------------------------------------------------------------------------------------------------------
B = bars()
t, m = B
o, h, low, c, v = m.T
N = len(t)


def table(text, data=None):
    r, _ = session(data or {"AAA": B})
    out = r.run("getSymbols('AAA', from = '1990-01-01')\n" + text)
    assert not r.skipped, (text, r.skipped)
    return rlibrary.flat(out)


def plain_ema(x, n, k):
    out, b = [nan] * len(x), next(i for i, q in enumerate(x) if q == q)
    out[b + n - 1] = sum(x[b:b + n]) / n
    for i in range(b + n, len(x)):
        out[i] = k * x[i] + (1 - k) * out[i - 1]
    return np.array(out)


def win(x, n, f):
    return np.array([nan if i < n - 1 or any(q != q for q in x[i - n + 1:i + 1]) else f(x[i - n + 1:i + 1]) for i in range(len(x))])


check("getSymbols: the columns of a share", value("1") == "1" and same(table("AAA")[:, :5], m) and same(table("Cl(AAA)")[:, 0], c) and same(table("HLC(AAA)"), m[:, 1:4]))
check("a year, a range and a month of a series", len(table("AAA['2018']")) == 365 and len(table("AAA['2018-03/2018-04']")) == 61 and len(table("AAA['2019-02']")) == 28, "")
check("a range outside of the bars is ignored", len(table("AAA['2007/2009']")) == N and R.OUTSIDE[-1] == "2007/2009")
check("lag, diff, ROC", same(table("lag(Cl(AAA), 2)")[:, 0], np.r_[nan, nan, c[:-2]]) and same(table("diff(Cl(AAA))")[:, 0], np.r_[nan, np.diff(c)]) and same(table("ROC(Cl(AAA), n = 3, type = 'discrete')")[:, 0], np.r_[[nan] * 3, c[3:] / c[:-3] - 1]))
check("two series meet on the times both have", len(table("Cl(AAA)[1:10] + Cl(AAA)[5:20]")) == 6)
check("merge keeps all times", table("merge(Cl(AAA)[1:10], Cl(AAA)[5:20])").shape == (20, 2))
mo = table("to.monthly(AAA)")
d = (t.astype("M8[s]").astype("M8[M]")).astype(int)
first = np.flatnonzero(np.r_[True, np.diff(d) != 0])
check("to.monthly", same(mo[:, 0], o[first]) and same(mo[:, 1], [h[d == q].max() for q in np.unique(d)]) and same(mo[:, 3], [c[d == q][-1] for q in np.unique(d)]) and same(mo[:, 4], [v[d == q].sum() for q in np.unique(d)]))
check("apply.weekly and endpoints", same(table("apply.weekly(Cl(AAA), max)")[:3, 0], [c[:7].max(), c[7:14].max(), c[14:21].max()]), table("apply.weekly(Cl(AAA), max)")[:3, 0])
check("cells of a series chosen by a condition", same(table("x <- Cl(AAA); y <- SMA(x, 5); x[y > x] <- 0; x")[:, 0], np.where(win(c, 5, np.mean) > c, 0, c)))
check("a table with two of its columns under other names", same(table("x <- AAA[, 1:4]; names(x) <- c('Close', 'High', 'Low', 'Open'); x$Open")[:, 0], o))
check("series that hold a time twice keep their rows", table("x <- rbind(Hi(AAA)[1:3], Lo(AAA)[1:3]); cbind(x, x * 2)").shape == (6, 2))
check("rollapply", same(table("rollapply(Cl(AAA), 5, function(x) max(x) - min(x))")[:, 0], np.r_[[nan] * 4, [np.ptp(c[i - 4:i + 1]) for i in range(4, N)]]))

# --- indicators, each reckoned bar by bar ------------------------------------------------------------------------------------------
up, dn = np.r_[nan, np.maximum(np.diff(c), 0)], np.r_[nan, np.maximum(-np.diff(c), 0)]
tr = np.r_[nan, [max(h[i], c[i - 1]) - min(low[i], c[i - 1]) for i in range(1, N)]]
typ = (h + low + c) / 3
hh, ll = win(h, 14, max), win(low, 14, min)
k14 = (c - ll) / (hh - ll)
fast, slow = plain_ema(c, 12, 2 / 13), plain_ema(c, 26, 2 / 27)
macd = 100 * (fast / slow - 1)
au, ad = plain_ema(up, 14, 1 / 14), plain_ema(dn, 14, 1 / 14)
sd20 = win(c, 20, np.std)
sma20 = win(c, 20, np.mean)
since_high, since_low = (np.array([nan if i < 20 else 100 * (20 - min(j for j in range(21) if x[i - j] == f(x[i - 20:i + 1]))) / 20 for i in range(N)]) for x, f in ((h, max), (low, min)))
for name, text, want in [
        ("SMA", "SMA(Cl(AAA), 20)", sma20), ("EMA", "EMA(Cl(AAA), n = 12)", fast), ("EMA wilder", "EMA(Cl(AAA), 14, wilder = TRUE)", plain_ema(c, 14, 1 / 14)), ("WMA", "WMA(Cl(AAA), 4)", win(c, 4, lambda w: np.dot(w, [1, 2, 3, 4]) / 10)),
        ("RSI", "RSI(Cl(AAA), 14)", 100 * au / (au + ad)), ("RSI of plain averages", "RSI(Cl(AAA), 5, maType = 'SMA')", 100 * win(up, 5, np.mean) / (win(up, 5, np.mean) + win(dn, 5, np.mean))),
        ("MACD", "MACD(Cl(AAA), 12, 26, 9)", np.column_stack([macd, plain_ema(macd, 9, 0.2)])), ("MACD in points", "MACD(Cl(AAA), 12, 26, 9, percent = FALSE)[, 1]", fast - slow),
        ("BBands", "BBands(Cl(AAA), 20, sd = 2)", np.column_stack([sma20 - 2 * sd20, sma20, sma20 + 2 * sd20, (c - sma20 + 2 * sd20) / (4 * sd20)])), ("BBands of high, low, close", "BBands(HLC(AAA), n = 10)$mavg", win(typ, 10, np.mean)),
        ("ATR", "ATR(HLC(AAA), 14)$atr", plain_ema(tr, 14, 1 / 14)), ("ATR of the whole table", "ATR(AAA, 14)$tr", tr), ("CCI", "CCI(HLC(AAA), 20)", win(typ, 20, lambda w: (w[-1] - np.mean(w)) / (0.015 * np.mean(np.abs(w - np.mean(w)))))),
        ("stoch", "stoch(HLC(AAA))", np.column_stack([k14, win(k14, 3, np.mean), win(win(k14, 3, np.mean), 3, np.mean)])), ("Donchian channel", "DonchianChannel(HLC(AAA)[, 1:2], 15)", np.column_stack([win(h, 15, max), (win(h, 15, max) + win(low, 15, min)) / 2, win(low, 15, min)])),
        ("aroon", "aroon(HL(AAA), 20)", np.column_stack([since_high, since_low, since_high - since_low])), ("runSD", "runSD(Cl(AAA), 10)", win(c, 10, lambda w: np.std(w, ddof=1))), ("runMax", "runMax(Hi(AAA), 9)", win(h, 9, max)),
        ("runPercentRank", "runPercentRank(Cl(AAA), 30)", win(c, 30, lambda w: (sum(w < w[-1]) + 0.5 * sum(w == w[-1])) / 30)), ("OBV", "OBV(Cl(AAA), Vo(AAA))", np.cumsum(np.r_[v[0], np.sign(np.diff(c)) * v[1:]])),
        ("runCor", "runCor(Cl(AAA), Vo(AAA), 25)", np.array([nan if i < 24 else np.corrcoef(c[i - 24:i + 1], v[i - 24:i + 1])[0, 1] for i in range(N)]))]:
    got = table(text)
    check(f"indicator {name}", same(got, np.asarray(want, float).reshape(N, -1), 1e-8), "")

for text in ["SMA(Cl(AAA), 20)", "RSI(Cl(AAA))", "MACD(Cl(AAA))", "BBands(HLC(AAA))", "ATR(HLC(AAA))", "ADX(HLC(AAA))", "SAR(HL(AAA))", "stoch(HLC(AAA))", "SMI(HLC(AAA))", "CCI(HLC(AAA))", "CMF(HLC(AAA), Vo(AAA))", "MFI(HLC(AAA), Vo(AAA))",
             "aroon(HL(AAA))", "TRIX(Cl(AAA))", "ZLEMA(Cl(AAA), 20)", "HMA(Cl(AAA), 20)", "DEMA(Cl(AAA))", "ALMA(Cl(AAA))", "EVWMA(Cl(AAA), Vo(AAA), 20)", "VWAP(Cl(AAA), Vo(AAA))", "CMO(Cl(AAA))", "WPR(HLC(AAA))", "VHF(Cl(AAA))", "FRAMA(HLC(AAA))",
             "volatility(OHLC(AAA), calc = 'garman.klass')", "chaikinVolatility(HL(AAA))", "PBands(Cl(AAA))", "runPercentRank(Cl(AAA), 50)", "roll_scale(Cl(AAA), 20)", "lagATR(HLC(AAA))", "rollapply(Cl(AAA), 7, median)", "na.locf(lag(Cl(AAA)))"]:
    whole, part = table(text), table(text, {"AAA": (t[:450], m[:450])})
    check(f"no bar to come in {text}", same(whole[:450], part), "")

# --- a strategy --------------------------------------------------------------------------------------------------------------------
HEAD = """
library(quantstrat)
currency('USD'); stock('AAA', currency = 'USD', multiplier = 1)
getSymbols('AAA', src = 'yahoo', from = '2000-01-01', to = '2010-01-01')
s <- p <- a <- 'one'
rm.strat(s)
initPortf(p, symbols = 'AAA', initDate = '1990-01-01', currency = 'USD')
initAcct(a, portfolios = p, initDate = '1990-01-01', currency = 'USD', initEq = 100000)
initOrders(portfolio = p, initDate = '1990-01-01')
strategy(s, store = TRUE)
add.indicator(s, name = 'SMA', arguments = list(x = quote(Cl(mktdata)), n = 10), label = 'fast')
add.indicator(s, name = 'SMA', arguments = list(x = quote(Cl(mktdata)), n = 30), label = 'slow')
add.signal(s, name = 'sigCrossover', arguments = list(columns = c('fast', 'slow'), relationship = 'gte'), label = 'up')
add.signal(s, name = 'sigCrossover', arguments = list(columns = c('fast', 'slow'), relationship = 'lt'), label = 'down')
"""
TAIL = "\nout <- applyStrategy(s, portfolios = p%s)\nupdatePortf(p)\nstats <- tradeStats(p)\nprint(stats)"


def fills(rules, more="", head=HEAD, data=None):
    r, w = session(data or {"AAA": B})
    r.run(head + rules + TAIL % more)
    assert not r.skipped, r.skipped
    return [(i, q, round(p, 6)) for i, q, p, _, _ in w.runs[-1]["books"]["AAA"].fills], w



f10, f30 = win(c, 10, np.mean), win(c, 30, np.mean)
above = np.where(np.isnan(f30), nan, (f10 >= f30).astype(float))
ups = [i for i in range(1, N) if above[i] == 1 and above[i - 1] == 0]
downs = [i for i in range(1, N) if above[i] == 0 and above[i - 1] == 1]
IN = "add.rule(s, name = 'ruleSignal', arguments = list(sigcol = 'up', sigval = TRUE, orderqty = 100, ordertype = 'market', orderside = 'long'%s), type = 'enter', label = 'IN')\n"
OUT = "add.rule(s, name = 'ruleSignal', arguments = list(sigcol = 'down', sigval = TRUE, orderqty = 'all', ordertype = 'market', orderside = 'long'%s), type = 'exit', label = 'OUT')\n"


def crossing(price):
    out, held = [], False
    for i in sorted(ups + downs):
        if i + 1 < N and (i in ups or held):
            out.append((i + 1, 100.0 if i in ups else -100.0, round(price[i + 1], 6)))
            held = i in ups
    return out


got, w = fills(IN % "" + OUT % "")
check("a market order is filled at the next close", got == crossing(c) and len(got) > 10, (got[:4], crossing(c)[:4]))
check("... at the next open where the rule prefers it", fills(IN % ", prefer = 'Open'" + OUT % ", prefer = 'Open'")[0] == crossing(o))
check("... or where applyStrategy says so", fills(IN % "" + OUT % "", ", prefer = 'Open'")[0] == crossing(o))
check("... never at a high", fills(IN % ", prefer = 'High'" + OUT % ", prefer = 'Open'")[0] == crossing(o))
got, _ = fills(IN % "" + OUT % "", ", parameters = list(n = 15)")
check("parameters of applyStrategy reach the indicators", got == [], got[:3])

chain = IN % ", prefer = 'Open', osFUN = 'osMaxPos'" + OUT % ", prefer = 'Open', orderset = 'oco'"
chain += "add.rule(s, name = 'ruleSignal', arguments = list(sigcol = 'up', sigval = TRUE, orderqty = 'all', ordertype = 'stoplimit', orderside = 'long', threshold = 0.02, tmult = TRUE, orderset = 'oco', replace = FALSE), type = 'chain', parent = 'IN', label = 'SL')\n"
chain += "add.rule(s, name = 'ruleSignal', arguments = list(sigcol = 'up', sigval = TRUE, orderqty = 'all', ordertype = 'limit', orderside = 'long', threshold = 0.03, tmult = TRUE, orderset = 'oco', replace = FALSE), type = 'chain', parent = 'IN', label = 'TP')\n"
want, i = [], 0
while i < N - 1:
    if i in ups:
        entry = o[i + 1]
        want.append((i + 1, 100.0, round(entry, 6)))
        j, sent = i + 2, None
        while j < N:
            if low[j] <= entry * 0.98:
                want.append((j, -100.0, round(min(o[j], entry * 0.98), 6)))
                break
            if h[j] >= entry * 1.03:
                want.append((j, -100.0, round(entry * 1.03, 6)))
                break
            if j - 1 in downs:
                want.append((j, -100.0, round(o[j], 6)))
                break
            j += 1
        i = j - 1 if j - 1 > i else i + 1
        if j in ups:
            pass
    i += 1
got, w = fills("addPosLimit(p, 'AAA', timestamp = '1990-01-01', maxpos = 100)\n" + chain)
check("stop and target of a filled entry, one cancels the other", got == want and len(got) > 10, (got[:8], want[:8]))
check("a stop the market opens beyond is filled at the open", "GAP-FILL" in w.stricter, w.stricter)

trail = IN % ", prefer = 'Open'" + "add.rule(s, name = 'ruleSignal', arguments = list(sigcol = 'up', sigval = TRUE, orderqty = 'all', ordertype = 'stoptrailing', orderside = 'long', threshold = quote(3), tmult = FALSE), type = 'chain', parent = 'IN', label = 'TRAIL')\n"
got, _ = fills(trail)
entry = ups[0] + 1
stop, j = o[entry] - 3, entry + 1
while low[j] > stop:
    stop = max(stop, h[j] - 3)
    j += 1
check("a trailing stop follows the highs of the bars before", got[1] == (j, -100.0, round(min(stop, o[j]), 6)), (got[:2], j, stop))

levels = "add.signal(s, name = 'sigThreshold', arguments = list(column = 'fast', threshold = 0, relationship = 'gt'), label = 'always')\naddPosLimit(p, 'AAA', timestamp = '1990-01-01', maxpos = 250, longlevels = 5)\n"
got, _ = fills(levels + "add.rule(s, name = 'ruleSignal', arguments = list(sigcol = 'always', sigval = TRUE, orderqty = 100, ordertype = 'market', orderside = 'long', osFUN = osMaxPos), type = 'enter')\n")
check("osMaxPos: no more than limit / levels at once, no more than the limit in all", [q for _, q, _ in got] == [50.0] * 5 and got[0][0] == 10, got)

own = """mine <- function(timestamp, orderqty, portfolio, symbol, ruletype, price_share, ...) {
  pos <- getPosQty(portfolio, symbol, timestamp)
  if (pos > 0) return(0)
  eq <- getEndEq('one', timestamp)
  floor(eq * price_share / as.numeric(Cl(mktdata[timestamp, ])))
}
"""
got, w = fills(own + IN % ", osFUN = mine, price_share = 0.5" + OUT % "")
check("a size function of the script", len(got) > 3 and got[0][1] == math.floor(50000 / c[ups[0]]) and got[1][1] == -got[0][1] and got[2][1] == math.floor((100000 + got[0][1] * (got[1][2] - got[0][2])) * 0.5 / c[got[2][0] - 1]), (got[:3], w.errors))

form = "add.signal(s, name = 'sigFormula', arguments = list(formula = '(SMA.fast > SMA.slow) & (AAA.Close > SMA.fast)', cross = TRUE), label = 'f')\n"
got, _ = fills(form + "add.rule(s, name = 'ruleSignal', arguments = list(sigcol = 'f', sigval = TRUE, orderqty = 1, ordertype = 'market', orderside = 'long'), type = 'enter')\n")
both = np.where(np.isnan(f30), nan, ((f10 > f30) & (c > f10)).astype(float))
check("sigFormula", [i for i, _, _ in got] == [i + 1 for i in range(1, N - 1) if both[i] == 1 and both[i - 1] == 0], got[:5])

r, w = session({"AAA": B})
r.run(HEAD.replace("strategy(s, store = TRUE)", "strategy(s, store = TRUE)\nn <- 5") + IN % "" + OUT % "" + "\nadd.distribution(s, paramset.label = 'x', component.type = 'indicator', component.label = 'fast', variable = list(n = 5:9), label = 'nf')\napply.paramset(s, paramset.label = 'x', portfolio.st = p, account.st = a, nsamples = 0)")
Q.finish(r)
check("a search over parameters is one run as written", w.runs[0]["applied_here"] == "as written" and [(i, q) for i, q, _, _, _ in w.runs[0]["books"]["AAA"].fills] == [(i, q) for i, q, _ in crossing(c)], w.runs)

r, w = session({"AAA": B})
r.run("run_it <- function(prices, symbol = 'df', n = 10) {\n" + HEAD.replace("library(quantstrat)", "") .replace("'AAA'", "symbol").replace("getSymbols(symbol, src = 'yahoo', from = '2000-01-01', to = '2010-01-01')", "") + IN % "" + OUT % "" + "\napplyStrategy(s, portfolios = p)\n}")
Q.uncalled(r)
check("a strategy in a function nobody calls", [(i, q) for i, q, _, _, _ in w.runs[0]["books"]["AAA"].fills] == [(i, q) for i, q, _ in crossing(c)] if w.runs else False, (w.runs, w.errors))

two = {"AAA": B, "BBB": bars(700, 9)}
r, w = session(two)
r.run("""syms <- c('AAA', 'BBB', 'CCC'); getSymbols(syms); for (x in syms) stock(x, currency = 'USD')
rm.strat('r'); initPortf('r', symbols = syms); initAcct('r', portfolios = 'r', initEq = 1e6); initOrders('r'); strategy('r', store = TRUE)
for (x in syms) addPosLimit('r', x, '1990-01-01', maxpos = 100)
add.indicator('r', name = 'SMA', arguments = list(x = quote(Cl(mktdata)), n = 10), label = 'ma')
add.signal('r', name = 'sigCrossover', arguments = list(columns = c('Close', 'ma'), relationship = 'gt'), label = 'up')
add.signal('r', name = 'sigCrossover', arguments = list(columns = c('Close', 'ma'), relationship = 'lt'), label = 'down')
add.rule('r', 'rulePctEquity', arguments = list(rebalance_on = 'months', trade.percent = 0.5, refprice = quote(last(getPrice(mktdata)[paste('::', curIndex, sep = '')])[, 1]), digits = 0), type = 'rebalance', label = 'reb')
add.rule('r', 'ruleSignal', arguments = list(sigcol = 'up', sigval = TRUE, orderqty = 1e6, ordertype = 'market', orderside = 'long', osFUN = 'osMaxPos'), type = 'enter', label = 'IN')
add.rule('r', 'ruleSignal', arguments = list(sigcol = 'down', sigval = TRUE, orderqty = 'all', ordertype = 'market', orderside = 'long'), type = 'exit', label = 'OUT')
applyStrategy.rebalancing('r', portfolios = 'r')""")
books = w.runs[0]["books"] if w.runs else {}
size = books["AAA"].fills[0][1] if books else 0
check("two markets, sized anew every month", set(books) == {"AAA", "BBB"} and abs(size - 1e6 * 0.5 / c[0]) < 1 and len({q for _, q, _, _, _ in books["AAA"].fills}) > 5 and not r.skipped, (list(books), size, w.errors, r.skipped))

# --- the worker --------------------------------------------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "bars").mkdir()
    for name, q in (("US500", B), ("EURUSD", bars(700, 5))):
        np.savez(tmp / "bars" / f"{name}_1d.npz", time=q[0], o=q[1][:, 0], h=q[1][:, 1], l=q[1][:, 2], c=q[1][:, 3], v=q[1][:, 4])

    def work(text, *more, name="x.R"):
        (tmp / name).write_text(text, encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", str(ROOT / "quantrolean_shims" / "run_quantstrat.py"), "--file", str(tmp / name), "--run-dir", str(tmp / "out"), "--bars", str(tmp / "bars"), "--trades", "--equity", *more], capture_output=True, text=True, check=False)
        assert p.returncode == 0, p.stderr[-1500:]
        return json.loads((tmp / "out" / "result.json").read_text(encoding="utf-8"))
    spy = (HEAD + IN % "" + OUT % "" + TAIL % "").replace("AAA", "SPY")
    x = work(spy, "--markets", "EURUSD", "--timeframes", "1d")
    want = crossing(c)
    check("the worker: the market a script names, then the charts", x["status"] == "ok" and [(q["symbol"], q["timeframe"], q.get("own")) for q in x["results"]] == [("US500", "1d", True), ("EURUSD", "1d", None)], x)
    one = x["results"][0]
    first = one["trade_list"][0]
    check("a trade of the worker", one["trades"] == len(want) // 2 and first[3:5] == [want[0][2], want[1][2]] and first[0] == t[want[0][0]] + DAY - 1 and first[6:8] == ["US500", "long"], first)
    line = [q.split(",") for q in (tmp / "out" / one["equity_file"]).read_text().split()[1:]]
    check("its equity, day by day", len(line) == N and abs(float(line[-1][1]) - 10000 - one["net"] - (one["open_at_end"] * (c[-1] - want[-1][2]) if len(want) % 2 else 0)) < 0.01, (line[-1], one["net"]))
    x = work(spy.replace("SPY", "NOBODY"), "--markets", "US500", "--timeframes", "1d", "--no-charts")
    check("a market without bars is the first of --markets", x["substituted"] == ["NOBODY"] and x["results"][0]["symbol"] == "US500" and x["results"][0]["trades"] == len(want) // 2, x)
    # [ITS-MARKET] the script calls the series it loaded by the name of another market
    said = spy.replace("SPY", "EURUSD").replace("getSymbols('EURUSD', ", "getSymbols('SPY', ").replace("s <- p <- a <- 'one'", "EURUSD <- SPY\ns <- p <- a <- 'one'")
    x = work(said, "--markets", "US500,EURUSD", "--timeframes", "1d")
    check("a series under a name of the script's own", [q["symbol"] for q in x["results"]] == ["US500", "US500", "EURUSD"] and [{v[6] for v in q["trade_list"]} for q in x["results"]] == [{"US500"}, {"US500"}, {"EURUSD"}],
          [(q["symbol"], q["trades"], {v[6] for v in q.get("trade_list", [])}) for q in x["results"]])
    x = work("\\section{A}\n<<one, echo=FALSE>>=\n" + spy + "\n@\ntext\n", "--no-charts", name="x.Rnw")
    check("R in a Sweave document", x["results"][0]["trades"] == len(want) // 2, x)
    x = work(spy.replace("'SMA'", "\u2018SMA\u2019"), "--no-charts")
    check("typographic quotes", x["results"][0]["trades"] == len(want) // 2, x)
    x = work("% made by a tool\n\\name{add.rule}\n\\usage{add.rule(strategy)}", "--no-charts")
    check("a manual page is no script", x["status"] == "no_strategy", x)
    sha = "c" * 64
    (tmp / "data" / "bots").mkdir(parents=True)
    (tmp / "data" / "blobs" / "aa").mkdir(parents=True)
    (tmp / "data" / "blobs" / "bb").mkdir(parents=True)
    (tmp / "data" / "blobs" / "aa" / "aa1").write_text("syms <- 'SPY'", encoding="utf-8")
    (tmp / "data" / "blobs" / "bb" / "bb1").write_text("stop('never run')\n'Average' <- function(x, n) SMA(x, n)", encoding="utf-8")
    (tmp / "data" / "bots" / f"{sha}.json").write_text(json.dumps({"path": "demo/a.R", "files": {"demo/names.R": "aa1", "R/average.R": "bb1"}, "before": [], "functions": ["R/average.R"]}), encoding="utf-8")
    x = work("source('names.R')\n" + spy.replace("'SMA'", "'Average'").replace("getSymbols('SPY'", "getSymbols(syms"), "--no-charts", "--data", str(tmp / "data"), name=f"{sha}.R")
    check("files of the script's repository: one it reads, one with a function it calls", x["results"][0]["trades"] == len(want) // 2, x)
    x = work("x <- 1", "--no-charts")
    check("no strategy in it", x["status"] == "no_strategy", x)

print("FAILED: " + ", ".join(FAILS) if FAILS else "all cases as measured")
sys.exit(1 if FAILS else 0)

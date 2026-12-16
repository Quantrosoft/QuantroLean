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
"""Worker: run the backtrader strategies of ONE file on the corpus bars and write a result JSON.

  python -I -B run_backtrader.py --file <script.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                                 [--bars <folder>] [--max-classes 4] [--max-bars 20000] [--trades]

The shim packages (src/Shims/Python) come first on sys.path, so `backtrader` and `talib` are QuantroLean's. The file
runs as __main__ under the sandbox (quantrolean_shims.sandbox), with an empty argv and stdin. When it calls
Cerebro.run(), that Cerebro is taken over ("captured"): its own broker, sizers, analyzers, observers, timers and
strategy parameters stay; every data source is replaced by corpus bars - name, filters and resample / replay links
kept, fromdate / todate dropped - and it runs once (an optimisation: its first parameter combination, as the shim's
Cerebro does); a captured Cerebro without any data (the script globbed a folder that is not here) gets one. A file
that never gets there (a data file or download it cannot have, arguments it demands, a run inside a function nobody
calls) runs each leaf Strategy subclass it defines in a Cerebro of its own ("own") on one data, and again on three
when the first run fails for want of a second data; the file's global name `cerebro` (which its strategies may read,
set in its main block) is then that Cerebro. The datas get the file's own feed class - when it defines several (one
per data), a class with the lines of all of them.

Corpus bars (the bars folder, quantrolean_shims/bars.py): the symbol comes from the words of the file (crypto, forex,
gold, Nasdaq, S&P words; default US500), the next datas get the next symbols, those of the first one's family (index,
forex, crypto) first; the time frame from the feed's own timeframe / compression (backtrader's default is Days; ticks
and seconds get 1-minute bars), built from the folder's base time frames, the last --max-bars bars. Datas of one time
frame keep only the time stamps they all have.
Prices above 500 are divided by a power of ten into 50 - 500 (share-price range; the factor is in the result).
Volumes are the folder's (tick counts of CFD quotes): they exercise the code, they are no basis for a volume signal.

Modules the file imports that this environment does not have (other packages, helper files of the bot's own
repository, modules of backtrader forks) become placeholders, so the classes still get defined; using one raises
MissingModuleError, reported with where = "missing-module" - an environment gap, not a shim gap. Installed modules
the file imports are loaded before the sandbox (some load native libraries on import, which the sandbox refuses).

Result: status per run (ok / error), the exception with the innermost frame and where it lies (shim / strategy /
library), trades, net, equity drawdown (broker value per bar), order outcomes, the datas used.

Differential test: with the environment variable QL_BT_REFERENCE set to the site folder of another backtrader
install (the original package), that backtrader is imported instead of the shim's (the other shim packages stay) and
the file runs the same way on the same bars (with the installed TA-Lib, not the shim's): each data keeps its class, only its loading is replaced by the corpus
bars (other lines NaN), and it is never live. The result names the engine ("engine": "reference")."""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import os
import re
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
REFERENCE = os.environ.get("QL_BT_REFERENCE") or ""
if REFERENCE:          # the original backtrader with the installed TA-Lib (it reads TA-Lib internals on import)
    sys.path.remove(str(SHIM_ROOT))
    import talib  # noqa: E402,F401
    sys.path.insert(0, str(SHIM_ROOT))
    sys.path.insert(0, REFERENCE)
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"

import numpy as np  # noqa: E402

import backtrader as bt  # noqa: E402
import backtrader.talib  # noqa: E402,F401
from backtrader.feed import AbstractDataBase, DataClone  # noqa: E402

if REFERENCE:
    import pandas as pd  # noqa: E402

    class _ResampledData:        # the original has no such class (its resampled datas are DataClones)
        pass

    def dates_to_num(dates) -> np.ndarray:
        return np.array([bt.date2num(pd.Timestamp(x).to_pydatetime()) for x in dates], dtype=float)

    _EMPTY = pd.DataFrame({n: [] for n in ("open", "high", "low", "close", "volume", "openinterest")},
                          index=pd.DatetimeIndex([], name="datetime"))
else:
    from backtrader.feed import _ResampledData, dates_to_num  # noqa: E402
from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.runner_common import (MissingModuleError, install_missing_finder, preload,  # noqa: E402
                                             utf8_output)

SYMBOL_WORDS = (("BTCUSD", r"\b(btc\w*|bitcoin|crypto\w*|binance|ccxt\w*|\w*usdt|bitmex|bybit|coinbase|kraken)\b"),
                ("ETHUSD", r"\b(eth|ethusd\w*|ethereum)\b"),
                ("EURUSD", r"\b(eur\w*|forex|fx\w*|oanda\w*|currenc\w*)\b"),
                ("GBPUSD", r"\b(gbp\w*|cable)\b"),
                ("XAUUSD", r"\b(gold|xau\w*|gld)\b"),
                ("NAS100", r"\b(nasdaq|qqq|ndx|nq|aapl|msft|tsla|nvda|amzn|goog\w*|meta)\b"),
                ("US500", r"(\bspy\b|s&p|\bsp500\b|\^gspc|\bspx\b|\bes\b)"))
FALLBACK_ORDER = ("US500", "NAS100", "EURUSD", "BTCUSD", "XAUUSD", "GBPUSD", "ETHUSD")
FAMILY = {"US500": "index", "NAS100": "index", "EURUSD": "fx", "GBPUSD": "fx", "BTCUSD": "crypto",
          "ETHUSD": "crypto", "XAUUSD": "metal"}
FIELDS = ("open", "high", "low", "close", "volume")
OWN_PACKAGES = ("backtrader", "talib", "quantrolean_shims")


class _Captured(BaseException):
    """raised by the patched Cerebro.run to end the file's own run before it starts"""


class _Bars(BarSource):
    def symbol_of(self, pair: str) -> str:
        return pair if pair in self.available else super().symbol_of(pair)


class _Stats(bt.Analyzer):
    """broker value per step, closed trades and order outcomes of one strategy"""

    def start(self):
        self.start_value = float(self.strategy.broker.getvalue())
        self.values, self.stamps, self.closed = [], [], []
        self.orders = Counter()

    def next(self):
        self.values.append(float(self.strategy.broker.getvalue()))
        self.stamps.append(float(self.strategy.datetime[0]))

    def notify_trade(self, trade):
        if trade.isclosed:
            self.closed.append(trade)

    def notify_order(self, order):
        if order.status not in (order.Submitted, order.Accepted):
            self.orders[order.getstatusname()] += 1

    def get_analysis(self):
        return {}


def where(path: str) -> str:
    p = os.path.abspath(path)
    if REFERENCE and p.startswith(os.path.abspath(REFERENCE)):
        return "reference"
    if p.startswith(str(SHIM_ROOT)):
        return "shim"
    if p == os.path.abspath(ARGS.file):
        return "strategy"
    return "library"


def describe_exc(e: BaseException) -> dict:
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    strat = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    own_syntax = isinstance(e, SyntaxError) and e.filename and os.path.abspath(e.filename) == os.path.abspath(ARGS.file)
    place = "missing-module" if isinstance(e, MissingModuleError) else (
        "strategy" if own_syntax else (where(inner.filename) if inner else "?"))
    return {"type": type(e).__name__, "msg": str(e)[:500],
            "module": getattr(e, "name", None) if isinstance(e, ImportError) else None,
            "where": place,
            "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": (f"{strat[-1].lineno}: {(strat[-1].line or '')[:160]}" if strat else ""),
            "tb": "".join(traceback.format_exception(type(e), e, e.__traceback__, limit=-6))[-2500:]}


def symbols_for(text: str) -> list:
    """the folder's symbols in the order the file's words suggest them, then the rest - those of the first one's
    family first (same trading hours, so further datas have the same bars as the first)"""
    low = text.lower()
    hits = sorted(((len(re.findall(rx, low)), -i, sym) for i, (sym, rx) in enumerate(SYMBOL_WORDS)), reverse=True)
    first = [sym for n, _, sym in hits if n > 0]
    rest = [s for s in FALLBACK_ORDER if s not in first]
    lead = FAMILY[(first or rest)[0]]
    return first + sorted(rest, key=lambda s: FAMILY[s] != lead)


def bars_tf(timeframe, compression) -> tuple:
    """(bars folder time frame, feed timeframe, feed compression) for a feed's own timeframe / compression"""
    tf, c = timeframe, max(int(compression or 1), 1)
    TF = bt.TimeFrame
    if tf in (TF.Ticks, TF.MicroSeconds, TF.Seconds):
        return "1m", TF.Minutes, 1
    if tf == TF.Minutes:
        if c % 1440 == 0:
            return f"{c // 1440}d", tf, c
        return (f"{c // 60}h" if c % 60 == 0 else f"{c}m"), tf, c
    if tf == TF.Weeks:
        return f"{c}w", tf, c
    if tf == TF.Months:
        return f"{c}M", tf, c
    if tf == TF.Years:
        return "1d", TF.Days, 1
    return f"{c}d", TF.Days, c


class Feeder:
    """puts corpus bars into the data sources of a Cerebro"""

    def __init__(self, bars: _Bars, symbols: list, max_bars: int):
        self.bars, self.symbols, self.max_bars = bars, symbols, max_bars
        self.used = []
        self._done = set()
        self._pending = []

    def _arrays(self, sym: str, tf: str) -> tuple:
        """the bars and the factor their prices were divided by: a power of ten that brings a first close above
        500 into 50 - 500, the range of the share prices the scripts are written for (a fixed order size of a few
        units is otherwise refused for margin on index or crypto prices); never scaled up"""
        df = self.bars.frame(sym, tf).tail(self.max_bars)
        first = float(df["close"].iloc[0]) if len(df) else 0.0
        scale = 1.0
        while first / scale >= 500.0:
            scale *= 10.0
        out = {"datetime": dates_to_num(df["date"])}
        for n in FIELDS:
            v = df[n].to_numpy(dtype=float)
            out[n] = v if n == "volume" else v / scale
        out["openinterest"] = np.zeros(len(df))
        return out, scale

    def fill(self, d):
        if id(d) in self._done:
            return
        self._done.add(id(d))
        if isinstance(d, (_ResampledData, DataClone)):
            if isinstance(getattr(d, "data", None), AbstractDataBase):
                self.fill(d.data)
            return
        sym = self.symbols[len(self.used) % len(self.symbols)]
        tf, tfe, comp = bars_tf(d._timeframe, d._compression)
        d._timeframe, d._compression = tfe, comp
        d.p.timeframe, d.p.compression = tfe, comp
        d.p.fromdate = d.p.todate = None
        d._started = False
        arrays, scale = self._arrays(sym, tf)
        names = list(d.lines.getlinealiases()) if REFERENCE else list(getattr(d, "_ql_lines", ()))
        extra = [n for n in names if n not in FIELDS and n not in ("datetime", "openinterest")]
        entry = {"name": d._name, "feed": type(d).__name__, "symbol": sym, "tf": tf,
                 "bars": int(len(arrays["datetime"])), "price_scale": scale, "nan_lines": extra}
        self.used.append(entry)
        self._pending.append((d, arrays, entry))

    def apply(self):
        """datas of one time frame get the bars of the time stamps they all have (as datas of one market would;
        the original backtrader cannot combine lines of datas of different lengths), then their bars"""
        by_tf = {}
        for d, arrays, entry in self._pending:
            by_tf.setdefault(entry["tf"], []).append((d, arrays, entry))
        for group in by_tf.values():
            if len(group) > 1:
                common = group[0][1]["datetime"]
                for _, arrays, _ in group[1:]:
                    common = np.intersect1d(common, arrays["datetime"])
                for i, (d, arrays, entry) in enumerate(group):
                    keep = np.isin(arrays["datetime"], common)
                    group[i] = (d, {k: v[keep] for k, v in arrays.items()}, entry)
                    entry["bars"] = int(keep.sum())
            for d, arrays, _ in group:
                if REFERENCE:
                    _load_from(d, arrays)
                else:
                    d._ql_arrays = arrays
        self._pending = []


def _load_from(d, arrays: dict):
    """reference engine: the data keeps its class (its lines, params, methods) but loads the given bars, one per
    _load(), and is never live"""
    names = list(d.lines.getlinealiases())
    cols = [np.asarray(arrays[n], dtype=float) if n in arrays else None for n in names]
    n_bars = len(arrays["datetime"])
    base = type(d)

    def start(self):
        AbstractDataBase.start(self)
        self._ql_i = 0

    def stop(self):
        pass

    def preload(self):
        AbstractDataBase.preload(self)

    def _load(self):
        i = self._ql_i
        if i >= n_bars:
            return False
        for k, col in enumerate(cols):
            self.lines[k][0] = col[i] if col is not None else float("nan")
        self._ql_i = i + 1
        return True

    d.__class__ = type(base)(base.__name__, (base,), {
        "start": start, "stop": stop, "preload": preload, "_load": _load, "islive": lambda self: False, "haslivedata": lambda self: False,
        "__module__": base.__module__})


def strategy_result(s, want_trades: bool) -> dict:
    st = next((a for a in s.analyzers if isinstance(a, _Stats)), None)
    res = {"class": type(s).__name__, "status": "ok"}
    if st is None:
        return res
    vals = np.asarray(st.values, dtype=float)
    end = float(vals[-1]) if len(vals) else st.start_value
    peak = np.maximum.accumulate(vals) if len(vals) else vals
    dd = peak - vals
    i = int(np.argmax(dd)) if len(dd) else 0
    pnl = [t.pnlcomm for t in st.closed]
    span = (st.stamps[-1] - st.stamps[0]) if len(st.stamps) > 1 else 0.0
    res.update({"trades": len(pnl), "wins": sum(1 for p in pnl if p > 0), "net": round(end - st.start_value, 2),
                "closed_pnl": round(float(sum(pnl)), 2), "start_value": round(st.start_value, 2),
                "equity_dd": round(float(dd[i]) if len(dd) else 0.0, 2),
                "equity_dd_pct_start": round(float(dd[i]) / st.start_value * 100, 2) if len(dd) and st.start_value
                else 0.0,
                "dd_at": str(bt.num2date(st.stamps[i])) if len(dd) else "", "steps": len(vals),
                "days": round(span, 1), "orders": dict(st.orders)})
    if want_trades:
        res["trade_list"] = [[str(bt.num2date(t.dtopen)), str(bt.num2date(t.dtclose)), getattr(t.data, "_name", ""),
                              round(t.price, 8), round(t.pnlcomm, 4), t.barlen] for t in st.closed]
    return res


def run_cerebro(cerebro, feeder: Feeder, label: str, run_kwargs: dict, want_trades: bool) -> list:
    """run one Cerebro on corpus bars; one result per strategy (or one error result for the run)"""
    t0 = time.time()
    stage = "data"
    try:
        for d in list(cerebro.datas):
            feeder.fill(d)
        feeder.apply()
        cerebro.addanalyzer(_Stats, _name="_ql_stats")
        stage = "run"
        out = cerebro.run(**run_kwargs)
        strats = [x for r in (out or []) for x in (r if isinstance(r, (list, tuple)) else [r])]
        results = [strategy_result(s, want_trades) for s in strats if isinstance(s, bt.Strategy)]
        if not results:
            results = [{"class": label, "status": "error", "stage": "run",
                        "error": {"type": "NoStrategy", "msg": "the run returned no strategy", "where": "?"}}]
    except BaseException as e:  # noqa: BLE001 - every failure is a result
        if isinstance(e, KeyboardInterrupt):
            raise
        results = [{"class": label, "status": "error", "stage": stage, "error": describe_exc(e)}]
    for r in results:
        r["datas"] = feeder.used
        r["seconds"] = round(time.time() - t0, 2)
    return results


def leaf_classes(mod) -> list:
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, bt.Strategy)
           and c.__module__ == mod.__name__]
    leaves = [c for c in own if not any(o is not c and issubclass(o, c) for o in own)]
    return leaves or own


def wants_more_datas(res: dict) -> bool:
    e = res.get("error") or {}
    line = (e.get("strategy_line") or "").lower()
    msg = (e.get("msg") or "").lower()
    return e.get("type") in ("IndexError", "KeyError", "AttributeError", "TypeError") and (
        "data" in line or "datas" in msg or "nonetype" in msg)


def feed_class(mod):
    """the data feed class the file defines (its extra lines are what the strategy reads), else PandasData. With
    several (one per data, e.g. execution bars and a signal feed) every data gets a class with the lines of all."""
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, AbstractDataBase)
           and c.__module__ == mod.__name__]
    leaves = [c for c in own if not any(o is not c and issubclass(o, c) for o in own)]
    if len(leaves) > 1:
        try:
            return type("_AllLinesFeed", tuple(leaves), {})
        except TypeError:       # bases that cannot be combined: the first one
            pass
    return leaves[0] if leaves else bt.feeds.PandasData


def new_feed(cls):
    src = _EMPTY if REFERENCE else None      # the original's PandasData reads its frame's columns when built
    try:
        return cls(dataname=src, timeframe=bt.TimeFrame.Minutes, compression=60)
    except Exception:  # noqa: BLE001 - a feed class of the file that will not build: the shim's own
        return bt.feeds.PandasData(dataname=src, timeframe=bt.TimeFrame.Minutes, compression=60)


def own_runs(classes: list, feedcls, bars: _Bars, symbols: list, want_trades: bool, mod=None) -> list:
    results = []
    script_globals = vars(mod) if mod is not None else {}
    keep_global = isinstance(script_globals.get("cerebro"), bt.Cerebro)
    for cls in classes[:ARGS.max_classes]:
        for n in (1, 3):
            cerebro = bt.Cerebro()
            if not keep_global:       # strategies that read the script's global `cerebro` (set in its main block)
                script_globals["cerebro"] = cerebro
            for k in range(n):
                cerebro.adddata(new_feed(feedcls), name=symbols[k % len(symbols)])
            cerebro.addstrategy(cls)
            res = run_cerebro(cerebro, Feeder(bars, symbols, ARGS.max_bars), cls.__name__, {}, want_trades)
            if n == 1 and len(res) == 1 and res[0]["status"] == "error" and wants_more_datas(res[0]):
                continue
            results.extend(res)
            break
    return results


class _Capped(io.TextIOBase):
    """stdout of the strategy: kept in the run folder up to a size, the rest counted"""

    def __init__(self, path: Path, limit: int):
        self.f = open(path, "w", encoding="utf-8", errors="replace")
        self.left, self.dropped = limit, 0

    def writable(self):
        return True

    def write(self, s):
        if self.left > 0:
            part = s[:self.left]
            self.f.write(part)
            self.left -= len(part)
            self.dropped += len(s) - len(part)
        else:
            self.dropped += len(s)
        return len(s)

    def flush(self):
        self.f.flush()


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    symbols = symbols_for(text)
    bars = _Bars(Path(ARGS.bars), symbols[0])
    os.chdir(run_dir)
    from quantrolean_shims import lean
    lean.indicators()  # load the .NET runtime and Lean before the sandbox: it blocks loading native libraries
    from quantrolean_shims import compat
    compat.install()  # numpy 1 / pandas 1 names the strategy may still use
    preload(text, OWN_PACKAGES)  # libraries may load native parts (DLL calls) on import: before the sandbox
    sandbox.install(run_dir)
    finder = install_missing_finder(ARGS.file)
    real_stdout = sys.stdout
    sys.stdout = _Capped(Path(run_dir) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    t0 = time.time()
    captured = []
    real_run = bt.Cerebro.run

    def capture(self, *args, **kwargs):
        captured.append((self, kwargs))
        raise _Captured()

    bt.Cerebro.run = capture
    spec = importlib.util.spec_from_file_location("__main__", ARGS.file)
    mod = importlib.util.module_from_spec(spec)
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod  # pickle, dataclasses and `import __main__` see the file, not the worker
    try:
        spec.loader.exec_module(mod)
    except _Captured:
        pass
    except BaseException as e:  # noqa: BLE001 - the file's own setup may fail; its classes may still run
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    finally:
        bt.Cerebro.run = real_run
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    compat.numpy1_view(mod)
    classes = leaf_classes(mod)
    out["classes_found"] = [c.__name__ for c in classes]
    out["placeholder_modules"] = finder.used
    out["symbols"] = symbols[:3]
    if captured:
        cerebro, kwargs = captured[0]
        out["mode"] = "captured"
        if not cerebro.datas:   # the script found none of its data files (a folder it globs is not here)
            cerebro.adddata(new_feed(feed_class(mod)), name=symbols[0])
            out["datas_added"] = 1
        out["results"] = run_cerebro(cerebro, Feeder(bars, symbols, ARGS.max_bars), "captured", kwargs, ARGS.trades)
    elif classes:
        out["mode"] = "own"
        out["results"] = own_runs(classes, feed_class(mod), bars, symbols, ARGS.trades, mod)
    if out.get("results"):
        out["status"] = "ok" if any(r["status"] == "ok" for r in out["results"]) else "error"
    elif "main_error" in out:
        out["stage"] = "import"
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    out["sandbox"] = sandbox.events()
    out["stdout_dropped"] = getattr(sys.stdout, "dropped", 0)
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--max-classes", type=int, default=4)
    ap.add_argument("--max-bars", type=int, default=20000)
    ap.add_argument("--trades", action="store_true")
    ARGS = ap.parse_args()
    main()

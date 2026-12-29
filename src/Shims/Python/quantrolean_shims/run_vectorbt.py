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
"""Worker: run ONE vectorbt script on corpus bars and write a result JSON.

  python -I -B run_vectorbt.py --file <script.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                               [--bars <folder>] [--max-bars 5000] [--max-portfolios 4] [--max-columns 4] [--trades]
                               [--max-driven 4] [--equity]
                               [--modules <folder>]

--charts <csv>: stem;symbol;timeframe - the market and the time frame the file is meant for: the first of its symbols, and
the bars of a price file whose name states none; a download without an interval stays daily, as at its source
[OWN-CHART].

--modules <folder>: <folder>/<stem of the file> holds the modules the file imports from its own repository; they
are found after the installed packages, and what they import is answered like the file's own imports
(quantrolean_shims/runner_common.py).

A vectorbt script is a script, not a class: it fetches prices, computes signals and builds portfolios. The script
runs as __main__ under the sandbox (quantrolean_shims.sandbox) with an empty argv and stdin; its price sources answer
with corpus bars (quantrolean_shims/bars.py): yfinance (download, Ticker.history), ccxt exchanges (fetch_ohlcv) and
vectorbt's own data classes (YFData, BinanceData, CCXTData, AlpacaData ... .download); a price file or download link
that is not here with those of the symbol and time frame of its name [PRICE-FILES] (quantrolean_shims/pricefiles.py).
The symbol comes from the words
of the file, the time frame from an interval the file names (default daily), the last --max-bars bars. Every
portfolio the script builds with Portfolio.from_signals / from_orders / from_holding is recorded; the first
--max-portfolios (and at least one of each driven call) are reported, each with its first --max-columns columns: trades, net (final minus initial value),
equity drawdown (largest fall of the portfolio value from its running peak). Figures are not shown.

A file that builds no portfolio when it runs but defines functions that do (a backtest module of a larger project) is
driven: each module-level function that builds a portfolio, directly or through the file's other functions, is
called - callers first, at most --max-driven - with its required parameters filled by name from the same corpus bars
(close / open / high / low / volume / returns, also in Turkish -> that Series; df / data / ohlcv / prices ... or a
DataFrame annotation -> the OHLCV frame; symbol / ticker -> the symbol, a title / label / name too; start / end ->
the first / last date; interval / timeframe -> the time frame; initial cash -> 10000; fees / slippage -> 0). After the
functions come the methods of the file's own classes [CLASS-RUNS]; a configuration, a dictionary of settings, the entries and
exits and the strategies a function wants are taken from the file and its repository [OWN-CONFIG] [OWN-PARAMS] [OWN-SIGNALS]
[OWN-STRATEGY] (each result names the call that made it, "made_by")
(quantrolean_shims/plans.py). What needs another value is skipped: the runner invents no strategy values
(quantrolean_shims/driver.py [FILE-RUNS]).

Clients of brokers, exchanges and data vendors answer with corpus bars too [PRICE-CLIENTS] (quantrolean_shims/clients.py);
packages that only show, log or repeat something are answered quietly [QUIET-MODULES] (quiet.py); pools of processes run in
this one [ONE-PROCESS], and arguments a script demands are filled by name [ASKED-ARGS] (oneprocess.py).

Differential test: with the environment variable QL_VBT_REFERENCE set to the site folder of the original vectorbt
package, that package is imported instead of the shim's, with the same stand-ins and bars; its compiled functions
cache inside the run folder (removed at the end). The result names the engine ("engine": "reference").

Result: status (ok when at least one portfolio was built), the portfolios, and the script's error if it stopped
(where it lies: shim / reference / strategy / library / missing-module / sandbox / data)."""
from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import sys
import time
import traceback
import types
import warnings
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
REFERENCE = os.environ.get("QL_VBT_REFERENCE") or ""
if REFERENCE:
    sys.path.insert(0, REFERENCE)
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

MAX_TRADES = 10000      # rows of a trade list that are kept
ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
ap.add_argument("--run-dir", required=True)
ap.add_argument("--bars", default=None)
ap.add_argument("--max-bars", type=int, default=5000)
ap.add_argument("--max-portfolios", type=int, default=4)
ap.add_argument("--max-columns", type=int, default=4)
ap.add_argument("--trades", action="store_true")
ap.add_argument("--equity", action="store_true")
ap.add_argument("--modules", default=None)  # folder of repository module folders, one per corpus file stem
ap.add_argument("--data", default=None)  # [SETTINGS-FILES] the repositories' settings files (runner_common.settings_files)
ap.add_argument("--charts", default=None)   # [OWN-CHART] csv stem;symbol;timeframe
ap.add_argument("--libs", default=None)  # folder of extra library packages (runner_common.add_libs)
ap.add_argument("--other-future", type=int, default=None)  # [OTHER-FUTURE] epoch seconds (bars.py)
ap.add_argument("--max-driven", type=int, default=4)
ARGS = ap.parse_args()
RUN_DIR = os.path.abspath(ARGS.run_dir)
os.makedirs(RUN_DIR, exist_ok=True)
os.environ["NUMBA_CACHE_DIR"] = os.path.join(RUN_DIR, "numba_cache")  # the reference's compiled functions

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import vectorbt as vbt  # noqa: E402
from quantrolean_shims import clients, oneprocess, sandbox, surroundings  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.dates import Mover  # noqa: E402
from quantrolean_shims.driver import known_value  # noqa: E402
from quantrolean_shims.plans import lower_columns, plans  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules,  # noqa: E402
                                             chart_of, flush_equity, install_missing_finder, lay_settings, load_on, own_package, preload,
                                             relative_levels, repo_modules, repo_sources, seed_draws, settings_files, source_spec,
                                             symbols_for, utf8_output)

OWN_PACKAGES = ("vectorbt", "vectorbtpro", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta", "yfinance", "ccxt")
BUILDERS = ("from_signals", "from_orders", "from_holding")
DATA_CLASSES = ("YFData", "BinanceData", "CCXTData", "AlpacaData", "YahooData", "Data")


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
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(
        e, sandbox.SandboxViolation) else ("strategy" if own_syntax or getattr(e, "ql_caller_error", False) else (
            where(inner.filename) if inner else "?"))
    if isinstance(e, FileNotFoundError):
        place = "data"  # a data file of the author's machine
    return {"type": type(e).__name__, "msg": str(e)[:500],
            "module": getattr(e, "name", None) if isinstance(e, ImportError) else None,
            "where": place,
            "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": (f"{strat[-1].lineno}: {(strat[-1].line or '')[:160]}" if strat else ""),
            "tb": "".join(traceback.format_exception(type(e), e, e.__traceback__, limit=-6))[-2500:]}


from quantrolean_shims.standins import (Prices, ccxt_module, timeframe_for,  # noqa: E402
                                     ticker_list as _tickers, yfinance_module)


class StandInData:
    """vectorbt's Data objects (YFData.download(...) and the like) on corpus bars: get(), data, symbols"""

    def __init__(self, symbols, prices: Prices, *asked):
        self.symbols = _tickers(symbols)
        self.data = {s: prices.frame(s, *asked) for s in self.symbols}

    def get(self, column=None, **kwargs):
        if len(self.symbols) == 1:
            df = self.data[self.symbols[0]]
            return df if column is None else df[column]
        if column is None:
            return {s: df for s, df in self.data.items()}
        cols = [column] if isinstance(column, str) else list(column)
        if len(cols) == 1:
            return pd.DataFrame({s: df[cols[0]] for s, df in self.data.items()}).rename_axis("symbol", axis=1)
        return tuple(pd.DataFrame({s: df[c] for s, df in self.data.items()}).rename_axis("symbol", axis=1)
                     for c in cols)

    def concat(self, level_name="symbol"):
        """{column: frame of that column with the symbols beside each other}"""
        frames = self.data
        return {c: pd.concat({s: f[c] for s, f in frames.items()}, axis=1, names=[level_name])
                for c in next(iter(frames.values())).columns}

    def update(self, *args, **kwargs):
        return self

    @property
    def close(self):
        return self.get("Close")

    @property
    def open(self):
        return self.get("Open")

    @property
    def high(self):
        return self.get("High")

    @property
    def low(self):
        return self.get("Low")

    @property
    def volume(self):
        return self.get("Volume")


def install_data(prices: Prices) -> None:
    sys.modules["yfinance"] = yfinance_module(prices)
    sys.modules["ccxt"] = ccxt_module(prices)

    def download(cls, symbols=None, *args, **kwargs):
        # every download_symbol of vectorbt.data.custom has "1d" as its interval / timeframe and all history as its range
        asked = kwargs.get("interval") or kwargs.get("timeframe") or "1d", kwargs.get("start") or 0, None
        if "period" in kwargs and not kwargs.get("start"):
            asked = asked[0], None, kwargs["period"]
        return StandInData(symbols if symbols is not None else "SPY", prices, *asked)

    for name in DATA_CLASSES:
        cls = getattr(vbt, name, None)
        if isinstance(cls, type):
            setattr(cls, "download", classmethod(download))


def quiet_figures() -> None:
    """figures are built but never shown (no browser, no window); plain figures, not notebook widgets"""
    plotting = getattr(getattr(vbt, "settings", None), "plotting", None)
    if plotting is not None and "use_widgets" in plotting:
        plotting["use_widgets"] = False
    try:
        import plotly.basedatatypes
        import plotly.io
        plotly.basedatatypes.BaseFigure.show = lambda self, *a, **k: None
        plotly.io.show = lambda *a, **k: None
    except ImportError:
        pass
    try:
        import matplotlib.pyplot as plt
        plt.show = lambda *a, **k: None
    except ImportError:
        pass


class Recorder:
    """every portfolio the script builds, in order"""

    def __init__(self):
        self.portfolios: list = []
        self.count = 0
        self.made_by: dict = {}     # position in portfolios -> the driven call that built it
        self.most = ARGS.max_portfolios

    def install(self):
        for name in BUILDERS:
            real = getattr(vbt.Portfolio, name)

            def wrapped(*args, __real=real, __name=name, **kwargs):
                pf = __real(*args, **kwargs)
                self.count += 1
                if len(self.portfolios) < self.most:
                    self.portfolios.append((__name, pf))
                return pf

            setattr(vbt.Portfolio, name, wrapped)


def _columns(obj) -> list:
    if isinstance(obj, pd.DataFrame):
        return [(str(c), obj[c]) for c in list(obj.columns)[:ARGS.max_columns]]
    if isinstance(obj, pd.Series):
        return [(str(obj.name), obj)]
    return []


def portfolio_result(builder: str, pf) -> dict:
    value = pf.value()
    init = pf.init_cash
    counts = pf.trades.count()
    cols = _columns(value)
    out = {"builder": builder, "columns_total": int(value.shape[1]) if isinstance(value, pd.DataFrame) else 1,
           "steps": int(len(value)), "columns": []}
    for i, (name, v) in enumerate(cols):
        v = np.asarray(v, dtype=float)
        start = float(init.iloc[i]) if isinstance(init, pd.Series) else float(init)
        n = counts.iloc[i] if isinstance(counts, pd.Series) and len(counts) == len(value.columns if isinstance(
            value, pd.DataFrame) else [0]) else (counts.sum() if isinstance(counts, pd.Series) else counts)
        peak = np.maximum.accumulate(v) if len(v) else v
        col = {"column": name, "trades": int(n), "start_value": round(start, 6),
               "net": round(float(v[-1]) - start, 4) if len(v) else 0.0,
               "equity_dd": round(float(np.max(peak - v)), 4) if len(v) else 0.0}
        if ARGS.equity:
            col["_equity"] = (value.index, v)
        if ARGS.trades and i == 0:
            rec = pf.trades.records_readable
            col["trade_list"] = rec.head(MAX_TRADES).astype(str).values.tolist()
        out["columns"].append(col)
    return out


# ---------------------------------------------------------------------------------------------- function driver
BUILD_NAMES = {"from_signals", "from_orders", "from_holding"}


def drive(mod, prices: "Prices", symbol: str, tf: str, recorder: "Recorder", text: str, modules) -> list:
    """call the file's portfolio functions and methods with corpus data until one builds a portfolio"""
    report, tried = [], 0
    frame = prices.frame(symbol)
    frame.attrs["lower_columns"] = lower_columns(chr(10).join([text, *repo_sources(modules)]))
    for name, calls, missing in plans(mod, ARGS.file, BUILD_NAMES, frame, symbol, tf, modules, text):
        if not calls and len(report) < 40:
            report.append({"function": name, "status": "skipped", "missing": missing})
        for label, call in calls:
            before, held = recorder.count, len(recorder.portfolios)
            recorder.most = max(ARGS.max_portfolios, held + 1)      # each strategy of the repository has at least one in the report
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    call()
                report.append({"function": label, "status": "ok", "portfolios": recorder.count - before})
            except BaseException as e:  # noqa: BLE001 - a failing function is reported, the next one is tried
                if isinstance(e, KeyboardInterrupt):
                    raise
                report.append({"function": label, "status": "error", "portfolios": recorder.count - before,
                               "error": describe_exc(e)})
            recorder.made_by.update({i: label for i in range(held, len(recorder.portfolios))})
        tried += bool(calls)
        if recorder.count or tried >= ARGS.max_driven:
            break
    return report


def write_result(out: dict) -> None:
    flush_equity(RUN_DIR, out.get("results"))
    Path(RUN_DIR, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    market, chart_tf = chart_of(ARGS.charts, ARGS.file)  # [OWN-CHART]
    given_file = ARGS.file
    ARGS.file, steps = use_readable(ARGS.file, RUN_DIR)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = RUN_DIR
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    symbols = symbols_for(text)
    if market:
        symbols = [market] + [s for s in symbols if s != market]
    if market or chart_tf:
        out["chart"] = [market, chart_tf]
    tf = chart_tf or timeframe_for(text)
    BarSource.other_future = ARGS.other_future
    bars = BarSource(Path(ARGS.bars or default_folder()), symbols[0])
    prices = Prices(bars, tf, ARGS.max_bars)
    os.chdir(RUN_DIR)
    from quantrolean_shims import lean
    lean.indicators()  # load the .NET runtime and Lean before the sandbox: it blocks loading native libraries
    from quantrolean_shims import compat
    compat.install(text)  # numpy 1 / pandas 1 names the script may still use
    add_libs(ARGS.libs)  # --libs: extra library packages, before preload
    preload(text, OWN_PACKAGES)  # libraries may load native parts (DLL calls) on import: before the sandbox
    modules = repo_modules(ARGS.modules, ARGS.file)  # --modules: the file's own repository modules; their
    for source in repo_sources(modules):  # installed imports load before the sandbox as well
        preload(source, OWN_PACKAGES)
    if any("vectorbtpro" in s for s in (text, *repo_sources(modules))):     # [PRO-WORDS] it brings numba along: before the sandbox, too
        importlib.import_module("vectorbtpro")
    install_data(prices)
    files = PriceFiles(prices, symbols, RUN_DIR, text)
    files.install()  # [PRICE-FILES]
    quiet_figures()
    oneprocess.install()
    recorder = Recorder()
    recorder.install()
    settings = settings_files(ARGS.data, given_file, modules)
    sandbox.install(RUN_DIR)
    lay_settings(settings, out)     # [SETTINGS-FILES]
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
    oneprocess.fill_argparse(known_value(prices, symbols[0], tf), symbols[0], tf)
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(RUN_DIR) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    seed_draws()  # scripts that draw random numbers draw the same ones on every engine and in every run [SEEDED-DRAWS]
    t0 = time.time()
    mover = Mover(text, *prices.window(symbols[0]))  # [AUTHOR-DATES]
    if mover.report:
        out["dates_moved"] = mover.report
    spec = source_spec("__main__", ARGS.file, mover)
    mod = importlib.util.module_from_spec(spec)
    if relative_levels(text):   # [RELATIVE-IMPORTS]
        mod.__package__ = own_package(modules, relative_levels(text))
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            surroundings.prepare(mod, "vectorbt", finder, out, text, *repo_sources(modules))
            load_on(spec, mod, finder, out)     # [LEFT-BY-EXIT]
    except BaseException as e:  # noqa: BLE001 - the script may stop after it built its portfolios
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    finally:
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    if not recorder.count:
        sys.argv = [ARGS.file]
        try:
            out["driven"] = drive(mod, prices, symbols[0], tf, recorder, text, modules)
        finally:
            sys.argv = argv
    results = []
    for i, (builder, pf) in enumerate(recorder.portfolios):
        try:
            results.append({"status": "ok", **portfolio_result(builder, pf)})
            if i in recorder.made_by:
                results[-1]["made_by"] = recorder.made_by[i]
        except BaseException as e:  # noqa: BLE001
            if isinstance(e, KeyboardInterrupt):
                raise
            results.append({"status": "error", "builder": builder, "error": describe_exc(e)})
    out["portfolios_built"] = recorder.count
    out["results"] = results
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    if files.answered:
        out["price_files"] = files.answered
        if not prices.used:     # the bars all came from files: their time frame is the run's
            tf = files.answered[0]["tf"]
    given = {x["tf"] for x in prices.handed}
    if len(given) == 1 and prices.used:     # every download named the same time frame [ASKED-FRAME]
        tf = given.pop()
    out["symbols"] = {**prices.used, **{x["file"]: x["symbol"] for x in files.answered}} or {symbols[0]: symbols[0]}
    out["tf"] = tf
    if any(r["status"] == "ok" for r in results):
        out["status"] = "ok"
    elif "main_error" in out:
        out["stage"] = "script"
        out["error"] = out["main_error"]
    elif any(d.get("status") == "error" for d in out.get("driven") or []):
        out["status"] = "error"
        out["stage"] = "driver"
        out["error"] = next(d["error"] for d in out["driven"] if d.get("status") == "error")
    else:
        out["status"] = "no_portfolio"
    out["sandbox"] = sandbox.events()
    out["stdout_dropped"] = getattr(sys.stdout, "dropped", 0)
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    write_result(out)


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(os.path.join(RUN_DIR, "numba_cache"), ignore_errors=True)

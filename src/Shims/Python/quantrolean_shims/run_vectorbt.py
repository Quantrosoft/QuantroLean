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

--modules <folder>: <folder>/<stem of the file> holds the modules the file imports from its own repository; they
are found after the installed packages, and what they import is answered like the file's own imports
(quantrolean_shims/runner_common.py).

A vectorbt script is a script, not a class: it fetches prices, computes signals and builds portfolios. The script
runs as __main__ under the sandbox (quantrolean_shims.sandbox) with an empty argv and stdin; its price sources answer
with corpus bars (quantrolean_shims/bars.py): yfinance (download, Ticker.history), ccxt exchanges (fetch_ohlcv) and
vectorbt's own data classes (YFData, BinanceData, CCXTData, AlpacaData ... .download). The symbol comes from the words
of the file, the time frame from an interval the file names (default daily), the last --max-bars bars. Every
portfolio the script builds with Portfolio.from_signals / from_orders / from_holding is recorded; the first
--max-portfolios are reported, each with its first --max-columns columns: trades, net (final minus initial value),
equity drawdown (largest fall of the portfolio value from its running peak). Figures are not shown.

A file that builds no portfolio when it runs but defines functions that do (a backtest module of a larger project) is
driven: each module-level function that builds a portfolio, directly or through the file's other functions, is
called - callers first, at most --max-driven - with its required parameters filled by name from the same corpus bars
(close / open / high / low / volume / returns, also in Turkish -> that Series; df / data / ohlcv / prices ... or a
DataFrame annotation -> the OHLCV frame; symbol / ticker -> the symbol, a title / label / name too; start / end ->
the first / last date; interval / timeframe -> the time frame; initial cash -> 10000; fees / slippage -> 0). A
function with another required parameter is skipped: the runner invents no strategy values.

Differential test: with the environment variable QL_VBT_REFERENCE set to the site folder of the original vectorbt
package, that package is imported instead of the shim's, with the same stand-ins and bars; its compiled functions
cache inside the run folder (removed at the end). The result names the engine ("engine": "reference").

Result: status (ok when at least one portfolio was built), the portfolios, and the script's error if it stopped
(where it lies: shim / reference / strategy / library / missing-module / sandbox / data)."""
from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import inspect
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
ap.add_argument("--libs", default=None)  # folder of extra library packages (runner_common.add_libs)
ap.add_argument("--max-driven", type=int, default=4)
ARGS = ap.parse_args()
RUN_DIR = os.path.abspath(ARGS.run_dir)
os.makedirs(RUN_DIR, exist_ok=True)
os.environ["NUMBA_CACHE_DIR"] = os.path.join(RUN_DIR, "numba_cache")  # the reference's compiled functions

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import vectorbt as vbt  # noqa: E402
from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.runner_common import (MissingModuleError, add_libs, add_repo_modules,  # noqa: E402
                                             flush_equity, install_missing_finder, own_package, preload,
                                             relative_levels, repo_modules, repo_sources, seed_draws, source_spec,
                                             symbols_for, utf8_output)

OWN_PACKAGES = ("vectorbt", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta", "yfinance", "ccxt")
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

    def __init__(self, symbols, prices: Prices):
        self.symbols = _tickers(symbols)
        self.data = {s: prices.frame(s) for s in self.symbols}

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
        return StandInData(symbols if symbols is not None else "SPY", prices)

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

    def install(self):
        for name in BUILDERS:
            real = getattr(vbt.Portfolio, name)

            def wrapped(*args, __real=real, __name=name, **kwargs):
                pf = __real(*args, **kwargs)
                self.count += 1
                if len(self.portfolios) < ARGS.max_portfolios:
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
            col["trade_list"] = rec.head(500).astype(str).values.tolist()
        out["columns"].append(col)
    return out


# ---------------------------------------------------------------------------------------------- function driver
SERIES_ARGS = {"close": "Close", "closes": "Close", "close_price": "Close", "close_prices": "Close", "price": "Close",
               "prices": "Close", "price_series": "Close", "series": "Close", "src": "Close", "source": "Close",
               "open": "Open", "open_price": "Open", "high": "High", "low": "Low", "volume": "Volume",
               "vol": "Volume", "kapanis": "Close", "acilis": "Open", "yuksek": "High", "dusuk": "Low",
               "hacim": "Volume"}
FRAME_ARGS = {"df", "data", "ohlcv", "ohlc", "bars", "candles", "dataframe", "frame", "df_ohlcv", "ohlcv_df",
              "price_data", "prices_df", "market_data", "data_df", "stock_data", "hist", "history", "klines",
              "df_price", "price_df", "dfs", "raw", "raw_data", "candle_data", "ohlcv_data"}
SYMBOL_ARGS = {"symbol", "ticker", "pair", "asset", "coin", "instrument", "stock", "market"}
SYMBOLS_ARGS = {"symbols", "tickers", "pairs", "assets", "coins", "instruments", "stocks"}
START_ARGS = {"start", "start_date", "since", "from_date", "begin"}
END_ARGS = {"end", "end_date", "until", "to_date"}
TF_ARGS = {"interval", "timeframe", "tf", "freq", "granularity"}
TITLE_ARGS = {"title", "label", "name", "baslik", "tag"}
CASH_ARGS = {"init_cash", "initial_cash", "cash", "capital", "initial_capital", "starting_cash", "start_cash"}
COST_ARGS = {"fees", "fee", "fee_rate", "commission", "slippage", "slippage_fraction", "fixed_fees"}
BUILD_NAMES = {"from_signals", "from_orders", "from_holding"}


class AnyCaseFrame(pd.DataFrame):
    """the OHLCV frame handed to a driven function: df["close"] and df.close find "Close" as well"""

    @property
    def _constructor(self):
        return pd.DataFrame

    def __getitem__(self, key):
        try:
            return super().__getitem__(key)
        except KeyError:
            if isinstance(key, str):
                for c in self.columns:
                    if isinstance(c, str) and c.lower() == key.lower():
                        return super().__getitem__(c)
            raise

    def __getattr__(self, name):
        if not name.startswith("_"):
            for c in pd.DataFrame.__getattribute__(self, "columns"):
                if isinstance(c, str) and c.lower() == name.lower():
                    return pd.DataFrame.__getitem__(self, c)
        return pd.DataFrame.__getattr__(self, name)


def _code_names(code) -> set:
    names = set(code.co_names)
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            names |= _code_names(c)
    return names


def driven_functions(mod) -> list:
    """(name, function) of the file's module-level functions that build a portfolio, directly or through its other
    functions; those no other such function calls first, then the rest, in file order"""
    here = os.path.abspath(ARGS.file)
    funcs = {n: f for n, f in vars(mod).items()
             if isinstance(f, types.FunctionType) and os.path.abspath(f.__code__.co_filename) == here}
    names = {n: _code_names(f.__code__) for n, f in funcs.items()}
    reach = {n for n, used in names.items() if used & BUILD_NAMES}
    grew = True
    while grew:
        grew = False
        for n, used in names.items():
            if n not in reach and used & reach:
                reach.add(n)
                grew = True
    called = set()
    for n in reach:
        called |= names[n] & reach - {n}
    order = [n for n in funcs if n in reach and n not in called] + [n for n in funcs if n in reach and n in called]
    return [(n, funcs[n]) for n in order]


_MISSING = object()


def _arg_value(param, frame: pd.DataFrame, symbol: str, tf: str):
    name = param.name.lower()
    ann = param.annotation
    ann_name = getattr(ann, "__name__", str(ann)) if ann is not inspect.Parameter.empty else ""
    if name in SERIES_ARGS:
        return frame[SERIES_ARGS[name]].rename(SERIES_ARGS[name])
    if name in ("returns", "rets", "ret"):
        return frame["Close"].pct_change().rename("Close")
    if name in FRAME_ARGS or ann_name == "DataFrame":
        return AnyCaseFrame(frame)
    if ann_name == "Series":
        return frame["Close"]
    if name in SYMBOL_ARGS:
        return symbol
    if name in SYMBOLS_ARGS:
        return [symbol]
    if name in START_ARGS:
        return str(frame.index[0].date())
    if name in END_ARGS:
        return str(frame.index[-1].date())
    if name in TF_ARGS:
        return tf
    if name in TITLE_ARGS:
        return symbol
    if name in CASH_ARGS:
        return 10000.0
    if name in COST_ARGS:
        return 0.0
    return _MISSING


def drive(mod, prices: "Prices", symbol: str, tf: str, recorder: "Recorder") -> list:
    """call the file's portfolio functions with corpus data until one builds a portfolio"""
    report = []
    frame = prices.frame(symbol)
    for name, fn in driven_functions(mod)[:ARGS.max_driven]:
        try:
            sig = inspect.signature(fn)
        except (TypeError, ValueError):
            continue
        kwargs, missing = {}, []
        for prm in sig.parameters.values():
            if prm.kind in (prm.VAR_POSITIONAL, prm.VAR_KEYWORD) or prm.default is not prm.empty:
                continue
            v = _arg_value(prm, frame, symbol, tf)
            if v is _MISSING:
                missing.append(prm.name)
            else:
                kwargs[prm.name] = v
        if missing:
            report.append({"function": name, "status": "skipped", "missing": missing})
            continue
        before = recorder.count
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fn(**kwargs)
            report.append({"function": name, "status": "ok", "portfolios": recorder.count - before})
        except BaseException as e:  # noqa: BLE001 - a failing function is reported, the next one is tried
            if isinstance(e, KeyboardInterrupt):
                raise
            report.append({"function": name, "status": "error", "portfolios": recorder.count - before,
                           "error": describe_exc(e)})
        if recorder.count:
            break
    return report


class _Capped(io.TextIOBase):
    """stdout of the script: kept in the run folder up to a size, the rest counted"""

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


def write_result(out: dict) -> None:
    flush_equity(RUN_DIR, out.get("results"))
    Path(RUN_DIR, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = RUN_DIR
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    symbols = symbols_for(text)
    tf = timeframe_for(text)
    bars = BarSource(Path(ARGS.bars or default_folder()), symbols[0])
    prices = Prices(bars, tf, ARGS.max_bars)
    os.chdir(RUN_DIR)
    from quantrolean_shims import lean
    lean.indicators()  # load the .NET runtime and Lean before the sandbox: it blocks loading native libraries
    from quantrolean_shims import compat
    compat.install()  # numpy 1 / pandas 1 names the script may still use
    add_libs(ARGS.libs)  # --libs: extra library packages, before preload
    preload(text, OWN_PACKAGES)  # libraries may load native parts (DLL calls) on import: before the sandbox
    modules = repo_modules(ARGS.modules, ARGS.file)  # --modules: the file's own repository modules; their
    for source in repo_sources(modules):  # installed imports load before the sandbox as well
        preload(source, OWN_PACKAGES)
    install_data(prices)
    quiet_figures()
    recorder = Recorder()
    recorder.install()
    sandbox.install(RUN_DIR)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    real_stdout = sys.stdout
    sys.stdout = _Capped(Path(RUN_DIR) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    seed_draws()  # scripts that draw random numbers draw the same ones on every engine and in every run [SEEDED-DRAWS]
    t0 = time.time()
    spec = source_spec("__main__", ARGS.file)
    mod = importlib.util.module_from_spec(spec)
    if relative_levels(text):   # [RELATIVE-IMPORTS]
        mod.__package__ = own_package(modules, relative_levels(text))
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            spec.loader.exec_module(mod)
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
            out["driven"] = drive(mod, prices, symbols[0], tf, recorder)
        finally:
            sys.argv = argv
    results = []
    for builder, pf in recorder.portfolios:
        try:
            results.append({"status": "ok", **portfolio_result(builder, pf)})
        except BaseException as e:  # noqa: BLE001
            if isinstance(e, KeyboardInterrupt):
                raise
            results.append({"status": "error", "builder": builder, "error": describe_exc(e)})
    out["portfolios_built"] = recorder.count
    out["results"] = results
    out["placeholder_modules"] = finder.used
    out["symbols"] = prices.used or {symbols[0]: symbols[0]}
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

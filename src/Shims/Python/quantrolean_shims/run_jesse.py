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
"""Worker: run the jesse strategies of ONE file on the corpus bars and write a result JSON.

  python -I -B run_jesse.py --file <strategy.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                            [--bars <folder>] [--max-classes 4] [--timeframe 4h] [--days N] [--trades] [--equity]
                            [--modules <folder>] [--libs <folder>]

The shim packages (src/Shims/Python) come first on sys.path, so `jesse` is QuantroLean's.

Differential test: with the environment variable QL_JESSE_REFERENCE set to the site folder of an original jesse
install (jesse 3.7.7 with its own dependencies, jesse-rust among them), that package is imported instead of the
shim's and the file runs the same way on the same bars. The result names the engine ("reference" / "shim") and
the jesse version.

Each leaf subclass of jesse.strategies.Strategy the file defines (at most --max-classes) runs once through
jesse.research.backtest, the isolated backtest jesse offers for research:
- Route [JESSE-ROUTE]: exchange "Binance Perpetual Futures" (shorts allowed; fee 0.0004 as jesse's exchange table),
  symbol <BASE>-USDT of the file's crypto symbol (quantrolean_shims.runner_common.symbols_for; BTCUSD when the file
  names none), timeframe --timeframe (default 4h; jesse strategies leave the timeframe to their routes file, which
  the corpus does not have). Starting balance 10000, cross, futures leverage 1; 10 or 100 only when an order needs it
  [ENOUGH-MARGIN] (result: leverage).
- Data routes [JESSE-DATA-ROUTES]: every other timeframe the file asks get_candles for, as a literal ('15m') or as a
  jesse.enums.timeframes name (timeframes.MINUTE_15), or as jesse.utils.anchor_timeframe, on the same exchange and symbol.
- Strategies in the words of an older jesse run too: quantrolean_shims/older_jesse.py [OLDER-JESSE].
- Candles [JESSE-CANDLES]: the corpus 1-minute bars of that symbol (quantrolean_shims/bars.py) as jesse's rows
  (open time ms, open, close, high, low, volume). Jesse's default 240 warm-up candles of the largest timeframe come
  from the first minutes of the series (warmup_candles), trading from the minute after them to the end (--days N: the
  last N days only).
- The file itself runs once as __main__ under the sandbox (quantrolean_shims.sandbox) with an empty argv and stdin,
  so its classes get defined; a backtest the file starts itself is not run (jesse's research functions are its own
  API, the worker calls them).
- Before the sandbox a one-minute backtest of a do-nothing strategy loads every module jesse imports lazily (native
  parts of jesse-rust among them); the sandbox refuses loading native libraries afterwards.

Result per strategy: status ok / error, the exception with where it lies (shim / reference / strategy / library /
missing-module), trades (jesse's closed trades), net (their PNL, fees deducted), jesse's metrics (win rate, Sharpe,
Sortino, Calmar, max drawdown on its daily balance), and [JESSE-EQUITY-DD] the equity drawdown measured here: the
executed orders of the trades replayed minute by minute on the same 1-minute bars, the open position marked at the
minute's low (long) or high (short), fees by the trade's fee rate; its end balance is checked against 10000 + the
sum of PNL (equity_check). --equity writes the daily equity (marked at each minute's close) beside result.json."""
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
import warnings
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
REFERENCE = os.environ.get("QL_JESSE_REFERENCE") or ""
if REFERENCE:
    sys.path.insert(0, REFERENCE)
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules,  # noqa: E402
                                             flush_equity, install_missing_finder, own_package, preload,
                                             relative_levels, repo_modules, repo_sources, seed_draws, source_spec,
                                             symbols_for, utf8_output)

OWN_PACKAGES = ("jesse", "jesse_rust", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta")
EXCHANGE = "Binance Perpetual Futures"
FEE = 0.0004
CAPITAL = 10_000.0
LEVERAGES = (1, 10, 100)
WARMUP = 240   # jesse's default warm-up candles (jesse/config.py env.data.warmup_candles_num)
CRYPTO = ("BTCUSD", "ETHUSD")
TF_MIN = {"1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30, "45m": 45, "1h": 60, "2h": 120, "3h": 180, "4h": 240,
          "6h": 360, "8h": 480, "12h": 720, "1D": 1440, "3D": 4320, "1W": 10080}
METRICS = ("total", "win_rate", "net_profit", "net_profit_percentage", "max_drawdown", "sharpe_ratio",
           "sortino_ratio", "calmar_ratio", "omega_ratio", "total_winning_trades", "total_losing_trades",
           "largest_losing_trade", "largest_winning_trade", "fee")
GET_CANDLES_RE = re.compile(r"get_candles\s*\(([^)]*)\)")
TF_LITERAL_RE = re.compile(r"""['"](\d{1,2}[mhDW])['"]""")
TF_NAME_RE = re.compile(r"timeframes\.([A-Z_0-9]+)")


def where(path: str) -> str:
    """[JESSE-WHERE] "reference" is jesse's own code only: the reference site also holds the libraries jesse needs
    (pandas, requests ...), and an error raised inside one of those is "library" on both engines"""
    p = os.path.abspath(path)
    if REFERENCE and p.startswith(os.path.abspath(REFERENCE)):
        top = Path(os.path.relpath(p, os.path.abspath(REFERENCE))).parts[0]
        return "reference" if top in ("jesse", "jesse_rust") else "library"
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
        e, sandbox.SandboxViolation) else ("strategy" if own_syntax else (where(inner.filename) if inner else "?"))
    if type(e).__name__ == "InvalidStrategy":
        place = "strategy"   # jesse's own report of a strategy error ("You forgot to set self.buy ...")
    return {"type": type(e).__name__, "msg": str(e)[:500],
            "module": getattr(e, "name", None) if isinstance(e, ImportError) else None,
            "where": place,
            "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": (f"{strat[-1].lineno}: {(strat[-1].line or '')[:160]}" if strat else ""),
            "tb": "".join(traceback.format_exception(type(e), e, e.__traceback__, limit=-6))[-2500:]}


def jesse_symbol(sym: str) -> str:
    return (sym[:-3] if sym.endswith("USD") else sym) + "-USDT"


def data_timeframes(text: str, route_tf: str) -> list:
    """[JESSE-DATA-ROUTES] the timeframes the file asks get_candles for, other than the route's"""
    from jesse.enums import timeframes
    out = []
    for call in GET_CANDLES_RE.findall(text):
        found = TF_LITERAL_RE.findall(call) + [getattr(timeframes, n, None) for n in TF_NAME_RE.findall(call)]
        for tf in found:
            if tf and tf in TF_MIN and tf != route_tf and tf not in out:
                out.append(tf)
    if "anchor_timeframe(" in text:     # get_candles(..., utils.anchor_timeframe(self.timeframe))
        from jesse.utils import anchor_timeframe
        anchor = anchor_timeframe(route_tf)
        if anchor in TF_MIN and anchor not in out and anchor != route_tf:
            out.append(anchor)
    return out


def load_minutes(folder: Path, sym: str) -> np.ndarray:
    """[JESSE-CANDLES] the corpus 1-minute bars as jesse rows: open time ms, open, close, high, low, volume"""
    z = np.load(folder / f"{sym}_1m.npz")
    return np.column_stack([z["time"].astype(np.int64) * 1000, z["o"], z["c"], z["h"], z["l"],
                            z["v"]]).astype(float)


def equity_replay(trades: list, minutes: np.ndarray, start_ms: float) -> dict:
    """[JESSE-EQUITY-DD] the trades' executed orders replayed on the 1-minute bars: balance (realised, fees
    deducted) + open position marked at each minute's adverse extreme; daily equity marked at the close"""
    fills = []
    for t in trades:
        orders = [o for o in (t.get("orders") or []) if o.get("status") == "EXECUTED" and o.get("filled_qty")]
        notional = sum(abs(float(o["filled_qty"])) * float(o["price"]) for o in orders)
        rate = float(t.get("fee") or 0.0) / notional if notional else 0.0
        for o in orders:
            fills.append((float(o["executed_at"]), float(o["filled_qty"]), float(o["price"]), rate))
    fills.sort(key=lambda f: f[0])
    m = minutes[minutes[:, 0] >= start_ms]
    balance, qty, avg = CAPITAL, 0.0, 0.0
    peak_worst, dd, dd_at = CAPITAL, 0.0, None
    close_eq = np.empty(len(m))
    k = 0
    for i in range(len(m)):
        ts = m[i, 0]
        while k < len(fills) and fills[k][0] <= ts:
            _, q, px, rate = fills[k]
            balance -= abs(q) * px * rate
            if qty == 0 or (qty > 0) == (q > 0):   # opening or adding
                avg = (avg * abs(qty) + px * abs(q)) / (abs(qty) + abs(q))
                qty += q
            else:                                   # reducing, closing or reversing
                closed = min(abs(q), abs(qty))
                balance += closed * (px - avg) * (1 if qty > 0 else -1)
                rest = abs(q) - closed
                qty += q
                if abs(qty) < 1e-12:
                    qty, avg = 0.0, 0.0
                if rest > 1e-12:
                    avg = px
            k += 1
        worst = m[i, 4] if qty > 0 else m[i, 3]
        eq_worst = balance + qty * (worst - avg)
        eq_best = balance + qty * ((m[i, 3] if qty > 0 else m[i, 4]) - avg)
        close_eq[i] = balance + qty * (m[i, 2] - avg)
        peak_worst = max(peak_worst, eq_best if qty else balance)
        if peak_worst - eq_worst > dd:
            dd, dd_at = peak_worst - eq_worst, ts
    return {"equity_dd": round(dd, 2), "equity_dd_at": (pd.Timestamp(dd_at, unit="ms", tz="UTC").isoformat()
                                                         if dd_at is not None else None),
            "end_balance": round(balance, 2), "open_qty_at_end": qty, "fills": len(fills), "unreplayed": len(fills) - k,
            "_equity": (pd.to_datetime(m[:, 0], unit="ms"), close_eq)}


def run_with_margin(*args) -> dict:
    """[ENOUGH-MARGIN] leverage 1 first; a strategy whose order is larger than that allows (its author's settings had more) runs again with 10, then 100"""
    for leverage in LEVERAGES:
        res = run_strategy(*args, leverage)
        res["leverage"] = leverage
        if (res.get("error") or {}).get("type") != "InsufficientMargin":
            break
    return res


def run_strategy(cls, sym: str, tf: str, extra: list, minutes: np.ndarray, start_i: int, warm_i: int, leverage: int) -> dict:
    from jesse import research
    t0 = time.time()
    js = jesse_symbol(sym)
    res = {"class": cls.__name__, "symbol": sym, "jesse_symbol": js, "tf": tf, "data_tfs": extra,
           "exchange": EXCHANGE}
    try:
        config = {"starting_balance": CAPITAL, "fee": FEE, "type": "futures", "futures_leverage": leverage,
                  "futures_leverage_mode": "cross", "exchange": EXCHANGE, "warm_up_candles": WARMUP}
        routes = [{"exchange": EXCHANGE, "strategy": cls, "symbol": js, "timeframe": tf}]
        data_routes = [{"exchange": EXCHANGE, "symbol": js, "timeframe": x} for x in extra]
        key = f"{EXCHANGE}-{js}"
        candles = {key: {"exchange": EXCHANGE, "symbol": js, "candles": minutes[start_i:]}}
        warm = {key: {"exchange": EXCHANGE, "symbol": js, "candles": minutes[warm_i:start_i]}}
        seed_draws()   # [SEEDED-DRAWS]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r = research.backtest(config, routes, data_routes, candles, warmup_candles=warm)
        trades = r.get("trades") or []
        metrics = r.get("metrics") or {}
        res["status"] = "ok"
        res["trades"] = len(trades)
        res["net"] = round(sum(float(t.get("PNL") or 0.0) for t in trades), 2)
        res["start_value"] = CAPITAL
        res["metrics"] = {k: (float(metrics[k]) if isinstance(metrics.get(k), (int, float, np.floating, np.integer))
                              and np.isfinite(metrics[k]) else None) for k in METRICS if k in metrics}
        rep = equity_replay(trades, minutes, minutes[start_i, 0])
        eq = rep.pop("_equity")
        res.update(rep)
        res["equity_dd_pct_start"] = round(rep["equity_dd"] / CAPITAL * 100, 2)
        res["equity_check"] = round(rep["end_balance"] - (CAPITAL + res["net"]), 2)
        if ARGS.equity:
            res["_equity"] = eq
        if ARGS.trades:
            res["trade_list"] = [[pd.Timestamp(float(t["opened_at"]), unit="ms", tz="UTC").isoformat(),
                                  pd.Timestamp(float(t["closed_at"]), unit="ms", tz="UTC").isoformat(), t.get("type"),
                                  float(t.get("qty") or 0.0), round(float(t.get("entry_price") or 0.0), 8),
                                  round(float(t.get("exit_price") or 0.0), 8), round(float(t.get("PNL") or 0.0), 4),
                                  round(float(t.get("fee") or 0.0), 4)] for t in trades]
    except BaseException as e:  # noqa: BLE001 - every failure is a result
        if isinstance(e, KeyboardInterrupt):
            raise
        res.update({"status": "error", "stage": "run", "error": describe_exc(e)})
    res["seconds"] = round(time.time() - t0, 2)
    return res


def leaf_classes(mod, base) -> list:
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, base) and c is not base
           and c.__module__ == mod.__name__]
    leaves = [c for c in own if not any(o is not c and issubclass(o, c) for o in own)]
    return leaves or own


def warm_engine(minutes: np.ndarray) -> None:
    """a tiny backtest of a do-nothing strategy: every module jesse imports lazily is loaded before the sandbox"""
    from jesse import research
    from jesse.strategies import Strategy

    class _Idle(Strategy):
        def should_long(self):
            return False

        def should_short(self):
            return False

        def go_long(self):
            pass

        def go_short(self):
            pass

    js = "BTC-USDT"
    key = f"{EXCHANGE}-{js}"
    config = {"starting_balance": CAPITAL, "fee": FEE, "type": "futures", "futures_leverage": 1,
              "futures_leverage_mode": "cross", "exchange": EXCHANGE, "warm_up_candles": 2}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        research.backtest(config, [{"exchange": EXCHANGE, "strategy": _Idle, "symbol": js, "timeframe": "1m"}], [],
                          {key: {"exchange": EXCHANGE, "symbol": js, "candles": minutes[2:200]}},
                          warmup_candles={key: {"exchange": EXCHANGE, "symbol": js, "candles": minutes[:2]}})


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    sym = next((s for s in symbols_for(text) if s in CRYPTO), "BTCUSD")
    tf = ARGS.timeframe
    os.chdir(run_dir)
    import jesse.version
    out["jesse_version"] = jesse.version.__version__
    from jesse.strategies import Strategy
    import jesse.indicators  # noqa: F401
    import jesse.utils  # noqa: F401
    import jesse.helpers  # noqa: F401
    minutes = load_minutes(Path(ARGS.bars), sym)
    warm_engine(minutes)
    extra = data_timeframes(text, tf)
    biggest = max([TF_MIN[tf]] + [TF_MIN[x] for x in extra])
    warm_i = 0
    start_i = WARMUP * biggest
    if ARGS.days:
        start_i = max(start_i, int(np.searchsorted(minutes[:, 0], minutes[-1, 0] - ARGS.days * 86_400_000)))
        warm_i = start_i - WARMUP * biggest
    out["window"] = {"symbol": sym, "first": pd.Timestamp(minutes[start_i, 0], unit="ms", tz="UTC").isoformat(),
                     "last": pd.Timestamp(minutes[-1, 0], unit="ms", tz="UTC").isoformat(),
                     "minutes": int(len(minutes) - start_i), "warmup_minutes": int(start_i - warm_i)}
    from quantrolean_shims import compat
    compat.install(text)  # numpy 1 / pandas 1 names the strategy may still use
    if not REFERENCE:
        from quantrolean_shims import older_jesse
        older_jesse.install(CAPITAL)    # [OLDER-JESSE]
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for source in repo_sources(modules):
        preload(source, OWN_PACKAGES)
    sandbox.install(run_dir)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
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
    except BaseException as e:  # noqa: BLE001 - the file's own setup may fail; its classes may still run
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    finally:
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    classes = leaf_classes(mod, Strategy)
    out["classes_found"] = [c.__name__ for c in classes]
    out["placeholder_modules"] = finder.used
    if not REFERENCE:
        for c in classes:
            older_jesse.hooks(c)
    if classes:
        out["results"] = [run_with_margin(c, sym, tf, extra, minutes, start_i, warm_i) for c in classes[:ARGS.max_classes]]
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
    sandbox.suspend()
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--max-classes", type=int, default=4)
    ap.add_argument("--timeframe", default="4h", choices=sorted(TF_MIN))
    ap.add_argument("--days", type=int, default=0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)  # folder of repository module folders, one per corpus file stem
    ap.add_argument("--libs", default=None)  # folder of extra library packages (runner_common.add_libs)
    ARGS = ap.parse_args()
    main()

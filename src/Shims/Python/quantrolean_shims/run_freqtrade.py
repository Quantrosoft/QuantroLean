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
"""Worker: run every freqtrade strategy class of ONE file on one pair and write a result JSON.

  python -I -B run_freqtrade.py --file <strategy.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                                [--bars <folder>] [--pair BTC/USDT] [--symbol BTCUSD] [--max-classes 4]
                                [--trades] [--equity] [--max-bars 5000]
                                [--modules <folder>] [--data <folder>] [--lookahead N] [--detail 1m [--trail-next]] [--rest]

--detail 1m: exits are checked on the 1-minute candles inside each candle of the strategy (freqtrade_engine
[MINUTE-EXITS]; a strategy on 1m candles checks them on its own candles); --trail-next is the cautious bound: a
trailed stop counts from the next minute on.

--lookahead N: every class that traded is analyzed again on N cut-off data sets, each ending on a candle with a signal
of the full run ([SIGNAL-CUTS]), and its signals compared with the full run's (lookahead_check, [LOOKAHEAD]); the
result names the cuts and candles whose signals differ. random,
numpy.random and optuna's samplers are seeded with 0 ([SEEDED-DRAWS]) before every analysis, with or without the option.

Each class' result counts the candles with an entry signal ("signals", [SIGNAL-COUNT]): 0 = its conditions never met on this
pair, more without a trade = the entries were refused or met an exit signal on the same candle.

--rest: only the strategies a normal run of the file leaves out [LEFT-OUT] - the classes after the first --max-classes, and
classes another one derives from that are whole strategies themselves
(quantrolean_shims/leftout.py); the result's mode is "rest", its status "nothing_left" when there is none.

--data <folder>: the settings files of the program's repository (runner_common.settings_files, [SETTINGS-FILES]). The one named like
the strategy's file with .json holds what its author's optimisation found; it goes before the values in the program, as on the
platform (freqtrade/strategy/hyper.py, [PARAMETER-FILE]): "parameters_file" names the spaces it set.

--modules <folder>: <folder>/<stem of the file> holds the modules the file imports from its own repository; they
are found after the installed packages, and what they import is answered like the file's own imports
(quantrolean_shims/runner_common.py).

The shim packages (src/Shims/Python) come first on sys.path, so `talib`, `freqtrade`, `technical`, `pandas_ta` are
QuantroLean's. The sandbox (quantrolean_shims.sandbox) is installed before the strategy file is executed; the run
folder is the only place it may write. yfinance and ccxt are answered with corpus bars (quantrolean_shims/standins.py,
the last --max-bars bars of the time frame the file names): a script that fetches prices with them never reaches the
network. Result: status per class (ok / error), the exception with the innermost frame
and where it lies (shim / strategy / library), trades, net profit, equity drawdown, exit reasons, callback errors."""
from __future__ import annotations

import argparse
import functools
import importlib.util
import json
import os
import sys
import time
import traceback
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import talib  # noqa: E402,F401
import talib.abstract  # noqa: E402,F401
import freqtrade.strategy  # noqa: E402,F401
import freqtrade.vendor.qtpylib.indicators  # noqa: E402,F401
from freqtrade.data.dataprovider import DataProvider  # noqa: E402
from freqtrade.enums import CandleType, RunMode  # noqa: E402
from freqtrade.persistence import LocalTrade, PairLocks  # noqa: E402
from freqtrade.strategy import hyper  # noqa: E402
from freqtrade.strategy.interface import IStrategy, call_flexible  # noqa: E402
from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.freqtrade_engine import Engine, _tf_minutes, analyze  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.leftout import left_out  # noqa: E402
from quantrolean_shims.renamed import Renamed, renamed  # noqa: E402
from quantrolean_shims.runner_common import (MissingModuleError, add_libs, add_repo_modules,  # noqa: E402
                                             flush_equity, install_missing_finder, lay_settings, own_package, preload,
                                             relative_levels, repo_modules, repo_sources, seed_draws, settings_files,
                                             settings_job, source_spec, user_data, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, timeframe_for, yfinance_module  # noqa: E402

OWN_PACKAGES = ("freqtrade", "talib", "technical", "pandas_ta", "ta", "finta", "rapidjson",
                "quantrolean_shims", "LeanSeries", "yfinance", "ccxt")

for _m in ("technical", "technical.indicators", "technical.util", "technical.qtpylib", "pandas_ta"):
    try:
        __import__(_m)
    except Exception:
        pass


def where(path: str) -> str:
    p = os.path.abspath(path)
    if p.startswith(str(SHIM_ROOT)):
        return "shim"
    if p == os.path.abspath(ARGS.file):
        return "strategy"
    return "library"


def describe_exc(e: BaseException) -> dict:
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    strat = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    detected = (type(e).__name__ == "StrategyError" and type(e).__module__ == "quantrolean_shims.freqtrade_engine") \
        or getattr(e, "ql_caller_error", False) \
        or (isinstance(e, SyntaxError) and e.filename and os.path.abspath(e.filename) == os.path.abspath(ARGS.file))
    return {"type": type(e).__name__, "msg": str(e)[:500],
            "module": getattr(e, "name", None) if isinstance(e, ImportError) else None,
            "where": "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(
                e, sandbox.SandboxViolation) else ("strategy" if detected else (where(inner.filename) if inner else "?")),
            "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": (f"{strat[-1].lineno}: {(strat[-1].line or '')[:160]}" if strat else ""),
            "tb": "".join(traceback.format_exception(type(e), e, e.__traceback__, limit=-6))[-2500:]}


def config_for(cls, pair: str, tf: str, run_dir: str) -> dict:
    return {"stake_currency": pair.split("/")[1].split(":")[0] if "/" in pair else "USDT",
            "stake_amount": "unlimited", "tradable_balance_ratio": 0.99, "dry_run_wallet": 10000.0,
            "available_capital": 10000.0, "max_open_trades": 1, "timeframe": tf,
            "exchange": {"name": "binance", "pair_whitelist": [pair], "pair_blacklist": [], "key": "", "secret": "",
                         "ccxt_config": {}, "ccxt_async_config": {}},
            "runmode": RunMode.BACKTEST, "dry_run": True, "trading_mode": "spot", "margin_mode": "",
            "candle_type_def": CandleType.SPOT, "user_data_dir": Path(run_dir), "datadir": Path(run_dir), "strategy": cls.__name__,
            "strategy_path": run_dir, "pairlists": [{"method": "StaticPairList"}], "bot_name": "quantrolean",
            "internals": {}, "entry_pricing": {"price_side": "same", "use_order_book": False, "order_book_top": 1,
                                               "price_last_balance": 0.0},
            "exit_pricing": {"price_side": "same", "use_order_book": False, "order_book_top": 1},
            "bid_strategy": {"price_side": "bid", "use_order_book": False, "ask_last_balance": 0.0},
            "ask_strategy": {"price_side": "ask", "use_order_book": False},
            "unfilledtimeout": {"entry": 10, "exit": 10, "unit": "minutes"}, "fee": 0.001, "timerange": None,
            "export": "none", "fiat_display_currency": "USD", "api_server": {"enabled": False},
            "telegram": {"enabled": False}, "freqai": {"enabled": False}, "original_config": {},
            "position_adjustment_enable": bool(class_value(cls, "position_adjustment_enable", False)),
            "max_entry_position_adjustment": class_value(cls, "max_entry_position_adjustment", -1),
            "startup_candle_count": int(class_value(cls, "startup_candle_count", 0) or 0)}


def class_value(cls, name: str, default):
    """a class attribute of the strategy for the config; one the strategy computes per instance (a property)
    stays at freqtrade's default here, the strategy reads its own value"""
    v = getattr(cls, name, default)
    return default if isinstance(v, (property, functools.cached_property)) or callable(v) else v


def stats(eng: Engine, equity: np.ndarray, df: pd.DataFrame) -> dict:
    trades = eng.trades
    net = sum(t.close_profit_abs for t in trades)
    peak = np.maximum.accumulate(equity)
    dd = peak - equity
    i = int(np.argmax(dd)) if len(dd) else 0
    reasons = {}
    for t in trades:
        reasons[t.exit_reason] = reasons.get(t.exit_reason, 0) + 1
    span_days = (df["date"].iloc[-1] - df["date"].iloc[0]).total_seconds() / 86400 if len(df) else 0
    return {"trades": len(trades), "wins": sum(1 for t in trades if t.close_profit_abs > 0),
            "net": round(net, 2), "equity_dd": round(float(dd[i]) if len(dd) else 0.0, 2),
            "equity_dd_pct_start": round(float(dd[i]) / eng.start_balance * 100, 2) if len(dd) else 0.0,
            "dd_at": str(df["date"].iloc[i]) if len(dd) else "", "exit_reasons": reasons,
            "shorts": sum(1 for t in trades if t.is_short), "days": round(span_days, 1),
            "avg_minutes": round(float(np.mean([(t.close_date - t.open_date).total_seconds() / 60 for t in trades])), 1)
            if trades else 0.0, "entries_refused": eng.entries_refused,
            "callback_errors": list(eng.callback_errors)[:10]}


def trade_row(t) -> list:
    """one trade: open, close, direction, open rate, close rate, net profit, exit reason, then pair, amount entered
    (all filled entry orders), filled entries, filled exits and the entry fills (time, amount, price) - position
    adjustments (DCA) show as several entries"""
    entries = t.select_filled_orders(t.entry_side)
    return [str(t.open_date), str(t.close_date), "short" if t.is_short else "long", round(t.open_rate, 8),
            round(t.close_rate, 8), round(t.close_profit_abs, 4), t.exit_reason, t.pair,
            round(sum(o.safe_filled for o in entries), 8), len(entries), t.nr_of_successful_exits,
            [[str(o.order_filled_date or o.order_date), round(o.safe_filled, 8), round(o.safe_price, 8)]
             for o in entries[:50]]]


def run_class(cls, bars: BarSource, pair: str, run_dir: str, want_trades: bool) -> dict:
    t0 = time.time()
    tf = getattr(cls, "timeframe", "") or getattr(cls, "ticker_interval", "") or "5m"
    res = {"class": cls.__name__, "timeframe": tf, "status": "error"}
    stage = "init"
    try:
        LocalTrade.reset_trades()
        PairLocks.reset_locks()
        cfg = config_for(cls, pair, tf, run_dir)
        strategy = cls(cfg)
        if strategy._ft_params_from_file:   # [PARAMETER-FILE]
            res["parameters_file"] = sorted(strategy._ft_params_from_file)
        tf = strategy.timeframe or tf
        res["timeframe"] = tf
        cfg["timeframe"] = tf
        dp = DataProvider(cfg)
        dp._set_loader(bars.frame)
        import freqtrade.data.history as _h
        _h._loader = bars.frame
        strategy.dp = dp
        stage = "bot_start"
        strategy.ft_bot_start()
        stage = "informative_pairs"
        call_flexible(strategy.informative_pairs)
        stage = "data"
        df = bars.frame(pair, tf)
        stage = "analyze"
        seed_draws()   # [LOOKAHEAD] the same draws as each cut's analysis [SEEDED-DRAWS]
        adf = analyze(strategy, df, pair)
        state = _state(strategy)   # [STATE-LOOKAHEAD] before the backtest's callbacks touch it
        dp._set_cached_df(pair, tf, adf)
        res["signals"] = {k: int((adf[k] == 1).sum()) for k in ("enter_long", "enter_short") if k in adf}   # [SIGNAL-COUNT]
        stage = "backtest"
        fine = None
        if ARGS.detail and _tf_minutes(tf) > _tf_minutes(ARGS.detail):   # [MINUTE-EXITS]
            fine = bars.frame(pair, ARGS.detail)
        res["detail"] = (ARGS.detail if fine is not None else tf) + (" trail-next" if ARGS.trail_next else "")
        eng = Engine(strategy, pair, dp, tf, detail=fine, trail_next=ARGS.trail_next)
        equity = eng.run(adf)
        res.update(stats(eng, equity, adf))
        res["status"] = "ok"
        if ARGS.lookahead and res["trades"]:
            stage = "lookahead"
            res["lookahead"] = lookahead_check(cls, bars, pair, tf, run_dir, df, adf, ARGS.lookahead, state)
        if ARGS.equity:
            res["_equity"] = (adf["date"].values, equity)
        if want_trades:
            res["trade_list"] = [trade_row(t) for t in eng.trades]
    except BaseException as e:  # noqa: BLE001 - every failure is a result
        if isinstance(e, (KeyboardInterrupt, SystemExit)) and not isinstance(e, SystemExit):
            raise
        res["stage"] = stage
        res["error"] = describe_exc(e)
    res["seconds"] = round(time.time() - t0, 2)
    return res


SIGNAL_COLUMNS = ("enter_long", "exit_long", "enter_short", "exit_short", "enter_tag", "exit_tag")


def _signals(frame: pd.DataFrame, cols: list) -> pd.DataFrame:
    """the signal columns as the engine reads them: flags as numbers (NaN = 0), tags as text (NaN = "")"""
    out = {}
    for c in cols:
        s = frame[c] if c in frame else pd.Series([np.nan] * len(frame), index=frame.index)
        out[c] = s.fillna("").astype(str) if c.endswith("_tag") else pd.to_numeric(s, errors="coerce").fillna(0.0)
    return pd.DataFrame(out).reset_index(drop=True)


def _plain(v, depth: int = 0):
    """a value as plain JSON data (flag, number, text, dicts and lists of them, two levels), else None"""
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v)
    if isinstance(v, str):
        return v
    if depth < 2 and isinstance(v, dict):
        out = {str(k): _plain(x, depth + 1) for k, x in v.items()}
        return {k: x for k, x in out.items() if x is not None}
    if depth < 2 and isinstance(v, (list, tuple)) and len(v) <= 1000:
        return [_plain(x, depth + 1) for x in v]
    return None


def _state(strategy) -> dict:
    """[STATE-LOOKAHEAD] the plain values the strategy keeps on itself (vars(), _plain), each as sorted JSON text -
    what populate_* left there is what every callback of the backtest reads (leverage, custom_stake_amount,
    custom_exit, adjust_trade_position ...)"""
    out = {}
    for k, v in vars(strategy).items():
        p = _plain(v)
        if p is not None:
            out[k] = json.dumps(p, sort_keys=True, default=str)
    return out


def lookahead_check(cls, bars: BarSource, pair: str, tf: str, run_dir: str, df: pd.DataFrame, adf: pd.DataFrame,
                    cuts: int, state_full: dict) -> dict:
    """[LOOKAHEAD] Does a signal of candle i depend on candles after i? The strategy is analyzed again, a fresh
    instance with a fresh DataProvider each time, on the data as it stood at `cuts` moments spread over the run (the
    candles up to the cut; every other timeframe and pair only with the candles closed by then, the cut candle's close)
    - what a live bot would have had. Every signal column (enter / exit, long / short, tags) of every candle up to the
    cut must equal the full run's: candle i's indicators may use candles 0..i only, so cutting the END changes no
    earlier value. A difference is a signal the backtest had and the live bot would not have (shift(-n), a centred
    window, a whole-frame max / mean / iloc[-1], an informative frame merged without its shift). random and
    numpy.random are seeded with 0 before each analysis; a strategy that draws random numbers still differs.
    freqtrade's own `lookahead-analysis` does the same with whole backtests over shortened time ranges.
    [SIGNAL-CUTS] The cuts are shared out evenly over the groups "candles with a signal in column c" (one group per
    signal column with a signal: enter / exit, long / short) and "candles without any signal"; inside a group they
    spread evenly, and each cut ends ON its candle. A look-ahead of one candle (shift(-1)) changes nothing but the
    signal of the cut's LAST candle: a future condition that MAKES a signal shows on the signal candles of its column,
    one that SUPPRESSES a signal on the candles without one. A cut at an arbitrary candle sees neither unless the full
    run happens to signal there: a strategy that enters when the NEXT close is 0.2 % higher passed 8 cuts spread
    evenly over 834,908 candles with 0 differences (92247c7); with these cuts 3 of 8 differ, and one that enters
    unless the next close is higher differs in 1 of 8.
    [STATE-LOOKAHEAD] The backtest analyzes the whole run ONCE, so a value populate_* keeps on the strategy (the ATR %
    of the frame's last candle for leverage(), the last support level for adjust_trade_position()) is the run END's
    value at every trade. Each cut's state (_state) is compared with the full run's: `state_differs` names the
    attributes that differ in any cut. That is no proof by itself - whether a callback reads them is in the code - so
    it is reported, not judged here."""
    t0 = time.time()
    cols = [c for c in SIGNAL_COLUMNS if c in adf]
    full = _signals(adf, cols)
    import freqtrade.data.history as _h
    base = pd.Timedelta(minutes=_tf_minutes(tf))
    start = int(class_value(cls, "startup_candle_count", 0) or 0) + 50
    n = len(adf)
    out = {"cuts": 0, "rows": 0, "cuts_differ": 0, "rows_differ": 0, "last_row_differ": 0, "errors": 0,
           "first": None, "columns": cols, "state_differs": [], "state_cuts_differ": 0}
    state_keys = set()
    if n - start < cuts * 2 or not cols:
        out["skipped"] = f"{n} candles, startup {start - 50}, columns {cols}"
        return out
    flags = [c for c in cols if not c.endswith("_tag")]
    on = (full[flags].values[start:] != 0) if flags else np.zeros((n - start, 0), bool)
    groups = [np.flatnonzero(on[:, i]) + start for i in range(len(flags))]
    groups = [g for g in groups if len(g)]
    n_signal_groups = len(groups)
    quiet = np.flatnonzero(~on.any(axis=1)) + start
    if len(quiet):
        groups.append(quiet)
    ends, signal_ends = set(), set()
    for gi, g in enumerate(groups):
        m = min(cuts // len(groups) + (1 if gi < cuts % len(groups) else 0), len(g))
        picked = {int(g[(2 * j + 1) * len(g) // (2 * m)]) + 1 for j in range(m)}
        ends |= picked
        if gi < n_signal_groups:
            signal_ends |= picked
    ends = sorted(ends)
    out["signal_cuts"] = len(signal_ends)
    for k in ends:
        close = adf["date"].iloc[k - 1] + base

        def loader(p, t, _close=close):
            f = bars.frame(p, t)
            return f[f["date"] + pd.Timedelta(minutes=_tf_minutes(t)) <= _close].reset_index(drop=True)

        try:
            LocalTrade.reset_trades()
            PairLocks.reset_locks()
            cfg = config_for(cls, pair, tf, run_dir)
            s = cls(cfg)
            dp = DataProvider(cfg)
            dp._set_loader(loader)
            _h._loader = loader
            s.dp = dp
            s.ft_bot_start()
            seed_draws()  # [SEEDED-DRAWS]
            cut = analyze(s, df.iloc[:k].reset_index(drop=True), pair)
            state_cut = _state(s)
        except BaseException as e:  # noqa: BLE001 - a strategy that cannot be analyzed on fewer candles
            if isinstance(e, KeyboardInterrupt):
                raise
            out["errors"] += 1
            out.setdefault("error", f"{type(e).__name__}: {e}"[:300])
            continue
        a, b = full.iloc[:k], _signals(cut, cols)
        diff = np.zeros(k, bool)
        for c in cols:
            diff |= (a[c].values != b[c].values)
        out["cuts"] += 1
        out["rows"] += k
        differs = [name for name in set(state_full) | set(state_cut) if state_full.get(name) != state_cut.get(name)]
        if differs:
            out["state_cuts_differ"] += 1
            state_keys.update(differs)
        if diff.any():
            out["cuts_differ"] += 1
            out["rows_differ"] += int(diff.sum())
            out["last_row_differ"] += int(diff[-1])
            if out["first"] is None:
                i = int(np.argmax(diff))
                c = next(c for c in cols if a[c].values[i] != b[c].values[i])
                out["first"] = {"cut_candle": str(adf["date"].iloc[k - 1]), "candle": str(adf["date"].iloc[i]),
                                "candles_before_cut": k - 1 - i, "column": c, "full": str(a[c].values[i]),
                                "cut": str(b[c].values[i])}
    _h._loader = bars.frame
    out["state_differs"] = sorted(state_keys)[:20]
    out["seconds"] = round(time.time() - t0, 2)
    return out


def own_settings(file: str, modules: str | None, run_dir: str) -> list:
    """the settings files of the program ([SETTINGS-FILES]), those of a folder user_data in the run's own one as well; [PARAMETER-FILE] is read here"""
    found = settings_files(ARGS.data, file, modules)
    beside = settings_job(ARGS.data, file).get("path", "").rpartition(".")[0] + ".json"
    for path, body, places in found:
        if "user_data/" in path:
            places.append(os.path.join(run_dir, *path.rpartition("user_data/")[2].split("/")))
        if path == beside:
            try:
                values = json.loads(body.decode("utf-8-sig"))
            except ValueError:
                continue
            if isinstance(values, dict) and "params" in values:
                hyper.PARAMETER_FILE.update(values)
    return found


def leaf_classes(mod) -> list:
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, IStrategy) and c is not IStrategy
           and c.__module__ == mod.__name__]
    leaves = [c for c in own if not any(o is not c and issubclass(o, c) for o in own)]
    return leaves or own


def main():
    out = {"file": ARGS.file, "pair": ARGS.pair, "status": "error"}
    given_file = ARGS.file
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    bars = BarSource(Path(ARGS.bars), ARGS.symbol)
    os.chdir(run_dir)
    utf8_output()
    user_data(run_dir)
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    from quantrolean_shims import lean
    lean.indicators()  # load the .NET runtime and Lean before the sandbox: it blocks loading native libraries
    from quantrolean_shims import compat
    compat.install(text)  # numpy 1 / pandas 1 names the strategy may still use
    add_libs(ARGS.libs)  # --libs: extra library packages, before preload
    preload(text, OWN_PACKAGES)  # libraries may load native parts (DLL calls) on import: before the sandbox
    modules = repo_modules(ARGS.modules, ARGS.file)  # --modules: the file's own repository modules; their
    for source in repo_sources(modules):  # installed imports load before the sandbox as well
        preload(source, OWN_PACKAGES)
    # the data packages are never loaded: a native library (yfinance fetches through curl_cffi) opens connections the
    # sandbox's audit hook does not see; corpus bars answer them
    prices = Prices(bars, timeframe_for(text), ARGS.max_bars)
    sys.modules["yfinance"] = yfinance_module(prices)
    sys.modules["ccxt"] = ccxt_module(prices)
    settings = own_settings(given_file, modules, run_dir)
    sandbox.install(run_dir)
    lay_settings(settings, out)     # [SETTINGS-FILES]
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    from freqtrade import resolvers
    resolvers.FOLDER = modules   # [NAMED-STRATEGIES]
    names = renamed(text, modules)
    if names:                       # [RENAMED-PLATFORM]
        sys.meta_path.insert(0, Renamed(names))
        out["renamed_platform"] = sorted(names)
    t0 = time.time()
    try:
        spec = source_spec("ql_strategy", ARGS.file)
        mod = importlib.util.module_from_spec(spec)
        if relative_levels(text):   # [RELATIVE-IMPORTS]
            mod.__package__ = own_package(modules, relative_levels(text))
        sys.modules["ql_strategy"] = mod
        spec.loader.exec_module(mod)
        compat.numpy1_view(mod)
    except BaseException as e:  # noqa: BLE001
        out["stage"] = "import"
        out["error"] = describe_exc(e)
        out["placeholder_modules"] = finder.used
        out["sandbox"] = sandbox.events()
        out["seconds"] = round(time.time() - t0, 2)
        Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")
        return
    classes = leaf_classes(mod)
    out["classes_found"] = [c.__name__ for c in classes]
    chosen = classes[:ARGS.max_classes]
    if ARGS.rest:   # [LEFT-OUT]
        out["mode"] = "rest"
        chosen = left_out(mod, IStrategy, ARGS.max_classes, acts=("populate_entry_trend", "populate_buy_trend"))
    if not chosen:
        out["status"] = "nothing_left" if classes else "no_strategy"
    else:
        out["results"] = [run_class(c, bars, ARGS.pair, run_dir, ARGS.trades) for c in chosen]
        out["status"] = "ok" if any(r["status"] == "ok" for r in out["results"]) else "error"
    out["placeholder_modules"] = finder.used
    out["substituted_pairs"] = bars.substituted
    out["sandbox"] = sandbox.events()
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--pair", default="BTC/USDT")
    ap.add_argument("--symbol", default="BTCUSD")
    ap.add_argument("--max-classes", type=int, default=4)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)  # folder of repository module folders, one per corpus file stem
    ap.add_argument("--data", default=None)  # [SETTINGS-FILES] the repositories' settings files (runner_common.settings_files)
    ap.add_argument("--libs", default=None)  # folder of extra library packages (runner_common.add_libs)
    ap.add_argument("--max-bars", type=int, default=5000)
    ap.add_argument("--lookahead", type=int, default=0)  # [LOOKAHEAD] cuts per traded class, 0 = no check
    ap.add_argument("--detail", default=None)  # [MINUTE-EXITS] fine candles for the exits, e.g. 1m
    ap.add_argument("--trail-next", action="store_true")
    ap.add_argument("--rest", action="store_true")  # [LEFT-OUT] only what a normal run leaves out
    ARGS = ap.parse_args()
    main()

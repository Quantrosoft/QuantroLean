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
"""Worker: run the script of ONE file for the bt library (portfolios of funds and shares) on the corpus bars and write a result JSON.

  python -I -B run_bt.py --file <script.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                         [--bars <folder>] [--max-bars 5000] [--max-runs 6] [--trades] [--equity]
                         [--modules <folder>] [--libs <folder>] [--data <folder>] [--max-driven 4]

The packages `bt` and `ffn` are QuantroLean's (src/Shims/Python). The script runs as __main__ in the sandbox; bt.get, yfinance and
price files are answered with corpus bars of the tickers it names [PRICE-FILES], its dates move into the time these bars cover
[AUTHOR-DATES]. Every Backtest it runs is a result. A file that runs none is driven [FILE-RUNS]: its functions that build a Backtest are
called; a strategy it only builds is run over eight funds [OWN-TABLE]. [PRICE-TABLE] A price file of a script that never names a close or
an open, and a query `select A,B,Date from ...` of a database, are answered with the closes of the tickers the script names (of the eight
funds, if it names fewer than two), one column each. [OWN-PRICES] A backtest on the columns of a candle (open, volume ...) as if they were
holdings, or on prices a script makes up, is `refused`: its trades are at no price of a market. [TABLE-COLUMN] A holding whose name is no
market (the column "Close" of a price file) is the market whose bars its prices were made from.

Orders fill at the close of the date. The trades are those of every holding, each sale against the oldest units bought; a trade: entry,
exit (UTC seconds: 16:00 New York for shares and funds, 17:00 for the other markets, midnight UTC for coins), units, entry and exit price,
gain, corpus symbol, long / short, commission of the script, number."""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import time
import traceback
import types
import warnings
import zoneinfo
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
ap.add_argument("--run-dir", required=True)
ap.add_argument("--bars", default=None)
ap.add_argument("--max-bars", type=int, default=5000)
ap.add_argument("--max-runs", type=int, default=6)
ap.add_argument("--max-driven", type=int, default=4)
ap.add_argument("--trades", action="store_true")
ap.add_argument("--equity", action="store_true")
ap.add_argument("--modules", default=None)
ap.add_argument("--data", default=None)  # [SETTINGS-FILES] the files and folders of the repositories (runner_common.settings_files)
ap.add_argument("--libs", default=None)
ARGS = ap.parse_args()
RUN_DIR = os.path.abspath(ARGS.run_dir)
os.makedirs(RUN_DIR, exist_ok=True)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import bt  # noqa: E402
import ffn  # noqa: E402
from quantrolean_shims import clients, fills, oneprocess, sandbox, standins  # noqa: E402
from quantrolean_shims.bars import COINS, BarSource, default_folder  # noqa: E402
from quantrolean_shims.dates import Mover  # noqa: E402
from quantrolean_shims.driver import known_value  # noqa: E402
from quantrolean_shims.plans import plans  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles, origin  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules,  # noqa: E402
                                             flush_equity, install_missing_finder, lay_settings, own_package, preload,
                                             relative_levels, repo_modules, repo_sources, seed_draws, settings_files, source_spec, utf8_output)

OWN_PACKAGES = ("bt", "ffn", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta", "yfinance", "ccxt")
FUNDS = ["SPY", "QQQ", "EFA", "EEM", "TLT", "AGG", "GLD", "VNQ"]      # [OWN-TABLE]
MONEY = "EUR USD GBP JPY CHF AUD NZD CAD SGD HKD XAU XAG".split()
LATE = re.compile(r"(NAS100|US500|US30|GER40|UK100|JPN225|AUS200|FRA40|EUSTX50|SPOTCRUDE|SPOTBRENT|NATGAS|COPPER|USDX|VIX)$")
NEW_YORK = zoneinfo.ZoneInfo("America/New_York")


def describe_exc(e: BaseException) -> dict:
    frames = traceback.extract_tb(e.__traceback__)
    own = [f for f in frames if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    at = frames[-1] if frames else None
    d = {"type": type(e).__name__, "msg": str(e)[:500], "inner": f"{Path(at.filename).name}:{at.lineno} {at.name}" if at else ""}
    if own:
        d["strategy_line"] = f"{own[-1].lineno}: {(own[-1].line or '').strip()[:200]}"
    d["where"] = "missing-module" if isinstance(e, (MissingModuleError, ImportError)) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else (
        "strategy" if at and own and at.filename == own[-1].filename else "shim" if at and str(SHIM_ROOT) in os.path.abspath(at.filename) else "library")
    return d


def stamps(dates, sym: str) -> np.ndarray:
    """UTC seconds of the closes of these dates"""
    d = pd.DatetimeIndex(dates)
    if sym in COINS:
        return ((d - pd.Timestamp(0)) // pd.Timedelta(seconds=1)).to_numpy() + 86400
    late = sym[:3] in MONEY and sym[3:] in MONEY or LATE.match(sym)
    t = (d.normalize() + pd.Timedelta(hours=17 if late else 16)).tz_localize(NEW_YORK).tz_convert("UTC").tz_localize(None)
    return ((t - pd.Timestamp(0)) // pd.Timedelta(seconds=1)).to_numpy()


def tables(prices: standins.Prices):
    """bt.get and ffn.get from the corpus: closes, one column each"""
    def closes(names, start=None, end=None, interval=None):
        got = {}
        for n in names:
            got[n] = prices.frame(n, interval, start)["Close"].tz_localize(None)
        out = pd.concat(got, axis=1)
        return out.loc[pd.Timestamp(start) if start is not None else None:pd.Timestamp(end) if end is not None else None]
    return closes


class Tables(PriceFiles):
    """[PRICE-TABLE]"""
    PARTS = re.compile(r"""(?i)["'.](adj[ _]?)?(close|open|high|low|adjclose)(_price)?["'\]\s),=]""")

    def __init__(self, prices, symbols, run_dir, text):
        super().__init__(prices, symbols, run_dir, text)
        self.wide = not self.PARTS.search(text)
        known = [t for t in dict.fromkeys(re.findall(r"""["']([A-Z]{2,5})["']""", text)) if t in prices.bars.available]
        self.tickers = known if len(known) > 1 else FUNDS

    def closes(self, names=None) -> pd.DataFrame:
        out = ffn.get_prices(names or self.tickers).dropna()
        out.index.name = "Date"
        self.answered.append({"file": "table", "symbol": ",".join(map(str, out.columns))[:200], "tf": "1d", "bars": len(out)})
        return out

    def read_csv(self, real, path, args, kwargs):
        if not self.wide:
            return super().read_csv(real, path, args, kwargs)
        name = os.path.join(self.run_dir, f"_table_{len(self.answered)}.csv")
        self.closes().to_csv(name)
        return real(name, *args, **{k: v for k, v in kwargs.items() if k not in ("encoding", "compression", "sep", "delimiter")})

    def read_frame(self, path, kwargs):
        return self.closes() if self.wide else super().read_frame(path, kwargs)

    def read_sql(self, real):
        def reader(sql, con=None, *a, **k):
            m = re.match(r"(?is)\s*select\s+(.+?)\s+from\s+\w+(.*)$", str(sql))
            names = [x.strip(" `[]" + chr(34)) for x in m[1].split(",")] if m else []
            stocks = [n for n in names if n.lower() not in ("date", "*")]
            if not m or not all(re.fullmatch(r"[\w.^=-]+", n) for n in stocks) or stocks and not any(n.upper() in self.prices.bars.available for n in stocks):
                return real(sql, con, *a, **k)
            out = self.closes(stocks).reset_index()
            when = re.search(r"(?i)between\s+'([^']+)'\s+and\s+'([^']+)'", m[2])
            if when:
                some = out[(out["Date"] >= pd.Timestamp(when[1])) & (out["Date"] <= pd.Timestamp(when[2]))]
                out = some if len(some) > 60 else out
            return out[[*(stocks or out.columns[1:]), "Date"]] if names[-1].lower() == "date" else out
        return reader

    def install(self):
        super().install()
        for name in ("read_sql", "read_sql_query"):
            setattr(pd, name, self.read_sql(getattr(pd, name)))
        try:
            import sqlalchemy
        except ImportError:
            return
        real = sqlalchemy.create_engine
        sqlalchemy.create_engine = lambda url, *a, **k: real("sqlite://") if re.match(r"(mysql|postgres|mssql|oracle|mariadb)", str(url)) else real(url, *a, **k)


def no_market(s, days, marked, bars: BarSource) -> str | None:
    """[OWN-PRICES] why the prices of the holdings are none of their markets'; a constant factor (another unit, rebased) is one"""
    parts = [n for n in marked if n.lower().replace("_", " ") in ("open", "high", "low", "volume", "adj close")]
    if parts:
        return "columns of a candle as holdings: " + ", ".join(parts)
    own = []
    for m in s.securities:
        if m._fills:
            f = bars.frame(marked[str(m.name)], "1d")
            close = pd.Series(f["close"].to_numpy(float), index=pd.DatetimeIndex(f["date"]).tz_localize(None).normalize())
            mine = pd.Series(np.asarray(m.prices, float), index=pd.DatetimeIndex(days).normalize())
            both = pd.concat([mine[~mine.index.duplicated()], close[~close.index.duplicated()]], axis=1, join="inner").dropna()
            both = both[(both > 0).all(axis=1)]
            r = np.log(both.iloc[:, 0] / both.iloc[:, 1]).to_numpy()
            if len(r) < 20 or np.percentile(np.abs(r - np.median(r)), 90) > 0.1:
                own.append(str(m.name))
    return "prices of its own: " + ", ".join(own[:8]) if own else None


def market_of(m, bars: BarSource, prices: standins.Prices) -> str:
    """[TABLE-COLUMN] the market of a holding: its name, or for a column called otherwise ("Close", "price") the one whose bars its prices were made from"""
    sym = bars.symbol_of(str(m.name))
    made = origin(prices.handed, m.prices) if str(m.name) in bars.substituted else None
    return made["symbol"] if made else sym


def result_of(b, bars: BarSource, prices: standins.Prices) -> dict:
    s = b.strategy
    v = s.values
    flows = float(s.flows.iloc[1:].sum())
    trades, left, marked = [], 0, {}
    days = v.index
    for m in s.securities:
        sym = marked[str(m.name)] = market_of(m, bars, prices)
        if m._fills:
            t = stamps(days, sym)
            done, rest = fills.round_trips(sym, [(int(t[i]), float(q), float(p), float(fee)) for i, q, p, fee in m._fills])
            trades += done
            left += abs(rest) > 1e-9
    trades.sort(key=lambda x: (x[1], x[0]))
    for i, x in enumerate(trades):
        x[9] = i + 1
    top = np.maximum.accumulate(v.to_numpy())
    out = {"class": str(b.name), "status": "ok", "symbol": next(iter(marked.values()), None), "markets": sorted(set(marked.values())), "trades": len(trades),
           "net": round(float(v.iloc[-1]) - b.initial_capital - flows, 4), "deposit": b.initial_capital, "equity_dd": round(float((top - v.to_numpy()).max()), 4), "open_at_end": int(left),
           "begin": str(days[min(1, len(days) - 1)])[:10], "until": str(days[-1])[:10], "dates": len(days) - 1, "holdings": round(float((b.security_weights > 0).sum(axis=1).mean()), 2) if marked else 0}
    if s.bankrupt:
        out["bankrupt"] = True
    why = no_market(s, days, marked, bars)
    if why:
        out["status"], out["refused"] = "refused", why
    if ARGS.trades:
        out["trade_list"] = trades
    if ARGS.equity:
        out["_equity"] = (days, v.to_numpy())
    return out


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "shim"}
    ARGS.file, steps = use_readable(ARGS.file, RUN_DIR)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = RUN_DIR
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    bars = BarSource(Path(ARGS.bars or default_folder()), "US500")
    prices = standins.Prices(bars, "1d", ARGS.max_bars)
    os.chdir(RUN_DIR)
    from quantrolean_shims import compat, lean
    lean.indicators()  # the .NET runtime before the sandbox: it blocks loading native libraries
    compat.install(text)
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    import scipy.optimize  # noqa: F401 - the weights need them, and the sandbox lets no native part in later
    import scipy.stats  # noqa: F401
    import sklearn.covariance  # noqa: F401
    modules = repo_modules(ARGS.modules, ARGS.file)
    for source in repo_sources(modules):
        preload(source, OWN_PACKAGES)
    ffn.get_prices = tables(prices)
    sys.modules["yfinance"] = standins.yfinance_module(prices)
    sys.modules["ccxt"] = standins.ccxt_module(prices)
    files = Tables(prices, ["US500"], RUN_DIR, chr(10).join([text, *repo_sources(modules)]))
    files.install()  # [PRICE-FILES]
    import matplotlib.pyplot as plt
    plt.show = lambda *a, **k: None
    oneprocess.install()
    settings = settings_files(ARGS.data, ARGS.file, modules)
    sandbox.install(RUN_DIR)
    lay_settings(settings, out)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
    oneprocess.fill_argparse(known_value(prices, "SPY", "1d"), "SPY", "1d")
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(RUN_DIR) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    seed_draws()
    t0 = time.time()
    mover = Mover(text, *prices.window("US500"))  # [AUTHOR-DATES]
    if mover.report:
        out["dates_moved"] = mover.report
    spec = source_spec("__main__", ARGS.file, mover)
    mod = importlib.util.module_from_spec(spec)
    if relative_levels(text):
        mod.__package__ = own_package(modules, relative_levels(text))
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod
    ran = bt.backtest.started
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            spec.loader.exec_module(mod)
    except BaseException as e:  # noqa: BLE001 - the script may stop after its backtests
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    if not ran:
        out["driven"] = drive(mod, prices, text, modules, ran)
    sys.argv = argv
    sys.modules["__main__"] = worker_main
    out["runs"] = len(ran)
    out["results"] = []
    for b in [b for b in ran if not getattr(b, "random", False)][:ARGS.max_runs]:
        if not b.stats:
            continue            # it stopped on the way; the script's error says why
        try:
            out["results"].append(result_of(b, bars, prices))
        except Exception as e:  # noqa: BLE001
            out["results"].append({"class": str(b.name), "status": "error", "error": describe_exc(e)})
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    if files.answered:
        out["price_files"] = files.answered[:20]
    out["symbols"] = {**prices.used, **{x["file"]: x["symbol"] for x in files.answered}}
    if bars.substituted:
        out["substituted"] = {str(k): v for k, v in list(bars.substituted.items())[:60]}
    if any(r["status"] == "ok" for r in out["results"]):
        out["status"] = "ok"
    elif any(r["status"] == "refused" for r in out["results"]):
        out["status"] = "refused"
    elif "main_error" in out:
        out["error"] = out["main_error"]
    else:
        bad = [d["error"] for d in out.get("driven") or [] if d.get("status") == "error"]
        out["status"] = "error" if bad else "no_strategy"
        if bad:
            out["error"] = bad[0]
    out["sandbox"] = sandbox.events()
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(RUN_DIR, out["results"])
    Path(RUN_DIR, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


class Whole(pd.DataFrame):
    _constructor = pd.DataFrame

    def rename(self, *a, **k):
        return pd.DataFrame(self) if a and isinstance(a[0], str) else super().rename(*a, **k)


class Closes(pd.DataFrame):
    """a table of closes for the driver, which asks candles for their columns as well: "Close" is the whole table, as in a download of several tickers,
    the others are those of the first fund"""
    _constructor = pd.DataFrame

    def __getitem__(self, k):
        if isinstance(k, str) and k == "Close":
            return Whole(self)
        if isinstance(k, str) and k in ("Open", "High", "Low", "Volume"):
            return super().__getitem__(self.columns[0]) * (0 if k == "Volume" else 1)
        return super().__getitem__(k)


def drive(mod, prices, text, modules, ran) -> list:
    """[FILE-RUNS] the functions that build a Backtest; [OWN-TABLE] a strategy nobody runs"""
    report = []
    frame = Closes(ffn.get_prices(FUNDS).dropna())

    def attempt(label, call):
        n = len(ran)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                got = call()
                for b in got if isinstance(got, (list, tuple)) else [got]:
                    if isinstance(b, bt.Backtest) and not b.has_run:
                        b.run()
                    elif isinstance(b, bt.Strategy) and len(ran) == n:
                        bt.Backtest(b, frame).run()
            report.append({"function": label, "status": "ok", "runs": len(ran) - n})
        except BaseException as e:  # noqa: BLE001 - the next one is tried
            if isinstance(e, KeyboardInterrupt):
                raise
            report.append({"function": label, "status": "error", "error": describe_exc(e)})

    for name, x in list(vars(mod).items()):
        if isinstance(x, bt.Backtest) and not x.has_run:
            attempt(name, x.run)
    if not ran:
        for name, x in list(vars(mod).items()):
            if isinstance(x, bt.Strategy):
                attempt(name, lambda x=x: x)
    tried = 0
    if not ran:
        for name, calls, missing in plans(mod, ARGS.file, {"Backtest", "Strategy"}, frame, "SPY", "1d", modules, text):
            if not calls and len(report) < 40:
                report.append({"function": name, "status": "skipped", "missing": missing})
            for label, call in calls:
                attempt(label, call)
            tried += bool(calls)
            if ran or tried >= ARGS.max_driven:
                break
    return report


if __name__ == "__main__":
    main()

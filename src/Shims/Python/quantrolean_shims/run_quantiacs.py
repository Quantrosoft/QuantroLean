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
"""Worker: one trading system of the Quantiacs toolbox (a file with myTradingSystem and mySettings), run over the daily bars of the corpus.

  python -B run_quantiacs.py --file X.py --run-dir out --bars <folder> [--start 2018-01-01 --end 2026-12-01] [--modules <folder>]
      [--libs <folder>] [--trades] [--equity] [--time-limit 240]

The system is a function that gets the last `lookback` days of all its markets as tables (a row a day, a column a market) and returns a weight per market; quantiacsToolbox
is this file's own module of that name, written after the public description of the toolbox. A script that never calls runts() is run all the same.

- [NEXT-OPEN] It decides on a day's close; the weights are held from the next day's open. Weights are divided by the sum of their sizes; CASH earns nothing.
- [CONSTANT-CAPITAL] A weight is a share of the starting capital, gains are not reinvested.
- [STEADY-WEIGHT] A weight that moves by less than a tenth of itself is no order: the units stay.
- [MARKETS] The futures of the toolbox are the markets of the corpus (MARKETS below: F_ES is US500, F_TY the fund of seven to ten year bonds). The futures on yen, Canadian dollar and Swiss franc
  rise where USDJPY, USDCAD and USDCHF fall: the system sees 1 / price, its trades are listed in the market itself. Shares go by their ticker. A market without bars is left out of
  settings["markets"] ("left_out"); where the system then breaks because it counts on its columns, it runs again with a relative in that place (RELATIVES, "stood_in"),
  from the first day on which every market has candles (a young share has none before its first day: nan).
- [NO-SUCH-SERIES] Open interest and economic series are not there: a system that reads one is `refused`; one that only names open interest among its arguments, as the toolbox's example
  does, gets zeros. The columns of the roll (R, RINFO, P) are zeros.
- Days are those of the stock exchange in New York. The day of a currency, metal or index begins at 17:00 New York the evening before, that of a share or fund at 09:30.

trade_list rows: entry, exit (UTC s), units, entry price, exit price, gain, market, side, fees, number."""
from __future__ import annotations

import argparse
import ctypes
import dis
import importlib.util
import inspect
import io
import json
import os
import sys
import threading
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

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import fills, oneprocess, python2, sandbox  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, flush_equity,  # noqa: E402
                                             install_missing_finder, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, source_spec, utf8_output)

# [MARKETS] a minus: the future rises where the market falls
MARKETS = dict(x.split("=") for x in (
    "F_AD=AUDUSD F_BP=GBPUSD F_EC=EURUSD F_ND=NZDUSD F_JY=-USDJPY F_CD=-USDCAD F_SF=-USDCHF F_RF=EURCHF F_RP=EURGBP F_RY=EURJPY F_DX=USDX F_ES=US500 F_NQ=NAS100 F_YM=US30 F_RU=US2000 F_MD=MDY "
    "F_AX=GER40 F_LX=UK100 F_NY=JPN225 F_CA=EWQ F_SX=EWL F_GC=XAUUSD F_SI=XAGUSD F_HG=COPPER F_CL=USO F_BC=BNO F_NG=NATGAS F_AG=DBA F_AH=DBC F_TU=SHY F_TY=IEF F_US=TLT F_VX=VIXY").split())
# a relative with bars, for a system that cannot do without the column
RELATIVES = dict(x.split("=") for x in (
    "F_AE=EWQ F_DM=GER40 F_FB=EWQ F_FP=EWL F_FY=EFA F_XX=EFA F_DE=EEM F_NH=EEM F_FV=IEF F_UB=IEF F_DT=IEF F_GX=TLT F_GS=TLT F_CF=IEF F_UZ=SHY F_EB=SHY F_ED=SHY F_F=SHY F_SS=SHY F_ZQ=SHY F_HO=USO "
    "F_RB=USO F_BG=BNO F_C=DBA F_W=DBA F_S=DBA F_SM=DBA F_BO=DBA F_O=DBA F_KC=DBA F_CC=DBA F_SB=DBA F_CT=DBA F_OJ=DBA F_LC=DBA F_LN=DBA F_FC=DBA F_LB=DBC F_PA=XAGUSD F_PL=XAUUSD F_MP=EEM F_LR=EWZ "
    "F_QT=FXI F_RR=EEM F_TR=EEM F_VF=VIXY").split())
MONEY = "EUR USD GBP JPY CHF AUD NZD CAD XAU XAG".split()
LATE = "US500 NAS100 US30 US2000 GER40 UK100 JPN225 USDX COPPER NATGAS VIX".split()
TABLES = ("OPEN", "HIGH", "LOW", "CLOSE", "VOL")
ROLL = ("OI", "R", "RINFO", "P")
OWN_PACKAGES = ("talib", "quantrolean_shims", "pandas_ta", "ta", "finta", "quantiacsToolbox")
NEW_YORK = zoneinfo.ZoneInfo("America/New_York")
CAPITAL = 100_000.0


class NoSuchSeries(Exception):
    """[NO-SUCH-SERIES]"""


class OutOfTime(BaseException):
    pass


class Bars:
    """the daily candles, laid on the days of the stock exchange"""

    def __init__(self, folder: Path, start: str, end: str):
        self.folder = folder
        self.names = {p.name[:-7] for p in folder.glob("*_1d.npz")}
        t = self._load("SPY")[0]
        self.days = t[(t >= np.datetime64(start)) & (t < np.datetime64(end))]
        self.date = np.array([int(str(d).replace("-", "")) for d in self.days])
        self.kept = {}

    def _load(self, sym):
        with np.load(self.folder / f"{sym}_1d.npz") as z:
            return z["time"].astype("datetime64[s]").astype("datetime64[D]"), np.column_stack([z[k].astype(float) for k in "ohlcv"])

    def table(self, sym: str) -> np.ndarray:
        """days x (open, high, low, close, volume); a day without a candle stands still at the close before, before the first one nan"""
        flip, name = sym.startswith("-"), sym.lstrip("-")
        if sym not in self.kept:
            t, x = self._load(name)
            if flip:
                x[:, :4] = 1 / x[:, [0, 2, 1, 3]]
            i = np.searchsorted(t, self.days, side="right") - 1
            out = np.where(i[:, None] >= 0, x[np.maximum(i, 0)], np.nan)
            still = (i >= 0) & (t[np.maximum(i, 0)] != self.days)
            out[still, :3] = out[still, 3:4]
            out[still, 4] = 0
            self.kept[sym] = out
        return self.kept[sym]

    def market(self, name: str) -> str | None:
        up = str(name).strip().upper()
        sym = MARKETS.get(up, up)
        return sym if sym.lstrip("-") in self.names and not (up.startswith("F_") and up not in MARKETS) else None


def opens(days: np.ndarray, sym: str) -> np.ndarray:
    """UTC seconds at which the candles of these days begin"""
    name = sym.lstrip("-")
    late = name in LATE or len(name) == 6 and name[:3] in MONEY and name[3:] in MONEY
    d = pd.DatetimeIndex(days)
    t = (d - pd.Timedelta(days=1) + pd.Timedelta(hours=17) if late else d + pd.Timedelta(hours=9, minutes=30)).tz_localize(NEW_YORK).tz_convert("UTC").tz_localize(None)
    return ((t - pd.Timestamp(0)) // pd.Timedelta(seconds=1)).to_numpy()


def drawdown(v: np.ndarray) -> float:
    return float((np.maximum.accumulate(v) - v).max()) if len(v) else 0.0


class Engine:
    def __init__(self, bars: Bars, trades: bool, equity: bool, limit: float):
        self.bars, self.trades, self.equity = bars, trades, equity
        self.stop_at = time.time() + limit
        self.results, self.main, self.calling, self.old = [], None, False, False
        threading.Thread(target=self.watch, args=(threading.get_ident(), ctypes.pythonapi.PyThreadState_SetAsyncExc), daemon=True).start()

    def watch(self, thread, throw):
        """ends a call that is still at work when the time is over; again every few seconds, for a system that catches everything"""
        while True:
            time.sleep(2)
            if self.calling and time.time() > self.stop_at + 2:
                throw(ctypes.c_ulong(thread), ctypes.py_object(OutOfTime))

    def execute(self, spec, mod):
        """[PAGE-PYTHON2]"""
        python2.execute(spec, mod, Path(spec.origin).read_text(encoding="utf-8-sig", errors="replace"), self.old)

    def functions(self, system):
        """(mySettings, myTradingSystem) of what runts() was given: a path (the script itself), a module, an object, a class"""
        if isinstance(system, type):
            system = system()
        if isinstance(system, (str, bytes, os.PathLike)) or not hasattr(system, "myTradingSystem"):
            system = self.main
            if not hasattr(system, "myTradingSystem") or not hasattr(system, "mySettings"):      # runts() stands above the two functions: the toolbox reads the file itself
                spec = source_spec("trading_system", self.main.__file__)
                system = importlib.util.module_from_spec(spec)
                self.execute(spec, system)
        if not callable(getattr(system, "myTradingSystem", None)) or not callable(getattr(system, "mySettings", None)):
            raise NoSuchSeries("no myTradingSystem and mySettings")
        return system.mySettings, system.myTradingSystem

    def run(self, system=None) -> dict:
        begin, trade = self.functions(system)
        name = getattr(self.main, "__file__", "") or ""
        try:
            r = self.once(begin, trade, False)
        except (NoSuchSeries, OutOfTime, sandbox.SandboxViolation, MissingModuleError):
            raise
        except Exception:
            if not self.left_out and not self.gaps:
                raise
            r = self.once(begin, trade, True)
        r["class"] = os.path.splitext(os.path.basename(name))[0]
        self.results.append(r)
        return self.answer(r)

    def markets(self, asked, relatives: bool):
        """[(name in the settings, market or None)] of the markets that stay"""
        out, self.left_out, self.stood_in = [], [], {}
        for m in asked:
            if str(m).upper() == "CASH":
                out.append((m, None))
                continue
            sym = self.bars.market(m)
            if sym is None and relatives:
                sym = RELATIVES.get(str(m).upper(), "US500")
                self.stood_in[str(m)] = sym
            if sym is None:
                self.left_out.append(str(m))
            else:
                out.append((m, sym))
        return out

    def once(self, begin, trade, again: bool) -> dict:
        b = self.bars
        self.left_out, self.gaps = [], False
        settings = begin()
        M = self.markets(list(settings["markets"]), again)
        if not any(s for _, s in M):
            raise NoSuchSeries("none of its markets has bars: " + ", ".join(map(str, settings["markets"][:12])))
        settings["markets"] = [m for m, _ in M]
        n, days = len(M), len(b.days)
        X = np.stack([b.table(s) if s else np.tile([1.0, 1.0, 1.0, 1.0, 0.0], (days, 1)) for _, s in M], axis=1)      # days, markets, columns
        back = max(1, int(settings.get("lookback") or 252))
        full = np.isfinite(X[:, :, 3]).all(axis=1)
        self.gaps = not full.all()
        names = [p.name for p in inspect.signature(trade).parameters.values() if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
        lost = [q for q in names if q not in (*TABLES, *ROLL, "DATE", "exposure", "equity", "settings", "fundEquity", "self") and q.upper() == q]
        if "OI" in names and any(q.argval == "OI" or isinstance(q.argval, tuple) and "OI" in q.argval for q in dis.get_instructions(trade) if q.opname.startswith("LOAD")):
            lost.append("OI")
        if lost:
            raise NoSuchSeries("series that are not here: " + ", ".join(lost))
        o, c = X[:, :, 0], X[:, :, 3]
        weights, units = np.zeros((days, n)), np.zeros((days, n))
        market_equity, fund = np.ones((days, n)), np.full(days, CAPITAL)
        first, called = min(back - 1 + (int(np.argmax(full)) if again else 0), days - 2), 0
        held, want = np.zeros(n), np.zeros(n)
        cut = None
        for i in range(first, days):
            if i > first:           # the day's candle: what was held overnight, then the new units from its open
                gap = np.nan_to_num(units[i - 1] * (o[i] - c[i - 1]))
                day = np.nan_to_num(held * (c[i] - o[i]))
                units[i], weights[i] = held, want
                fund[i] = fund[i - 1] + gap.sum() + day.sum()
                market_equity[i] = market_equity[i - 1] + (gap + day) / CAPITAL
            if time.time() > self.stop_at:
                cut = i
                break
            if i == days - 1:
                break
            a = slice(i + 1 - back, i + 1) if i + 1 >= back else slice(0, i + 1)
            given = {"DATE": b.date[a].copy(), "exposure": weights[a].copy(), "equity": market_equity[a].copy(), "fundEquity": fund[a].copy() / CAPITAL, "settings": settings}
            given |= {k: X[a, :, j].copy() for j, k in enumerate(TABLES)} | {k: np.zeros((a.stop - a.start, n)) for k in ROLL}
            try:
                self.calling = True
                got = trade(**{q: given[q] for q in names if q in given})
                self.calling = False
            except OutOfTime:
                self.calling = False
                cut = i
                break
            called += 1
            p, settings = got if isinstance(got, tuple) and len(got) == 2 else (got, settings)
            p = np.nan_to_num(np.asarray(p, dtype=float).reshape(-1), posinf=0.0, neginf=0.0)
            if len(p) != n:
                raise ValueError(f"{len(p)} weights for {n} markets")
            p = p / np.abs(p).sum() if np.abs(p).sum() > 0 else p
            px = c[i]
            for k, (_, s) in enumerate(M):
                now = p[k] if s and np.isfinite(px[k]) and np.isfinite(o[i + 1, k]) else 0.0
                if abs(now - want[k]) > 0.1 * abs(want[k]) or now * want[k] < 0:        # [STEADY-WEIGHT]
                    want[k] = now
                    held[k] = now * CAPITAL / px[k] if now else 0.0
            held, want = held.copy(), want.copy()
        end = cut or days - 1
        return self.report(M, units[:end + 1], o, fund[:end + 1], first, end, called, settings, cut)

    def report(self, M, units, o, fund, first, end, called, settings, cut) -> dict:
        b, trades, left = self.bars, [], 0
        for k, (_, s) in enumerate(M):
            step = np.diff(np.concatenate([[0.0], units[:, k]]))
            at = np.flatnonzero(np.abs(step) > 1e-12)
            if not s or not len(at):
                continue
            when = opens(b.days[at], s)
            done, rest = fills.round_trips(s.lstrip("-"), [(int(t), float(step[i]), float(o[i, k]), 0.0) for t, i in zip(when, at)])
            left += abs(rest) > 1e-9
            if s.startswith("-"):       # units of the other currency at 1 / price: the same gain in the market itself
                for x in done:
                    x[2], x[3], x[4], x[7] = round(x[2] * x[3], 8), 1 / x[3], 1 / x[4], "short" if x[7] == "long" else "long"
            trades += done
        trades.sort(key=lambda x: (x[1], x[0]))
        for i, x in enumerate(trades):
            x[9] = i + 1
        r = {"status": "ok", "timeframe": "1d", "markets": [s.lstrip("-") for _, s in M if s], "trades": len(trades), "net": round(float(fund[-1] - CAPITAL), 4), "deposit": CAPITAL,
             "equity_dd": round(drawdown(fund[first:]), 4), "open_at_end": int(left), "begin": str(b.days[first]), "until": str(b.days[end]), "calls": called,
             "days_in": int((np.abs(units[first:]).sum(axis=1) > 0).sum()), "settings": {k: v for k, v in settings.items() if isinstance(v, (int, float, str)) and k != "markets"}}
        r |= {k: v for k, v in (("left_out", self.left_out), ("stood_in", self.stood_in)) if v}
        if cut:
            r["cut"] = True
        if self.trades:
            r["trade_list"] = trades
        if self.equity or self.trades:
            r["_equity"] = (pd.DatetimeIndex(b.days[first:end + 1]), fund[first:])
        self.last = (b.date[first:end + 1], fund[first:] / CAPITAL, units[first:])
        return r

    def answer(self, r) -> dict:
        """what runts() returns to the script"""
        date, fund, units = self.last
        ret = np.diff(fund, prepend=fund[0])
        sd = ret.std()
        stats = {"sharpe": float(ret.mean() / sd * 252 ** .5) if sd else 0.0, "volaYearly": float(sd * 252 ** .5), "returnYearly": float(ret.mean() * 252), "maxDD": drawdown(fund), "sortino": 0.0, "mar": 0.0,
                 "maxTimeOffPeak": 0}
        return {"tsName": r["class"], "fundDate": date.tolist(), "fundEquity": fund.tolist(), "returns": ret.tolist(), "marketEquity": [], "marketExposure": units.tolist(), "errorLog": [],
                "runtime": 0.0, "stats": stats, "settings": dict(r["settings"]), "evalDate": int(date[-1])}

    def load(self, marketList=None, dataToLoad=None, refresh=False, beginInSample=None, endInSample=None, dataDir=None, **_):
        """loadData(): the tables of these markets over all days"""
        M = self.markets(list(marketList or []), True)
        X = np.stack([self.bars.table(s) if s else np.tile([1.0, 1.0, 1.0, 1.0, 0.0], (len(self.bars.days), 1)) for _, s in M], axis=1)
        out = {k: X[:, :, j].copy() for j, k in enumerate(TABLES)} | {k: np.zeros(X.shape[:2]) for k in ROLL}
        return out | {"DATE": self.bars.date.copy()}


def toolbox(engine: Engine) -> types.ModuleType:
    """the module quantiacsToolbox"""
    m = types.ModuleType("quantiacsToolbox")
    m.__path__ = []
    m.__version__ = "2.2"

    def runts(tradingSystem=None, plotEquity=True, reloadData=False, state=None, sourceData=None, **_):
        return engine.run(tradingSystem)

    def stats(equityCurve):
        x = np.asarray(equityCurve, float).reshape(-1)
        r = x[1:] / x[:-1] - 1
        sd = r.std()
        return {"sharpe": float(r.mean() / sd * 252 ** .5) if sd else 0.0, "returnYearly": float(r.mean() * 252), "volaYearly": float(sd * 252 ** .5), "maxDD": drawdown(x / np.maximum.accumulate(x))}

    def fillnans(inArr):
        """each nan the value above it"""
        return pd.DataFrame(np.asarray(inArr, float)).ffill().to_numpy()

    def fillwith(field, lookup):
        """each nan of field the value of lookup in the row above"""
        out, other = np.array(field, float), np.asarray(lookup, float)
        for i in range(1, len(out)):
            gap = np.isnan(out[i])
            out[i, gap] = other[i - 1, gap]
        return out

    def ismember(a, b):
        where = {x: i for i, x in enumerate(b)}
        return [where.get(x) for x in a]
    m.runts, m.optimize, m.loadData, m.stats, m.fillnans, m.fillwith, m.ismember = runts, runts, engine.load, stats, fillnans, fillwith, ismember
    m.updateCheck = m.submit = m.plotts = lambda *a, **k: None
    inner = types.ModuleType("quantiacsToolbox.quantiacsToolbox")
    inner.__dict__.update({k: v for k, v in vars(m).items() if not k.startswith("__")})
    m.quantiacsToolbox = inner
    sys.modules[m.__name__], sys.modules[inner.__name__] = m, inner
    return m


def describe(e: BaseException, file: str) -> dict:
    frames = traceback.extract_tb(e.__traceback__)
    own = [f for f in frames if os.path.abspath(f.filename) == os.path.abspath(file)]
    at = frames[-1] if frames else None
    d = {"type": type(e).__name__, "msg": str(e)[:500], "inner": f"{Path(at.filename).name}:{at.lineno} {at.name}" if at else ""}
    if own:
        d["strategy_line"] = f"{own[-1].lineno}: {(own[-1].line or '').strip()[:200]}"
    d["where"] = "missing-module" if isinstance(e, ImportError) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else "strategy" if at and own and at.filename == own[-1].filename else "library"
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", required=True)
    ap.add_argument("--start", default="2018-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--time-limit", type=float, default=240.0)
    args = ap.parse_args()
    run_dir, t0 = os.path.abspath(args.run_dir), time.time()
    os.makedirs(run_dir, exist_ok=True)
    out = {"file": args.file, "status": "error", "engine": "shim"}
    engine = Engine(Bars(Path(os.path.abspath(args.bars)), args.start, args.end), args.trades, args.equity, args.time_limit)
    modules = repo_modules(os.path.abspath(args.modules) if args.modules else None, os.path.abspath(args.file))
    file, steps = use_readable(os.path.abspath(args.file), run_dir)      # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
        engine.old = "python2" in steps
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(file).read_text(encoding="utf-8", errors="replace")
    from quantrolean_shims import compat, lean
    lean.indicators()       # the .NET runtime before the sandbox: it blocks loading native libraries
    compat.install(text)
    add_libs(args.libs)
    toolbox(engine)
    preload(text, OWN_PACKAGES)
    for source in repo_sources(modules):
        preload(source, OWN_PACKAGES)
    import matplotlib.pyplot as plt
    plt.show = lambda *a, **k: None
    os.chdir(run_dir)
    oneprocess.install()
    sandbox.install(run_dir)
    finder = install_missing_finder(file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    real, sys.stdout, sys.stdin = sys.stdout, Captured(Path(run_dir) / "stdout.txt", 500_000), io.StringIO("")
    seed_draws()
    engine.stop_at = time.time() + args.time_limit
    spec = source_spec("__main__", file)
    mod = engine.main = importlib.util.module_from_spec(spec)
    if relative_levels(text):
        mod.__package__ = own_package(modules, relative_levels(text))
    argv, worker, error = sys.argv, sys.modules["__main__"], None
    sys.argv, sys.modules["__main__"] = [file], mod
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore")
        try:
            engine.execute(spec, mod)
        except (Exception, SystemExit, OutOfTime) as e:
            error = e
        if not engine.results and callable(getattr(mod, "myTradingSystem", None)) and not isinstance(error, NoSuchSeries):
            try:
                engine.run()
                error = None
            except (Exception, SystemExit, OutOfTime) as e:
                error = e
    sys.argv, sys.modules["__main__"] = argv, worker
    out["results"] = engine.results[:4]
    if engine.results:
        out["status"] = "ok"
        if error:
            out["main_error"] = describe(error, file)
    elif isinstance(error, NoSuchSeries):
        out["status"], out["refused"] = ("no_strategy" if "no myTradingSystem" in str(error) else "refused"), str(error)
    elif error:
        out["error"] = describe(error, file)
    else:
        out["status"] = "no_strategy"
    out["placeholder_modules"], out["sandbox"] = finder.used, sandbox.events()
    sys.stdout.flush()
    sys.stdout = real
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(run_dir, out["results"])
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

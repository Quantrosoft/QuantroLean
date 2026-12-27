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
"""Worker: run the Lean algorithms of ONE corpus file (C# .cs or Python .py) on QuantroLean and write a result JSON.

  python -I -B run_lean.py --file <algorithm.cs|.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                           [--tool <LeanCorpus.exe>] [--shim-root <src/Shims/Python>] [--lean-data <folder>]
                           [--period-start 2025-12-01]
                           [--period-end 2026-11-30] [--max-classes 2] [--run-timeout 480] [--trades] [--equity]
                           [--reparse] [--modules <folder>] [--deps <folder>] [--keep-sandbox]

Each algorithm class (leaf classes first) runs as one backtest of tools/LeanCorpus (`LeanCorpus run`) over the corpus
test period on the Lean data folder that tools/BotCorpus/lean_bars.py writes: the algorithm's own dates are replaced by
the period, and every equity / forex / crypto / CFD ticker it adds reads the bars of one corpus ticker of that type,
chosen from the words of the file (spy or qqq, eurusd or gbpusd, btcusd or ethusd, xauusd / spx500usd / nas100usd).

A corpus file is untrusted. C#: `LeanCorpus compile` rewrites the file's file access to the sandbox types of
tools/LeanCorpus/SandboxIO.cs (every path lands below out_<class>/sandbox_fs, which starts empty; --keep-sandbox keeps
the files, else the result has their count and size) and refuses a file that reaches the network, other processes,
native code or a URL before it runs. Python: the file is refused for a URL string, `Download` or a remote
custom data source (Lean's own downloader would fetch them); otherwise it runs inside Lean's Python behind
quantrolean_shims/sandbox.py (no network, no new processes, no native libraries, no file changes outside the run
folder), loaded by a wrapper module (`ql_algo.py`) that keeps only the chosen class as the module's algorithm.
--modules <folder>: <folder>/<stem of the file> holds the modules a Python file imports from its own repository; they
are found after the installed packages, and what they import is answered like the file's own imports. A repository
module (or package) that the refusal rules stop stays out of the run [DROP-REFUSED-MODULES] - the file's import of it
then meets the placeholder of a missing module, as without --modules - and the result lists it in modules_dropped
(the run uses a copy of the module folder without it, deleted after the run). A Python file that does not parse although
its algorithm is whole (dates with leading zeros, print statements, code inside a chat answer) runs from its readable
text [READABLE-SOURCE], and one that puts the resolution where the moving average type belongs or names a brokerage
Lean does not have runs as its author means it [AUTHOR-SLIPS] (both quantrolean_shims/readable.py; the result's
source_steps names what was done).
--deps <folder>: <folder>/<stem of the file> holds the .cs files of a C# file's own repository that declare types it
uses [CS-DEPS]; `LeanCorpus compile --deps` compiles them into the same assembly (one that clashes or does not compile
stays out, listed in compile.deps_dropped; the others pass the same sandbox and refusal rules).

Result: per class status (ok / error), trades (closed trades), orders, net (end minus start equity), the equity
drawdown from Lean's equity chart, Lean's statistics, the substituted tickers; an error names its stage (compile,
refused, initialize, runtime, timeout) and where it lies (strategy, missing-module, lean, sandbox, refused, data -
prices of a kind the corpus has not: futures, options, indexes, alternative data; listed in missing_data). A class is
ok when LeanCorpus exits 0 (the algorithm completed) with statistics and Lean sent no runtime error (an error in the function
that selects a universe ends the run with exit 0 [SELECTION-ERROR]). company_figures names the figures of companies the
algorithm asked for and the corpus lacks [SHARE-LIST]. --trades adds the closed trades (entry and exit time, quantity, entry and exit price, profit/loss, symbol,
direction, fees, orders), --equity
writes the daily equity of each class beside result.json (equity_<class>.csv, date_utc,equity: the last value of
Lean's Strategy Equity chart on each UTC day). --reparse re-evaluates an existing run folder from its logs and Lean
result files without running anything (after a change of this evaluation, or to add --trades / --equity)."""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SHIM_ROOT = REPO / "src" / "Shims" / "Python"
DEFAULT_TOOL = REPO / "tools" / "LeanCorpus" / "bin" / "Debug" / "LeanCorpus.exe"
IDLE = 0x00000040 if os.name == "nt" else 0
sys.path.insert(0, str(HERE))
import active_run  # noqa: E402  [ACTIVE-TIMEOUT] the timeouts count processor time, not time on the wall

WORDS = {
    "equity": (("usa/qqq", r"\b(qqq|nasdaq|ndx|aapl|msft|tsla|nvda|amzn|goog\w*|meta|nflx|amd)\b"),
               ("usa/spy", r"\b(spy|s&p|sp500|spx|ivv|voo)\b")),
    "forex": (("oanda/gbpusd", r"\b(gbp\w*|cable)\b"), ("oanda/eurusd", r"\b(eur\w*)\b")),
    "crypto": (("coinbase/ethusd", r"\b(eth\w*|ethereum)\b"), ("coinbase/btcusd", r"\b(btc\w*|bitcoin)\b")),
    "cfd": (("oanda/xauusd", r"\b(xau\w*|gold)\b"), ("oanda/nas100usd", r"\b(nas100\w*|nasdaq)\b"),
            ("oanda/spx500usd", r"\b(spx500\w*|s&p|sp500)\b")),
}
PY_REFUSED_NAMES = {"Download", "download", "SubscriptionTransportMedium", "RemoteFile", "remote_file"}
PY_REFUSED_MODULES = {"socket", "requests", "urllib", "urllib2", "urllib3", "http", "httpx", "aiohttp", "subprocess",
                      "ctypes", "webbrowser", "ftplib", "smtplib", "paramiko", "winreg", "multiprocessing"}


def corpus_map(text: str) -> dict:
    low = text.lower()
    out = {}
    for typ, options in WORDS.items():
        hits = [(len(re.findall(rx, low)), -i, target) for i, (target, rx) in enumerate(options)]
        best = max(hits)
        out[typ] = best[2] if best[0] > 0 else options[-1][0] if typ != "cfd" else "oanda/xauusd"
    return out


def class_bases(tree: ast.Module) -> dict:
    """class name -> the names of its bases, for every class of one Python text"""
    return {node.name: [b.attr if isinstance(b, ast.Attribute) else getattr(b, "id", "") for b in node.bases]
            for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}


def python_classes(tree: ast.Module, modules: Path | None = None, readable=None) -> list:
    """QCAlgorithm subclasses defined in the file, leaves first (bases by name, also through the file's own classes and
    [REPO-BASE] through the classes of the file's repository modules: `from base_algorithm import BaseAlgorithm`)"""
    bases = class_bases(tree)
    algo_roots = {"QCAlgorithm", "QCAlgorithmFramework", "QCAlgorithmFrameworkBridge"}
    known = algo_roots | set(bases)
    if modules is not None and any(b and b not in known for names in bases.values() for b in names):
        theirs = {}
        for p in sorted(modules.rglob("*.py")):
            try:
                mod = p.read_text(encoding="utf-8-sig", errors="replace")
                for name, names in class_bases(ast.parse(readable(mod)[0] or mod if readable else mod)).items():
                    theirs.setdefault(name, []).extend(names)
            except (SyntaxError, ValueError, RecursionError):
                continue
        own = set(bases)
        bases = {**theirs, **bases}
    else:
        own = set(bases)

    def is_algo(name, seen=()):
        if name in seen:
            return False
        return any(b in algo_roots or (b in bases and is_algo(b, seen + (name,))) for b in bases.get(name, ()))

    algos = [n for n in bases if n in own and is_algo(n)]
    derived = {b for n in algos for b in bases[n]}
    return sorted(algos, key=lambda n: n in derived)  # leaves (no algorithm derives from them) first


def python_refused(tree: ast.Module) -> list:
    found = []
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "://" in node.value \
                and id(node) not in docstrings:
            found.append(f"{line}: URL literal")
        elif isinstance(node, ast.Attribute) and node.attr in PY_REFUSED_NAMES:
            found.append(f"{line}: {node.attr}")
        elif isinstance(node, ast.Name) and node.id in PY_REFUSED_NAMES:
            found.append(f"{line}: {node.id}")
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for m in mods:
                if m.split(".")[0] in PY_REFUSED_MODULES:
                    found.append(f"{line}: import {m}")
    return sorted(set(found))[:40]


WRAPPER = '''# generated by run_lean.py: loads one corpus file behind the sandbox and keeps one algorithm class
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, {tool_dir!r})
# Lean's own Python framework models (Alphas, Portfolio, Selection ...) lie in folders beside AlgorithmImports.py; some
# Portfolio models import a sibling without its folder ("from EqualWeightingPortfolioConstructionModel import ...")
sys.path.append({tool_dir!r} + "/Portfolio")
sys.path.append({shim_root!r})
from AlgorithmImports import *
from quantrolean_shims import lean_compat as _ql_lean_compat
_ql_lean_compat.install()
from quantrolean_shims import sandbox as _ql_sandbox
from quantrolean_shims.runner_common import install_missing_finder as _ql_missing, preload as _ql_preload
from quantrolean_shims.runner_common import add_repo_modules as _ql_add_modules, repo_sources as _ql_sources
_QL_FILE = {file!r}
_QL_MODULES = {modules!r} or None
with open(_QL_FILE, encoding="utf-8-sig", errors="replace") as _ql_f:
    _QL_SRC = _ql_f.read()
_ql_preload(_QL_SRC, ())
for _ql_s in _ql_sources(_QL_MODULES):
    _ql_preload(_ql_s, ())
_ql_sandbox.install({run_dir!r})
_QL_MISSING = _ql_missing(_QL_FILE)
if {python2!r}:
    from quantrolean_shims.readable import python2_names as _ql_python2
    _ql_python2()
_ql_add_modules(_QL_MODULES, _QL_MISSING)
exec(compile(_QL_SRC, _QL_FILE, "exec"), globals())
# [ORDER-TAG-POSITION] the chosen class, or its subclass that takes order tags passed by position; Lean's loader takes
# the one class left in this module (the file's own name keeps pointing at the file's class)
_ql_algorithm_class = _ql_lean_compat.with_order_tags(globals().get({cls!r}))
for _ql_name, _ql_value in list(globals().items()):
    if isinstance(_ql_value, type) and _ql_value is not _ql_algorithm_class and \\
            getattr(_ql_value, "__module__", "") == __name__:
        _ql_value.__module__ = "ql_corpus_other"
'''


def load_readable(shim_root: str):
    """quantrolean_shims/readable.py by its path: this worker runs without the shims on its search path"""
    spec = importlib.util.spec_from_file_location("ql_readable", Path(shim_root) / "quantrolean_shims" / "readable.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def lean_error(log: str, text: str = "") -> dict | None:
    """the first runtime / initialization error Lean logged, with where it lies: a type-like name the file uses but
    never defines, or an attribute a Lean object lacks, is Lean API that QuantroLean does not have ("lean"); an
    undefined variable or constant name is the file's own ("strategy")"""
    pats = (r"Runtime Error: (.*)", r"Failed to initialize algorithm: (.*)", r"During the algorithm initialization, "
            r"the following exception has occurred: (.*)", r"ERROR:: Loader\.\w+\(\): (.*)",
            r"ERROR:: (AlgorithmPythonWrapper.*)")
    for pat in pats:
        m = re.search(pat, log)
        if m:
            start = m.start()
            msg = log[start:start + 1500]
            where = "lean"
            if "MissingModuleError" in msg or "is not installed or not part of" in msg or "is not available" in msg:
                where = "missing-module"
                # Lean's own Python framework modules (Lean ships them as .py files next to its launcher)
                if re.search(r"\b(Alphas|Execution|Portfolio|Risk|Selection)(\.\w+)*: module ", msg) or \
                        re.search(r"No module named '(Alphas|Execution|Portfolio|Risk|Selection)", msg):
                    where = "lean"
            elif "ql_algo.py" in msg or re.search(r"\b[0-9a-f]{64}\.(py|cs)\b", msg) or "in Initialize" in msg \
                    or "QuantConnect.Algorithm.CSharp" in msg or " at line " in msg:
                where = "strategy"
            undefined = re.search(r"name '(\w+)' is not defined", msg)
            # a type-like name (CBOE, Fred, TiingoNews, EquityFeeModel) is Lean API or a Lean data type QuantroLean
            # does not ship; a variable or constant name (algorithm_name, rsi, STARTDATE_YEAR) is the file's own bug
            if undefined and undefined.group(1)[0].isupper() and "_" not in undefined.group(1) and \
                    not re.search(rf"\b(class|def)\s+{undefined.group(1)}\b|\b{undefined.group(1)}\s*=[^=]|"
                                  rf"import[^\n]*\b{undefined.group(1)}\b", text):
                where = "lean"
            elif undefined:
                where = "strategy"
            if re.search(r"'(QCAlgorithm|\w*Wrapper|Security|SecurityPortfolioManager|SecurityHolding|Slice|"
                         r"TradeBar|QuoteBar|Symbol)' object has no attribute", msg):
                where = "lean"
            if "SandboxViolation" in msg or "sandbox:" in msg:
                where = "sandbox"
            return {"msg": m.group(1)[:500], "where": where, "text": msg}
    return None


PROVIDED = {"equity", "forex", "crypto", "cfd"}


def missing_types(out_dir: Path) -> list:
    """the data kinds (security type, or alternative data) Lean asked for and the corpus folder does not provide,
    from Lean's failed-data-requests file"""
    kinds = set()
    for f in out_dir.glob("failed-data-requests-*.txt"):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            path = line.strip().replace("\\", "/").lower()
            # a note line is no path; without the interest-rate table Lean takes its default rate (1 %) for every day
            if not path or " " in path or path.startswith("alternative/interest-rate/"):
                continue
            first = path.split("/", 1)[0]
            if first and first not in PROVIDED:
                kinds.add(first)
    return sorted(kinds)


def equity_dd(result: dict) -> tuple:
    """(max equity drawdown, points) from Lean's Strategy Equity chart (candles [t, o, h, l, c] or points [t, v])"""
    series = ((result.get("charts") or {}).get("Strategy Equity") or {}).get("series") or {}
    values = (series.get("Equity") or {}).get("values") or []
    peak, worst = None, 0.0
    for v in values:
        if isinstance(v, dict):
            hi = lo = float(v.get("y", 0))
        elif len(v) >= 5:
            hi, lo = float(v[2]), float(v[3])
        else:
            hi = lo = float(v[1])
        peak = hi if peak is None else max(peak, hi)
        worst = max(worst, peak - lo)
    return round(worst, 2), len(values)


def daily_equity(result: dict) -> list:
    """[UTC date, last equity of that day] from Lean's Strategy Equity chart (candles [t, o, h, l, c], points
    [t, v] or {x, y}; t in Unix seconds)"""
    series = ((result.get("charts") or {}).get("Strategy Equity") or {}).get("series") or {}
    days = {}
    for v in (series.get("Equity") or {}).get("values") or []:
        if isinstance(v, dict):
            t, y = v.get("x"), v.get("y")
        elif len(v) >= 5:
            t, y = v[0], v[4]
        else:
            t, y = v[0], v[1]
        if t is None or y is None:
            continue
        day = time.strftime("%Y-%m-%d", time.gmtime(float(t)))
        days[day] = round(float(y), 4)
    return sorted(days.items())


def stat(stats: dict, key: str) -> float | None:
    v = str(stats.get(key, "")).replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        return float(v)
    except ValueError:
        return None


def trade_row(t: dict) -> list:
    """one closed trade of Lean's result: entry time, exit time, quantity (absolute), entry price, exit price,
    profit/loss, then symbol, direction, fees and the number of orders of the trade"""
    syms = t.get("symbols") or []
    first = syms[0] if syms else t.get("symbol")
    sym = first.get("value") if isinstance(first, dict) else first
    d = t.get("direction")
    direction = {0: "long", 1: "short", 2: "flat"}.get(d, str(d).lower() if d is not None else None)
    return [t.get("entryTime"), t.get("exitTime"), t.get("quantity"), t.get("entryPrice"), t.get("exitPrice"),
            t.get("profitLoss"), sym, direction, t.get("totalFees"), len(t.get("orderIds") or [])]


def run_class(cls: str, lang: str, location: str, args, maps: dict, text: str) -> dict:
    rd = Path(args.run_dir)
    out_dir = rd / f"out_{cls}"
    out_dir.mkdir(exist_ok=True)
    corpus = {
        "algorithm-type-name": cls, "algorithm-id": cls, "algorithm-language": lang, "algorithm-location": location,
        "data-folder": str(Path(args.lean_data)) + os.sep, "results-destination-folder": str(out_dir),
        "object-store-root": str(rd / "storage"), "log-handler": "QuantConnect.Logging.ConsoleLogHandler",
        "corpus-period-start": args.period_start, "corpus-period-end": args.period_end,
        # [LAUNCHER-SETTINGS] what an algorithm of a Lean fork reads from its launcher file: the period of this run and one share
        "start-date": args.period_start.replace("-", ""), "end-date": args.period_end.replace("-", ""), "symbols": "SPY",
        "corpus-redirect-log": str(out_dir / "redirects.txt"), "show-missing-data-logs": False,
        "corpus-fundamental-log": str(out_dir / "company_figures.txt"),
        "debugging": False, "close-automatically": True,
    }
    for typ, target in maps.items():
        corpus[f"corpus-map-{typ}"] = target
    (rd / f"corpus_{cls}.json").write_text(json.dumps(corpus, indent=1), encoding="utf-8")
    tool = Path(args.tool)
    cmd = [str(tool), "run", "--config", str(tool.parent / "config.json"), "--corpus", str(rd / f"corpus_{cls}.json")]
    env = dict(os.environ)
    env["PYTHONNET_PYDLL"] = str(Path(sys.base_prefix) / f"python{sys.version_info[0]}{sys.version_info[1]}.dll")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    sandbox = sandbox_env(env, out_dir)
    t0 = time.time()
    res = {"class": cls, "status": "error"}
    log_path = out_dir / "lean.log"
    try:
        with open(log_path, "w", encoding="utf-8", errors="replace") as log:
            p = active_run.run(cmd, cwd=str(rd), env=env, stdout=log, stderr=subprocess.STDOUT,
                               timeout=args.run_timeout, creationflags=IDLE)
        res["exit"] = p.returncode
    except subprocess.TimeoutExpired:
        res["stage"] = "timeout"
    res["seconds"] = round(time.time() - t0, 1)
    sandbox_done(res, sandbox, getattr(args, "keep_sandbox", False))
    return slim(evaluate(res, cls, out_dir, args, text), cls, out_dir, args)


def slim(res: dict, cls: str, out_dir: Path, args) -> dict:
    """[SLIM] with --slim: the raw files of an evaluated run go - Lean's result (<cls>.json), its order events and
    <cls>-log.txt, a second copy of lean.log; a lean.log over 512 KB leaves its first and last 256 KB in
    lean_log_ends.txt. A corpus run of 1614 files wrote 16 GB of them, 0.3 GB of it are figures, trades and equity."""
    if not getattr(args, "slim", False):
        return res
    for name in (f"{cls}.json", f"{cls}-order-events.json", f"{cls}-log.txt"):
        (out_dir / name).unlink(missing_ok=True)
    log, keep = out_dir / "lean.log", 256 * 1024
    size = log.stat().st_size if log.exists() else 0
    if size > 2 * keep:
        with open(log, "rb") as f:
            head = f.read(keep)
            f.seek(size - keep)
            tail = f.read()
        (out_dir / "lean_log_ends.txt").write_bytes(
            f"lean.log had {size} bytes; its first and last {keep} bytes follow\n".encode() + head + b"\n\n[...]\n\n" + tail)
        log.unlink()
    res["slim"] = True
    return res


def sandbox_env(env: dict, out_dir: Path) -> Path:
    """[SANDBOX-IO] a C# corpus file's file access (rewritten by the corpus compiler to tools/LeanCorpus/SandboxIO.cs)
    lands below out_<class>/sandbox_fs, which starts empty: the folder, set in env as QL_SANDBOX_DIR"""
    sandbox = out_dir / "sandbox_fs"
    env["QL_SANDBOX_DIR"] = str(sandbox)
    return sandbox


def sandbox_done(res: dict, sandbox: Path, keep: bool) -> None:
    """count and size of the files the run wrote into its sandbox; the folder goes unless keep"""
    if not sandbox.is_dir():
        return
    written = [f for f in sandbox.rglob("*") if f.is_file()]
    res["sandbox_files"] = len(written)
    res["sandbox_bytes"] = sum(f.stat().st_size for f in written)
    if not keep:
        shutil.rmtree(sandbox, ignore_errors=True)


def corpus_names(folder: str, tickers: set) -> dict:
    """ticker -> the corpus symbol whose bars the data folder holds under it (lean_bars.py's corpus_manifest.json)"""
    p = Path(folder) / "corpus_manifest.json"
    listed = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    return {m["ticker"]: m["from"] for m in listed if m["ticker"] in tickers}


def evaluate(res: dict, cls: str, out_dir: Path, args, text: str) -> dict:
    """the result of one class from its run folder (Lean's log and result JSON); res holds class, exit, seconds
    and stage = timeout when the run was stopped"""
    log_path = out_dir / "lean.log"
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    redirects = out_dir / "redirects.txt"
    res["substituted"] = redirects.read_text(encoding="utf-8").splitlines() if redirects.exists() else []
    figures = out_dir / "company_figures.txt"     # [SHARE-LIST] company figures the algorithm asked for and the corpus lacks
    if figures.exists():
        res["company_figures"] = figures.read_text(encoding="utf-8").splitlines()
    result_file = out_dir / f"{cls}.json"
    result = {}
    if result_file.exists():
        try:
            result = json.loads(result_file.read_text(encoding="utf-8"))
        except ValueError:
            result = {}
    stats = result.get("statistics") or {}
    if stats:
        start, end = stat(stats, "Start Equity"), stat(stats, "End Equity")
        closed = ((result.get("totalPerformance") or {}).get("closedTrades")) or []
        dd, points = equity_dd(result)
        res.update({"trades": len(closed), "orders": int(stat(stats, "Total Orders") or 0),
                    "start_value": start, "net": round(end - start, 2) if start is not None and end is not None else None,
                    "equity_dd": dd, "equity_points": points,
                    "equity_dd_pct_start": round(dd / start * 100, 2) if start else None,
                    "stats": {k: stats.get(k) for k in ("Net Profit", "Drawdown", "Sharpe Ratio", "Sortino Ratio",
                                                         "Win Rate", "Compounding Annual Return")}})
        if args.trades:
            res["trade_list"] = [trade_row(t) for t in closed]
            res["corpus"] = corpus_names(args.lean_data, {str(t[6]).lower() for t in res["trade_list"]}
                                         | {x.split()[-1] for x in res["substituted"]})
        if getattr(args, "equity", False):
            name = f"equity_{cls}.csv"
            with open(out_dir.parent / name, "w", encoding="utf-8", newline="") as f:
                f.write("date_utc,equity\n")
                f.writelines(f"{day},{v}\n" for day, v in daily_equity(result))
            res["equity_file"] = name
    err = lean_error(log, text)
    if res.get("stage") == "timeout":
        res["error"] = {"type": "Timeout", "msg": f"over {args.run_timeout} s", "where": "lean"}
    # LeanCorpus exits 0 only when the algorithm completed; [SELECTION-ERROR] an error in a universe's selection function ends the
    # data instead, and Lean closes the run as completed after it
    elif res.get("exit") == 0 and stats and "Engine.Run(): Sending runtime error to user" not in log:
        res["status"] = "ok"
    elif err:
        res["stage"] = "initialize" if "initializ" in err["text"].lower()[:300] else "runtime"
        res["error"] = {"type": "LeanError", "msg": err["msg"], "where": err["where"], "tb": err["text"][-2500:]}
        missing = missing_types(out_dir)
        if missing:
            res["missing_data"] = missing
            if err["where"] == "lean":
                res["error"]["where"] = "data"  # the algorithm needs prices of a kind the corpus bars do not have
    else:
        res["stage"] = "lean"
        res["error"] = {"type": "LeanExit", "msg": f"exit {res.get('exit')}, no statistics", "where": "lean",
                        "tb": log[-2500:]}
    if res.get("status") == "ok" and err is None and "SandboxViolation" in log:
        res["sandbox"] = True
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--tool", default=str(DEFAULT_TOOL))
    ap.add_argument("--shim-root", default=str(SHIM_ROOT))
    ap.add_argument("--lean-data", default=str(Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus"
                                               / "lean_data"))
    ap.add_argument("--period-start", default="2025-12-01")
    ap.add_argument("--period-end", default="2026-11-30")
    ap.add_argument("--max-classes", type=int, default=2)
    ap.add_argument("--run-timeout", type=int, default=480)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--keep-sandbox", action="store_true",
                    help="C#: keep the files a class wrote (out_<class>/sandbox_fs); by default only their count and size")
    ap.add_argument("--modules", default=None)  # folder of repository module folders, one per corpus file stem
    ap.add_argument("--deps", default=None)  # C#: folder of repository .cs folders, one per corpus file stem [CS-DEPS]
    ap.add_argument("--slim", action="store_true",
                    help="after the evaluation keep only the figures of a run: Lean's result files and its second log go, "
                         "a long lean.log keeps its two ends [SLIM]")
    ap.add_argument("--reparse", action="store_true",
                    help="re-evaluate an existing run folder (logs and Lean result files) without running anything")
    args = ap.parse_args()
    rd = Path(args.run_dir).resolve()
    rd.mkdir(parents=True, exist_ok=True)
    args.run_dir = str(rd)
    file = Path(args.file).resolve()
    source, fixes = file, []
    if file.suffix.lower() != ".cs":
        reader = load_readable(args.shim_root)
        path, fixes = reader.use_readable(str(file), str(rd), reader.lean_slips)   # [READABLE-SOURCE] [AUTHOR-SLIPS]
        source = Path(path)
    text = source.read_text(encoding="utf-8-sig", errors="replace")
    maps = corpus_map(text)
    if args.reparse:
        reparse(rd, args, text)
        return
    out = {"file": str(file), "status": "error", "maps": maps, "period": [args.period_start, args.period_end]}
    modules = Path(args.modules) / file.stem if args.modules and file.suffix.lower() != ".cs" else None
    modules = modules if modules is not None and modules.is_dir() else None
    out["repo_modules"] = modules is not None
    if fixes:
        out["source_steps"] = fixes
    t0 = time.time()
    if file.suffix.lower() == ".cs":
        lang = "CSharp"
        dll = rd / "algorithm.dll"
        report = rd / "compile.json"
        deps = Path(args.deps) / file.stem if args.deps else None
        deps = deps if deps is not None and deps.is_dir() else None
        out["repo_deps"] = deps is not None
        try:
            active_run.run([args.tool, "compile", "--file", str(file), "--out", str(dll), "--report", str(report)]
                           + (["--deps", str(deps)] if deps else []),
                           cwd=str(rd), capture_output=True, timeout=300, creationflags=IDLE)
            comp = json.loads(report.read_text(encoding="utf-8"))
        except (subprocess.TimeoutExpired, OSError, ValueError) as e:
            comp = {"compiled": False, "errors": [{"id": "tool", "line": 0, "message": str(e)}], "refused": [],
                    "algorithms": []}
        out["compile"] = {k: comp.get(k) for k in ("compiled", "error_count", "errors", "refused", "adapted", "deps",
                                                   "deps_dropped")}
        classes = [a["name"] for a in sorted(comp.get("algorithms") or [], key=lambda a: not a.get("leaf"))]
        if comp.get("refused"):
            out.update(status="refused", stage="refused", error={"msg": "; ".join(comp["refused"][:5]), "where": "refused"})
        elif not comp.get("compiled"):
            errs = comp.get("errors") or []
            ids = {e.get("id") for e in errs}
            missing = ids & {"CS0246", "CS0234", "CS0103", "CS0117", "CS1061", "CS0012"}
            syntax = any(str(i).startswith("CS1") and len(str(i)) == 6 for i in ids)
            where = "strategy" if syntax else "missing-module" if missing else "strategy"
            first = errs[0] if errs else {"message": "no compile report"}
            out.update(stage="compile", error={"msg": f"{first.get('id', '')} line {first.get('line', 0)}: "
                                                      f"{first.get('message', '')}"[:500], "where": where})
        location = str(dll)
    else:
        lang = "Python"
        try:
            tree = ast.parse(text, filename=str(file))
        except SyntaxError as e:
            tree = None
            out.update(stage="import", error={"msg": f"SyntaxError line {e.lineno}: {e.msg}", "where": "strategy"})
        classes = python_classes(tree, modules, load_readable(args.shim_root).readable) if tree is not None else []
        refused = python_refused(tree) if tree is not None else []
        if modules is not None and not refused:
            # [DROP-REFUSED-MODULES] the file's repository modules run in the same Lean: one the refusal rules stop
            # stays out (its whole top-level module or package), as a repository .cs file that does not compile does
            # for NinjaCorpus
            dropped = {}
            readable = load_readable(args.shim_root).readable
            for p in sorted(modules.rglob("*.py")):
                try:
                    mod = p.read_text(encoding="utf-8-sig", errors="replace")
                    sub = python_refused(ast.parse(readable(mod)[0] or mod))    # as its import reads it
                except (SyntaxError, ValueError, RecursionError):
                    continue
                if sub:
                    dropped.setdefault(p.relative_to(modules).parts[0], f"{p.relative_to(modules).as_posix()} {sub[0]}")
            if dropped:
                kept = rd / "repo_modules"
                shutil.rmtree(kept, ignore_errors=True)
                kept.mkdir(parents=True)
                for child in modules.iterdir():
                    if child.name in dropped:
                        continue
                    if child.is_dir():
                        shutil.copytree(child, kept / child.name)
                    else:
                        shutil.copy2(child, kept / child.name)
                modules = kept
                out["modules_dropped"] = sorted(dropped.values())
        if refused:
            out.update(status="refused", stage="refused", error={"msg": "; ".join(refused[:5]), "where": "refused"})
        location = str(rd / "ql_algo.py")
    out["classes_found"] = classes
    if out.get("stage") is None:
        if not classes:
            out["status"] = "no_strategy"
        else:
            results = []
            for cls in classes[:args.max_classes]:
                if lang == "Python":
                    (rd / "ql_algo.py").write_text(WRAPPER.format(tool_dir=str(Path(args.tool).parent),
                                                                  shim_root=args.shim_root, file=str(source),
                                                                  python2="python2" in fixes,
                                                                  modules=str(modules) if modules else "",
                                                                  run_dir=str(rd), cls=cls), encoding="utf-8")
                results.append(run_class(cls, lang, location, args, maps, text))
            out["results"] = results
            out["status"] = "ok" if any(r["status"] == "ok" for r in results) else "error"
    shutil.rmtree(rd / "repo_modules", ignore_errors=True)   # [DROP-REFUSED-MODULES] the run's copy
    out["seconds"] = round(time.time() - t0, 1)
    (rd / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


def reparse(rd: Path, args, text: str) -> None:
    path = rd / "result.json"
    if not path.exists():
        return
    out = json.loads(path.read_text(encoding="utf-8"))
    results = []
    for old in out.get("results") or []:
        cls = old.get("class")
        out_dir = rd / f"out_{cls}"
        if not cls or not out_dir.is_dir() or old.get("slim"):   # [SLIM] its files are gone, its figures stay
            results.append(old)
            continue
        res = {"class": cls, "status": "error", "exit": old.get("exit"), "seconds": old.get("seconds")}
        if old.get("stage") == "timeout" or (old.get("error") or {}).get("type") == "Timeout":
            res["stage"] = "timeout"
        results.append(evaluate(res, cls, out_dir, args, text))
    if results:
        out["results"] = results
        out["status"] = "ok" if any(r["status"] == "ok" for r in results) else "error"
    out["reparsed"] = True
    path.write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

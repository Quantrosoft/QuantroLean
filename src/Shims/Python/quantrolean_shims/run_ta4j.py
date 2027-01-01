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
"""Worker of the ta4j shim: runs the strategies one Java source makes with the ta4j library.

  python -B run_ta4j.py --file X.java --run-dir out --libs <folder> [--bars <folder>] [--data <folder>] [--markets NAS100,XAUUSD]
      [--timeframes 15m,1h,4h,1d] [--sets <maker>] [--trades] [--equity] [--time-limit 240] [--max-classes 12]

ta4j is a library, not a platform: a program makes a Strategy (an entry rule and an exit rule) from a series of bars, and the rest of it
gets the bars and shows what came out. This worker looks for what makes strategies in the file - methods that return one, classes that
are one - and does the rest itself. java/host has the market, the bars and the orders, java/ta4j the run, javarun.py compiles.

- [LIBRARY-VERSION] --libs is a folder with the library's own sources (MIT licence), one subfolder for each version, named after it.
  A program is compiled with the versions its source looks like first and then with the others; the first that takes it runs it. A
  repository that holds a library of its own (a fork with classes added) is compiled with that one: `own`.
- [MAKERS] every method of the file that returns a Strategy is one strategy, and every class that extends one. It is called with the
  series; a number or text it asks for is what the program's own repository calls it with (a call with literals, constants, or variables
  whose first value stands in the method, also that of a loop over a list); a text named after a market is the run's market, one named
  after a name the class's; a switch `isBackTest` is on. An object of the repository is what its method without arguments gives (its
  defaults) or a new one; a service of the program's surroundings hands out the run's series. What else it asks for is named and the
  strategy does not run.
- [ONE-ORDER] Of several methods of one name the name alone is the one that takes the series and asks for least; `Name.build/3` is another
  one that asks for three things, `Name.build/3-2` a second of that kind. The order is the same in every run.
- [GIVEN] a field a framework fills (@Autowired, @Inject, @Resource) gets one object of its class, made and told to begin (its methods
  `init...`); a repository of Spring Data keeps in memory what is saved to it.
- [CASTS] an argument declared as an interface, cast to a class by the method, is made of that class.
- [NUMBERS] a program that names DoubleNum alone gets a series of those, as does one that fails for mixing the two kinds.
- [CAUGHT] a strategy made inside a method that keeps it to itself (a `main` that prints a backtest, a service that returns the profit)
  is caught when it is made: the method is called like a maker, else one of the file that calls it. A maker `Quickstart.main#2` is
  the second one made there.
- [THEIR-SERIES] what loads or builds a series (a method that returns one and is given none) gives the run's.
- [GROWING-SERIES] the series grows as the market does: the strategy is made after --history bars and asked at the end of every bar; it
  never sees a bar that has not ended. What it asks for is a market order, filled at the open of the next minute; the library's
  own backtest takes the same or the next bar's prices, by its version.
- [WITHOUT-ITS-SURROUNDINGS] what does not compile because it leans on a library nobody has here is taken out, statement by statement
  (javaplain.repair), a method up to the statement where it needs it; `left_out` of the result names it, first what is in the program's
  own file.
- A strategy of the library knows no direction: it buys, unless its method or class is named after selling short.
- One position of one unit. Bid, ask and last are one price; costs are not part of the result (fee 0).

--data is a folder with bots/<sha256>.json {"path": path in the repository, "root": folder of the repository's Java files}.
Every trade_list row is scaled so that the middle fill is worth the deposit: entry, exit, units, entry price, exit price, gross, market,
side, fee, number."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SHIM_ROOT.parent))
from quantrolean_shims import javaplain, javarun, run_motivewave  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder, tf_seconds  # noqa: E402
from quantrolean_shims.runner_common import flush_equity  # noqa: E402

JDK = tuple(f"javax.{x}." for x in ("accessibility", "crypto", "imageio", "lang", "management", "naming", "net", "print", "script", "security", "sound", "sql", "swing", "tools", "xml"))
LIBRARY = ("org.ta4j.core", "ta4jexamples")
FORMER = ("eu.verdelhan.ta4j", "org.ta4j.core"), ("BigDecimalNum", "PrecisionNum")      # the package up to version 0.9; a class before 0.12 came out
SHORT = re.compile(r"(?i)short(?!er|term|_?(?:term|sma|ema|ma|period|bar|time|window))|sell|bear")
NUMBERS = re.compile(r"num\.(Double|Decimal|Precision)Num cannot be cast to class org\.ta4j\.core\.num\.(Double|Decimal|Precision)Num")
CALL = r"\s*\(((?:[^()\"]|\"(?:\\.|[^\"\\])*\"|\([^()]*\))*)\)"


def today(text: str) -> str:
    """the source with the names the library's versions here have"""
    for a, b in FORMER:
        text = text.replace(a, b)
    return text


def number(version: str) -> tuple:
    return tuple(int(x) for x in version.split("."))


def family(version: str) -> str:
    v = number(version)
    return "tick" if v < (0, 11) else "candle" if v < (0, 12) else "time" if v < (0, 13) else "bar" if v < (0, 18) else "build"


def own_library(root) -> tuple:
    """(the folder over the packages of a library the repository holds itself, the family it belongs to), or None"""
    for p in sorted(root.rglob("BaseStrategy.java")) if root else []:
        if p.parent.as_posix().endswith("/org/ta4j/core") and "/test/" not in p.as_posix():
            core = p.parent
            if (core / "BarSeries.java").exists():
                kind = "build" if re.search(r"\bbarBuilder\s*\(", (core / "BarSeries.java").read_text(encoding="utf-8", errors="replace")) else "bar"
            else:
                kind = "tick" if (core / "BaseTick.java").exists() else "candle" if (core / "Decimal.java").exists() else "time"
            return core.parents[2], kind
    return None


def order(code: str, versions: list) -> list:
    """the versions by how well the names in a program fit them, the likeliest first"""
    def fits(v: str) -> tuple:
        n, k = number(v), family(v)
        wants = "tick" if re.search(r"\bTick\b|\bBaseTick\b", code) else "candle" if re.search(r"ta4j\.core\.Decimal\b|\bDecimal\.valueOf", code) else "time" if re.search(r"\bTimeSeries\b", code) else ""
        if not wants and re.search(r"[nN]umFactory\b|\bbarBuilder\(", code):
            wants = "build"
        far = wants != k if wants else k not in ("bar", "build")
        old = "core.trading.rules" in code
        return far, old != (n < (0, 14)), k == "build" and wants != "build", tuple(-x for x in n)
    return sorted(versions, key=fits)


def absent(texts: list, libs: Path, version: str) -> int:
    """how many of the library's classes the texts import this version does not have"""
    wanted = {m[1] for t in texts for m in re.finditer(r"^\s*import\s+(?:static\s+)?((?:org\.ta4j|ta4jexamples)\.[\w.]*?[A-Z]\w*)", t, re.M)}
    return sum(not (libs / version / ("examples" if w.startswith("ta4jexamples") else "") / (w.replace(".", "/") + ".java")).exists() for w in wanted)


def mended(build, folders: list, said=None) -> tuple:
    """[WITHOUT-ITS-SURROUNDINGS] builds, takes out what does not compile and builds again until it does or nothing changes; (what the
    compiler still says, [(file, what went)]). Only files in `folders` are changed; `said`: what the compiler said already"""
    went = []
    said = build() if said is None else said
    for _ in range(40):
        changed = False
        for f, bad in javaplain.faults(said).items():
            p = Path(f)
            if any(d in p.parents for d in folders):
                old = p.read_text(encoding="utf-8")
                new, told = javaplain.repair(old, bad)
                if new != old:
                    p.write_text(new, encoding="utf-8")
                    changed = True
                    went.append((p, told))
        if not changed:
            break
        said = build()
    return said, went


def library(libs: Path, version: str, own=None) -> Path:
    """the compiled classes of the host, the layer and one version of the library, made once for each state of their sources. What in the
    library leans on another library is taken out like in a program (reports as JSON, a Kalman filter)"""
    folder, kind = own if version == "own" else (libs / version, family(version))
    ours = sorted(f for part in ("host", "libraries", "ta4j/common", f"ta4j/{kind}") for f in (javarun.JAVA / part).rglob("*.java"))
    theirs = sorted(p for p in (folder / "org" / "ta4j" / "core").rglob("*.java") if p.stem not in ("module-info", "package-info"))
    state = hashlib.sha256(b"".join(p.name.encode() + p.read_bytes() for p in ours + theirs)).hexdigest()[:16]
    out = default_folder().parent / "java_classes" / f"ta4j_{version}_{state}"
    if out.exists():
        return out
    part, copies = out.with_name(f"{out.name}.{os.getpid()}"), out.with_name(f"{out.name}.{os.getpid()}.src")
    shutil.copytree(folder / "org" / "ta4j" / "core", copies / "org" / "ta4j" / "core", ignore=shutil.ignore_patterns("package-info.java", "module-info.java"))
    base = copies / "org" / "ta4j" / "core" / "BaseStrategy.java"
    base.write_text(re.sub(r"(this\.exitRule = [^;]+;\s*this\.unstable\w+ = [^;]+;)", r"\1 qljava.ta4j.Caught.add(this);", base.read_text(encoding="utf-8")), encoding="utf-8")      # [CAUGHT]
    said, went = mended(lambda: javarun.javac(ours + sorted(copies.rglob("*.java")), part, seconds=600, most=5000), [copies])
    shutil.rmtree(copies)
    if said:
        shutil.rmtree(part, ignore_errors=True)
        raise SystemExit(f"ta4j {version} does not compile: {said[:2000]}")
    (part / "left_out.txt").write_text("\n".join(x for _, told in went for x in told), encoding="utf-8")
    try:
        part.rename(out)
    except OSError:      # another process was first
        shutil.rmtree(part, ignore_errors=True)
        if not out.exists():
            raise
    return out


def calls(sources: list) -> dict:
    """{"Name/count": the arguments of the first call with nothing but literals and constants in it} over `new Name(...)` and
    `Name.method(...)` / `method(...)` of the texts"""
    constants, found = {}, {}
    for text in sources:
        for m in re.finditer(r"\b([A-Z][A-Z0-9_]*)\s*=\s*(-?\d[\d_.]*[dDfFlL]?|\"[^\"\n]*\"|true|false)\s*[;,]", text):
            constants.setdefault(m[1], m[2])

    def local(name: str, code: str, at: int):
        """the first value a variable of the method around a place has: its own one or that of the list a loop goes through"""
        for m in reversed(list(re.finditer(rf"\b{name}\s*(?:=\s*([^;{{}}()]+);|:\s*(\w+)\s*\))", code[max(0, at - 6000):at]))):
            depth, low = 0, 0
            for c in code[max(0, at - 6000) + m.start():at]:
                depth += (c == "{") - (c == "}")
                low = min(low, depth)
            if low < 0:
                continue      # of a block that has ended
            if m[1]:
                return m[1].strip()
            of = re.search(rf"\b{m[2]}\s*=\s*(?:(?:Arrays\.asList|List\.of|Set\.of|Stream\.of)\s*\(|(?:new\s+\w+\s*\[\s*\]\s*)?\{{)\s*([^,(){{}}]+)", code)
            return of[1].strip() if of else None
        return None

    def literal(a: str, code: str = "", at: int = 0):
        a = a.strip()
        if code and re.fullmatch(r"[a-z]\w*", a) and a not in ("true", "false", "null"):
            a = local(a, code, at) or a
        a = constants.get(a.split(".")[-1], a) if re.fullmatch(r"[\w.]*[A-Z][A-Z0-9_]*", a) else a
        boxed = re.fullmatch(r"(?:\w+\.valueOf|new BigDecimal)\(([^()]*)\)", a)
        a = boxed[1].strip() if boxed else a
        if re.fullmatch(r"-?\d[\d_]*\.?\d*[dDfFlL]?|-?\.\d+[dDfF]?|true|false", a):
            return a
        text = re.fullmatch(r"\"([\w .,:/+-]*)\"", a)
        return text[1] if text else None

    for text in sources:
        code = javarun.clean(text)
        for m in re.finditer(r"(?:\bnew\s+([A-Z]\w*)|\b(?:([A-Z]\w*)\s*\.\s*)?([a-z]\w*))(?=" + CALL + ")", code):      # a call inside the arguments of another counts too
            args = split(m[4])
            if not args:
                continue
            given = [literal(a, code, m.start()) for a in args]
            if all(x is None for x in given):
                continue
            name = f"{m[1] or (m[2] + '.' if m[2] else '.') + m[3]}/{len(args)}"
            known = sum(x is not None for x in given)
            if known > found.get(name, (0, None))[0]:
                found[name] = known, ["" if x is None else x for x in given]
    return {k: v for k, (_, v) in found.items()}


def catches(text: str, texts: list) -> dict:
    """[CAUGHT] {"Class.method#n": (the methods to call for it, whether it sells)} of the strategies the methods of a file make"""
    kinds = {"BaseStrategy"} | {m[1] for t in texts for m in re.finditer(r"\bclass\s+(\w+)[^{]*\bextends\s+BaseStrategy\b", t)}
    made = re.compile(r"\bnew\s+(?:org\.ta4j\.core\.)?(?:" + "|".join(sorted(kinds)) + r")\s*\(")
    all_of, out = javaplain.methods(text), {}
    for owner, name, head, body in all_of:
        n = len(made.findall(body))
        if not n:
            continue
        ways, look = [f"{owner}.{name}"], [name]
        while look:
            wanted = look.pop(0)
            for o, other, _, b in all_of:
                if f"{o}.{other}" not in ways and re.search(rf"\b{wanted}\s*\(", b):
                    ways.append(f"{o}.{other}")
                    look.append(other)
        sells = bool(re.search(r"\b(?:TradeType|OrderType)\.SELL\b", body)) and not re.search(r"\b(?:TradeType|OrderType)\.BUY\b", body)
        for k in range(1, n + 1):
            out.setdefault(f"{owner}.{name}#{k}", (ways[:6], sells))
    return out


SERIES = r"(?:Base)?(?:Time|Bar)Series"


def their_series(text: str) -> str:
    """[THEIR-SERIES] the methods that load or build a series give the run's"""
    if not re.search(SERIES, text) or re.search(rf"\b(?:implements|extends)\s+{SERIES}\b", text):
        return text
    m, edits = javaplain.masked(text), []
    for kind, name, _, start, end in javaplain.bodies(m):
        for a, b, brace in javaplain.pieces(m, start, end):
            head = re.search(rf"\b({SERIES})\s+(\w+)\s*\(([^{{]*)$", m[a:brace]) if brace >= 0 else None
            if head and not re.search(rf"\b{SERIES}\b", head[3]) and head[2] != "getSubSeries":
                edits.append((brace, b, f"{{ if (true) return ({head[1]}) (Object) qljava.ta4j.Caught.series; return null; " + re.sub(r"[^\n]", "", text[brace:b]) + "}"))
    for a, b, new in sorted(edits, reverse=True):
        text = text[:a] + new + text[b:]
    return text


def split(text: str) -> list:
    out, depth, start, quoted = [], 0, 0, False
    for i, c in enumerate(text):
        if c == '"' and (i == 0 or text[i - 1] != "\\"):
            quoted = not quoted
        elif not quoted:
            depth += c in "([{<"
            depth -= c in ")]}>"
            if c == "," and depth == 0:
                out.append(text[start:i])
                start = i + 1
    return out + [text[start:]] if text.strip() else []


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--libs", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--data", default=None)
    ap.add_argument("--markets", default="NAS100,US500,XAUUSD,EURUSD,BTCUSD")
    ap.add_argument("--timeframes", default="15m,1h,4h,1d")
    ap.add_argument("--max-bars", type=int, default=3000000, help="minutes of each market")
    ap.add_argument("--history", type=int, default=200, help="bars there are when the strategy is made")
    ap.add_argument("--max-classes", type=int, default=12, help="strategies of one file")
    ap.add_argument("--maker", default=None, help="this one of the file's strategies alone")
    ap.add_argument("--time-limit", type=float, default=240.0, help="seconds for each strategy, over all markets and sizes of bars")
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--compile-only", action="store_true")
    ap.add_argument("--keep", action="store_true", help="leave the compiled program in the run folder")
    args = ap.parse_args()
    run_dir, file, t0 = Path(os.path.abspath(args.run_dir)), Path(os.path.abspath(args.file)), time.time()
    run_dir.mkdir(parents=True, exist_ok=True)
    known = Path(args.data or ".") / "bots" / f"{file.stem}.json"
    bot = json.loads(known.read_text(encoding="utf-8")) if args.data and known.exists() else {"path": file.name, "root": None}
    out = {"file": str(file), "status": "error", "path": bot["path"]}
    source, program = run_dir / "source", run_dir / "classes"
    for p in (source, program, run_dir / "examples"):
        shutil.rmtree(p, ignore_errors=True)
    libs = Path(os.path.abspath(args.libs))
    root = Path(args.data) / bot["root"] if bot["root"] else None
    texts = [javarun.read(p) for p in sorted(root.rglob("*.java"))] if root else []
    text = javarun.read(file)
    packages = {javarun.package_of(t) for t in [*texts, text]}
    ours = {p.parent.relative_to(javarun.JAVA / "libraries").as_posix().replace("/", ".") for p in (javarun.JAVA / "libraries").rglob("*.java")}
    settings = {}
    for p in sorted(root.rglob("application*.properties")) if root else []:
        settings |= {k.strip(): v.strip() for k, sep, v in (x.partition("=") for x in javarun.read(p).splitlines()) if sep and not k.lstrip().startswith("#")}

    def there(name: str) -> bool:
        parts = name.split(".")
        return name.startswith(("java.", "org.ta4j.", "ta4jexamples")) or any(".".join(parts[:i]) in packages | ours for i in range(1, len(parts) + 1)) \
            or name.startswith(JDK)

    own = own_library(root)
    if own:
        try:
            library(libs, "own", own)
        except SystemExit:      # a copy between two versions
            own = None
    copy, name = javarun.stage(file, bot["path"], root, source, LIBRARY[:1] if own else LIBRARY, lambda t: their_series(javaplain.plain(today(t), there, settings)))
    for p in sorted(root.rglob("*.proto")) if root else []:      # [MESSAGES]
        for (where, stem), made in javaplain.messages(javarun.read(p)).items():
            target = source.joinpath(*where.split("."), f"{stem}.java")
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(made, encoding="utf-8")
    versions = ["own"] if own else order(today(text), [p.name for p in libs.iterdir() if (p / "org").is_dir()])
    said = "no class in the file" if copy is None else ""
    if copy is not None:
        examples = run_dir / "examples"

        def built(version: str) -> str:
            shutil.rmtree(program, ignore_errors=True)
            return javarun.javac([copy], program, [source, *([examples] if examples.is_dir() else [])], [library(libs, version, own)], most=2000, flags=["-parameters"])

        def lay(version: str) -> None:      # a program that leans on the library's own examples gets those of the version
            shutil.rmtree(examples, ignore_errors=True)
            if any("ta4jexamples" in t for t in (text, *texts)) and (libs / version / "examples").is_dir():
                shutil.copytree(libs / version / "examples", examples)
                for p in examples.rglob("*.java"):
                    p.write_text(their_series(p.read_text(encoding="utf-8")), encoding="utf-8")
        best = None
        mine = [today(text)] + [today(t) for t in texts if "org.ta4j" in t]
        lacks = {v: (absent(mine[:1], libs, v), absent(mine[1:], libs, v)) for v in versions}
        likely = [v for v in versions if lacks[v] == min(lacks.values())]
        if lacks[likely[0]][0]:      # no version has every class the program names
            likely += sorted((v for v in versions if v not in likely), key=lacks.get)[:max(0, 3 - len(likely))]
        for version in likely[:5]:
            lay(version)
            said = built(version)
            n = len(re.findall(r": error:", said))
            if best is None or n < best[0]:
                best = n, version, said
            if not said:
                break
        out["library"], said = best[1:]
        lay(out["library"])
        said, went = mended(lambda: built(out["library"]), [source, examples], said)
        if went:
            out["left_out"] = list(dict.fromkeys([x for p, told in went if p == copy for x in told] + [f"{p.stem}: {x}" for p, told in went if p != copy for x in told]))[:60]
        classes = library(libs, out["library"], own)
    if said:
        out.update(status="no_strategy" if copy is None else "error", error={"type": "compile", "msg": said.replace(str(source), "").replace(str(run_dir), "")[:3000]})
    else:
        markets, sizes, seen = args.markets.split(","), {}, {}
        for tf in args.timeframes.split(","):
            sizes["-1" if tf == "1d" else "-7" if tf == "1w" else str(tf_seconds(tf) * 1000)] = tf
        job = {"job": "qljava.ta4j.Run", "class": name, "markets": markets[0], "sizes": next(iter(sizes)), "history": args.history}
        inside = catches(today(text), [text, *texts])
        job["caught"] = ";".join(inside)
        first = javarun.launch(job | {f"market.{markets[0]}": "index|1"}, run_dir, classes, program, 60)
        found = (first.get("results") or [{}])[0]
        makers = found.get("makers") or []
        out["makers"] = makers
        if not makers:
            out.update({"error": found.get("error") or first.get("error")} if found.get("error") or first.get("error") else {"status": "no_strategy"})
        elif args.compile_only:
            out["status"] = "ok"
        else:
            bars = BarSource(Path(args.bars), markets[0])
            job |= {"markets": ",".join(markets), "sizes": ",".join(sizes)}
            for m in markets:
                job[f"market.{m}"], *seen[m] = javarun.minutes(bars, m, args.max_bars)
            given = calls([text, *texts])
            job["num"] = "double" if "DoubleNum" in text and not re.search(r"DecimalNum|PrecisionNum", text) else ""      # [NUMBERS]
            results = []
            for maker in [args.maker] if args.maker else makers[:args.max_classes]:
                owner, _, method = maker.split("/")[0].partition(".")
                asks = {}
                for k, v in given.items():
                    k = k if not k.startswith(".") else owner.split("$")[-1] + k
                    if all(re.fullmatch(r"[\w .,:/+-]*", x) for x in v):
                        asks[f"call.{k}"] = "\\u001f".join(v)
                sells = inside[maker][1] if maker in inside else bool(SHORT.search(method or owner))
                if maker in inside:
                    asks["ways"] = ";".join(inside[maker][0])
                host = javarun.launch(job | asks | {"maker": maker, "sells": str(sells).lower()}, run_dir, classes, program, args.time_limit)
                other = NUMBERS.search(json.dumps(host, default=str))
                if other and other[1] != other[2]:
                    host = javarun.launch(job | asks | {"maker": maker, "sells": str(sells).lower(), "num": "double" if other[1] == "Double" else ""}, run_dir, classes, program, args.time_limit)
                rows = [run_motivewave.result(r, maker, sizes[str(r["size"])], *seen[r["market"]], args) for r in host.get("results") or []]
                results += rows or [{"class": maker, "status": "error", "error": host.get("error") or "no result", "trades": 0}]
            out.update(results=results, status="ok" if any(r["status"] == "ok" for r in results) else "error")
            if out["status"] == "error":
                out["error"] = results[0]["error"]
    if not args.keep:
        for p in (source, program, run_dir / "examples", run_dir / "disk"):
            shutil.rmtree(p, ignore_errors=True)
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(str(run_dir), out.get("results"))
    (run_dir / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

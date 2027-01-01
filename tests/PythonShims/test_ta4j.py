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
"""run_ta4j.py: strategies written with the Java library ta4j. The same crossing of two averages in every way a program holds one (a method, one
that asks for numbers, a class, a `main` that keeps it to itself, one between libraries nobody has here, one whose numbers are a message or a
bean, one that asks for the market's name, one that asks a service of a framework, one that fails after its strategy is made) must give the trades an independent reckoning in numpy gives, with every family of the library's versions. Needs a JDK 17 to 23 and the
library's sources, one folder for each version, named by the environment variable QUANTROLEAN_TA4J; without them the test says so and passes."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fmz as J  # noqa: E402

sys.path.insert(0, str(J.ROOT))
import talib  # noqa: E402
from quantrolean_shims import javarun, run_ta4j  # noqa: E402

FAILS = J.FAILS
check, wider = J.check, J.wider
HISTORY = 200

NEW = """import java.util.*;
import org.ta4j.core.*;
import org.ta4j.core.indicators.SMAIndicator;
import org.ta4j.core.indicators.helpers.ClosePriceIndicator;
import org.ta4j.core.rules.*;
"""
OLD = NEW.replace("core.rules", "core.trading.rules")
RULES = """ClosePriceIndicator close = new ClosePriceIndicator(series);
        SMAIndicator fast = new SMAIndicator(close, %s), slow = new SMAIndicator(close, %s);
        """
CROSS = RULES % (5, 20) + "return new BaseStrategy(new CrossedUpIndicatorRule(fast, slow), new CrossedDownIndicatorRule(fast, slow));"
ASKED = CROSS.replace("close, 5", "close, quick").replace("close, 20", "close, calm")

PROGRAMS = {
    "Method": NEW + "public class Method {\n    public static Strategy build(BarSeries series) {\n        " + CROSS + "\n    }\n}\n",
    "Several": NEW + "public class Several {" + chr(10) + "    Strategy build(String words) { return null; }" + chr(10) + "    Strategy build(BarSeries series, long quick, int calm) { return null; }" + chr(10)
               + "    Strategy build(BarSeries series, int quick, int calm) { " + ASKED + " }" + chr(10) + "    Strategy build(BarSeries series) { return build(series, 5, 20); }" + chr(10) + "}" + chr(10),
    "Short": NEW + "public class Short {\n    public static Strategy shortStrategy(BarSeries series) {\n        " + CROSS + "\n    }\n}\n",
    "Numbers": NEW + "public class Numbers {\n    static final int CALM = 20;\n    Strategy make(BarSeries series, int quick, int calm) {\n        " + ASKED
               + "\n    }\n    void show(BarSeries s) { System.out.println(make(s, 5, CALM)); }\n}\n",
    "Named": NEW + """public class Named {
    Named(String symbol, String strategyName) { if (!symbol.equals("TEST") || strategyName.isEmpty()) throw new IllegalStateException(symbol); }
    Strategy make(BarSeries series, String line) {
        if (line.length() != 2 || line.charAt(0) != 0x5feb) throw new IllegalStateException(line);
        """ + CROSS + "\n    }\n    void show(BarSeries s) { System.out.println(make(s, \"" + chr(0x5FEB) + chr(0x7EBF) + "\")); }\n}\n",
    "Looped": NEW + "public class Looped {\n    Strategy make(BarSeries series, int quick, int calm) {\n        " + ASKED
              + "\n    }\n    void show(BarSeries s) {\n        List<Integer> many = Arrays.asList(5, 8);\n        for (Integer quick : many) {\n            for (int calm = 20; calm < 90; calm += 10) make(s, quick, calm);\n        }\n    }\n}\n",
    "Later": NEW + "public class Later {\n    static BarSeries load() { throw new IllegalStateException(\"no file here\"); }\n    public static void main(String[] args) {\n        BarSeries series = load();\n        "
             + CROSS.replace("return new", "Strategy kept = new") + "\n        com.nowhere.Chart chart = com.nowhere.Chart.of(kept);\n        chart.show();\n    }\n}\n",
    "Kept": "package shop;\n" + NEW + """import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;
@Component
public class Kept {
    @Autowired private Accounts accounts;
    public Strategy build(BarSeries series) {
        int quick = accounts.active().getQuick(), calm = accounts.active().getCalm();
        """ + ASKED + "\n    }\n}\n",
    "Cast": NEW + "public class Cast {\n    interface Asked { }\n    static class Pair implements Asked { final int quick, calm; Pair(int quick, int calm) { this.quick = quick; this.calm = calm; } }\n"
            + "    Strategy build(BaseBarSeries series, Asked asked) {\n        Pair pair = (Pair) asked;\n        int quick = pair.quick, calm = pair.calm;\n        " + ASKED
            + "\n    }\n    static Pair usual() { return new Pair(5, 20); }\n}\n",
    "Unknown": NEW + "public class Unknown {\n    Strategy make(BarSeries series, int quick, int calm) {\n        " + ASKED + "\n    }\n}\n",
    "Whole": NEW + "public class Whole extends BaseStrategy {\n    public Whole(BarSeries series) { super(up(series), down(series)); }\n"
             + "".join(f"    static Rule {n}(BarSeries series) {{ {RULES % (5, 20)} return new Crossed{k}IndicatorRule(fast, slow); }}\n" for n, k in (("up", "Up"), ("down", "Down"))) + "}\n",
    "Main": NEW + "public class Main {\n    static BarSeries load() { throw new IllegalStateException(\"no file here\"); }\n    public static void main(String[] args) {\n        BarSeries series = load();\n        "
            + CROSS.replace("return new", "Strategy kept = new") + "\n        System.out.println(kept.shouldEnter(3));\n    }\n}\n",
    "Service": "package shop;\n" + NEW + """import lombok.*;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.*;
import org.springframework.stereotype.Service;
import com.nowhere.Exchange;
@Service @Slf4j @RequiredArgsConstructor
public class Service1 {
    private final Exchange exchange;
    @Value("${quick:5}") private int quick;
    private final Settings settings = Settings.builder().calm(20).build();
    public Exchange where() { return exchange.at("here"); }
    public Strategy build(BarSeries series) {
        log.info("made {}", quick);
        int calm = settings.getCalm();
        """.replace("Service1", "Service") + ASKED + "\n    }\n    @Data @Builder static class Settings { private int calm; }\n}\n",
    "Message": "package shop;\n" + NEW + """import com.google.protobuf.*;
public class Message {
    public Pair getDefaultParameters() { return Pair.newBuilder().setQuick(5).setCalm(20).build(); }
    public Strategy createStrategy(BarSeries series, Pair pair) throws InvalidProtocolBufferException {
        int quick = pair.getQuick(), calm = pair.getCalm();
        """ + ASKED + "\n    }\n}\n",
    "Nothing": "public class Nothing { int twice(int n) { return 2 * n; } }\n",
}
PROTO = """syntax = "proto3";
package shop;
option java_package = "shop";
option java_multiple_files = true;
message Pair { int32 quick = 1; int32 calm = 2; }
"""
ACCOUNTS = {"Accounts": """package shop;
import org.springframework.beans.factory.annotation.*;
import org.springframework.stereotype.Service;
@Service
public class Accounts {
    @Value("${calm:20}") private int calm;
    @Autowired AccountRepository repository;
    private Account active;
    public void initAccounts() {
        repository.deleteAll();
        repository.save(new Account("SMALL", 5, calm));
        repository.save(new Account("LARGE", 9, 40));
        active = repository.findByKindAndCalm("SMALL", calm);
    }
    public Account active() { return active; }
}
""", "Account": """package shop;
import lombok.*;
@Data @AllArgsConstructor
public class Account { private String kind; private int quick; private int calm; }
""", "AccountRepository": """package shop;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;
@Repository
public interface AccountRepository extends JpaRepository<Account, Long> { Account findByKindAndCalm(String kind, int calm); }
"""}
WORDS = {"tick": ("TimeSeries", OLD), "candle": ("TimeSeries", OLD), "time": ("TimeSeries", OLD), "bar": ("BarSeries", None), "build": ("BarSeries", NEW)}


def run(folder, name, text, libs, *args):
    file = folder / f"{name}.java"
    file.write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(J.ROOT / "quantrolean_shims" / "run_ta4j.py"), "--file", str(file), "--run-dir", str(folder / f"{name}_run"), "--libs", str(libs), "--bars",
                        str(folder / "bars"), "--markets", "TEST", "--timeframes", "1h", "--trades", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / f"{name}_run" / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-800:]}


def one(r):
    return (r.get("results") or [{}])[0]


def words():
    """what is read from a source, without a compiler"""
    found = run_ta4j.calls(["class A { static final int N = 14; void a() { make(s, N, 2.5); Maker.of(\"x\", 3); new Way(1, y); make(s, q, r); print(show(pick(s, 7))); } }"])
    check("the numbers a program calls with", found.get(".make/3") == ["", "14", "2.5"] and found.get("Maker.of/2") == ["x", "3"] and found.get("Way/2") == ["1", ""] and found.get(".pick/2") == ["", "7"], str(found))
    text = "class A { void inner() { Strategy s = new BaseStrategy(a, b, TradeType.SELL); } void outer() { inner(); } void other() { } }"
    check("a strategy a method keeps", run_ta4j.catches(text, [text]) == {"A.inner#1": (["A.inner", "A.outer"], True)}, str(run_ta4j.catches(text, [text])))
    text = "class A { BarSeries load(String file) { return read(file); } BarSeries cut(BarSeries s) { return s; } }"
    got = run_ta4j.their_series(text)
    check("a method that loads a series", "read(file)" not in got and "Caught.series" in got and "{ return s; }" in got, got)
    text = "class A { void a() { List<Double> xs = Arrays.asList(0.5, 1.0); for (Double x : xs) b(s, x); int n = 7; { int k = 2; } c(s, n); d(s, k); } void e(int n) { f(s, n); } }"
    found = run_ta4j.calls([text])
    check("values of a loop and of a method's own variables", found.get(".b/2") == ["", "0.5"] and found.get(".c/2") == ["", "7"] and ".d/2" not in found and ".f/2" not in found, str(found))
    names = ["0.10", "0.11", "0.12", "0.13", "0.15", "0.22"]
    first = [run_ta4j.order(t, names)[0] for t in ("Tick x; TimeSeries s; import org.ta4j.core.trading.rules.A;", "TimeSeries s; Decimal.valueOf(3); import org.ta4j.core.trading.rules.A;",
                                                  "TimeSeries s; import org.ta4j.core.trading.rules.A;", "BarSeries s; import org.ta4j.core.trading.rules.A;", "BarSeries s; import org.ta4j.core.rules.A;",
                                                  "BarSeries s; s.barBuilder(); import org.ta4j.core.rules.A;")]
    check("the version a source looks like", first == names, str(first))


def main():
    words()
    home = os.environ.get("QUANTROLEAN_TA4J")
    try:
        javarun.tool("javac")
        if not home or not Path(home).is_dir():
            raise SystemExit("QUANTROLEAN_TA4J names no folder")
    except SystemExit as e:
        print(f"{e}: no program run")
        sys.exit(bool(FAILS))
    home = Path(home)
    families = {}
    for p in sorted((p for p in home.iterdir() if (p / "org").is_dir()), key=lambda p: run_ta4j.number(p.name)):
        families[run_ta4j.family(p.name)] = p
    m = J.market()
    h = wider(m, "1h")
    o, c = h["open"].to_numpy(), h["close"].to_numpy()
    t0 = int(m["date"][0].timestamp())
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        J.lay(d / "bars", m)
        (d / "data" / "bots").mkdir(parents=True)
        shop = d / "data" / "repo" / "src" / "shop"
        shop.mkdir(parents=True)
        (shop / "pair.proto").write_text(PROTO, encoding="utf-8")
        for name, text in ACCOUNTS.items():
            (shop / f"{name}.java").write_text(text, encoding="utf-8")
        for name in ("Service", "Message", "Kept"):
            (shop / f"{name}.java").write_text(PROGRAMS[name], encoding="utf-8")
            (d / "data" / "bots" / f"{name}.json").write_text(json.dumps({"path": f"src/shop/{name}.java", "root": "repo"}), encoding="utf-8")
        for kind, p in families.items():      # each family alone, so that no other version takes the program
            shutil.copytree(p, d / "libs" / kind / p.name)
        jobs = {}
        for kind, p in families.items():
            series, head = WORDS[kind]
            head = head or (OLD if run_ta4j.number(p.name) < (0, 14) else NEW)
            if not (p / "org" / "ta4j" / "core" / "indicators" / "SMAIndicator.java").exists():
                head = head.replace("indicators.SMA", "indicators.averages.SMA")
            if kind in ("time", "bar", "build"):      # the versions that know two kinds of numbers
                jobs[f"Double_{kind}"] = (PROGRAMS["Method"].replace(NEW, head + "import org.ta4j.core.num.DoubleNum;\n").replace("BarSeries", series).replace("class Method", f"class Double_{kind}")
                                          .replace("        ClosePrice", "        if (!(series.getClass().getName().contains(\"Series\") && close(series) instanceof DoubleNum)) throw new IllegalStateException(\"numbers\");\n        ClosePrice", 1)
                                          .replace("    public static", f"    static Object close({series} s) {{ return s.getLastBar().getClosePrice(); }}\n    public static", 1), d / "libs" / kind, [])
            jobs[f"With_{kind}"] = PROGRAMS["Method"].replace(NEW, head).replace("BarSeries", series).replace("class Method", f"class With_{kind}"), d / "libs" / kind, []
        middle = d / "libs" / "bar"
        for name, text in PROGRAMS.items():
            jobs[name] = text, middle, ["--data", str(d / "data")]
        with ThreadPoolExecutor(5) as ex:
            got = dict(zip(jobs, ex.map(lambda k: run(d, k, *jobs[k][:2], *jobs[k][2]), jobs)))
    a, b = talib.SMA(c, 5), talib.SMA(c, 20)
    up = np.concatenate([[False], (a[1:] > b[1:]) & (a[:-1] <= b[:-1])])
    down = np.concatenate([[False], (a[1:] < b[1:]) & (a[:-1] >= b[:-1])])
    mine, since = [], None
    for i in range(HISTORY - 1, len(c) - 1):
        if since is None and up[i]:
            since = i
        elif since is not None and down[i]:
            mine.append((t0 + 3600 * (since + 1), t0 + 3600 * (i + 1), o[since + 1], o[i + 1]))
            since = None
    check("the reckoning trades", len(mine) > 5, str(len(mine)))
    for name in [k for k in jobs if k not in ("Unknown", "Nothing")]:
        rows = one(got[name]).get("trade_list") or []
        side = "short" if name == "Short" else "long"
        check(f"{name}: the crossings", got[name].get("status") == "ok" and len(rows) == len(mine) and all(
            abs(q[0] - e) <= 60 and abs(q[1] - x) <= 60 and q[7] == side and abs(q[3] - p) < 1e-3 and abs(q[4] - z) < 1e-3 for q, (e, x, p, z) in zip(rows, mine)),
            f"{len(rows)} {len(mine)} {rows[:2]} {mine[:2]} {str({k: v for k, v in got[name].items() if k != 'results'})[:700]} {str(one(got[name]).get('error'))[:300]}")
    check("what was taken out is named", any("where" in x for x in got["Service"].get("left_out", [])) and not got["Method"].get("left_out"), str(got["Service"].get("left_out")))
    check("the strategies are named", got["Main"].get("makers") == ["Main.main#1"] and got["Method"].get("makers") == ["Method.build"], str((got["Main"].get("makers"), got["Method"].get("makers"))))
    check("methods of one name", got["Several"].get("makers") == ["Several.build", "Several.build/1", "Several.build/3", "Several.build/3-2"], str(got["Several"].get("makers")))
    said = str(one(got["Unknown"]).get("error"))
    check("a number nobody gives stops it", got["Unknown"].get("status") == "error" and "int" in said, said)
    check("a file without a strategy", got["Nothing"].get("status") == "no_strategy", str(got["Nothing"])[:300])
    print("all passed" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()

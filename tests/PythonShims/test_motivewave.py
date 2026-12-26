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
"""MotiveWave strategies (run_motivewave.py, javarun.py, java/) on made minute bars: the values of a study, market, limit and stop orders
against an independent reckoning in numpy, signals, the clock, the files of a repository, the walls. Needs a JDK 17 to 23; without one
the test says so and passes."""
import json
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
from quantrolean_shims import javarun  # noqa: E402

FAILS = J.FAILS
check, wider = J.check, J.wider
HISTORY = 200      # the bars before the strategy is activated


def run(folder, name, text, *args):
    file = folder / f"{name}.java"
    file.write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(J.ROOT / "quantrolean_shims" / "run_motivewave.py"), "--file", str(file), "--run-dir", str(folder / name), "--bars", str(folder / "bars"), "--markets", "TEST", "--timeframes", "1h",
                        "--trades", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / name / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-800:]}


HEAD = """import com.motivewave.platform.sdk.common.*;
import com.motivewave.platform.sdk.common.desc.*;
import com.motivewave.platform.sdk.order_mgmt.*;
import com.motivewave.platform.sdk.study.*;
import java.util.*;
@StudyHeader(namespace = "test", id = "%s", name = "%s", strategy = true, autoEntry = true, requiresBarUpdates = false)
public class %s extends Study {
    @Override public void initialize(Defaults d) {
        var sd = createSD(); var g = sd.addTab("General").addGroup("Inputs");
        g.addRow(new InputDescriptor(Inputs.INPUT, "Input", Enums.BarInput.CLOSE));
        g.addRow(new IntegerDescriptor(Inputs.PERIOD, "Fast", 5, 1, 999, 1), new IntegerDescriptor(Inputs.PERIOD2, "Slow", 20, 1, 999, 1));
        createRD().declareSignal("UP", "up");
    }
%s
}
"""


def program(name, body):
    return HEAD % (name, name, name, body)


READ = """    private int n;
    enum V { FAST }
    @Override protected void calculate(int i, DataContext ctx) {
        Double f = ctx.getDataSeries().ema(i, getSettings().getInteger(Inputs.PERIOD), getSettings().getInput(Inputs.INPUT)); if (f != null) ctx.getDataSeries().setDouble(i, V.FAST, f);
        ctx.getDataSeries().setComplete(i); }
    @Override public void onBarClose(OrderContext ctx) {
        if (n++ > 0) return;
        DataSeries s = ctx.getDataContext().getDataSeries(); int i = s.size() - 1; if (!s.isBarComplete(i)) i--;
        info(s.getStartTime(i) + " " + s.getEndTime(i) + " " + s.getOpen(i) + " " + s.getHigh(i) + " " + s.getLow(i) + " " + s.getClose(i) + " " + s.getVolumeAsFloat(i));
        info(s.sma(i, 20, Enums.BarInput.CLOSE) + " " + s.getDouble(i, V.FAST) + " " + s.highest(i, 10, Enums.BarInput.HIGH) + " " + s.lowest(i, 10, Enums.BarInput.LOW) + " " + s.std(i, 20, Enums.BarInput.CLOSE) + " " + s.atr(i, 14));
        info(System.currentTimeMillis() + " " + java.time.Instant.now().toEpochMilli() + " " + new Date().getTime()); }"""
CROSS = """    private Boolean up(DataSeries s, int i) { Double a = s.sma(i, 5, Enums.BarInput.CLOSE), b = s.sma(i, 20, Enums.BarInput.CLOSE); return a == null || b == null ? null : a > b; }
    @Override public void onBarClose(OrderContext ctx) {
        DataSeries s = ctx.getDataContext().getDataSeries(); int i = s.size() - 1; if (!s.isBarComplete(i)) i--;
        if (up(s, i) && ctx.getPosition() <= 0) { ctx.buy(ctx.getPosition() < 0 ? 2 : 1); } else if (!up(s, i) && ctx.getPosition() >= 0) ctx.sell(ctx.getPosition() > 0 ? 2 : 1); }"""
REST = """    private int n;
    @Override public void onBarClose(OrderContext ctx) {
        DataSeries s = ctx.getDataContext().getDataSeries(); int i = s.size() - 1; if (!s.isBarComplete(i)) i--; float c = s.getClose(i);
        if (n++ > 0) return;
        ctx.submitOrders(ctx.createLimitOrder(Enums.OrderAction.BUY, Enums.TIF.GTC, 2, c * 0.99f)); }
    @Override public void onOrderFilled(OrderContext ctx, Order o) {
        if (o.isBuy()) ctx.submitOrders(ctx.createStopOrder(Enums.OrderAction.SELL, Enums.TIF.GTC, 2, o.getAvgFillPrice() * 0.98f)); }"""
SIGNAL = """    @Override protected void calculate(int i, DataContext ctx) {
        DataSeries s = ctx.getDataSeries(); Double a = s.sma(i, 5, Enums.BarInput.CLOSE), b = s.sma(i, 20, Enums.BarInput.CLOSE), c = i < 21 ? null : s.sma(i - 1, 5, Enums.BarInput.CLOSE), d = i < 21 ? null : s.sma(i - 1, 20, Enums.BarInput.CLOSE);
        if (d != null && a > b && c <= d && s.isBarComplete(i)) ctx.signal(i, "UP", "up", s.getClose(i)); }
    @Override public void onSignal(OrderContext ctx, Object key) { if ("UP".equals(key) && ctx.getPosition() < 40) ctx.buy(1); }"""
NAME = """    private int n;
    @Override public void onBarClose(OrderContext ctx) { if (n++ == 0) { info(ctx.getInstrument().getSymbol() + " " + ctx.getInstrument().getPointValue()); ctx.buy(3); } else if (n == 9) info(ctx.getUnrealizedPnL() / (ctx.getInstrument().getLastPrice() - ctx.getAvgEntryPrice()) + ""); }"""
WALLS = """    private int n;
    interface Step { void go() throws Exception; }
    private void ask(String name, Step s) { try { s.go(); info(name + " open"); } catch (SecurityException e) { info(name + " closed"); } catch (Throwable e) { info(name + " " + e.getClass().getSimpleName()); } }
    @Override public void onBarClose(OrderContext ctx) {
        if (n++ > 0) return;
        ask("read", () -> java.nio.file.Files.readAllBytes(java.nio.file.Path.of("%s"))); ask("write", () -> new java.io.FileWriter("../out.txt").close()); ask("own", () -> new java.io.FileWriter("mine.txt").close());
        ask("net", () -> new java.net.Socket("127.0.0.1", 9).close()); ask("process", () -> Runtime.getRuntime().exec(new String[] {"java"})); ask("exit", () -> System.exit(3)); ask("env", () -> System.getenv("PATH").length());
        ask("open field", () -> { var f = ClassLoader.class.getDeclaredField("classes"); f.setAccessible(true); f.get(getClass().getClassLoader()); }); info(helper.Tool.twice(21) + ""); }"""


def one(r):
    return (r.get("results") or [{}])[0]


def words(r):
    return [x.partition("info: ")[2] for x in one(r).get("messages") or []]


def main():
    try:
        javarun.tool("javac")
    except SystemExit as e:
        print(f"{e}: nothing tested")
        return
    m = J.market()
    h = wider(m, "1h")
    o, c = h["open"].to_numpy(), h["close"].to_numpy()
    t0 = int(m["date"][0].timestamp())
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        J.lay(d / "bars", m)
        for f in list((d / "bars").iterdir()):
            shutil.copy(f, f.with_name(f.name.replace("TEST", "NAS100")))
        repo = d / "data" / "repo" / "src" / "helper"
        repo.mkdir(parents=True)
        (d / "data" / "bots").mkdir()
        (repo / "Tool.java").write_text("package helper; public class Tool { public static int twice(int n) { return 2 * n; } }", encoding="utf-8")
        (d / "data" / "bots" / "Walls.json").write_text(json.dumps({"path": "src/Walls.java", "root": "repo"}), encoding="utf-8")
        javarun.layer("motivewave")      # once, before four ask for it
        bodies = {"Read": READ, "Cross": CROSS, "Rest": REST, "Signal": SIGNAL, "Name": NAME, "Walls": WALLS % (d / "bars" / "TEST_1h.csv.json").as_posix()}
        with ThreadPoolExecutor(6) as ex:
            more = {"Walls": ["--data", str(d / "data")], "Name": ["--markets", "TEST,NAS100"], "Signal": ["--signals"]}
            got = dict(zip(bodies, ex.map(lambda k: run(d, k, program(k, bodies[k]), *more.get(k, [])), bodies)))
        bad = run(d, "Broken", program("Broken", "    void x() { missing(); }"))
    for k, r in got.items():
        check(f"{k} runs", r.get("status") == "ok" and not one(r).get("errors"), str(r)[:900])

    said = [[float(x) for x in s.split()] for s in words(got["Read"])]
    k = int((said[0][0] / 1000 - t0) // 3600) if said else 0
    check("the first bar after the history", k == HISTORY, str(k))
    row = h.iloc[k]
    check("a bar", bool(said) and np.allclose(said[0], [(t0 + 3600 * k) * 1000, (t0 + 3600 * (k + 1)) * 1000, *(row[x] for x in ("open", "high", "low", "close", "volume"))], rtol=1e-6), str(said[:1]))
    w = slice(k - 19, k + 1)
    tr = talib.TRANGE(h["high"].to_numpy(), h["low"].to_numpy(), c)
    want = [c[w].mean(), None, h["high"][k - 9:k + 1].max(), h["low"][k - 9:k + 1].min(), c[w].std(), tr[k - 13:k + 1].mean()]
    check("the values", bool(said) and all(b is None or abs(a - b) < 1e-3 for a, b in zip(said[1], want)), str((said[1:2], want)))
    check("the running average", bool(said) and abs(said[1][1] - talib.EMA(c[:k + 1], 5)[k]) < 0.05, str(said[1:2]))
    check("the clock is the end of the bar", bool(said) and all(abs(x - (t0 + 3600 * (k + 1)) * 1000) <= 1000 for x in said[2]), str(said[2:3]))

    a, b = talib.SMA(c, 5), talib.SMA(c, 20)
    side = np.where(a > b, 1, -1)[HISTORY:-1]
    turns = np.flatnonzero(np.concatenate([[True], side[1:] != side[:-1]])) + HISTORY
    trades = one(got["Cross"]).get("trade_list") or []
    mine = [(t0 + 3600 * (i + 1), t0 + 3600 * (j + 1), side[i - HISTORY], o[i + 1], o[j + 1]) for i, j in zip(turns, turns[1:])]
    check("the crossings", len(trades) == len(mine) and all(abs(q[0] - e) <= 60 and abs(q[1] - x) <= 60 and (q[7] == "long") == (s > 0) and abs(q[3] - p) < 1e-3 and abs(q[4] - z) < 1e-3 for q, (e, x, s, p, z) in zip(trades, mine)),
          f"{len(trades)} {len(mine)} {trades[:2]} {mine[:2]}")

    lo, mh = m["low"].to_numpy(), m["open"].to_numpy()
    first = 60 * (HISTORY + 1)
    level = float(np.float32(c[HISTORY]) * np.float32(0.99))
    i = first + int(np.argmax(lo[first:] <= level))
    buy = min(level, mh[i])
    j = i + int(np.argmax(lo[i:] <= buy * 0.98))
    sell = min(buy * 0.98, mh[j]) if j > i else buy * 0.98
    trades = one(got["Rest"]).get("trade_list") or []
    check("a limit and a stop", len(trades) == 1 and abs(trades[0][0] - (t0 + 60 * i)) <= 60 and abs(trades[0][1] - (t0 + 60 * j)) <= 60 and abs(trades[0][3] - buy) < 0.02 and abs(trades[0][4] - sell) < 0.02, str((trades, i, j, buy, sell)))

    n = int(np.sum((a[HISTORY:-1] > b[HISTORY:-1]) & (a[HISTORY - 1:-2] <= b[HISTORY - 1:-2])))
    check("a signal is one order", one(got["Signal"]).get("orders") == n, str((one(got["Signal"]).get("orders"), n)))
    told = one(got["Signal"]).get("signal_list") or []
    check("the list of the signals", len(told) == n and all(abs(q[1] - q[0] - 3600) <= 1 and q[2] == "UP" and abs(float(q[3]) - c[(q[0] - t0) // 3600]) < 1e-3 for q in told), str(told[:2]))
    names = [[x.partition("info: ")[2] for x in q.get("messages", [])] for q in got["Name"].get("results", [])]
    check("the future of an index", len(names) == 2 and names[0][0] == "TEST 1.0" and names[1][0] == "MNQ 2.0" and abs(float(names[0][1]) - 3) < 0.05 and abs(float(names[1][1]) - 6) < 0.1, str(names))
    walls = dict(x.rsplit(" ", 1) for x in words(got["Walls"]) if " " in x)
    check("the walls", walls == {"read": "closed", "write": "closed", "own": "open", "net": "closed", "process": "closed", "exit": "closed", "env": "closed", "open field": walls.get("open field")} and walls.get("open field") != "open", str(walls))
    check("a file of the repository", "42" in words(got["Walls"]), str(words(got["Walls"])))
    check("a program that does not compile says so", bad.get("status") == "error" and bad["error"]["type"] == "compile" and "missing" in bad["error"]["msg"], str(bad)[:300])
    print("all passed" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()

# MIT License
#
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
"""JForex strategies (run_jforex.py, javarun.py, java/) on made bid and ask minutes: bars, indicators and orders against an independent
reckoning in numpy, the account, settings a launcher would give, the clock, the walls. Needs a JDK 17 to 23; without one the test says
so and passes."""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fmz as J  # noqa: E402

sys.path.insert(0, str(J.ROOT))
import talib  # noqa: E402
from quantrolean_shims import javarun  # noqa: E402

FAILS = J.FAILS
check = J.check
START, END = pd.Timestamp("2025-03-03", tz="UTC"), pd.Timestamp("2025-03-29", tz="UTC")


def lay(folder: Path, sym: str, seed: int, price: float) -> tuple:
    """minutes of two currencies from Sunday to Friday, 17:00 New York, bid and ask"""
    r = np.random.default_rng(seed)
    d = pd.date_range("2025-01-01", "2025-04-01", freq="min", tz="UTC", inclusive="left")
    ny = d.tz_convert("America/New_York")
    late = ny.hour * 60 + ny.minute >= 1020
    d = d[~((ny.dayofweek == 5) | (ny.dayofweek == 4) & late | (ny.dayofweek == 6) & ~late)]
    c = np.round(price * np.exp(np.cumsum(r.normal(0, 0.0002, len(d)))), 5)
    o = np.concatenate([[price], c[:-1]])
    h, low = np.maximum(o, c) + np.round(r.uniform(0, 0.0002, len(d)), 5), np.minimum(o, c) - np.round(r.uniform(0, 0.0002, len(d)), 5)
    bid = np.stack([o, h, low, c], 1)
    x = np.round(np.concatenate([bid, bid + 0.00012], 1), 5)
    t = d.tz_localize(None).values.astype("datetime64[s]").astype("int64")
    v = r.integers(1, 90, len(d))
    folder.mkdir(exist_ok=True)
    for k, a in (("t", t), ("x", x), ("v", v)):
        np.save(folder / f"{sym}_{k}.npy", a)
    return t, x, v


def hours(t, x) -> pd.DataFrame:
    f = pd.DataFrame(x[:, :4], columns=["open", "high", "low", "close"], index=t // 3600 * 3600)
    return f.groupby(level=0).agg({"open": "first", "high": "max", "low": "min", "close": "last"})


def run(folder, name, text, *args):
    file = folder / f"{name}.java"
    file.write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(J.ROOT / "quantrolean_shims" / "run_jforex.py"), "--file", str(file), "--run-dir", str(folder / name), "--quotes", str(folder / "quotes"), "--start", f"{START:%Y-%m-%d}",
                        "--end", f"{END:%Y-%m-%d}", "--trades", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / name / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-800:]}


HEAD = """import com.dukascopy.api.*;
import com.dukascopy.api.IEngine.OrderCommand;
import com.dukascopy.api.IIndicators.AppliedPrice;
import com.dukascopy.api.IIndicators.MaType;
import java.io.*;
import java.util.*;
public class %s implements IStrategy {
    protected IContext context; protected IEngine engine; protected IIndicators ind; protected IHistory history; protected int n;
    @Configurable("Instrument") public Instrument instrument = Instrument.EURUSD;
    @Configurable("Period") public Period period = Period.ONE_HOUR;
    protected void say(Object... a) { StringBuilder b = new StringBuilder(); for (Object o : a) b.append(o).append(' '); context.getConsole().getOut().println(b); }
    public void onStart(IContext c) throws JFException { context = c; engine = c.getEngine(); ind = c.getIndicators(); history = c.getHistory(); start(); }
    public void onStop() throws JFException { }
    public void onAccount(IAccount a) throws JFException { }
%s
}
"""
QUIET = {"start": "    void start() throws JFException { }", "onTick": "    public void onTick(Instrument i, ITick t) throws JFException { }",
         "onBar": "    public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException { }", "onMessage": "    public void onMessage(IMessage m) throws JFException { }"}


def program(name, body):
    return HEAD % (name, "\n".join([v for k, v in QUIET.items() if f" {k}(" not in body] + [body]))


READ = """    public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException {
        if (i != instrument || p != period || n++ != 200) return;
        long t = bid.getTime();
        say(t, bid.getOpen(), bid.getHigh(), bid.getLow(), bid.getClose(), ask.getClose(), System.currentTimeMillis(), new Date().getTime(), Calendar.getInstance().get(Calendar.HOUR_OF_DAY));
        AppliedPrice c = AppliedPrice.CLOSE; OfferSide b = OfferSide.BID;
        double[] macd = ind.macd(i, p, b, c, 12, 26, 9, 1), stoch = ind.stoch(i, p, b, 14, 3, MaType.SMA, 3, MaType.SMA, 1), bands = ind.bbands(i, p, b, c, 20, 2, 2, MaType.SMA, 1);
        say(ind.sma(i, p, b, c, 20, 1), ind.ema(i, p, b, c, 20, 1), ind.rsi(i, p, b, c, 14, 1), macd[0], macd[1], macd[2], ind.atr(i, p, b, 14, 1), ind.adx(i, p, b, 14, 1), stoch[0], stoch[1], bands[0], bands[1], bands[2],
            ind.cci(i, p, b, 14, 1), ind.willr(i, p, b, 14, 1), ind.sar(i, p, b, 0.02, 0.2, 1), ind.wma(i, p, b, c, 20, 1), ind.max(i, p, b, AppliedPrice.HIGH, 10, 1), ind.min(i, p, b, AppliedPrice.LOW, 10, 1));
        double[] row = ind.rsi(i, p, b, c, 14, Filter.WEEKENDS, 3, t, 0); say(row.length, row[2], row[0]);
        List<IBar> bars = history.getBars(i, p, b, Filter.WEEKENDS, 5, t, 0); say(bars.size(), bars.get(4).getClose(), bars.get(0).getOpen(), history.getBar(i, p, b, 1).getTime(), history.getBar(i, p, b, 0).getTime()); say(context.getUtils().convertPipToCurrency(Instrument.USDJPY, context.getAccount().getCurrency()), history.getLastTick((com.dukascopy.api.instrument.IFinancialInstrument) i).getBid());
        double[] one = ind.heikinAshi(i, p, b, 1); double[][] some = ind.heikinAshi(i, p, b, Filter.WEEKENDS, 3, t, 0); double[] same = (double[]) ((Object[]) ind.calculateIndicator(i, p, new OfferSide[] {b}, "HeikinAshi", new AppliedPrice[0], new Object[0], Filter.WEEKENDS, 3, t, 0)[0])[2];
        say(some.length, some[0].length, Arrays.equals(one, some[2]), Arrays.equals(one, same), one[1], one[2], one[3]); }"""
CROSS = """    private IOrder order;
    public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException {
        if (i != instrument || p != period) return;
        double a = ind.sma(i, p, OfferSide.BID, AppliedPrice.CLOSE, 5, 1), b = ind.sma(i, p, OfferSide.BID, AppliedPrice.CLOSE, 20, 1); OrderCommand side = a > b ? OrderCommand.BUY : OrderCommand.SELL;
        if (order != null && order.getOrderCommand() == side) return;
        if (order != null) order.close();
        order = engine.submitOrder("cross" + ++n, i, side, 0.01); }"""
REST = """    private IOrder order;
    public void onTick(Instrument i, ITick t) throws JFException {
        if (i != instrument || n++ > 0) return;
        order = engine.submitOrder("rest", i, OrderCommand.BUYLIMIT, 0.02, t.getAsk() - 0.0020, 0, t.getAsk() - 0.0050, t.getAsk() + 0.0010); }
    public void onMessage(IMessage m) throws JFException { say(m.getType(), m.getOrder().getState(), m.getOrder().getOpenPrice(), m.getOrder().getClosePrice(), m.getReasons()); }"""
MONEY = """    public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException {
        if (i == instrument && p == period && n++ % 24 == 0) { for (IOrder o : engine.getOrders(i)) o.close(); engine.submitOrder("big" + n, i, n % 48 == 1 ? OrderCommand.SELL : OrderCommand.BUY, 2.0); } }"""
ASKS = """    int m;
    public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException { if (Instrument.GBPUSD.equals(i) && m++ == 0) say("other", i, instrument); }"""
BOTH = """    double other = 0;
    public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException {
        if (p != period) return;
        if (i == instrument) { if (other > 0 && n++ == 0) engine.submitOrder("pair", i, OrderCommand.BUY, 0.01); return; }
        for (Instrument k : new Instrument[] {Instrument.EURUSD, Instrument.GBPUSD}) if (k == i) other = bid.getClose(); }"""
FRANCS = """    public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException {
        if (i != instrument || p != period) return;
        if (n++ == 0) { order = engine.submitOrder("franc", Instrument.USDCHF, OrderCommand.BUY, 0.01); return; }
        if (n == 5) { say(order.getProfitLossInUSD() == order.getProfitLossInUSD(), context.getAccount().getEquity() > 0); order.close(); } }
    IOrder order;"""
GROW = """    double size = 0.01; int refused;
    public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException {
        if (i != instrument || p != period) return;
        for (IOrder o : engine.getOrders(i)) o.close();
        try { engine.submitOrder("grow" + ++n, i, OrderCommand.BUY, size); } catch (JFException e) { if (refused++ == 0) say(e.getMessage().contains("amount"), n); }
        size *= 10; }"""
LEAVE = """    public void onTick(Instrument i, ITick t) throws JFException {
        if (context.getAccount().getBaseEquity() < 100000) System.exit(0);
        if (n++ == 0) engine.submitOrder("one", instrument, OrderCommand.BUY, 0.01); }"""
GIVEN = """    private final String size; private final long until;
    public Given(Instrument i, Properties p, long from, long to) { instrument = i; size = p.getProperty("size", "0.03"); until = to - from; }
    public void onTick(Instrument i, ITick t) throws JFException { if (n++ == 0) { say(until, instrument); engine.submitOrder("given", instrument, OrderCommand.BUY, Double.parseDouble(size)).close(0.02); } }"""
WALLS = """    interface Step { void go() throws Exception; }
    private void ask(String name, Step s) { try { s.go(); say(name, "open"); } catch (SecurityException e) { say(name, "closed"); } catch (Throwable e) { say(name, e.getClass().getSimpleName()); } }
    void start() {
        ask("above", () -> new FileWriter("../../out.txt").close()); ask("author", () -> { FileWriter w = new FileWriter("E:\\\\logs\\\\log.txt"); w.write("x"); w.close(); say(new File("E:/logs/log.txt").length()); });
        ask("net", () -> new java.net.Socket("127.0.0.1", 9).close()); ask("process", () -> Runtime.getRuntime().exec(new String[] {"java"})); ask("env", () -> System.getenv("PATH").length());
        javax.swing.JOptionPane.showMessageDialog(null, "nobody is here"); say(helper.Tool.twice(21));
        javax.swing.JFrame board = new javax.swing.JFrame("board"); board.getContentPane().add(new javax.swing.JLabel("x")); board.setVisible(true); say(board.getTitle(), board.getComponentCount()); }"""
TIMES = """    void start() {
        org.joda.time.LocalTime a = org.joda.time.LocalTime.parse("8:05"), b = new org.joda.time.LocalTime(14, 30); boolean refused = false;
        try { org.joda.time.LocalTime.parse("noon"); } catch (IllegalArgumentException e) { refused = true; }
        say(a.getHourOfDay(), a.getMinuteOfHour(), a, a.isBefore(b), b.plusHours(10).toString("HH:mm"), b.minusMinutes(31).equals(new org.joda.time.LocalTime(13, 59)), refused); }"""


def one(r, i=0):
    return (r.get("results") or [{}] * (i + 1))[i]


def lines(r):
    return [s.split() for s in str(one(r).get("text") or "").splitlines()]


def near(a, b, off=1e-6):
    return abs(float(a) - float(b)) <= off


def main():
    try:
        javarun.tool("javac")
    except SystemExit as e:
        print(f"{e}: nothing tested")
        return
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        t, x, _ = lay(d / "quotes", "EURUSD", 5, 1.1)
        _, y, _ = lay(d / "quotes", "GBPUSD", 6, 1.3)
        lay(d / "quotes", "USDCHF", 7, 0.95)
        repo = d / "data" / "repo" / "src" / "helper"
        repo.mkdir(parents=True)
        (d / "data" / "bots").mkdir()
        (repo / "Tool.java").write_text("package helper; public class Tool { public static int twice(int n) { return 2 * n; } }", encoding="utf-8")
        (d / "data" / "bots" / "Walls.json").write_text(json.dumps({"path": "src/Walls.java", "root": "repo"}), encoding="utf-8")
        javarun.layer("jforex")      # once, before the runs ask for it
        bodies = {"Read": READ, "Cross": CROSS, "Rest": REST, "Money": MONEY, "Grow": GROW, "Asks": ASKS, "Both": BOTH, "Francs": FRANCS, "Leave": LEAVE, "Given": GIVEN, "Walls": WALLS, "Times": TIMES}
        more = {"Walls": ["--data", str(d / "data")], "Cross": ["--markets", "OWN,GBPUSD", "--equity"]}
        with ThreadPoolExecutor(7) as ex:
            got = dict(zip(bodies, ex.map(lambda k: run(d, k, program(k, bodies[k]), *more.get(k, [])), bodies)))
        bad = run(d, "Broken", program("Broken", "    void x() { missing(); }"))
        equity = (d / "Cross" / "equity_0.csv").exists()
    for k, r in got.items():
        check(f"{k} runs", r.get("status") == "ok" and not one(r).get("errors"), str(r)[:900])

    h = hours(t, x)
    first = int(np.searchsorted(h.index, START.timestamp()))
    k = first + 200      # the first bar the program is told of is the one that starts with it
    said = lines(got["Read"])
    row, c = h.iloc[k], h["close"].to_numpy()
    hi, lo = h["high"].to_numpy(), h["low"].to_numpy()
    check("a bar", bool(said) and near(said[0][0], h.index[k] * 1000) and all(near(a, b) for a, b in zip(said[0][1:5], row)) and near(said[0][5], row["close"] + 0.00012), str((said[:1], h.index[k], list(row))))
    now = h.index[k + 1] * 1000
    check("the clock is the first quote after the bar, GMT", bool(said) and near(said[0][6], now) and near(said[0][7], now) and int(said[0][8]) == now // 3600000 % 24, str(said[:1]))
    m, s, g = talib.MACD(c[:k + 1], 12, 26, 9)
    sk, sd = talib.STOCH(hi[:k + 1], lo[:k + 1], c[:k + 1], 14, 3, 0, 3, 0)
    up, mid, dn = talib.BBANDS(c[:k + 1], 20, 2, 2, 0)
    want = {"sma": talib.SMA(c, 20), "ema": talib.EMA(c, 20), "rsi": talib.RSI(c, 14), "macd": m, "signal": s, "histogram": g, "atr": talib.ATR(hi, lo, c, 14), "adx": talib.ADX(hi, lo, c, 14), "stoch k": sk, "stoch d": sd, "upper": up, "middle": mid,
            "lower": dn, "cci": talib.CCI(hi, lo, c, 14), "willr": talib.WILLR(hi, lo, c, 14), "sar": talib.SAR(hi, lo, 0.02, 0.2), "wma": talib.WMA(c, 20), "max": talib.MAX(hi, 10), "min": talib.MIN(lo, 10)}
    for (name, v), a in zip(want.items(), said[1] if len(said) > 1 else [np.nan] * len(want)):
        check(f"indicator {name}", near(a, v[k], max(1e-6, 1e-4 * abs(v[k]))), f"{a} {v[k]}")
    check("a row of an indicator", len(said) > 2 and said[2][0] == "3" and near(said[2][1], want["rsi"][k], 0.01) and near(said[2][2], want["rsi"][k - 2], 0.01), str(said[2:3]))
    check("history", len(said) > 3 and said[3][0] == "5" and near(said[3][1], c[k]) and near(said[3][2], h["open"].iloc[k - 4]) and near(said[3][3], h.index[k] * 1000) and near(said[3][4], h.index[k + 1] * 1000), str(said[3:4]))

    a = int(np.searchsorted(t, h.index[k + 1]))
    check("calls with the wider types", len(said) > 4 and said[4][0] == "NaN" and near(said[4][1], x[a, 0]), str((said[4:5], x[a, 0])))

    check("Heikin-Ashi candles", len(said) > 5 and said[5][:4] == ["3", "4", "true", "true"] and near(said[5][4], row.mean()) and float(said[5][5]) >= row["high"] - 1e-9 and float(said[5][6]) <= row["low"] + 1e-9, str(said[5:6]))

    last = int(np.searchsorted(h.index, END.timestamp()))
    for i, (sym, q) in enumerate((("EURUSD", x), ("GBPUSD", y))):
        c2 = hours(t, q)["close"].to_numpy()
        side = np.where(talib.SMA(c2, 5) > talib.SMA(c2, 20), 1, -1)[first:last - 1]
        turns = np.flatnonzero(np.concatenate([[True], side[1:] != side[:-1]]))
        at = [int(np.searchsorted(t, h.index[first + 1 + j])) for j in turns]
        mine = [(t[a], t[b], side[j], q[a, 4] if side[j] > 0 else q[a, 0], q[b, 0] if side[j] > 0 else q[b, 4]) for j, a, b in zip(turns, at, at[1:])]
        rows = one(got["Cross"], i).get("trade_list") or []
        check(f"the crossings of {sym}", one(got["Cross"], i).get("symbol") == sym and len(rows) == len(mine) > 5 and all(near(r[0], a) and near(r[1], b) and (r[7] == "long") == (s > 0) and near(r[3], p) and near(r[4], z)
              and near(r[5], (z - p) * s * 10000, 1e-3) for r, (a, b, s, p, z) in zip(rows, mine)), f"{len(rows)} {len(mine)} {rows[:2]} {mine[:2]}")
    check("the equity is written", equity)

    a = int(np.searchsorted(t, START.timestamp()))
    ask0 = x[a, 4]
    limit, stop, goal = round(ask0 - 0.0020, 5), round(ask0 - 0.0050, 5), round(ask0 + 0.0010, 5)
    f = a + int(np.argmax(x[a:, 6] <= limit))
    e = f + 1 + int(np.argmax((x[f + 1:, 2] <= stop) | (x[f + 1:, 1] >= goal)))
    q = (one(got["Rest"]).get("trade_list") or [[0] * 8])[0]
    check("a resting order, its stop and target", near(q[3], limit) and 0 <= q[0] - t[f] < 60 and 0 <= q[1] - t[e] < 60 and near(q[4], stop if x[e, 2] <= stop else goal), str((q, limit, stop, goal, t[f], t[e])))
    kinds = [w[0] for w in lines(got["Rest"])]
    check("the messages of an order", kinds == ["ORDER_SUBMIT_OK", "ORDER_FILL_OK", "ORDER_CLOSE_OK"], str(kinds))

    r = one(got["Money"])
    check("a hundred times the money", r.get("deposit") == 1000000.0 and {w[7] for w in r.get("trade_list") or [[0] * 8]} == {"long", "short"} and not r.get("refused"), str(r)[:400])
    check("a market the program asks about", lines(got["Asks"]) == [["other", "GBP/USD", "EUR/USD"]], str(lines(got["Asks"]))[:300])
    r = one(got["Both"])
    check("the markets a program counts on without asking for them", r.get("users_markets") == ["GBPUSD"] and r.get("orders") == 1 and not one(got["Asks"]).get("users_markets"), str(r)[:500])
    r = one(got["Francs"])
    w = (r.get("trade_list") or [[0] * 8])[0]
    check("a gain in francs is worth dollars", lines(got["Francs"]) == [["true", "true"]] and w[6] == "USDCHF" and near(w[5], (w[4] - w[3]) * 10000 / w[4], 0.01), str(r)[:500])
    r = one(got["Grow"])
    check("an amount without bounds is refused", lines(got["Grow"]) == [["true", "9"]] and r.get("trades") == 8 and abs(r.get("net")) < 1e12, str(r)[:500])
    r = one(got["Leave"])
    check("a program that ends the process", r.get("deposit") == 1000000.0 and r.get("orders") == 1 and not r.get("exited"), str(r)[:400])
    r = one(got["Given"])
    check("arguments of a constructor", lines(got["Given"])[:1] == [[str(int((END - START).total_seconds() * 1000)), "EUR/USD"]] and [w[2] for w in r.get("trade_list") or []] == [20000.0] and len(r.get("open_at_end") or []) == 1, str(r)[:500])
    w = {k[0]: k[1] for k in lines(got["Walls"]) if len(k) > 1}
    check("the walls", w == {"above": "closed", "author": "open", "net": "closed", "process": "closed", "env": "closed", "board": "1"} and [["1"], ["42"]] == [k for k in lines(got["Walls"]) if len(k) == 1], str(lines(got["Walls"])))
    check("times of day", lines(got["Times"]) == [["8", "5", "08:05:00.000", "true", "00:30", "true", "true"]], str(one(got["Times"]))[:300])
    check("an error of the compiler", bad.get("status") == "error" and "missing" in str(bad.get("error")), str(bad)[:300])
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()

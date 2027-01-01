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
"""Checks of the layer for bots of Trality and programs on blankly (quantrolean_shims/run_handlers.py) on minutes made up here: python tests/PythonShims/test_handlers.py"""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

WORKER = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python" / "quantrolean_shims" / "run_handlers.py"
T0, DAYS = 1577836800, 60
PROGRAMS = {
    # above the mean of twenty hours, a thousand each time
    "cross": """
def initialize(state):
    state.seen = 0

@schedule(interval="1h", symbol="BTCUSDT", window_size=50)
def handler(state, data):
    state.seen += 1
    mean = data.sma(20)
    have = query_open_position_by_symbol(data.symbol, include_dust=False)
    if have is None and data.close_last > mean.last:
        order_market_value(symbol=data.symbol, value=1000)
    elif have is not None and data.close.select("close")[-1] < mean[-1]:
        close_position(data.symbol)
""",
    # one of the list has no bars; a barrier on both sides, one cancels the other
    "barrier": """
SYMBOLS = ["NOTHINGUSDT", "BTCUSDT"]

@schedule(interval="1h", symbol=SYMBOLS, window_size=30)
def handler(state, data):
    for symbol, x in data.items():
        if has_open_position(symbol) or state.never:
            continue
        o = order_market_value(symbol=symbol, value=1000)
        with OrderScope.one_cancels_others():
            up = order_take_profit(symbol, o.quantity, 0.01, subtract_fees=True)
            down = order_stop_loss(symbol, o.quantity, 0.005, subtract_fees=True)
        if up.status != OrderStatus.Pending or down.is_filled():
            raise ValueError("not waiting")
""",
    "trail": """
@schedule(interval="1h", symbol="BTCUSDT", window_size=30)
def handler(state, data):
    if not has_open_position(data.symbol):
        o = order_market_amount(data.symbol, 0.5)
        order_trailing_iftouched_amount(data.symbol, amount=-1 * float(o.quantity), trailing_percent=0.01, stop_price=data.close_last * 0.98)
""",
    # the same rule as "cross" with all the money, on blankly
    "blankly": """
import blankly

def init(symbol, state):
    state.variables['history'] = state.interface.history(symbol, 50, resolution=state.resolution, return_as='deque')['close']

def price_event(price, symbol, state):
    h = state.variables['history']
    if h[-1] != price:
        h.append(price)
    mean = blankly.indicators.sma(h, period=20)[-1]
    have = blankly.trunc(state.interface.account[state.base_asset].available, 6)
    if price > mean and not have:
        state.interface.market_order(symbol, side='buy', size=blankly.trunc(state.interface.cash / price, 6))
    elif price < mean and have:
        state.interface.market_order(symbol, side='sell', size=have)

if __name__ == "__main__":
    exchange = blankly.CoinbasePro()
    strategy = blankly.Strategy(exchange)
    strategy.add_price_event(price_event, symbol='BTC-USD', resolution='1h', init=init)
    print(strategy.backtest(to='1y', initial_values={'USD': 10000}))
""",
    # a class for the program of another file
    "library": """
from blankly import StrategyState

class Hold:
    @staticmethod
    def init(symbol, state: StrategyState):
        state.variables["n"] = 0

    @staticmethod
    def price_event(price, symbol, state: StrategyState):
        state.variables["n"] += 1
        if state.variables["n"] % 10 == 1:
            state.interface.market_order(symbol, "buy", 1000 / price)
        elif state.variables["n"] % 10 == 6:
            state.interface.market_order(symbol, "sell", state.interface.account[symbol].available)
""",
    # [CLOSE-IT] bought and sold short in turn, five candles each, handed back by the helper of the futures part
    "closing": """
from blankly import Side
from blankly.futures import BinanceFutures, FuturesStrategy, FuturesStrategyState
from blankly.futures.utils import close_position

def init(symbol, state: FuturesStrategyState):
    close_position(symbol, state)
    state.variables["n"] = 0

def price_event(price, symbol, state: FuturesStrategyState):
    n = state.variables["n"] = state.variables["n"] + 1
    if n % 10 == 1:
        state.interface.market_order(symbol, Side.BUY if n % 20 == 1 else Side.SELL, 1000 / price)
    elif n % 10 == 6:
        close_position(symbol, state)
        assert not state.interface.get_position(symbol)

if __name__ == "__main__":
    strategy = FuturesStrategy(BinanceFutures())
    strategy.add_price_event(price_event, init=init, teardown=close_position, symbol="BTC-USDT", resolution="1h")
    strategy.backtest(to="1mo", initial_values={"USDT": 10000})
""",
    # long or short by the mean, every order seen from candles that are over
    "turning": """
# @param weight float 0.4 share of the account range=0.1:0.9:0.1
def initialize(context):
    g.symbol = "Crypto:BTC/USDT@swap"
    g.side = 0
    context.set_universe([g.symbol])
    context.subscribe(frequency="1h", fields=["open", "close"])
    context.subscribe(frequency="4h")
    context.set_warmup(30)
    context.allow_leverage(max_leverage=1)

def handle_data(context, data):
    bars = get_history(20, "1h", "close", g.symbol)
    slow = get_history(3, "4h", ["high", "low"], g.symbol)
    now = context.current_dt
    assert bars.index[-1] + pd.Timedelta(hours=1) == now and slow.index[-1] + pd.Timedelta(hours=4) <= now < slow.index[-1] + pd.Timedelta(hours=8)
    assert data.current(g.symbol, "close") == bars["close"].iloc[-1]
    side = 1 if bars["close"].iloc[-1] > bars["close"].mean() else -1
    if side != g.side:
        order_target_percent(g.symbol, side * context.params.get("weight", 0.9), reason="turn")
        g.side = side
        assert get_position(g.symbol).amount * side > 0
""",
    # a stop, a goal and a trail that wakes up
    "protected": """
def initialize(context):
    g.symbol = "Crypto:BTC/USDT@swap"
    context.set_universe([g.symbol])
    context.subscribe(frequency="1h")

def handle_data(context, data):
    if not get_position(g.symbol).amount:
        g.long = not getattr(g, "long", False)
        order_target_percent(g.symbol, 0.5 if g.long else -0.5, stop_loss_pct=0.01, take_profit_pct=0.02, trailing_stop_pct=0.006, trailing_activation_pct=0.008)
""",
    # half of it at the goal, the rest by the stop or the clock
    "halves": """
def initialize(context):
    g.symbol = "Crypto:BTC/USDT@swap"
    context.set_universe([g.symbol])
    context.subscribe(frequency="1h")

def handle_data(context, data):
    if not get_position(g.symbol).amount:
        price = data.current(g.symbol, "close")
        order_target(g.symbol, 0.3, protection={"stop_loss_price": price * 0.985, "take_profit_price": price * 1.01, "take_profit_exit_fraction": 0.5}, time_limit_seconds=36000)
""",
    "nothing": "import pandas\nprint(1)\n"}


def bars(folder: Path) -> dict:
    """a walk in minutes, and its longer candles"""
    r = np.random.default_rng(3)
    n = DAYS * 1440
    c = 10000 * np.exp(np.cumsum(r.normal(0, 0.0006, n)))
    o = np.r_[c[0], c[:-1]] * (1 + r.normal(0, 0.0001, n))
    x = {"time": T0 + 60 * np.arange(n), "o": o, "h": np.maximum(o, c) * (1 + abs(r.normal(0, 0.0003, n))), "l": np.minimum(o, c) * (1 - abs(r.normal(0, 0.0003, n))), "c": c, "v": np.ones(n)}
    for tf, k in (("1m", 1), ("5m", 5), ("15m", 15), ("30m", 30), ("1h", 60), ("4h", 240), ("1d", 1440)):
        by = {a: b.reshape(-1, k) for a, b in x.items()}
        np.savez(folder / f"BTCUSD_{tf}.npz", time=by["time"][:, 0], o=by["o"][:, 0], h=by["h"].max(1), l=by["l"].min(1), c=by["c"][:, -1], v=by["v"].sum(1))
    return x


def run(work: Path, name: str) -> dict:
    (work / f"{name}.py").write_text(PROGRAMS[name], encoding="utf-8")
    p = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(WORKER), "--file", str(work / f"{name}.py"), "--run-dir", str(work / name), "--bars", str(work / "bars"),
                        "--markets", "BTCUSD", "--time-limit", "60", "--trades"], capture_output=True, text=True, timeout=150, stdin=subprocess.DEVNULL)
    file = work / name / "result.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"status": "NO RESULT", "said": p.stderr[-1500:]}


def hours(x: dict) -> tuple:
    """(minutes after which a handler is called, the closes of the hours)"""
    return np.arange(60, len(x["c"]) + 1, 60), x["c"][59::60]


def expected_cross(x: dict, size) -> list:
    ends, c = hours(x)
    out, have, money = [], None, 10000.0
    for i in range(249, len(c)):
        k = ends[i]
        if k >= len(x["o"]):
            break
        mean, px = c[i - 19:i + 1].mean(), x["o"][k]
        if have is None and c[i] > mean:
            have = (k, size(money, c[i]), px)
            money -= have[1] * px
        elif have and c[i] < mean:
            out.append((k0 := have[0], k, have[1], have[1] * (px - have[2])))
            money += have[1] * px
            have = None
    return out


def expected_guard(x: dict, trail: bool) -> list:
    ends, c = hours(x)
    out, i = [], 249
    while i < len(c) and ends[i] < len(x["o"]):
        k, px = ends[i], x["o"][ends[i]]
        size, stop, goal, best = 0.5 if trail else 1000 / c[i], c[i] * (0.98 if trail else 0.995), c[i] * 1.01, 0.0
        while k < len(x["o"]):
            line = max(stop, best * 0.99) if trail else stop
            if x["l"][k] <= line:
                got = min(line, x["o"][k])
            elif not trail and x["h"][k] >= goal:
                got = max(goal, x["o"][k])
            else:
                best = max(best, x["h"][k])
                k += 1
                continue
            out.append((ends[i], k, size, size * (got - px)))
            break
        else:
            break
        i = int(np.searchsorted(ends, k, "right"))
    return out


def expected_turning(x: dict) -> list:
    ends, c = hours(x)
    out, units, cash, have = [], 0.0, 10000.0, None
    for i in range(249, len(c)):
        k = ends[i]
        side = 1 if c[i] > c[i - 19:i + 1].mean() else -1
        if k >= len(x["o"]) or units * side > 0:
            continue
        px, new = x["o"][k], side * 0.4 * (cash + units * c[i]) / c[i]
        if have:
            out.append((have[0], k, abs(units), units * (px - have[1])))
        cash -= (new - units) * px
        units, have = new, (k, px)
    return out


def expected_protected(x: dict) -> list:
    ends, c = hours(x)
    out, i, cash, side = [], 249, 10000.0, 1
    while i < len(c) and ends[i] < len(x["o"]):
        k, px, units = ends[i], x["o"][ends[i]], 0.5 * cash / c[i]
        stop, goal, awake, best = px * (1 - side * 0.01), px * (1 + side * 0.02), px * (1 + side * 0.008), px
        found, against, ahead = [], x["l"] if side > 0 else x["h"], x["h"] if side > 0 else x["l"]
        while k < len(x["o"]) and not found:
            for line in [stop] + ([best * (1 - side * 0.006)] if (best - awake) * side >= 0 else []):
                if (against[k] - line) * side <= 0:
                    found.append(min(line * side, x["o"][k] * side) * side)
            if (ahead[k] - goal) * side >= 0:
                found.append(max(goal * side, x["o"][k] * side) * side)
            best, k = max(best * side, ahead[k] * side) * side, k + 1
        if not found:
            break
        got = min(f * side for f in found) * side
        out.append((ends[i], k - 1, units, side * units * (got - px)))
        cash += out[-1][3]
        i, side = int(np.searchsorted(ends, k - 1, "right")), -side
    return out


def expected_halves(x: dict) -> list:
    ends, c = hours(x)
    out, i = [], 249
    while i < len(c) and ends[i] < len(x["o"]):
        a, px, left, late = ends[i], x["o"][ends[i]], 0.3, ends[i] + 600
        k, stop, goal = a, c[i] * 0.985, c[i] * 1.01
        while left and k < min(late, len(x["o"])):
            if x["l"][k] <= stop:
                out.append((a, k, left, left * (min(stop, x["o"][k]) - px)))
                left = 0.0
            elif goal and x["h"][k] >= goal:
                out.append((a, k, 0.15, 0.15 * (max(goal, x["o"][k]) - px)))
                left, goal = 0.15, None
                continue
            k += 1
        if left and k < len(x["o"]):
            out.append((a, k, left, left * (x["o"][k] - px)))
        i = int(np.searchsorted(ends, k, "left" if left else "right"))
    return out


def same(r: dict, x: dict, want: list, least: int) -> bool:
    got = r.get("trade_list") or []
    return least <= len(want) == len(got) and all(int(g[0]) == x["time"][a] and int(g[1]) == x["time"][z] and abs(g[2] - u) < 1e-6 and abs(g[5] - p) < 1e-3 for g, (a, z, u, p) in zip(got, want))


def main():
    with tempfile.TemporaryDirectory(prefix="handlers_") as tmp:
        work = Path(tmp)
        (work / "bars").mkdir()
        x = bars(work / "bars")
        with ThreadPoolExecutor(4) as ex:
            q = dict(zip(PROGRAMS, ex.map(lambda n: run(work, n), PROGRAMS)))
    bad = []

    def check(name, ok, *said):
        print("ok " if ok else "BAD", name, *([] if ok else said))
        if not ok:
            bad.append(name)

    first = {n: (r.get("results") or [{}])[0] for n, r in q.items()}
    for name, want, least in (("cross", expected_cross(x, lambda money, px: 1000 / px), 20), ("barrier", expected_guard(x, False), 40), ("trail", expected_guard(x, True), 10),
                              ("blankly", expected_cross(x, lambda money, px: int(money / px * 1e6 + 1e-9) / 1e6), 20),
                              ("turning", expected_turning(x), 40), ("protected", expected_protected(x), 40), ("halves", expected_halves(x), 60)):
        r = first[name]
        check(name, same(r, x, want, least) and not r.get("stumbles"), len(want), want[:2], str(q[name])[:900])
    check("names without bars", first["barrier"].get("symbols") == {"BTCUSDT": "BTCUSD"}, first["barrier"].get("symbols"))
    r = first["library"]
    check("library", r.get("trades", 0) > 100 and all(t[1] - t[0] == 5 * 3600 for t in r["trade_list"]), str(q["library"])[:900])
    r = first["closing"]
    sides = [t[7] for t in r.get("trade_list", [])]
    check("closing", len(sides) > 100 and all(t[1] - t[0] == 5 * 3600 for t in r["trade_list"]) and sides[:4] == ["long", "short"] * 2 and r.get("stumbles", 0) <= 1 and (r.get("first_error") or {}).get("msg") in (None, "no more bars"), str(q["closing"])[:900])
    check("nothing", q["nothing"]["status"] == "no_strategy", q["nothing"])
    print("all good" if not bad else f"{len(bad)} BAD: {bad}")
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()

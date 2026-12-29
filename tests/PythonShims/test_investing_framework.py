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
"""Checks of the investing algorithm framework's layer (quantrolean_shims/investing_names.py, indicator_packages.py,
run_investing_framework.py) on bars made up here: runs against the same rule reckoned bar by bar in plain Python, fills against prices
worked out by hand, indicators against TA-Lib.

  python tests/PythonShims/test_investing_framework.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIMS = ROOT / "src" / "Shims" / "Python"
sys.path.insert(0, str(SHIMS))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import talib  # noqa: E402

from quantrolean_shims import indicator_packages  # noqa: E402
from quantrolean_shims import investing_names as iaf  # noqa: E402

indicator_packages.install()
import pyindicators as pi  # noqa: E402
import tulipy as tp  # noqa: E402

bad = []


def check(name, good, more=""):
    print(("ok    " if good else "FAIL  ") + name + (f"  {more}" if more and not good else ""))
    if not good:
        bad.append(name)


N, H = 3000, 3600
T0 = int(pd.Timestamp("2021-03-01").timestamp())
FRAMES = {}


def frame(o, h, lo, c, step=H):
    return pd.DataFrame({"date": pd.to_datetime(T0 + step * np.arange(len(c)), unit="s"), "open": o, "high": h, "low": lo, "close": c, "volume": 100.0 + np.arange(len(c)) % 7})


for k, seed, px in (("BTC", 1, 100.0), ("ETH", 2, 50.0), ("SOL", 3, 20.0)):
    dice = np.random.default_rng(seed)
    c = px * np.exp(np.cumsum(dice.normal(0.0001, 0.01, N)))
    o = np.r_[px, c[:-1]] * np.exp(dice.normal(0, 0.003, N))
    FRAMES[k] = frame(o, np.maximum(o, c) * (1 + np.abs(dice.normal(0, 0.004, N))), np.minimum(o, c) * (1 - np.abs(dice.normal(0, 0.004, N))), c)


def source(symbol, time_frame):
    f, step = FRAMES[iaf.base(symbol)], iaf.seconds_of(time_frame)
    if step == H:
        return f
    g = f.groupby(f["date"].dt.floor(f"{step}s"))
    return pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last(), "volume": g["volume"].sum()}).reset_index()


iaf.SOURCE[0], iaf.MAX_RUNS[0] = source, 1000


def go(strategy, cash=1000.0):
    r = iaf.Run(strategy, cash).go()
    assert r.finished
    return r


def same(fills, want, tol=1e-9):
    return len(fills) == len(want) and all(a[0] == b[0] and a[1] == b[1] and abs(a[2] - b[2]) < tol and abs(a[3] - b[3]) < tol for a, b in zip(fills, want))


def ohlcv(symbol, tf="1h", window=60, pandas=True):
    return iaf.DataSource(identifier=f"{symbol}-{tf}", data_type="OHLCV", symbol=f"{symbol}/EUR", time_frame=tf, market="BITVAVO", warmup_window=window, pandas=pandas)


# --- 1. a crossing rule on two markets, as orders, signals and series, against plain Python
class Cross(iaf.TradingStrategy):
    schedule = iaf.Schedule.every(1, iaf.TimeUnit.HOUR)
    symbols = ["BTC", "ETH"]
    data_sources = [ohlcv("BTC"), ohlcv("ETH")]
    position_sizes = [iaf.PositionSize("BTC", percentage_of_portfolio=30), iaf.PositionSize(symbol="ETH", percentage_of_portfolio=20)]

    def lines(self, f):
        a, b = f["Close"].rolling(5).mean(), f["Close"].rolling(20).mean()
        return (a > b) & (a.shift() <= b.shift()), (a < b) & (a.shift() >= b.shift())


class AsSignals(Cross):
    def generate_signals(self, context, data):
        for s in self.symbols:
            up, down = self.lines(data[f"{s}-1h"])
            if up.iloc[-1]:
                yield iaf.Signal(symbol=s, side=iaf.SignalSide.OPEN_LONG, source="cross")
            if down.iloc[-1]:
                yield iaf.Signal(symbol=s, side=iaf.SignalSide.CLOSE_LONG, source="cross")


class AsSeries(Cross):
    def generate_signal_series(self, data):
        for s in self.symbols:
            f = data[f"{s}-1h"].assign(up=lambda f: self.lines(f)[0], down=lambda f: self.lines(f)[1])
            yield iaf.signal_series_from_column(f, "up", side=iaf.SignalSide.OPEN_LONG, symbol=s)
            yield iaf.signal_series_from_column(f, "down", side="close_long", symbol=s)


class AsOld(Cross):
    def generate_buy_signals(self, data):
        return {s: self.lines(data[f"{s}-1h"])[0] for s in self.symbols}

    def generate_sell_signals(self, data):
        return {s: self.lines(data[f"{s}-1h"])[1] for s in self.symbols}


class AsOrders(Cross):
    def run_strategy(self, context, data):
        for s, part in (("ETH", 0.2), ("BTC", 0.3)):
            f = data[f"{s}-1h"]
            up, down = self.lines(f)
            if down.iloc[-1] and context.has_position(s):
                context.close_position(s)
            elif up.iloc[-1] and not context.has_position(s):
                context.create_order(target_symbol=s, order_side=iaf.OrderSide.BUY, order_type=iaf.OrderType.MARKET, amount=context.get_portfolio().net_size * part / f["Close"].iloc[-1])


def by_hand(shares, window=60, cash=1000.0):
    data = {s: {k: FRAMES[s][k].to_numpy() for k in ("open", "close")} for s in shares}
    held, wait, fills, worth = dict.fromkeys(shares, 0.0), {}, [], []
    for i in range(N):
        for s in shares:
            if s in wait:
                q = wait.pop(s)
                fills.append((s, T0 + H * i, q, data[s]["open"][i]))
                cash -= q * data[s]["open"][i]
                held[s] += q
        equity = cash + sum(held[s] * data[s]["close"][i] for s in shares)
        worth.append(equity)
        if i < window - 1 or i == N - 1:
            continue
        for s, part in shares.items():
            c = data[s]["close"][i - 20:i + 1]
            a, a0, b, b0 = c[-5:].mean(), c[-6:-1].mean(), c[-20:].mean(), c[-21:-1].mean()
            if a < b and a0 >= b0 and held[s]:
                wait[s] = -held[s]
            elif a > b and a0 <= b0 and not held[s]:
                wait[s] = equity * part / c[-1]
    return fills, worth


want, worth = by_hand({"BTC": 0.3, "ETH": 0.2})
for cls in (AsSignals, AsSeries, AsOld, AsOrders):
    r = go(cls())
    check(f"a crossing rule on two markets, {cls.__name__}", len(want) > 150 and same(r.fills, want) and np.allclose(r.values_, worth) and not r.saw_ahead, (len(r.fills), len(want), r.fills[:3], want[:3], r.saw_ahead))


class Polars(AsSignals):
    data_sources = [ohlcv("BTC", pandas=False), ohlcv("ETH", pandas=False)]

    def lines(self, f):
        return super().lines(f.to_pandas() if hasattr(f, "to_pandas") else f)


check("the same on polars frames", same(go(Polars()).fills, want))


# --- 2. what a strategy is shown
class Look(iaf.TradingStrategy):
    time_unit, interval, symbols = iaf.TimeUnit.HOUR, 4, ["BTC"]
    data_sources = [ohlcv("BTC", "1h", 30), ohlcv("BTC", "1d", 10), iaf.DataSource(identifier="px", data_type="Ticker", symbol="BTC/EUR")]

    def __init__(self):
        super().__init__(algorithm_id="look")
        self.seen = []

    def run_strategy(self, context, data):
        a, b = data["BTC-1h"], data["BTC-1d"]
        self.seen.append((int(a.index[-1].timestamp()), len(a), int(b.index[-1].timestamp()), len(b), data["px"]["bid"], a["Close"].iloc[-1], a["Datetime"].iloc[0] == a.index[0]))


s = Look()
go(s)
seen, c = s.seen, FRAMES["BTC"]["close"].to_numpy()
check("only closed bars, on the schedule, after the warm-up", len(seen) > 600 and all((t + H - T0) % (4 * H) == 0 and n == 30 and d + 86400 <= t + H < d + 2 * 86400 and m == 10 and bid == x == c[(t - T0) // H] and head for t, n, d, m, bid, x, head in seen)
      and seen[0][0] + H == T0 + 10 * 86400, (len(seen), seen[:2]))


# --- 3. orders, stops and targets on bars written by hand
def bars_of(*rows):
    f = np.array(rows, float)
    FRAMES["XYZ"] = frame(*f.T)


class Hand(iaf.TradingStrategy):
    schedule, symbols, data_sources = iaf.Schedule.every(1, iaf.TimeUnit.HOUR), ["XYZ"], [ohlcv("XYZ", window=1)]

    def __init__(self, does, **rules):
        super().__init__(algorithm_id="hand", **rules)
        self.does, self.step, self.events = does, 0, []

    def run_strategy(self, context, data):
        if self.step in self.does:
            self.does[self.step](context)
        self.step += 1

    def on_trade_stop_loss_triggered(self, context, trade): self.events.append("stop")
    def on_trade_trailing_stop_loss_triggered(self, context, trade): self.events.append("trail")
    def on_trade_take_profit_triggered(self, context, trade): self.events.append("goal")
    def on_trade_closed(self, context, trade): self.events.append("closed")


def told(does, **rules):
    s = Hand(does, **rules)
    r = go(s)
    return [((f[1] - T0) // H, round(f[2], 6), round(f[3], 6)) for f in r.fills], s, r


def limit(side, price, **more):
    return lambda c: c.create_limit_order(target_symbol="XYZ", order_side=side, price=price, **more)


def market(amount, side="BUY"):
    return lambda c: c.create_order("XYZ", side, "MARKET", amount=amount)


bars_of((100, 101, 99, 100), (100, 102, 97, 101), (94, 96, 93, 95), (95, 97, 94, 96), (96, 104, 95, 103), (108, 109, 107, 108), (108, 108, 108, 108))
got = [told({0: limit("BUY", 98, amount=2)})[0], told({0: limit("BUY", 96, amount=2)})[0], told({0: limit("BUY", 90, amount=2)})[0]]
check("a limit buy fills at its price, at a better open, or not", got == [[(1, 2, 98)], [(2, 2, 94)], []], got)
got = [told({0: market(2), 2: limit("SELL", 103, amount=5)})[0], told({0: market(2), 3: limit("SELL", 105, amount=1)})[0], told({0: limit("SELL", 90, amount=1)})[0]]
check("a limit sale, never more than held", got == [[(1, 2, 100), (4, -2, 103)], [(1, 2, 100), (5, -1, 108)], []], got)
got = [told({0: market(50)})[0], told({0: limit("BUY", 98, percentage_of_portfolio=25, precision=1)})[0]]
check("no more than the money there is", got == [[(1, 10, 100)], [(1, 2.5, 98)]], got)
asked = []
told({0: limit("BUY", 98, amount=2), 1: lambda c: asked.append((c.has_open_orders("XYZ"), c.get_unallocated(), c.get_position("XYZ").get_amount())), 2: limit("BUY", 50, amount=4), 3: lambda c: asked.append((c.has_open_orders("XYZ"), c.get_unallocated()))})
check("open orders and free money", asked == [(False, 804.0, 2.0), (True, 604.0)], asked)
stop = iaf.StopLossRule(symbol="XYZ", percentage_threshold=2, sell_percentage=100)
got = [told({0: market(2)}, stop_losses=[stop]), told({1: market(2)}, stop_losses=[iaf.StopLossRule(symbol="XYZ", percentage_threshold=1, trailing=False)])]
check("a stop at its price, within the entry bar too", [g[0] for g in got] == [[(1, 2, 100), (1, -2, 98)], [(2, 2, 94), (2, -2, 93.06)]] and got[0][1].events == ["closed", "stop"], [g[0] for g in got])
bars_of((100, 101, 99, 100), (100, 102, 99, 101), (94, 96, 93, 95), (95, 97, 94, 96))
got = told({0: market(2)}, stop_losses=[iaf.StopLossRule(symbol="XYZ", percentage_threshold=3)])[0]
check("a stop the bar opens beyond fills at the open", got == [(1, 2, 100), (2, -2, 94)], got)
bars_of((100, 101, 99, 100), (100, 110, 99, 109), (109, 112, 108, 111), (111, 111, 105, 106), (100, 100, 90, 95))
got = [told({0: market(2)}, stop_losses=[iaf.StopLossRule(symbol="XYZ", percentage_threshold=5, trailing=True)]), told({0: market(2)}, take_profits=[iaf.TakeProfitRule(symbol="XYZ", percentage_threshold=8, sell_percentage=50), iaf.TakeProfitRule(symbol="XYZ", percentage_threshold=11)])]
check("a trailing stop under the highest price of the bars before", got[0][0] == [(1, 2, 100), (3, -2, 106.4)] and got[0][1].events == ["closed", "trail"], got[0][0])
check("targets that sell a part and the rest", got[1][0] == [(1, 2, 100), (1, -1, 108), (2, -1, 111)] and got[1][1].events == ["goal", "closed", "goal"], (got[1][0], got[1][1].events))
got = told({0: market(2)}, take_profits=[iaf.TakeProfitRule(symbol="XYZ", percentage_threshold=9, trailing=True)])[0]
check("a trailing target follows once the price has been there", got == [(1, 2, 100), (4, -2, 100)], got)
got = told({0: market(2)}, stop_losses=[stop], take_profits=[iaf.TakeProfitRule(symbol="XYZ", percentage_threshold=3)])[0]
bars_of((100, 101, 99, 100), (100, 110, 97, 109), (109, 112, 108, 111))
both = told({0: market(2)}, stop_losses=[stop], take_profits=[iaf.TakeProfitRule(symbol="XYZ", percentage_threshold=3)])[0]
check("a bar that holds both ends at the stop", got == [(1, 2, 100), (1, -2, 103)] and both == [(1, 2, 100), (1, -2, 98)], (got, both))
bars_of(*[(100, 101, 99, 100)] * 2, (100, 101, 94, 95), (95, 97, 95, 96), (96, 112, 96, 110), (110, 110, 110, 110))


def guarded(price, percentage):
    def does(c):
        order = c.create_limit_order(target_symbol="XYZ", order_side="BUY", price=price, amount=2)
        c.add_stop_loss(trade=c.get_trade(order_id=order.id), trade_risk_type="fixed", percentage=percentage, sell_percentage=50)
    return does


got = told({0: guarded(100, 3), 1: guarded(95, 20), 3: lambda c: c.add_take_profit(c.get_trades("XYZ")[1], percentage=10, sell_percentage=100)})
check("a stop and a target of one trade alone", got[0] == [(1, 2, 100), (2, 2, 95), (2, -1, 97), (4, -2, 104.5)] and len(got[2].stops) == 1 and not got[2].goals, (got[0], len(got[2].stops), len(got[2].goals)))
trade = told({0: market(2)})[2].trades[0]
check("a stop the script reckons itself", trade.is_manual_stop_loss_trigger(current_price=103, prices=[100, 110], stop_loss_percentage=6) and not trade.is_manual_stop_loss_trigger(current_price=104, prices=[100, 110], stop_loss_percentage=6))


# --- 4. signals: sides, scaling, cooldowns, exposure
class Said(iaf.TradingStrategy):
    schedule, symbols, data_sources, position_sizes = iaf.Schedule.every(1, iaf.TimeUnit.HOUR), ["XYZ"], [ohlcv("XYZ", window=1)], [iaf.PositionSize(symbol="XYZ", percentage_of_portfolio=10)]

    def __init__(self, plan, **rules):
        super().__init__(algorithm_id="said", **rules)
        self.plan, self.step = plan, -1

    def generate_signals(self, context, data):
        self.step += 1
        return tuple(iaf.Signal(symbol="XYZ", side=getattr(iaf.SignalSide, x)) for x in self.plan.get(self.step, "").split())


def signs(plan, **rules):
    return [((f[1] - T0) // H, round(f[2], 6)) for f in go(Said(plan, **rules)).fills]


bars_of(*[(100, 100, 100, 100)] * 14)
got = [signs({0: "OPEN_LONG", 1: "OPEN_LONG", 2: "OPEN_SHORT", 3: "OPEN_SHORT CLOSE_LONG", 5: "CLOSE_SHORT"}), signs({0: "SCALE_OUT CLOSE_LONG"}), signs({0: "OPEN_SHORT", 2: "CLOSE_LONG", 3: "OPEN_LONG CLOSE_SHORT"})]
check("a side opens only when the other one goes", got == [[(1, 1), (4, -1), (4, -1), (6, 1)], [], [(1, -1), (4, 1), (4, 1)]], got)
scale = iaf.ScalingRule(symbol="XYZ", max_entries=3, scale_in_percentage=[50, 25], cooldown_in_bars=2)
got = [signs(dict.fromkeys(range(12), "OPEN_LONG"), scaling_rules=[scale]), signs({0: "OPEN_LONG", 3: "SCALE_IN", 6: "SCALE_OUT"}, scaling_rules=[iaf.ScalingRule(symbol="XYZ", max_entries=2, scale_in_percentage=100, scale_out_percentage=25)])]
check("adding to a position by its rule", got == [[(1, 1), (3, 0.5), (5, 0.25)], [(1, 1), (4, 1), (7, -0.5)]], got)
wait = iaf.CooldownRule(symbol="XYZ", trigger="sell", blocks="buy", bars=4)
got = signs({0: "OPEN_LONG", 2: "CLOSE_LONG", 3: "OPEN_LONG", 5: "OPEN_LONG", 6: "OPEN_LONG", 8: "OPEN_LONG"}, cooldowns=[wait])
check("a cooldown after a sale", got == [(1, 1), (3, -1), (7, 1)], got)
got = signs({0: "OPEN_LONG", 4: "OPEN_LONG"}, scaling_rules=[iaf.ScalingRule(symbol="XYZ", max_entries=9)], exposure_rule=iaf.ExposureRule(max_portfolio_percentage=15))
check("a cap on what is held", got == [(1, 1), (5, 0.5)], got)


# --- 5. series that read later bars
class Ahead(Cross):
    def generate_signal_series(self, data):
        for s in self.symbols:
            c = data[f"{s}-1h"]["Close"]
            yield iaf.SignalSeries(symbol=s, side=iaf.SignalSide.OPEN_LONG, series=c.shift(-1) > c)
            yield iaf.SignalSeries(symbol=s, side=iaf.SignalSide.CLOSE_LONG, series=~(c.shift(-1) > c))


r = go(Ahead())
check("series that read the next bar are named and asked bar by bar", r.saw_ahead == ["Ahead"] and not r.fills, (r.saw_ahead, len(r.fills)))

# --- 6. conditions, cards and screens
f = pd.DataFrame({"a": [1.0, 3, 2, 5, 4], "b": [2.0, 2, 2, 4, 6], "rsi": [20.0, 40, 60, 80, np.nan]})
card = iaf.ConfluenceCard("long", primary=iaf.PrimaryGroup("trend", rules=(iaf.ScoreRule("up", iaf.condition("a", iaf.Operator.GT, reference="b"), 2), iaf.ScoreRule("turn", iaf.condition("a", iaf.Operator.CROSS_ABOVE, reference="b"), 3)), minimum_score=2),
                          secondary=(iaf.EvidenceGroup("rest", rules=(iaf.ScoreRule("calm", iaf.condition("rsi", iaf.Operator.BETWEEN, value=(30, 70)), 1),)),), minimum_score=3)
rows = f.to_dict("records")
one = [card.evaluate(iaf.EvaluationContext(values=rows[i], previous_values=rows[i - 1])) for i in range(1, 5)]
check("a card scores a row as it scores a frame", card.evaluate_series(f).tolist() == [False, True, False, True, False] and one == [True, False, True, False], (card.evaluate_series(f).tolist(), one))
either = iaf.AllOf((iaf.AnyOf((iaf.condition("a", iaf.Operator.LTE, 1), iaf.condition("b", iaf.Operator.EQ, 6))), iaf.Not(iaf.condition("rsi", iaf.Operator.LT, 10))))
check("all, any, not, at least", either.evaluate_series(f).tolist() == [True, False, False, False, True] and iaf.AtLeast(2, (iaf.condition("a", iaf.Operator.GTE, 3), iaf.condition("b", iaf.Operator.GT, 3), iaf.condition("rsi", iaf.Operator.NE, 80.0))).evaluate_series(f).tolist() == [False, True, False, True, True])


class Screen(iaf.Pipeline):
    dollars = iaf.AverageDollarVolume(window=5)
    gain = iaf.Returns(window=10)
    universe = dollars.top(2)
    alpha = gain.rank(mask=universe) - 0.5


class Ranked(iaf.TradingStrategy):
    schedule, symbols, pipelines = iaf.Schedule.every(1, iaf.TimeUnit.HOUR), ["BTC", "ETH", "SOL"], [Screen]
    data_sources = [ohlcv(k, window=20) for k in ("BTC", "ETH", "SOL")]

    def __init__(self):
        super().__init__()
        self.rows = []

    def run_strategy(self, context, data):
        self.rows.append([tuple(r.values()) for r in data["Screen"].sort("alpha", descending=True).head(5).iter_rows(named=True)])


s = Ranked()
go(s)
good, C, V = [], {k: FRAMES[k]["close"].to_numpy() for k in FRAMES if k != "XYZ"}, FRAMES["BTC"]["volume"].to_numpy()
for j, i in enumerate(range(19, 400)):
    money, gain = {k: np.mean(C[k][i - 4:i + 1] * V[i - 4:i + 1]) for k in C}, {k: C[k][i] / C[k][i - 10] - 1 for k in C}
    top = sorted(sorted(money, key=money.get)[-2:], key=gain.get, reverse=True)
    got = s.rows[j]
    good.append([x[0] for x in got] == [f"{k}/EUR" for k in top] and np.allclose([x[1:3] for x in got], [(money[k], gain[k]) for k in top]) and [x[-1] for x in got] == [1.5, 0.5])
check("a screen over three markets", all(good), (sum(good), len(good), s.rows[0]))

# --- 7. indicators
B = FRAMES["BTC"]
h, lo, c = (B[k].to_numpy() for k in ("high", "low", "close"))


def tail(mine, theirs, last=2000, tol=1e-6):
    return np.allclose(mine[-last:], theirs[-last:], atol=tol, rtol=0)


full = {"sma": (tp.sma(c, 20), talib.SMA(c, 20), 19), "willr": (tp.willr(h, lo, c, 14), talib.WILLR(h, lo, c, 14), 13), "cci": (tp.cci(h, lo, c, 20), talib.CCI(h, lo, c, 20), 38), "rsi": (tp.rsi(c, 14), talib.RSI(c, 14), 14), "atr": (tp.atr(h, lo, c, 14), talib.ATR(h, lo, c, 14), 13),
        "adx": (tp.adx(h, lo, c, 14), talib.ADX(h, lo, c, 14), 26), "di up": (tp.di(h, lo, c, 14)[0], talib.PLUS_DI(h, lo, c, 14), 13), "di down": (tp.di(h, lo, c, 14)[1], talib.MINUS_DI(h, lo, c, 14), 13), "ema": (tp.ema(c, 10), talib.EMA(c, 10), 0)}
for (name, theirs, first), mine in zip([("low", talib.BBANDS(c, 20, 2, 2)[2], 19), ("mid", talib.BBANDS(c, 20, 2, 2)[1], 19), ("top", talib.BBANDS(c, 20, 2, 2)[0], 19)], tp.bbands(c, 20, 2)):
    full["bbands " + name] = (mine, theirs, first)
k, d = talib.STOCH(h, lo, c, 14, 3, 0, 3, 0)
full["stoch k"], full["stoch d"] = (tp.stoch(h, lo, c, 14, 3, 3)[0], k, 17), (tp.stoch(h, lo, c, pct_k_period=14, pct_k_slowing_period=3, pct_d_period=3)[1], d, 17)
line, signal, _ = talib.MACD(c, 10, 21, 9)
full["macd"], full["macd signal"] = (tp.macd(c, 10, 21, 9)[0], line, 20), (tp.macd(c, short_period=10, long_period=21, signal_period=9)[1], signal, 20)
wrong = {n: (len(a), len(b), first) for n, (a, b, first) in full.items() if len(a) != N - first or not tail(a, b)}
check("tulipy's indicators as TA-Lib's, starting where they are known", not wrong, wrong)
check("an option by a name of the caller's own", np.allclose(tp.stoch(h, lo, c, k_period=14, k_slow_period=3, d_period=3)[0], tp.stoch(h, lo, c, 14, 3, 3)[0]))
f = pd.DataFrame({"High": h, "Low": lo, "Close": c})
g = pi.bollinger_bands(pi.wilders_rsi(pi.ema(f, "Close", 12, "quick"), source_column="Close", period=14, result_column="wr"), source_column="Close", period=20, std_dev=2)
check("pyindicators' ema, Wilder's rsi and bands", tail(g["quick"], talib.EMA(c, 12)) and tail(g["wr"], talib.RSI(c, 14)) and tail(g["bollinger_upper"], talib.BBANDS(c, 20, 2, 2)[0]) and "quick" not in f, list(g))
d = np.diff(c)
mine = pi.rsi(f, source_column="Close", period=14, result_column="r")["r"].to_numpy()
from pyti.bollinger_bands import lower_bollinger_band, percent_bandwidth, upper_bollinger_band  # noqa: E402
from pyti.relative_strength_index import relative_strength_index  # noqa: E402
from pyti.simple_moving_average import simple_moving_average  # noqa: E402
from pyti.stochastic import percent_d, percent_k  # noqa: E402
one, high, low = pd.Series(c), pd.Series(c).rolling(14).max(), pd.Series(c).rolling(14).min()
up, mid, down = talib.BBANDS(c, 20)
same = lambda x, y: len(x) == len(c) and np.isnan(np.asarray(x)[0]) and np.allclose(np.asarray(x)[60:], np.asarray(y)[60:])       # noqa: E731
check("pyti", same(simple_moving_average(list(c), 9), talib.SMA(c, 9)) and same(relative_strength_index(c, 14), talib.RSI(c, 14)) and same(upper_bollinger_band(c, 20), up) and same(lower_bollinger_band(c, 20, 2.0), down)
      and same(percent_bandwidth(c, 20, 2), 100 * (c - down) / (up - down)) and same(percent_k(c, 14), 100 * (one - low) / (high - low)) and same(percent_d(c, 14), (100 * (one - low) / (high - low)).rolling(3).mean()))
check("pyindicators' rsi on plain averages", all(abs(mine[i] - 100 * d[i - 14:i].clip(0).sum() / np.abs(d[i - 14:i]).sum()) < 1e-6 for i in range(14, N)))
g = pi.crossunder(pi.crossover(pi.sma(pi.ema(f, "Close", 12, "quick"), source_column="Close", period=30, result_column="slow"), first_column="quick", second_column="slow", result_column="up"), "quick", "slow", "down")
q, w = g["quick"].to_numpy(), g["slow"].to_numpy()
check("crossings", g["up"].sum() > 50 and all(g["up"][i] == (q[i] > w[i] and q[i - 1] <= w[i - 1]) and g["down"][i] == (q[i] < w[i] and q[i - 1] >= w[i - 1]) for i in range(31, N)))
check("crossings and sides asked of the last bars", all(pi.is_crossover(g[:i + 1], "quick", "slow", number_of_data_points=2) == (g["up"][i] + g["up"][i - 1] > 0) and pi.is_crossunder(g[:i + 1], first_column="quick", second_column="slow") == (g["down"][i] > 0)
      and pi.is_above(g[:i + 1], "quick", "slow") == (q[i] > w[i]) and pi.is_below(data=g[:i + 1], first_column="quick", second_column="slow") == (q[i] < w[i]) for i in range(40, 400)))
g = pi.supertrend(f, atr_length=10, factor=3)
t, line = g["supertrend_trend"].to_numpy(), g["supertrend"].to_numpy()
check("the supertrend's line, trend and signal", set(t) == {0, 1} and all((line[i] < c[i]) == (t[i] == 1) and g["supertrend_signal"][i] == t[i] - t[i - 1] and (t[i] != t[i - 1] or (line[i] >= line[i - 1] if t[i] else line[i] <= line[i - 1])) for i in range(1, N)))
import polars as pl  # noqa: E402
g = pi.crossover(pi.ema(pl.from_pandas(f), source_column="Close", period=12, result_column="quick"), first_column="Close", second_column="quick", result_column="x")
check("a polars frame stays one", isinstance(g, pl.DataFrame) and tail(g["quick"].to_numpy(), talib.EMA(c, 12)) and g["x"].sum() > 50)

# --- 8. the worker
work_dir = Path(tempfile.mkdtemp(prefix="iaf_"))
bars = work_dir / "bars"
bars.mkdir()
FRAMES.pop("XYZ")
for name, k in (("BTCUSD", "BTC"), ("ETHUSD", "ETH"), ("LTCUSD", "SOL"), ("US500", "ETH"), ("EURUSD", "SOL")):
    for tf in ("1h", "2h", "1d"):
        f = source(k, tf)
        np.savez(bars / f"{name}_{tf}.npz", time=pd.DatetimeIndex(f["date"]).as_unit("s").asi8, o=f["open"], h=f["high"], l=f["low"], c=f["close"], v=f["volume"])


def work(text, *more):
    run = Path(tempfile.mkdtemp(dir=work_dir))
    (run / "s.py").write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(SHIMS / "quantrolean_shims" / "run_investing_framework.py"), "--file", str(run / "s.py"), "--run-dir", str(run / "out"), "--bars", str(bars), "--trades", *more], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    out = run / "out" / "result.json"
    return json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"status": p.stderr[-600:], "results": []}


HEAD = """
from datetime import datetime, timezone
import logging.config
import pandas as pd
from investing_algorithm_framework import (TradingStrategy, Schedule, TimeUnit, DataSource, PositionSize, SignalSide, SignalSeries, create_app, Study, Universe, BacktestDateRange, BacktestEngine,
    BacktestWindow, PortfolioConfiguration, ConflictPolicy, DEFAULT_LOGGING_CONFIG, RESOURCE_DIRECTORY, generate_algorithm_id)
from investing_algorithm_framework.infrastructure import CSVOHLCVDataProvider
from pyindicators import sma, crossover, crossunder
logging.config.dictConfig(DEFAULT_LOGGING_CONFIG)
class Mine(TradingStrategy):
    conflict_policy = ConflictPolicy.default().evolve(close_and_open='CLOSE')
    def __init__(self, symbols, short_window: int, long_window: int, timeframe, trading_symbol='EUR'):
        self.a, self.b = short_window, long_window
        super().__init__(algorithm_id=generate_algorithm_id(params={'a': short_window}), schedule=Schedule.every(1, TimeUnit.HOUR), symbols=symbols,
            data_sources=[DataSource(identifier=f'{s}_ohlcv', data_type='OHLCV', symbol=f'{s}/{trading_symbol}', time_frame=timeframe, warmup_window=200, pandas=True) for s in symbols],
            position_sizes=[PositionSize(symbol=s, percentage_of_portfolio=40) for s in symbols])
    def generate_signal_series(self, data):
        for s in self.symbols:
            f = sma(sma(data[f'{s}_ohlcv'], 'Close', self.a, 'fast'), 'Close', self.b, 'slow')
            f = crossunder(crossover(f, 'fast', 'slow', 'up'), 'fast', 'slow', 'down')
            yield SignalSeries(symbol=s, side=SignalSide.OPEN_LONG, series=f['up'] == 1)
            yield SignalSeries(symbol=s, side=SignalSide.CLOSE_LONG, series=f['down'] == 1)
"""


def rule(k, a, b, tf, start=0):
    f = source(k, tf)
    x, q, w, hand, held = f["open"].to_numpy(), f["close"].rolling(a).mean().to_numpy(), f["close"].rolling(b).mean().to_numpy(), [], False
    at = (f["date"].astype("datetime64[s]").astype("int64")).to_numpy()
    for i in range(max(b, start), len(f) - 1):
        if not held and q[i] > w[i] and q[i - 1] <= w[i - 1] or held and q[i] < w[i] and q[i - 1] >= w[i - 1]:
            held = not held
            hand.append((at[i + 1], x[i + 1]))
    return hand[:len(hand) // 2 * 2]


def pairs(r):
    return [y for q in r["trade_list"] for y in ((q[0], q[3]), (q[1], q[4]))]


r = work(HEAD + """
app = create_app(name='x', config={RESOURCE_DIRECTORY: '.'})
app.add_market(market='BITVAVO', trading_symbol='EUR', initial_balance=5000)
app.add_data_provider(CSVOHLCVDataProvider(storage_path='x.csv', symbol='BTC/EUR', time_frame='1h', market='BITVAVO'))
if __name__ == '__main__':
    span = BacktestDateRange(start_date=datetime(2021, 6, 1, tzinfo=timezone.utc), end_date=datetime(2021, 7, 1, tzinfo=timezone.utc), name='June')
    app.add_strategy(Mine(['BTC'], 5, 20, '1h'))
    done = app.run_backtest(backtest_date_range=span, study=Study(name='s', engines=[BacktestEngine.VECTOR], windows=[BacktestWindow(train=span)]))
    print(done.get_backtest_metrics(span).total_net_gain, next(done.iter_backtests()))
""", "--markets", "US500")
check("a program that runs its backtest, on another market too", r["status"] == "ok" and [(q["symbol"], q["deposit"], q["timeframe"]) for q in r["results"]] == [("BTCUSD", 5000, "1h"), ("US500", 5000, "1h")] and np.allclose(pairs(r["results"][0]), rule("BTC", 5, 20, "1h", 199))
      and np.allclose(pairs(r["results"][1]), rule("ETH", 5, 20, "1h", 199)), (r["status"], r.get("main_error"), r.get("call_errors"), [(q["symbol"], q["trades"], q["deposit"]) for q in r["results"]]))
r = work(HEAD)
check("a strategy class nobody runs, with arguments by name", r["status"] == "ok" and r["called"][0]["filled"] == {"symbols": ["BTC"], "short_window": 20, "long_window": 100, "timeframe": "2h"} and len(r["results"]) == 1 and np.allclose(pairs(r["results"][0]), rule("BTC", 20, 100, "2h", 199)),
      (r["status"], r.get("called"), r.get("call_errors"), r.get("main_error")))
r = work(HEAD + """
app = create_app()
app.add_strategy(Mine(['ADA', 'BTC', 'DOT'], 5, 20, '1h'))
app.run_backtests(study=Study(universe=Universe(initial_capital=2000)))
""")
check("symbols without bars are markets of their own", r["status"] == "ok" and r["results"][0]["deposit"] == 2000 and r["results"][0]["markets"]["BTC"] == "BTCUSD" and len(set(r["results"][0]["markets"].values())) == 3, (r.get("main_error"), [q.get("markets") for q in r["results"]]))
print("all cases as measured" if not bad else f"{len(bad)} BAD: {bad}")
sys.stdout.flush()
os._exit(1 if bad else 0)

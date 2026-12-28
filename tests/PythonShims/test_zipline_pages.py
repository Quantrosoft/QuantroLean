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
"""Checks the page layer of run_zipline.py without prices: Python 2 pages, the page's own names, platforms whose algorithms are
zipline's (Blueshift, pylivetrader, pipeline_live), their schedule rules and bars of other frequencies."""
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
sys.path.insert(0, str(ROOT))
from quantrolean_shims import old_zipline, python2, zipline_relatives  # noqa: E402


def run(text, two, **names):
    space = dict(python2.names(), **names)
    exec(compile(python2.tree(text, two), "page.py", "exec"), space)      # noqa: S102
    return space


def check(name, got, want):
    if got != want:
        raise SystemExit(f"FAIL {name}: {got!r}, expected {want!r}")


def python_2_pages():
    page = "import itertools\nit = itertools.cycle([1, 2])\na = it.next()\nb = it.next()\nc = 7 / 2\nd = map(str, [1, 2])\n"
    got = run(page, True)
    check("x.next()", (got["a"], got["b"]), (1, 2))
    check("a whole division", got["c"], 3)
    check("map is a list", got["d"], ["1", "2"])
    got = run("p = {'A': 1, 'B': 2}\nout = p.keys() - pd.Index(['B'])\nboth = p.keys() | {'C'}\nfirst = p.keys()[0]\n", True, pd=pd)
    check("the set operations of keys()", (got["out"], got["both"], got["first"]), ({"A"}, {"A", "B", "C"}, "A"))
    check("the division of a Python 3 page", run("c = 7 / 2\n", False)["c"], 3.5)

    class Own:
        def next(self):
            return "own"
    space = dict(python2.names(), x=Own())
    exec(compile(python2.tree("y = x.next()\n", True), "page.py", "exec"), space)      # noqa: S102
    check("an object with a method next", space["y"], "own")
    got = run("a, b, c, d = 5.0 > None, 5.0 < None, None < -9.0, None >= None\ne = 1 < 2 < 3\n", False)
    check("None before every number", [got[x] for x in "abcde"], [True, False, True, True, True])
    for text in ("x = 1 < 'a' or None\n", "try:\n    x = 1 < None\nexcept TypeError:\n    raise KeyError\n"):
        try:
            run(text, False)
        except (TypeError, KeyError) as e:
            check("two things without an order", type(e), KeyError if "try" in text else TypeError)
        else:
            raise SystemExit("FAIL compared " + text)


def futures_and_harness():
    asked = []
    import zipline.api as api
    real, api.symbol = api.symbol, lambda name: asked.append(name) or name
    try:
        got = [old_zipline.future(x) for x in ("ESH27", "CL", "6E", "GCZ6")]
    finally:
        api.symbol = real
    check("the market of a future's root", got, ["ES", "SPOTCRUDE", "6E", "GC"])
    page = {"INSTRUMENTS": {"ES": 50.0, "NQ": 20.0}, "safe_history": old_zipline.safe_history}
    old_zipline.loaded(page)
    check("the point values of the harness", page["INSTRUMENTS"], {"ES": 1.0, "NQ": 1.0})
    check("sessions of a month", old_zipline.MonthDays().get((2026, 11), 21), 20)
    f = old_zipline.with_context(lambda context, data: (context, data))
    check("initialize(context, data)", f(1), (1, None))


def one_argument():
    f = old_zipline.with_data(lambda context: context + 1)
    check("before_trading_start(context)", f(1, None), 2)
    g = lambda context, data: (context, data)      # noqa: E731
    check("before_trading_start(context, data)", old_zipline.with_data(g)(1, 2), (1, 2))


def relatives():
    with tempfile.TemporaryDirectory() as folder:
        shelf = Path(folder) / "blueshift" / "library" / "technicals"
        shelf.mkdir(parents=True)
        (shelf / "indicators.py").write_text("def sma(px, n):\n    return sum(px[-n:]) / n\n", encoding="utf-8")
        sys.path.append(folder)
        zipline_relatives.install()
        import datetime
        import trading_calendars
        from trading_calendars import get_calendar
        from trading_calendars.always_open import AlwaysOpenCalendar
        from trading_calendars.utils.pandas_utils import days_at_time
        from zipline.utils import calendar_utils
        check("trading_calendars hands out zipline's", get_calendar("NYSE") is calendar_utils.get_calendar("NYSE") and AlwaysOpenCalendar is calendar_utils.AlwaysOpenCalendar
              and isinstance(get_calendar("NYSE"), trading_calendars.TradingCalendar), True)
        check("a time on days", [str(x) for x in days_at_time(["2025-01-06", "2025-07-07"], datetime.time(9, 31), "America/New_York")],
              ["2025-01-06 14:31:00+00:00", "2025-07-07 13:31:00+00:00"])
        import zipline.api
        import zipline.finance.commission
        import zipline.pipeline.data
        from blueshift.api import date_rules, get_open_orders, order_target_percent, schedule_function, square_off, time_rules  # noqa: F401
        from blueshift.errors import NoFurtherDataError      # noqa: F401
        from blueshift.finance import commission
        from blueshift.library.technicals import sma
        from blueshift_library.technicals.indicators import sma as older
        from pipeline_live.data.iex.pricing import USEquityPricing
        from pylivetrader.api import order
        check("order_target_percent", order_target_percent.__wrapped__, zipline.api.order_target_percent)
        check("order", order, zipline.api.order)
        check("commission.PerShare", commission.PerShare, zipline.finance.commission.PerShare)
        check("USEquityPricing", USEquityPricing, zipline.pipeline.data.USEquityPricing)
        check("the library by package and by its older name", (sma([1, 2, 3], 2), older([1, 2, 3], 2)), (2.5, 2.5))
        import blueshift.api
        try:
            blueshift.api.order_with_stoploss("AAPL", "PERCENT", 1)
        except NotImplementedError as e:
            check("a function that is not built", str(e), "blueshift.api.order_with_stoploss")
        else:
            raise SystemExit("FAIL order_with_stoploss did nothing")
        check("market_open(5)", [str(time_rules.market_open(x).offset) for x in (5,)], [str(zipline.utils.events.time_rules.market_open(minutes=5).offset)])
        from blueshift_library.utils.utils import square_off as of_the_library
        check("square_off of the library", of_the_library, square_off)
        minutely()
        their_context(blueshift.api)
        from zipline.utils.calendar_utils import get_calendar
        cal = get_calendar("XNYS")
        day = [pd.Timestamp("2026-06-01 09:30", tz="America/New_York") + pd.Timedelta(minutes=k) for k in range(1, 391)]
        for name, rule, want in (("every_nth_minute(30)", time_rules.every_nth_minute(30), 13), ("every_nth_hour(1)", time_rules.every_nth_hour(1), 6),
                                 ("at('15:00')", time_rules.at("15:00"), 1), ("at('09:15')", time_rules.at("09:15"), 1),
                                 ("at('09:30')", time_rules.at("09:30"), 1), ("at('17:00')", time_rules.at("17:00"), 0)):
            rule.cal = cal
            check(name, sum(bool(rule.should_trigger(t.tz_convert("UTC"))) for t in day), want)
        sys.path.remove(folder)


def minutely():
    """[EVERY-MINUTE] a stop, a trailing stop, a target and a call put off, on prices given here"""
    from types import SimpleNamespace as Bag
    import zipline.api as api
    prices = [100.0, 100.4, 101.0, 100.6, 100.2, 99.0, 98.0, 99.5]
    for kind, args, more, want in (("stop", ("PERCENT", 0.01), {}, 5), ("stop", ("PERCENT", 0.007), {"trailing": True}, 4), ("target", ("PERCENT", 0.01), {}, 2),
                                   ("stop", ("PRICE", 98.5), {}, 6), ("target", ("PNL", 8), {}, 2)):
        said, book, now = [], {"A": Bag(amount=10, cost_basis=100.0)}, [pd.Timestamp("2026-06-01 13:31", tz="UTC")]
        run = Bag(portfolio=Bag(positions=book), get_datetime=lambda: now[0], trading_calendar=None, add_event=lambda rule, func: None)
        kept = old_zipline.algo, api.order_target, zipline_relatives.open_orders
        old_zipline.algo, api.order_target, zipline_relatives.open_orders = lambda: run, lambda a, n: book.pop(a), lambda a=None: {}
        try:
            m = zipline_relatives.Minutely()
            m.line(kind)("A", *args, on_stoploss=lambda context, asset: said.append(k), on_takeprofit=None, **more)
            m.later(lambda context, data: said.append("later"), 3)
            told = []
            m.on("trade")(lambda context, data: told.append(k))
            for k, px in enumerate(prices):
                m.minute(None, Bag(current=lambda a, f: px))
                now[0] += pd.Timedelta(minutes=1)
        finally:
            old_zipline.algo, api.order_target, zipline_relatives.open_orders = kept
        check("on_trade", told, [0] + [want + 1] * (want < 7))
        check(f"{kind} {args} {more}", ([x for x in said if x != "later"], said.count("later")), ([want], 1))


def their_context(theirs):
    from zipline.algorithm import TradingAlgorithm
    from zipline.protocol import Position
    from types import SimpleNamespace as Bag
    p = Position(Bag(amount=-3, last_sale_price=20.0))
    check("position.quantity, get_exposure()", (p.quantity, p.get_exposure()), (-3, -60.0))
    from zipline.protocol import Account
    check("account.net_exposure", Account().net_exposure, 0.0)
    check("context.mode, broker.name", (TradingAlgorithm.mode, TradingAlgorithm.broker.name), ("BACKTEST", "regT"))
    check("context.orders", TradingAlgorithm.orders.fget(Bag(blotter=Bag(orders={"x": 1}))), {"x": 1})
    check("an order's words for another broker", zipline_relatives._without(lambda *a, **k: (a, k))("A", 1, product_type="margin", limit_price=2),
          (("A", 1), {"limit_price": 2}))
    check("the names that are not built", [n for n in ("order_with_stoploss", "set_stoploss") if "not_built" in getattr(theirs, n).__qualname__], ["order_with_stoploss"])


def tables():
    """in_steps and stacked beside pandas' own way to the same tables"""
    import numpy as np
    from zipline._protocol import stacked
    draw = np.random.default_rng(3)
    index = pd.date_range("2026-06-01 13:31", periods=400, freq="min", tz="UTC").append(pd.date_range("2026-06-02 13:31", periods=77, freq="min", tz="UTC"))
    for size in (1, 5, 30, 240):
        frames = {}
        for field, how in zipline_relatives.HOW.items():
            x = draw.normal(100, 1, (len(index), 3))
            x[draw.random(x.shape) < 0.4] = np.nan
            x[30:95, 1] = np.nan
            table = pd.DataFrame(x, index=index, columns=pd.Index(["B", "A", "C"]))
            steps = (index - pd.Timedelta(minutes=1)).floor(f"{size}min")
            want = table.groupby(steps).agg(how)
            want.index = pd.DatetimeIndex(pd.Series(index, index=steps).groupby(level=0).last())
            frames[field] = zipline_relatives.in_steps(table, field, size)
            pd.testing.assert_frame_equal(frames[field], want, check_freq=False, check_names=False, rtol=1e-12, atol=0)
        fields = ["close", "open", "volume"]
        want = pd.DataFrame({f: frames[f].stack(future_stack=True) for f in fields}, columns=fields)
        got = stacked(frames, fields)
        pd.testing.assert_frame_equal(got, want, check_exact=True)
        check("the levels", [list(x) for x in got.index.levels], [list(x) for x in want.index.levels])
        for asset in "ABC":
            pd.testing.assert_frame_equal(got.xs(asset, level=1), want.xs(asset, level=1), check_exact=True)
        pd.testing.assert_frame_equal(got.unstack(), want.unstack(), check_exact=True)


def their_day():
    """[THEIR-DAY] the sessions of currency pairs and coins"""
    from quantrolean_shims import run_zipline
    ny = "America/New_York"
    cal = run_zipline.own_calendar(["EURUSD", "XAUUSD"])
    day = pd.Timestamp("2026-06-01")
    check("a Monday of the currencies", [str(x.tz_convert(ny)) for x in (cal.session_open(day), cal.session_close(day))],
          ["2026-05-31 17:00:00-04:00", "2026-06-01 17:00:00-04:00"])
    check("its minutes", (len(cal.session_minutes(day)), str(cal.session_minutes(day)[0].tz_convert(ny))), (1440, "2026-05-31 17:01:00-04:00"))
    check("no weekend", [str(d.date()) for d in cal.sessions_in_range(pd.Timestamp("2026-06-05"), pd.Timestamp("2026-06-08"))], ["2026-06-05", "2026-06-08"])
    cal = run_zipline.own_calendar(["BTCUSD"])
    check("the coins' days", (len(cal.sessions_in_range(pd.Timestamp("2026-06-05"), pd.Timestamp("2026-06-08"))), str(cal.session_open(day))),
          (4, "2026-06-01 00:00:00+00:00"))
    check("shares, and a pair beside a share", [run_zipline.own_calendar(x).name for x in (["AAPL"], ["EURUSD", "AAPL"], [])], ["XNYS"] * 3)


def frequencies():
    index = pd.date_range("2026-06-01 13:31", periods=60, freq="min", tz="UTC")      # stamps at the end of each minute

    class Bars:
        def history(self, assets, fields, count, frequency):
            check("the minutes asked for", frequency, "1m")
            return pd.DataFrame({a: range(60) for a in assets}, index=index).iloc[-count:]
    zipline_relatives.bar_history(Bars)
    zipline_relatives.TABLES["asset first"] = False
    got = Bars().history(["A", "B"], "close", 2, "30T")
    check("two half hours", (got["A"].tolist(), [str(t)[11:16] for t in got.index]), ([29, 59], ["14:00", "14:30"]))
    check("the open of a half hour", Bars().history("A", "open", 2, "30min").tolist(), [0, 30])
    zipline_relatives.TABLES["asset first"] = True
    table = Bars().history(["A", "B"], ["open", "close"], 2, "30m")
    check("asset first", table.xs("B")["close"].tolist(), [29, 59])
    check("a table for one asset", Bars().history("B", ["open", "close"], 2, "30m")["close"].tolist(), [29, 59])
    nan = float("nan")
    got = {"open": pd.DataFrame({"A": [1.0, nan, 3.0], "B": [nan, 5.0, 6.0]}), "volume": pd.DataFrame({"A": [7.0, nan, 9.0], "B": [nan, 1.0, 1.0]})}
    got = zipline_relatives.no_gaps(got, lambda f: pd.DataFrame({"A": [1.5, nan, 3.5], "B": [nan, 5.5, 6.5]}))
    check("no gaps", {f: t.to_dict("list") for f, t in got.items()}, {"open": {"A": [1.0, 1.5, 3.0], "B": [5.5, 5.0, 6.0]},
                                                                     "volume": {"A": [7.0, 0.0, 9.0], "B": [0.0, 1.0, 1.0]}})

    class Now:
        def history(self, *a):
            pass

        def current(self, assets, fields):
            return {"price": 2.0, "close": nan}[fields] if isinstance(fields, str) else pd.Series({f: nan for f in fields})
    zipline_relatives.bar_history(Now)
    check("the last close", (Now().current("A", columns="close"), Now().current("A", ["open", "close"])["close"]), (2.0, 2.0))
    zipline_relatives.TABLES["asset first"] = False
    check("zipline's close", str(Now().current("A", "close")), "nan")


if __name__ == "__main__":
    os.environ.setdefault("ZIPLINE_ROOT", tempfile.gettempdir())
    python_2_pages()
    one_argument()
    futures_and_harness()
    relatives()
    tables()
    their_day()
    frequencies()
    print("zipline pages: all checks passed")

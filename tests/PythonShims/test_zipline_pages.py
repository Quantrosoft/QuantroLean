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
        check("order_target_percent", order_target_percent, zipline.api.order_target_percent)
        check("order", order, zipline.api.order)
        check("commission.PerShare", commission.PerShare, zipline.finance.commission.PerShare)
        check("USEquityPricing", USEquityPricing, zipline.pipeline.data.USEquityPricing)
        check("the library by package and by its older name", (sma([1, 2, 3], 2), older([1, 2, 3], 2)), (2.5, 2.5))
        import blueshift.api
        try:
            blueshift.api.set_stoploss("AAPL", "PERCENT", 1)
        except NotImplementedError as e:
            check("a function that is not built", str(e), "blueshift.api.set_stoploss")
        else:
            raise SystemExit("FAIL set_stoploss did nothing")
        from zipline.utils.calendar_utils import get_calendar
        cal = get_calendar("XNYS")
        day = [pd.Timestamp("2026-06-01 09:30", tz="America/New_York") + pd.Timedelta(minutes=k) for k in range(1, 391)]
        for name, rule, want in (("every_nth_minute(30)", time_rules.every_nth_minute(30), 13), ("every_nth_hour(1)", time_rules.every_nth_hour(1), 6),
                                 ("at('15:00')", time_rules.at("15:00"), 1)):
            rule.cal = cal
            check(name, sum(bool(rule.should_trigger(t.tz_convert("UTC"))) for t in day), want)
        sys.path.remove(folder)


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
    zipline_relatives.TABLES["asset first"] = False


if __name__ == "__main__":
    os.environ.setdefault("ZIPLINE_ROOT", tempfile.gettempdir())
    python_2_pages()
    one_argument()
    futures_and_harness()
    relatives()
    frequencies()
    print("zipline pages: all checks passed")

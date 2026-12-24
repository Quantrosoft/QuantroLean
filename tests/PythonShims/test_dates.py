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
"""[AUTHOR-DATES]: the window dates of a script move onto the bars it gets.

  python -I -B test_dates.py"""
import datetime
import importlib.util
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
from quantrolean_shims.dates import MovedLoader, Mover  # noqa: E402

FIRST, LAST = pd.Timestamp("2024-12-01 00:00", tz="UTC"), pd.Timestamp("2026-12-02 23:45", tz="UTC")
SCRIPT = '''"""Backtest 2015-01-01 to 2020-01-01"""
import datetime
import datetime as dt
from datetime import date
START, END = "2015-01-01", "20200101"
SPLIT = datetime.datetime(2018, 7, 2, 9, 30)
STAMP = "2015-01-01 08:00:00"
CONFIG = {"fromdate": dt.datetime(2015, 1, 1), "todate": date(2020, 1, 1), "version": "1.2.3", "n": 20150101}
MEETINGS = ["2016-01-27", "2016-03-16", "2016-04-27", "2016-06-15", "2016-07-27"]
EVENTS = {"2016-01-27": 1, "2016-03-16": 2, "2016-04-27": 3, "2016-06-15": 4}
PARTS = {"a": "2015-01-01", "b": "2018-07-02", "c": "2018-07-02", "d": "2020-01-01"}
YEARS = (lambda x: x)([0, 1, 2])
'''


def load(text: str, mover: Mover, folder: Path):
    p = folder / "script.py"
    p.write_text(text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("moved", p, loader=MovedLoader("moved", str(p), mover))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        mover = Mover(SCRIPT, FIRST, LAST)
        assert mover.report == {"from": ["2015-01-01", "2020-01-01"], "to": ["2024-12-01", "2026-12-02"], "dates": 3}
        m = load(SCRIPT, mover, folder)
        assert (m.START, m.END, m.STAMP) == ("2024-12-01", "20261202", "2024-12-01 08:00:00"), (m.START, m.END, m.STAMP)
        share = (pd.Timestamp("2018-07-02") - pd.Timestamp("2015-01-01")) / (pd.Timestamp("2020-01-01") - pd.Timestamp("2015-01-01"))
        want = pd.Timestamp("2024-12-01") + (pd.Timestamp("2026-12-02") - pd.Timestamp("2024-12-01")) * share
        assert m.SPLIT == datetime.datetime(want.year, want.month, want.day, 9, 30)
        assert m.CONFIG["fromdate"] == datetime.datetime(2024, 12, 1) and m.CONFIG["todate"] == datetime.date(2026, 12, 2)
        assert (m.PARTS["a"], m.PARTS["b"], m.PARTS["d"]) == ("2024-12-01", str(want.date()), "2026-12-02")
        assert m.CONFIG["n"] == 20150101 and m.MEETINGS[0] == list(m.EVENTS)[0] == "2016-01-27" and "2015-01-01" in m.__doc__

        text = "import pandas as pd\ns = pd.Series(1, pd.date_range('2024-12-01', '2026-12-02'))\n"
        cut = "a = s.loc['2012':'2015-06']\nb = s['2015-07':'2016']\n"
        mover = Mover(cut, FIRST, LAST)
        spec = compile(mover.change(__import__("ast").parse(cut)), "x", "exec")
        names = {}
        exec(text, names)
        exec(spec, names)
        n, a, b = len(names["s"]), len(names["a"]), len(names["b"])
        assert a + b in (n, n + 1) and abs(a / n - 0.7) < 0.01, (n, a, b)      # 3.5 of 5 years stay 70 %

        # parts open to one side: the split keeps a part behind it, before it, and an epoch is no window date
        day = pd.Timedelta(days=1)
        for text, share in (
                ("START = '2018-12-02'\nSPLIT = '2022-12-02'\ntest = df[df.index >= SPLIT]\n", 0.5),
                ("START = '2018-12-02'\nSPLIT = '2022-12-02'\ntest = df.loc[pd.Timestamp(SPLIT):]\n", 0.5),
                ("def f(split='2022-12-02', start='2018-12-02'):\n    return df[df['date'] > split]\n", 0.5),
                ("CFG = {'start': '2018-12-02', 'split': '2022-12-02'}\ntest = df[df.index > CFG['split']]\n", 0.5),
                ("get(start='2018-12-02', end=datetime.now())\nSPLIT = '2022-12-02'\n", 0.5),
                ("SPLIT, EPOCH = '2022-12-02', datetime(1970, 1, 1)\na, b = df[:'2022-12-02'], df['2022-12-02':]\n", 0.5),
                ("SPLIT = '2020-12-02'\nEND = '2022-12-02'\na, b = df[df.index < SPLIT], df[SPLIT:END]\n", 0.5),
                ("START = '2018-12-02'\nSPLIT = '2022-12-02'\nname = datetime.now()\n", 1.0),
                ("A, B = '2018-12-02', '2022-12-02'\nstart_time = datetime.now()\nend_time = datetime.now()\n", 1.0)):
            mover = Mover(text, FIRST, LAST)
            new = mover.day(pd.Timestamp("2020-12-02" if "SPLIT = '2020" in text else "2022-12-02"))
            want = FIRST.tz_localize(None).normalize() + (LAST - FIRST).round("D") * share
            assert abs(new - want) <= 2 * day, (text, new, want, mover.report)

        for left in ("x = '2015-01-01'\n", "x = '2020-01-01', '2027-01-01'\n", "x = '2025-01-01', '2025-01-10'\n", "x = (", ""):
            assert Mover(left, FIRST, LAST).report is None, left
    print("author's dates: all checks passed")


if __name__ == "__main__":
    main()

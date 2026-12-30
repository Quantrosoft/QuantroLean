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
"""Names of older Python and pandas versions that programs still use (quantrolean_shims/compat.py): typing.io, typing.re, Index.get_loc(key, method=);
the packages of an exchange's days and the settings of a program without its environment, offered in the same place.

  python -I tests/PythonShims/test_old_names.py"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
import pandas as pd  # noqa: E402

from quantrolean_shims import compat  # noqa: E402

FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + name, "" if ok else detail)
    if not ok:
        FAILS.append(name)


plain = pd.DatetimeIndex.get_loc
compat.install("print(frame.index.get_loc(day))")
check("get_loc stays pandas' own where no method is asked", pd.DatetimeIndex.get_loc is plain)
import typing  # noqa: E402

check("typing.io and typing.re", importlib.import_module("typing.io").IO is typing.IO and importlib.import_module("typing.re").Pattern is typing.Pattern)
compat.install("i = frame.index.get_loc(day, method='nearest')")
days, day = pd.DatetimeIndex(["2020-01-01", "2020-01-05", "2020-01-09"]), pd.Timestamp("2020-01-06")
got = [days.get_loc(day, method=m) for m in ("nearest", "pad", "ffill", "backfill")] + [days.get_loc(days[2]), pd.Index([1, 5]).get_loc(4, method="ffill")]
check("get_loc with a method", got == [1, 1, 1, 2, 2, 0], str(got))
try:
    days.get_loc(pd.Timestamp("2019-01-01"), method="ffill")
    check("nothing before the first row is a KeyError", False)
except KeyError:
    check("nothing before the first row is a KeyError", True)
frame = pd.DataFrame({"a": [1, 2, 3]}, days)
check("rows by label work as before", frame.loc["2020-01-05", "a"] == 2 and frame.loc[days[1]:, "a"].tolist() == [2, 3])
try:
    from pydantic_settings import BaseSettings
except ImportError:
    BaseSettings = None
if BaseSettings:
    class Settings(BaseSettings):
        PROJECT_NAME: str
        database_url: str
        alpaca_key: str
        workers: int
        risk: float = .02

    s = Settings()
    check("a class of settings without its author's environment", (s.database_url, s.workers, s.risk, bool(s.PROJECT_NAME and s.alpaca_key)) == ("sqlite://", 1, .02, True), repr(s))
    check("a class that has everything is as it was", Settings(PROJECT_NAME="a", database_url="b", alpaca_key="c", workers=3).workers == 3)
nyse = importlib.import_module("pandas_market_calendars").get_calendar("NYSE").schedule(start_date="2020-07-01", end_date="2020-07-07")
check("[CALENDARS] the days of New York's exchange", [str(d.date()) for d in nyse.index] == ["2020-07-01", "2020-07-02", "2020-07-06", "2020-07-07"], str(nyse))
check("[CALENDARS] holidays knows them too", pd.Timestamp("2020-12-25") in importlib.import_module("holidays").US())
print("all good" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(bool(FAILS))

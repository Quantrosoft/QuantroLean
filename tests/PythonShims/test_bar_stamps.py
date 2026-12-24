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
"""No bar of a longer time frame may be read before it has closed: the hour and daily files of the equities in the Lean
data folder (tools/BotCorpus/lean_bars.py [EQUITY-DAYS]) and the datas of one backtrader run (run_backtrader.py
[CLOSED-FRAMES]).

    python -I tests/PythonShims/test_bar_stamps.py"""
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src" / "Shims" / "Python"), str(ROOT / "tools" / "BotCorpus")]
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import lean_bars  # noqa: E402
import run_lean  # noqa: E402
from quantrolean_shims.run_backtrader import closed_stamps  # noqa: E402

HOURS = [{"start": "04:00:00", "end": "09:30:00", "state": "premarket"}, {"start": "09:30:00", "end": "16:00:00", "state": "market"},
         {"start": "16:00:00", "end": "20:00:00", "state": "postmarket"}]


class Bars:
    """minutes of an index that trades around the clock: the price is the number of minutes since the first one"""

    def __init__(self):
        t = pd.date_range("2024-07-01 22:00", "2024-07-08 21:59", freq="min", tz="UTC")     # a week with 4 July and its early close
        p = 100.0 + np.arange(len(t)) / 100
        self.minute = pd.DataFrame({"date": t, "open": p, "high": p + 0.01, "low": p - 0.01, "close": p, "volume": 1.0})

    def frame(self, sym, tf):
        if tf == "1m":
            return self.minute
        days = self.minute.set_index("date").resample({"1h": "1h", "1d": "1D"}[tf])
        return days.agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna().reset_index()


def rows(path):
    with zipfile.ZipFile(path) as z:
        return [x.split(",") for x in z.read(z.namelist()[0]).decode().splitlines()]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        (out / "market-hours").mkdir()
        week = {d: HOURS for d in ("monday", "tuesday", "wednesday", "thursday", "friday")}
        (out / "market-hours" / "market-hours-database.json").write_text(json.dumps({"entries": {"Equity-usa-[*]": {
            **week, "saturday": [], "sunday": [], "holidays": ["7/4/2024"], "earlyCloses": {"7/3/2024": "13:00:00"}}}}), encoding="utf-8")
        bars = Bars()
        lean_bars.write_ticker(out, bars, "equity", "usa", "spy", "US500", "trade")
        daily, hour = rows(out / "equity/usa/daily/spy.zip"), rows(out / "equity/usa/hour/spy.zip")
        assert [x[0] for x in daily] == ["20240702 00:00", "20240703 00:00", "20240705 00:00", "20240708 00:00"], daily
        ny = bars.minute.set_index(bars.minute["date"].dt.tz_convert("America/New_York"))
        for x, close in zip(daily, ("15:59", "12:59", "15:59", "15:59")):
            day = f"{x[0][:4]}-{x[0][4:6]}-{x[0][6:8]}"
            assert int(x[1]) == round(ny.loc[f"{day} 09:30", "open"].item() * 10000), x
            assert int(x[4]) == round(ny.loc[f"{day} {close}", "close"].item() * 10000), x
        assert [x[0][9:] for x in hour[:7]] == ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00"]
        assert int(hour[0][1]) == int(daily[0][1]) and int(hour[6][4]) == int(daily[0][4]) and len(hour) == 7 + 4 + 7 + 7
        before = (out / "equity/usa/daily/spy.zip").read_bytes()
        minutes = sorted(p.stat().st_mtime_ns for p in (out / "equity/usa/minute/spy").iterdir())
        lean_bars.write_ticker(out, bars, "equity", "usa", "spy", "US500", "trade", only="equity-days")
        assert rows(out / "equity/usa/daily/spy.zip") == daily and len(before)
        assert minutes == sorted(p.stat().st_mtime_ns for p in (out / "equity/usa/minute/spy").iterdir())
        lean_bars.write_ticker(out, bars, "crypto", "coinbase", "btcusd", "BTCUSD", "trade")
        assert rows(out / "crypto/coinbase/daily/btcusd_trade.zip")[1][0] == "20240702 00:00"
        lean_bars.write_ticker(out, bars, "forex", "oanda", "eurusd", "EURUSD", "quote", only="fx-days")      # the corpus' own days, nothing else
        days = bars.frame("EURUSD", "1d")
        got = rows(out / "forex/oanda/daily/eurusd.zip")
        assert [x[0] for x in got] == [f"{d:%Y%m%d %H:%M}" for d in days["date"]]
        assert np.allclose([float(x[4]) for x in got], days["close"], rtol=1e-9)
        assert [p.name for p in (out / "forex/oanda").iterdir()] == ["daily"]
        # [ADD-MARKETS] a share of another bars folder, at its own price and under both of its names
        more = out / "more"
        more.mkdir()
        for tf in ("1m", "1h", "1d"):
            x = bars.frame("", tf)
            np.savez(more / f"NEW_{tf}.npz", time=((x["date"] - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(seconds=1)).to_numpy(),
                     **{k[0]: x[k].to_numpy() + (2000 if k != "volume" else 0) for k in ("open", "high", "low", "close", "volume")})
        (more / "NEW_1m.csv.json").write_text(json.dumps({"symbol": "NEW", "lean": "equity/usa/new,equity/usa/old"}), encoding="utf-8")
        (out / "corpus_manifest.json").write_text(json.dumps([{"type": "equity", "market": "usa", "ticker": "spy", "from": "US500"}]), encoding="utf-8")
        lean_bars.add_markets(out, more, 1)
        for name in ("new", "old"):
            got = rows(out / f"equity/usa/daily/{name}.zip")
            assert [x[0] for x in got] == [x[0] for x in daily] and int(got[0][1]) == int(daily[0][1]) + 2000 * 10000, got
        assert run_lean.corpus_names(str(out), {"old", "spy", "ibm"}) == {"old": "NEW", "spy": "US500"}
        # [EARLIER-DAYS] the later days first and the earlier ones put in front: the same files as from all days at once
        cut = int(pd.Timestamp("2024-07-05", tz="America/New_York").timestamp())
        for name, keep in (("late", lambda t: t >= cut), ("early", lambda t: t < cut)):
            (out / name).mkdir()
            for tf in ("1m", "1h", "1d"):
                with np.load(more / f"NEW_{tf}.npz") as x:
                    np.savez(out / name / f"NEW_{tf}.npz", **{k: x[k][keep(x["time"])] for k in x.files})
            (out / name / "NEW_1m.csv.json").write_text((more / "NEW_1m.csv.json").read_text(encoding="utf-8"), encoding="utf-8")
        two = out / "two"
        shutil.copytree(out / "market-hours", two / "market-hours")
        (two / "corpus_manifest.json").write_text("[]", encoding="utf-8")
        lean_bars.add_markets(two, out / "late", 1)
        lean_bars.earlier_days(two, out / "early", "2024-07-01", 1)
        both = [{p.relative_to(o / "equity/usa").as_posix(): rows(p) for p in (o / "equity/usa").rglob("*.zip") if "new" in p.as_posix()[len(o.as_posix()):]}
                for o in (out, two)]
        assert both[0] == both[1] and len(both[0]) == 10, [sorted(x) for x in both]
        assert json.loads((two / "corpus_manifest.json").read_text())[0]["minute_days"] == 8
        # [SHARE-LIST] one line a day and company, the index ticker with its real dollar volume (a day without one: the day before)
        (out / "dollars.csv").write_text("ticker;date;dollars\nspy;2024-07-02;1000000\nspy;2024-07-05;3000000\n", encoding="ascii")
        lean_bars.share_list(out, str(out / "dollars.csv"))
        folder = out / "equity/usa/fundamental/coarse"
        assert sorted(p.name for p in folder.iterdir()) == [f"{x[0][:8]}.csv" for x in daily]
        for x, money in zip(daily, (1000000, 1000000, 3000000, 3000000)):
            listed = (folder / f"{x[0][:8]}.csv").read_text().splitlines()
            new, spy = ([y for y in listed if y.startswith(t)] for t in ("NEW 2T,NEW,", "SPY 2T,SPY,"))
            assert len(new) == len(spy) == 1 and len(listed) == 2, listed
            f = spy[0].split(",")
            assert float(f[2]) == int(x[4]) / 10000 and int(f[4]) == money and int(f[3]) == round(money / float(f[2])) and f[5] == "False", f
            f = new[0].split(",")
            assert abs(float(f[2]) - int(x[4]) / 10000 - 2000) < 1e-6 and abs(int(f[4]) - float(f[2]) * int(f[3])) <= float(f[2]), f
            assert f[5:] == ["True", "1", "1"], f

    low = np.array([100 + k / 48 for k in range(96)])       # the half hours of two days
    assert np.allclose(closed_stamps(np.array([100.0, 101.0]), low, "1d", "30m"), [100 + 47 / 48, 101 + 47 / 48])
    cut = low[(low < 100.7) | (low > 101.2)]                # no half hours in the first evening
    got = closed_stamps(np.array([100.0, 101.0]), cut, "1d", "30m")
    assert got[0] == cut[cut < 101].max() and np.isclose(got[1], 101 + 47 / 48)
    assert np.allclose(closed_stamps(np.array([90.0]), low, "1d", "30m"), [90 + 47 / 48])      # a day without any
    print("bar stamps: all checks passed")


if __name__ == "__main__":
    main()

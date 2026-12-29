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
"""The words of vectorbtpro on QuantroLean's vectorbt [PRO-WORDS], against trades reckoned by hand on ten daily bars.

  python -I -B test_vectorbtpro.py

[MORE-STOPS] the trailing stop beside a fixed one, its start, the longest holding time; [PARAM-COLUMNS]; [AUTO-CASH]; stops in percent of a
hundred, as a distance and as a price; the next open; long and short signals of their own; an hour's price on quarter hours without looking
ahead; windows [WINDOWS]; a script with several saved coins [SEVERAL-COINS] in the worker, whose compiled functions load before the sandbox."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

SHIMS = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
sys.path.insert(0, str(SHIMS))
import vectorbtpro as vbt  # noqa: E402

SCRIPT = """
import vectorbtpro as vbt
from vectorbtpro import *

data = vbt.BinanceData.from_parquet('prices/all_coins')
assert len(data.symbols) > 1
best = data.returns.idxmax(axis=1).shift(1)
entries = pd.DataFrame({s: best == s for s in data.symbols})

@njit
def grow(x):
    return vbt.nb.rolling_mean_1d_nb(x, 5)

assert grow(data.close.iloc[:, 0].to_numpy()).shape == (len(data.index),)
pf = vbt.PF.from_signals(data, long_entries=entries, long_exits=~entries, td_stop=20, fees=0.001, freq='1h')
print(pf.sharpe_ratio, pf.trades.win_rate)
"""


def trades(pf) -> list:
    r = pf.trades.records_readable
    start = pd.Timestamp("2024-01-01")
    return [((a - start).days, (b - start).days, round(float(p), 4), round(float(q), 4), d) for a, b, p, q, d in
            zip(r["Entry Index"], r["Exit Index"], r["Avg Entry Price"], r["Avg Exit Price"], r["Direction"])]


def main() -> None:
    index = pd.date_range("2024-01-01", periods=10, freq="D")
    o = pd.Series([100, 100, 104, 109, 112, 108, 105, 103, 101, 99.0], index=index)
    h = pd.Series([101, 105, 110, 114, 113, 109, 106, 104, 102, 100.0], index=index)
    lo = pd.Series([99, 99, 103, 108, 106, 104, 102, 100, 98, 97.0], index=index)
    c = pd.Series([100, 104, 109, 112, 108, 105, 103, 101, 99, 98.0], index=index)
    first = pd.Series([True] + [False] * 9, index=index)
    never = pd.Series(False, index=index)
    data = vbt.Data.from_data(pd.DataFrame({"Open": o, "High": h, "Low": lo, "Close": c, "Volume": 1.0}))

    def run(entries=first, exits=never, **named):
        return trades(vbt.PF.from_signals(data, entries=entries, exits=exits, freq="1D", **named))

    # bought at 100; the best price before the bar is 114 when the low of day 4 (106) falls through 114 * 0.95 = 108.3
    assert run(tsl_stop=0.05) == [(0, 4, 100.0, 108.3, "Long")], run(tsl_stop=0.05)
    assert run(tsl_stop=0.05, tsl_th=0.10) == [(0, 4, 100.0, 108.3, "Long")]        # it starts once 110 is reached
    assert run(tsl_stop=0.05, tsl_th=0.15)[0][1:4] == (9, 100.0, 98.0)              # 115 is never reached: held to the last close
    assert run(td_stop=3) == run(td_stop="3 days") == [(0, 3, 100.0, 112.0, "Long")]
    assert run(tp_stop=8, delta_format="percent100") == run(tp_stop=0.08) == [(0, 2, 100.0, 108.0, "Long")]
    assert run(tp_stop=8.0, delta_format="absolute") == [(0, 2, 100.0, 108.0, "Long")]
    assert run(sl_stop=0.01, tsl_stop=0.05)[0][1:4] == (1, 100.0, 99.0)             # the nearer of the two
    assert run(price="nextopen", td_stop=2) == [(1, 3, 100.0, 112.0, "Long")]
    pf = vbt.PF.from_signals(c, short_entries=c == 112, short_exits=c == 101, long_entries=first, long_exits=c == 109, open=o, high=h, low=lo)
    assert trades(pf) == [(0, 2, 100.0, 109.0, "Long"), (3, 7, 112.0, 101.0, "Short")], trades(pf)

    pf = vbt.PF.from_signals(data, first, never, tp_stop=vbt.Param([0.02, 0.08]), td_stop=vbt.Param([3, 5]), size=1, init_cash="auto")
    assert pf.total_profit.to_dict() == {(0.02, 3): 2.0, (0.02, 5): 2.0, (0.08, 3): 8.0, (0.08, 5): 8.0}, pf.total_profit
    assert list(pf.total_profit.index.names) == ["tp_stop", "td_stop"] and (pf.init_cash == 100).all()

    quarter = pd.date_range("2024-01-01", periods=12, freq="15min")
    hour = pd.Series([1.0, 2.0, 3.0], index=pd.date_range("2024-01-01", periods=3, freq="h"))
    seen = hour.vbt.realign_closing(quarter, freq="15m").tolist()       # the bar of 0:00 has closed when the quarter of 0:45 closes
    assert np.isnan(seen[:3]).all() and seen[3:7] == [1.0] * 4 and seen[7:11] == [2.0] * 4 and seen[11] == 3.0, seen
    assert hour.vbt.realign_opening(quarter).tolist() == [1.0] * 4 + [2.0] * 4 + [3.0] * 4

    cut = vbt.Splitter.from_n_rolling(index, n=3, length=6, split=0.5, set_labels=["train", "test"])
    assert cut.take(c)[(2, "test")].tolist() == [101, 99, 98] and cut.take(c, into="reset_stacked").shape == (3, 6)
    assert [s.stop - s.start for s in vbt.Splitter.from_rolling(index, 4, split=0.5).splits.iloc[:, 1]] == [2] * 4

    @vbt.parameterized(merge_func="concat")
    def last(x, n, k=1):
        return x.iloc[-n] * k
    assert last(c, vbt.Param([1, 2]), k=vbt.Param([1, 10])).tolist() == [98, 980, 99, 990]

    r = np.array([np.nan, 0.10, -0.05, 0.02, -0.01])
    f = vbt.ret_nb
    assert abs(f.total_return_1d_nb(r) - (1.1 * 0.95 * 1.02 * 0.99 - 1)) < 1e-12
    assert abs(f.max_drawdown_1d_nb(r) + 0.05) < 1e-12        # 1.02 * 0.99 stays above 1
    assert abs(f.omega_ratio_1d_nb(r) - 0.12 / 0.06) < 1e-12 and abs(f.sharpe_ratio_1d_nb(r, 1.0) - np.mean(r[1:]) / np.std(r[1:])) < 1e-12
    assert abs(f.sortino_ratio_1d_nb(r, 1.0) - np.mean(r[1:]) / np.sqrt((0.05 ** 2 + 0.01 ** 2) / 4)) < 1e-12

    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "rotation.py").write_text(SCRIPT, encoding="utf-8")
        run_it = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SHIMS / "quantrolean_shims" / "run_vectorbt.py"), "--file",
                                 str(Path(folder) / "rotation.py"), "--run-dir", str(Path(folder) / "out"), "--max-bars", "1500"], capture_output=True, text=True)
        out = json.loads((Path(folder) / "out" / "result.json").read_text(encoding="utf-8"))
        assert out["status"] == "ok" and not out.get("main_error"), (out, run_it.stderr[-500:])
        cols = out["results"][0]["columns"]
        assert len(cols) > 1 and all(c["trades"] > 5 for c in cols), cols
    print("all good")


if __name__ == "__main__":
    main()

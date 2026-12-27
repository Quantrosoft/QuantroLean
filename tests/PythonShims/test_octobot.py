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
"""Checks of the OctoBot layer (quantrolean_shims/octobot_names.py, run_octobot.py) on bars and evaluators made up here: notes against the same rule
reckoned in plain Python, fills against prices worked out by hand, the added tulipy functions against the check values their project publishes.

  python tests/PythonShims/test_octobot.py"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIMS = ROOT / "src" / "Shims" / "Python"
sys.path.insert(0, str(SHIMS))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from quantrolean_shims import indicator_packages  # noqa: E402
from quantrolean_shims import octobot_names as names  # noqa: E402

indicator_packages.install()
names.install()
import octobot_commons.constants as constants  # noqa: E402
import octobot_commons.data_util as data_util  # noqa: E402
import octobot_commons.enums as enums  # noqa: E402
import octobot_evaluators.evaluators as evaluators  # noqa: E402
import octobot_evaluators.util as evaluators_util  # noqa: E402
import octobot_trading.api as trading_api  # noqa: E402
import tulipy  # noqa: E402

bad = []


def check(name, good, more=""):
    print(("ok    " if good else "FAIL  ") + name + (f"  {more}" if more and not good else ""))
    if not good:
        bad.append(name)


def bars_of(o, h=None, lo=None, c=None):
    o = np.array(o, float)
    c = np.append(o[1:], o[-1]) if c is None else np.array(c, float)
    h = np.maximum(o, c) + 1 if h is None else np.array(h, float)
    lo = np.minimum(o, c) - 1 if lo is None else np.array(lo, float)
    return {"time": np.arange(len(o)) * 3600.0, "o": o, "h": h, "l": lo, "c": c, "v": np.ones(len(o)) * 5}


# --- what an evaluator says
class Above(evaluators.TAEvaluator):
    """a note for the close against its average, as an evaluator of the platform is written"""

    def __init__(self, tentacles_setup_config):
        super().__init__(tentacles_setup_config)
        self.length = None

    def init_user_inputs(self, inputs):
        self.length = self.UI.user_input("length", enums.UserInputTypes.INT, 5, inputs, min_val=1, title="Length")

    async def ohlcv_callback(self, exchange, exchange_id, cryptocurrency, symbol, time_frame, candle, inc_in_construction_data):
        close = trading_api.get_symbol_close_candles(self.get_exchange_symbol_data(exchange, exchange_id, symbol), time_frame, include_in_construction=inc_in_construction_data)
        await self.evaluate(cryptocurrency, symbol, time_frame, close, candle)

    async def evaluate(self, cryptocurrency, symbol, time_frame, close, candle):
        self.eval_note = constants.START_PENDING_EVAL_NOTE
        if len(close) >= self.length:
            assert candle[enums.PriceIndexes.IND_PRICE_CLOSE.value] == close[-1]
            self.eval_note = 1 if close[-1] > tulipy.sma(close, self.length)[-1] else -1
        await self.evaluation_completed(cryptocurrency, symbol, time_frame, eval_time=evaluators_util.get_eval_time(full_candle=candle, time_frame=time_frame))


rng = np.random.default_rng(3)
walk = bars_of(np.round(1000 + np.cumsum(rng.normal(0, 8, 900)), 2))
c = walk["c"]
own = [None] * 4 + [1.0 if c[i] > c[i - 4:i + 1].mean() else -1.0 for i in range(4, len(c))]
said, last = names.notes(Above, walk, "1h")
check("a note at the close of each bar, from the bars up to it", said == own and last == len(c), [i for i in range(len(c)) if said[i] != own[i]][:5])
longer = {k: np.append(v, v[-1] * 3) for k, v in walk.items()}
check("a later bar changes no earlier note", names.notes(Above, longer, "1h")[0][:-1] == own)
names.settings_of, before = lambda cls: {"length": 9}, names.settings_of
own9 = [None] * 8 + [1.0 if c[i] > c[i - 8:i + 1].mean() else -1.0 for i in range(8, len(c))]
check("a published setting goes before the default", names.notes(Above, walk, "1h")[0] == own9)
names.settings_of = before


class Sums(evaluators.TAEvaluator):
    def __init__(self):
        super().__init__()

    async def ohlcv_callback(self, exchange, exchange_id, cryptocurrency, symbol, time_frame, candle, inc_in_construction_data):
        self.set_eval_note(0.4 if candle[1] < 104 else -0.7)
        await self.evaluation_completed(cryptocurrency, symbol, time_frame)


class Live(evaluators.RealTimeEvaluator):
    async def ohlcv_callback(self, exchange, exchange_id, cryptocurrency, symbol, time_frame, candle):
        volume = self.get_symbol_candles(exchange, exchange_id, symbol, time_frame).get_symbol_volume_candles(3)
        await self.evaluation_completed(cryptocurrency, symbol, time_frame, eval_note=len(volume) / 10)


class Yes(Live):
    async def ohlcv_callback(self, exchange, exchange_id, cryptocurrency, symbol, time_frame, candle):
        self.eval_note = True
        await self.evaluation_completed(cryptocurrency, symbol, time_frame)


class Asks(Live):
    async def ohlcv_callback(self, exchange, exchange_id, cryptocurrency, symbol, time_frame, candle):
        import asyncio
        await asyncio.sleep(0)
        for _ in range(1000):
            await asyncio.sleep(0)


up = bars_of([100, 101, 102, 103, 104, 105])
check("set_eval_note adds up within -1 and 1; built without an argument", np.allclose(names.notes(Sums, up, "1h")[0], [0.4, 0.8, 1, 1, 0.3, -0.4]), names.notes(Sums, up, "1h")[0])
check("a real-time evaluator is asked at the closes", np.allclose(names.notes(Live, up, "1h")[0], [0.1, 0.2, 0.3, 0.3, 0.3, 0.3]))
check("yes or no is no direction", names.notes(Yes, up, "1h")[0] == [None] * 6)
try:
    names.notes(Asks, up, "1h")
    check("waiting for an answer from outside fails", False)
except ConnectionError:
    check("waiting for an answer from outside fails", True)

# --- what is traded
flat = bars_of([100, 102, 104, 103, 101, 99, 98, 100])
r = names.trade(flat, [None, -0.16, -1.0, -0.15, 0.149, 0.15, 0.9, -0.5], 8)
check("the published thresholds at half the risk, the fill at the next open, the state held in between", [(i, round(q, 9), px) for i, q, px in r["fills"]]
      == [(2, round(10000 / 104, 9), 104.0), (6, round(-10000 / 104, 9), 98.0), (6, round(-10000 / 98, 9), 98.0)], r["fills"])
own = 10000 + 10000 / 104 * (98 - 104) - 10000 / 98 * (100 - 98)
check("the account at the last close", abs(r["values"][-1] - own) < 1e-9 and r["held"] < 0, (r["values"][-1], own))
check("the worst price of a bar in the account", abs(r["worst"][3] - (10000 + 10000 / 104 * (flat["l"][3] - 104))) < 1e-9)
dips = bars_of([100, 90, 80, 85, 84, 100], h=[101, 91, 86, 86, 85, 101], lo=[89, 79, 79, 83, 83, 99])
r = names.trade(dips, [{"price_weight": 1, "volume_weight": 1}, {"price_weight": 3, "volume_weight": 3}, None, None, None, None], 6)
q1, q2 = 5000 / 90, 5000 / 80
check("purchases on dips with shares of the money left, sold at the prices of their weights", np.allclose(r["fills"], [(1, q1, 90), (2, q2, 80), (5, -q1, 100), (5, -q2, 100)]) and r["adds"] == 1 and abs(r["held"]) < 1e-9, r["fills"])
r = names.trade(dips, [None, {"price_weight": 1, "volume_weight": 1}, None, None, None, None], 6)
check("a goal within the bar of the purchase", np.allclose(r["fills"], [(2, 62.5, 80), (2, -62.5, 83.2)]), r["fills"])

# --- the added functions: their project's published check values
p = [81.59, 81.06, 82.87, 83.00, 83.61, 83.15, 82.84, 83.99, 84.55, 84.36, 85.53, 86.54, 86.89, 87.77, 87.29]
hi = [82.15, 81.89, 83.03, 83.30, 83.85, 83.90, 83.33, 84.30, 84.84, 85.00, 85.90, 86.58, 86.98, 88.00, 87.87]
lo = [81.29, 80.64, 81.31, 82.65, 83.07, 83.11, 82.49, 82.30, 84.15, 84.11, 84.03, 85.39, 85.76, 87.17, 87.01]
v = [5653100, 6447400, 7690900, 3831400, 4455100, 3798000, 3936200, 4732000, 4841300, 3915300, 6830800, 6694100, 5293600, 7985800, 4807900]
p, hi, lo, v = (np.array(x, float) for x in (p, hi, lo, v))
check("kama", np.allclose(tulipy.kama(p, 5), [83.610, 83.560, 83.452, 83.506, 83.647, 83.686, 84.126, 85.026, 85.690, 86.447, 86.673], atol=1.1e-3))
check("linreg", np.allclose(tulipy.linreg(p, 5), [83.622, 83.722, 83.112, 83.560, 84.172, 84.604, 85.404, 86.210, 86.946, 87.854, 87.754], atol=1.1e-3))
check("vwma", np.allclose(tulipy.vwma(p, v, 5)[:6], [82.332, 82.610, 83.070, 83.354, 83.682, 83.822], atol=1.1e-3))
check("kvo", np.allclose(tulipy.kvo(hi, lo, p, v, 2, 5)[:7], [0, 80292599.241, 121572746.633, 117732669.219, -5942017.641, -71041561.798, 34448275.848], rtol=1e-6))
s, rsi = tulipy.stochrsi(p, 5), tulipy.rsi(p, 5)
check("stochrsi: where the RSI stands among its last ones", len(s) == 6 and np.allclose(s, [(rsi[i] - rsi[i - 4:i + 1].min()) / np.ptp(rsi[i - 4:i + 1]) for i in range(4, len(rsi))]))
check("wma, dpo", np.allclose(tulipy.wma(p, 5)[0], (p[:5] * [1, 2, 3, 4, 5]).sum() / 15) and np.allclose(tulipy.dpo(p, 5)[0], p[1] - p[:5].mean()))
check("the platform's helpers", data_util.drop_nan(np.array([1, np.nan, 2])).tolist() == [1, 2] and np.allclose(data_util.normalize_data(np.array([1.0, 2, 3])), [-0.5, 0, 0.5]) and enums.TimeFramesMinutes[enums.TimeFrames("4h")] == 240)

# --- through the worker
with tempfile.TemporaryDirectory() as folder:
    run = Path(folder)
    (run / "bars").mkdir()
    for m in ("BTCUSD", "US500"):
        for tf in ("1h", "1d"):
            np.savez(run / "bars" / f"{m}_{tf}.npz", **{k: walk[k].astype("int64") + 1600000000 if k == "time" else walk[k] for k in walk})
    text = Path(__file__).read_text(encoding="utf-8")
    body = text[text.index("class Above("):text.index("rng = np.random")] + text[text.index("class Yes("):text.index("class Asks(")].replace("(Live)", "(evaluators.RealTimeEvaluator)")
    (run / "s.py").write_text("import tulipy\nimport octobot_commons.constants as constants\nimport octobot_commons.enums as enums\nimport octobot_evaluators.evaluators as evaluators\n"
                              "import octobot_evaluators.util as evaluators_util\nimport octobot_trading.api as trading_api\n\n\n" + body, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(SHIMS / "quantrolean_shims" / "run_octobot.py"), "--file", str(run / "s.py"), "--run-dir", str(run / "out"), "--bars", str(run / "bars"), "--markets", "BTCUSD,US500",
                        "--timeframes", "1h", "--trades", "--equity"], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    r = json.loads((run / "out" / "result.json").read_text(encoding="utf-8"))
    own = names.trade(walk, names.notes(Above, walk, "1h")[0], len(c))
    got = r.get("results", [])
    check("a file through the worker, on each market", r["status"] == "ok" and [(q["class"], q["symbol"], q["timeframe"]) for q in got] == [("Above", "BTCUSD", "1h"), ("Above", "US500", "1h")] and r["silent"] == {"Yes": {"msg": "no note"}}, (p.stderr[-300:], r))
    check("its trades are those of the notes", got and got[0]["orders"] == len(own["fills"]) and got[0]["trades"] > 50 and abs(sum(t[5] for t in got[0]["trade_list"]) + own["held"] * (c[-1] - own["fills"][-1][2]) + 10000 - own["values"][-1]) < 1e-3)
    high = np.maximum.accumulate(np.maximum(own["values"], 10000.0))
    check("its largest fall of the account", got and abs(got[0]["equity_dd"] - max(high - np.minimum(own["values"], own["worst"]))) < 1e-5)
print("all cases as measured" if not bad else f"{len(bad)} BAD: {bad}")
sys.exit(1 if bad else 0)

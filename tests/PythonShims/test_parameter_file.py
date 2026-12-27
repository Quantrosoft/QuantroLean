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
"""The files beside a freqtrade strategy: <strategy file>.json with the values an optimisation found goes before the values in the program
([PARAMETER-FILE], freqtrade/strategy/hyper.py), other settings files lie where the program looks ([SETTINGS-FILES], run_freqtrade.py --data).

  python -I tests/PythonShims/test_parameter_file.py"""
import hashlib
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

SHIM = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
FAILS = []
CODE = '''import json
from pathlib import Path
from freqtrade.strategy import DecimalParameter, IntParameter, IStrategy


class Turns(IStrategy):
    timeframe = "1h"
    minimal_roi = {"0": 10}
    stoploss = -0.9
    buy_params = {"every": 40, "kept": 7}
    every = IntParameter(2, 100, default=60, space="buy")
    kept = IntParameter(1, 10, default=1, space="buy")
    wait = IntParameter(2, 100, default=30, space="sell")
    fixed = DecimalParameter(0.0, 1.0, default=0.5, space="sell", load=False)

    def populate_indicators(self, frame, metadata):
        here = Path(self.config["user_data_dir"]) / "limits.json"
        limits = json.loads(here.read_text()) if here.exists() else {}
        frame["row"] = range(len(frame))
        frame["told"] = str([self.every.value, self.kept.value, self.wait.value, float(self.fixed.value), self.stoploss, self.trailing_stop, limits.get("most")])
        raise_if(self, frame)
        return frame

    def populate_entry_trend(self, frame, metadata):
        frame.loc[frame["row"] % self.every.value == 0, "enter_long"] = 1
        return frame

    def populate_exit_trend(self, frame, metadata):
        frame.loc[frame["row"] % self.every.value == self.wait.value, "exit_long"] = 1
        return frame


def raise_if(strategy, frame):
    print("TOLD", frame["told"].iloc[0], strategy.minimal_roi)
'''
FOUND = {"strategy_name": "Turns", "params": {"buy": {"every": 20}, "sell": {"wait": 5, "fixed": 0.9}, "roi": {"0": 5}, "stoploss": {"stoploss": -0.5},
                                             "trailing": {"trailing_stop": False}, "max_open_trades": {"max_open_trades": 3}}, "ft_stratparam_v": 1}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + name, "" if ok else detail)
    if not ok:
        FAILS.append(name)


def run(d: Path, name: str, files: dict) -> dict:
    """the strategy with files beside it in its repository; what the worker wrote, and what the program said"""
    code = CODE + f"# {name}" + chr(10)
    home, data = d / name, d / name / "data"
    (home / "run").mkdir(parents=True)
    (data / "bots").mkdir(parents=True)
    file = home / "strategy.py"
    file.write_bytes(code.encode())
    blobs = {}
    for path, body in files.items():
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        key = hashlib.sha1(raw).hexdigest()
        (data / "blobs" / key[:2]).mkdir(parents=True, exist_ok=True)
        (data / "blobs" / key[:2] / key).write_bytes(raw)
        blobs[path] = key
    (data / "bots" / (hashlib.sha256(code.encode()).hexdigest() + ".json")).write_text(json.dumps({"path": "user_data/strategies/Turns.py", "files": blobs}))
    p = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SHIM / "quantrolean_shims" / "run_freqtrade.py"), "--file", str(file), "--run-dir", str(home / "run"),
                        "--bars", str(d / "bars"), "--data", str(data), "--trades"], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    r = json.loads((home / "run" / "result.json").read_text(encoding="utf-8"))
    r["said"] = next((x[5:] for x in p.stdout.splitlines() if x.startswith("TOLD ")), p.stderr[-300:])
    return r


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "bars").mkdir()
        t = np.arange(1735689600, 1735689600 + 3600 * 1500, 3600)
        c = 90000 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.001, len(t))))
        o = np.r_[90000.0, c[:-1]]
        np.savez(d / "bars" / "BTCUSD_1h.npz", time=t, o=o, h=np.maximum(o, c) * 1.0005, l=np.minimum(o, c) * 0.9995, c=c, v=np.full(len(t), 100.0))
        (d / "bars" / "BTCUSD_1h.csv.json").write_text(json.dumps({"symbol": "BTCUSD", "timeframe": "1h", "source": "made up"}))
        cases = {"alone": {}, "found": {"user_data/strategies/Turns.json": FOUND}, "other": {"user_data/strategies/Turns.json": FOUND | {"strategy_name": "Turned"}},
                 "elsewhere": {"user_data/hyperopts/Turns.json": FOUND, "user_data/limits.json": {"most": 4}, "*best/limits.json": {"most": 9}}, "broken": {"user_data/strategies/Turns.json": b"{not json"}}
        with ThreadPoolExecutor(5) as ex:
            got = dict(zip(cases, ex.map(lambda k: run(d, k, cases[k]), cases)))
    own = "[40, 7, 30, 0.5, -0.9, False, None] {'0': 10}"
    one = {k: (r.get("results") or [{}])[0] for k, r in got.items()}
    for k, r in got.items():
        check(f"{k} runs", r.get("status") == "ok" and (one[k].get("trades") or 0) > 20, str(r)[:600])
    check("the program's own values", got["alone"]["said"] == own and "parameters_file" not in one["alone"], got["alone"]["said"])
    check("the file goes before them, what it leaves out stays, load=False stays", got["found"]["said"] == "[20, 7, 5, 0.5, -0.5, False, None] {'0': 5}", got["found"]["said"])
    check("the result names the spaces", one["found"].get("parameters_file") == sorted(FOUND["params"]), str(one["found"].get("parameters_file")))
    check("the trades follow the file", one["found"]["trades"] > 1.8 * one["alone"]["trades"], str((one["found"]["trades"], one["alone"]["trades"])))
    check("a file for another strategy counts for nothing", got["other"]["said"] == own, got["other"]["said"])
    check("nor one from another folder; settings of user_data are found", got["elsewhere"]["said"] == own.replace("None", "4"), got["elsewhere"]["said"])
    check("nor one that is no JSON", got["broken"]["said"] == own, got["broken"]["said"])
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()

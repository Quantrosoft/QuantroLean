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
"""jesse.services.trading_hours of the shim against a jesse install: valid and invalid schedules (overnight windows,
closed dates, overrides, daylight saving in three time zones, each ValueError text), asked for single moments and for
a candles array.

usage: py -3.13 -I trading_hours_vs_reference.py <folder holding a jesse install>"""
import json
import subprocess
import sys
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parents[3]
SPECS = [
    {'timezone': 'America/New_York', 'hours': {'Mon-Fri': '09:30-16:00'}},
    {'timezone': 'America/New_York', 'hours': {'Sun-Thu': '18:00-17:00', 'Fri': ['00:00-12:00', '13:00-17:00']},
     'closed': ['2025-11-27', '2025-12-25'], 'overrides': {'2025-11-28': '09:30-13:00'}},
    {'timezone': 'Europe/Berlin', 'hours': {'Mon,Wed,Fri': '22:00-02:00', 'Sat': '00:00-24:00'}},
    {'timezone': 'Asia/Tokyo', 'hours': {'Fri-Mon': '08:00-15:00'}},
    {'timezone': 'Nowhere/City', 'hours': {'Mon': '09:00-10:00'}},
    {'timezone': 'UTC', 'hours': {'Mon': '09:00-09:00'}},
    {'timezone': 'UTC', 'hours': {'Mon-Fri': '09:00-10:00', 'Fri': '11:00-12:00'}},
    {'timezone': 'UTC', 'hours': {'Mon': '9:0-10'}},
    {'timezone': 'UTC', 'hours': {}},
    {'timezone': 'UTC', 'hours': {'Mon': '09:00-10:00'}, 'extra': 1},
    {'timezone': 'UTC', 'hours': {'Xyz': '09:00-10:00'}},
]


def one_engine(folder: str) -> list:
    import numpy as np
    sys.path.insert(0, folder)
    from jesse.services import trading_hours as th
    rng = np.random.default_rng(5)
    ts = np.sort((1_735_689_600_000 + rng.integers(0, 400 * 86_400_000, 3000) // 60_000 * 60_000).astype(np.int64))
    candles = np.column_stack([ts, rng.normal(size=(len(ts), 5))])
    out = []
    for spec in SPECS:
        try:
            out.append({"one": [th.is_in_trading_hours(int(t), spec) for t in ts[:800]],
                        "many": th.filter_candles(candles, spec)[:, 0].astype(np.int64).tolist()})
        except Exception as e:  # noqa: BLE001
            out.append({"error": repr(e)})
    out.append(th.filter_candles(candles, None) is candles)
    return out


def main() -> int:
    if sys.argv[1] == "--engine":
        print(json.dumps(one_engine(sys.argv[2])))
        return 0
    runs = [json.loads(subprocess.run([sys.executable, "-I", __file__, "--engine", folder], capture_output=True,
                                      text=True, check=True).stdout) for folder in (sys.argv[1], str(SHIM_ROOT))]
    bad = 0
    for i, (ref, shim) in enumerate(zip(*runs)):
        what = ref.get("error") or f"{len(ref['many'])} candles inside" if isinstance(ref, dict) else ref
        print(f"{'equal' if ref == shim else 'DIFF '} case {i}: {what}")
        bad += ref != shim
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

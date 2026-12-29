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
"""MetaTrader programs that take the time from pandas: Timestamp.now(), "today" and a bare time of day are of the simulated terminal's day (run_mt5_present.py)."""
import calendar
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
BOT = """
import time
import pandas as pd
import MetaTrader5 as mt5
mt5.initialize()
for turn in range(4):
    now, bars = pd.Timestamp.now(tz="UTC"), pd.DataFrame(mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_H1, 0, 5))
    print("NOW", now.strftime("%Y-%m-%d %H"), pd.to_datetime("today").strftime("%Y-%m-%d"), pd.Timestamp("09:15").strftime("%Y-%m-%d %H:%M"), len(bars))
    if now.year == 2026 and now >= pd.Timestamp("2026-01-05 11:00", tz="UTC") and not mt5.positions_total():
        ask = mt5.symbol_info_tick("XAUUSD").ask
        mt5.order_send({"action": mt5.TRADE_ACTION_DEAL, "symbol": "XAUUSD", "volume": 0.1, "type": mt5.ORDER_TYPE_BUY, "price": ask, "deviation": 20, "magic": 7})
        break
    time.sleep(1800)
"""


def main(folder):
    begin = calendar.timegm((2026, 1, 4, 23, 0, 0))
    stamps = begin + 60 * np.arange(3 * 1440, dtype=np.int64)
    price = 100 + np.arange(len(stamps)) * 0.001
    bid = np.stack([price, price + 0.01, price - 0.01, price + 0.001], axis=1)
    np.save(f"{folder}/XAUUSD_t.npy", stamps)
    np.save(f"{folder}/XAUUSD_x.npy", np.hstack([bid, bid + 0.2]))
    np.save(f"{folder}/XAUUSD_v.npy", np.full(len(stamps), 10, dtype=np.int64))
    page = Path(folder, "bot.py")
    page.write_text(BOT, encoding="utf-8", newline="")
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "quantrolean_shims" / "run_mt5_present.py"), "--file", str(page), "--run-dir", folder + "/run", "--quotes", folder,
                        "--start", "2026-01-05", "--end", "2026-01-07", "--trades"], env=dict(os.environ, PYTHONPATH=str(ROOT)), capture_output=True, text=True, timeout=200, stdin=subprocess.DEVNULL, check=False)
    try:
        r = json.loads(Path(folder, "run", "result.json").read_text(encoding="utf-8"))
    except OSError:
        raise SystemExit(f"FAIL no result: {p.stderr[-800:]}") from None
    said = [x for x in Path(folder, "run", "stdout.txt").read_text(encoding="utf-8").splitlines() if x.startswith("NOW")]
    want = ["NOW 2026-01-05 10 2026-01-05 2026-01-05 09:15 5", "NOW 2026-01-05 10 2026-01-05 2026-01-05 09:15 5", "NOW 2026-01-05 11 2026-01-05 2026-01-05 09:15 5"]
    if said[:3] != want or any(int(x.split()[2]) > 23 or x.split()[1] != x.split()[3] for x in said):
        raise SystemExit(f"FAIL {said[:6]} {r.get('status')} {r.get('error')}")
    if [x[:4] for x in r["open_positions"]] != [[begin + 10 * 3600.0, "XAUUSD", "long", 0.1]]:      # 11:00 on the terminal's clock, 09:00 UTC
        raise SystemExit(f"FAIL {r['open_positions']}")
    print("all good")


if __name__ == "__main__":
    began = time.time()
    with tempfile.TemporaryDirectory(prefix="mt5_present_", ignore_cleanup_errors=True) as place:
        main(place)
    print(f"{time.time() - began:.1f} s")

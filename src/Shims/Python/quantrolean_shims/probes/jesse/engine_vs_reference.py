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
"""Run a few small strategies through jesse.research.backtest on made-up 1-minute candles with gaps, once on the
shim and once on a jesse install, and compare trades and metrics value for value.

usage: py -3.13 -I engine_vs_reference.py <folder holding a jesse install>        (driver: runs both, compares)
       py -3.13 -I engine_vs_reference.py --engine <shim|folder> --out <json>     (one engine)
The strategies cover market, limit and stop entries, stop-loss / take-profit in several steps, changes in
update_position, shorts, liquidate(), @cached and a few indicators."""
import json
import os
import subprocess
import sys
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parents[3]


def minutes(seed: int, n: int, gap_every: int):
    import numpy as np
    rng = np.random.default_rng(seed)
    close = 20000 + np.cumsum(rng.normal(0, 12, n))
    opn = np.concatenate(([close[0]], close[:-1])) + rng.normal(0, 3, n)
    high = np.maximum(opn, close) + rng.uniform(0, 15, n)
    low = np.minimum(opn, close) - rng.uniform(0, 15, n)
    t = 1_600_000_000_000 - 1_600_000_000_000 % 86_400_000 + np.arange(n, dtype=np.int64) * 60_000
    keep = np.ones(n, bool)
    if gap_every:
        keep[rng.integers(0, n, n // gap_every)] = False
        keep[:5] = True
    rows = np.column_stack([t, opn, close, high, low, rng.uniform(1, 50, n)])[keep]
    return rows.astype(float)


def strategies():
    import jesse.indicators as ta
    from jesse import utils
    from jesse.strategies import Strategy, cached

    class EmaCross(Strategy):
        @cached
        def fast(self):
            return ta.ema(self.candles, 9)

        @cached
        def slow(self):
            return ta.ema(self.candles, 21)

        def should_long(self):
            return self.fast() > self.slow()

        def should_short(self):
            return self.fast() < self.slow()

        def go_long(self):
            qty = utils.size_to_qty(self.balance * 0.5, self.price)
            self.buy = qty, self.price
            self.stop_loss = qty, self.price - 3 * ta.atr(self.candles)
            self.take_profit = [(qty / 2, self.price + 2 * ta.atr(self.candles)),
                                (qty / 2, self.price + 4 * ta.atr(self.candles))]

        def go_short(self):
            qty = utils.size_to_qty(self.balance * 0.5, self.price)
            self.sell = qty, self.price
            self.stop_loss = qty, self.price + 3 * ta.atr(self.candles)
            self.take_profit = qty, self.price - 3 * ta.atr(self.candles)

    class LimitStop(Strategy):
        def should_long(self):
            return ta.rsi(self.candles, 14) < 45

        def should_short(self):
            return ta.rsi(self.candles, 14) > 60

        def go_long(self):
            qty = utils.size_to_qty(self.balance * 0.3, self.price)
            self.buy = qty, self.price - 10

        def go_short(self):
            qty = utils.size_to_qty(self.balance * 0.3, self.price)
            self.sell = qty, self.price - 8   # below the price: a stop entry

        def should_cancel_entry(self):
            return True

        def on_open_position(self, order):
            self.stop_loss = self.position.qty, self.position.entry_price * (0.99 if self.is_long else 1.01)
            self.take_profit = self.position.qty, self.position.entry_price * (1.006 if self.is_long else 0.994)

        def update_position(self):
            if self.index - self.last_trade_index > 6:
                self.liquidate()

    class Bands(Strategy):
        def should_long(self):
            bb = ta.bollinger_bands(self.candles, 20)
            return self.close < bb.lowerband

        def go_long(self):
            qty = utils.size_to_qty(self.balance * 0.8, self.price)
            self.buy = [(qty / 2, self.price), (qty / 2, self.price * 0.997)]
            self.stop_loss = qty, self.price * 0.985

        def update_position(self):
            dc = ta.donchian(self.candles, 10)
            self.take_profit = self.position.qty, max(dc.middleband, self.price * 1.001)

    return [EmaCross, LimitStop, Bands]


def one_engine(engine: str, out: str) -> None:
    if engine != "shim":
        sys.path.insert(0, engine)
    else:
        sys.path.insert(0, str(SHIM_ROOT))
    import random

    import numpy as np
    import jesse.version
    from jesse import research
    exchange = "Binance Perpetual Futures"
    results = {"version": jesse.version.__version__, "runs": []}
    for seed, tf, gap in ((1, "15m", 37), (2, "1h", 11), (3, "5m", 0), (4, "4h", 23)):
        warm_n = 60 * {"5m": 5, "15m": 15, "1h": 60, "4h": 240}[tf]
        rows = minutes(seed, warm_n + (40 if tf == "4h" else 6) * 1440, gap)
        if gap:   # the warm-up holds no gap: its row count is the number of minutes
            rows = np.concatenate([minutes(seed, warm_n, 0), rows[rows[:, 0] > minutes(seed, warm_n, 0)[-1, 0]]])
        for cls in strategies():
            random.seed(7)
            np.random.seed(7)
            key = f"{exchange}-BTC-USDT"
            config = {"starting_balance": 10000, "fee": 0.0004, "type": "futures", "futures_leverage": 1,
                      "futures_leverage_mode": "cross", "exchange": exchange, "warm_up_candles": 60}
            try:
                r = research.backtest(config, [{"exchange": exchange, "strategy": cls, "symbol": "BTC-USDT",
                                                "timeframe": tf}], [],
                                      {key: {"exchange": exchange, "symbol": "BTC-USDT", "candles": rows[warm_n:]}},
                                      warmup_candles={key: {"exchange": exchange, "symbol": "BTC-USDT",
                                                            "candles": rows[:warm_n]}})
                trades = [{k: v for k, v in t.items() if k not in ("id", "orders", "strategy_name")}
                          for t in r.get("trades") or []]
                orders = [[{k: v for k, v in o.items() if k not in ("id", "trade_id", "session_id",
                                                                     "exchange_id")} for o in t.get("orders") or []]
                          for t in r.get("trades") or []]
                results["runs"].append({"case": f"{seed}-{tf}-{cls.__name__}", "metrics": r["metrics"],
                                        "trades": trades, "orders": orders})
            except Exception as e:  # noqa: BLE001
                import traceback
                results["runs"].append({"case": f"{seed}-{tf}-{cls.__name__}", "error": repr(e)[:300],
                                        "tb": traceback.format_exc()[-1500:]})
    Path(out).write_text(json.dumps(results, default=repr, indent=1), encoding="utf-8")


def compare(a, b, path="") -> list:
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: only in {'reference' if k in a else 'shim'}")
            else:
                out += compare(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length reference {len(a)} shim {len(b)}"]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += compare(x, y, f"{path}[{i}]")
        return out
    if a != b and not (isinstance(a, float) and isinstance(b, float) and a != a and b != b):
        return [f"{path}: reference {a!r} shim {b!r}"]
    return []


def main() -> int:
    if "--engine" in sys.argv:
        one_engine(sys.argv[sys.argv.index("--engine") + 1], sys.argv[sys.argv.index("--out") + 1])
        return 0
    ref_folder = sys.argv[1]
    work = Path(os.environ.get("TEMP", ".")) / "ql_jesse_engine_cmp"
    work.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, engine in (("reference", ref_folder), ("shim", "shim")):
        files[name] = work / f"{name}.json"
        subprocess.run([sys.executable, "-I", __file__, "--engine", engine, "--out", str(files[name])], check=True)
    ref = json.loads(files["reference"].read_text(encoding="utf-8"))
    shim = json.loads(files["shim"].read_text(encoding="utf-8"))
    bad = 0
    for r, s in zip(ref["runs"], shim["runs"]):
        diffs = compare({k: v for k, v in r.items() if k != "tb"}, {k: v for k, v in s.items() if k != "tb"})
        n_trades = len(r.get("trades") or [])
        print(f"{'equal' if not diffs else 'DIFF '} {r['case']}: {n_trades} trades"
              f"{' reference error ' + r['error'] if 'error' in r else ''}")
        for d in diffs[:6]:
            print("     ", d[:300])
        if diffs and "tb" in s:
            print(s["tb"])
        bad += bool(diffs)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

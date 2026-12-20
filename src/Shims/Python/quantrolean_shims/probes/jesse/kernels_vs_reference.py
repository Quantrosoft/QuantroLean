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
"""Compare the jesse shim's indicator kernels (jesse/indicators/_kernels.py) with jesse's compiled kernels, bit for bit.

usage: py -3.13 -I kernels_vs_reference.py <folder holding a jesse install with jesse_rust>
Random-walk candles of several lengths, periods from 2 to 60, plus short series (fewer rows than the period).
Prints one line per kernel: equal / the first differing case. Exit code 1 when any kernel differs."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, sys.argv[1])
import jesse_rust as jr  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "kernels", Path(__file__).resolve().parents[3] / "jesse" / "indicators" / "_kernels.py")
K = importlib.util.module_from_spec(spec)
spec.loader.exec_module(K)


def candles(seed: int, n: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    close = 30000 + np.cumsum(rng.normal(0, 30, n))
    high = close + rng.uniform(0, 40, n)
    low = close - rng.uniform(0, 40, n)
    if n > 10:
        high[5] = low[5] = close[5]   # a flat bar
    return np.ascontiguousarray(np.column_stack([np.arange(n) * 60000.0, close + rng.normal(0, 5, n), close, high,
                                                 low, rng.uniform(1, 9, n)]))


def same(a, b) -> bool:
    if isinstance(a, dict):
        return all(same(a[k], b[k]) for k in a)
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    a = np.atleast_1d(np.asarray(a, dtype=np.float64))
    b = np.atleast_1d(np.asarray(b, dtype=np.float64))
    if a.shape != b.shape:
        return False
    both_nan = np.isnan(a) & np.isnan(b)
    return bool(np.all(both_nan | (a.view(np.int64) == b.view(np.int64))))   # bit for bit, any NaN equals NaN


CASES = [(s, n) for s, n in ((1, 700), (2, 3000), (3, 9), (4, 1), (5, 40))]
PERIODS = (2, 3, 5, 9, 14, 20, 26, 60)


def checks():
    for seed, n in CASES:
        c = candles(seed, n)
        x = c[:, 2].copy()
        for p in PERIODS:
            yield "ema", (lambda: jr.ema(x, p)), (lambda: K.ema(x, p))
            yield "ema_last", (lambda: jr.ema_last(x, p)), (lambda: K.ema_last(x, p))
            yield "sma", (lambda: jr.sma(x, p)), (lambda: K.sma(x, p))
            yield "sma_last", (lambda: jr.sma_last(x, p)), (lambda: K.sma_last(x, p))
            yield "rsi", (lambda: jr.rsi(x, p)), (lambda: K.rsi(x, p))
            yield "rsi_last", (lambda: jr.rsi_last(x, p)), (lambda: K.rsi_last(x, p))
            yield "atr", (lambda: jr.atr(c, p)), (lambda: K.atr(c, p))
            yield "atr_last", (lambda: jr.atr_last(c, p)), (lambda: K.atr_last(c, p))
            yield "wma", (lambda: jr.wma(x, p)), (lambda: K.wma(x, p))
            yield "rma", (lambda: jr.rma(x, p)), (lambda: K.rma(x, p))
            yield "smma", (lambda: jr.smma(x, p)), (lambda: K.smma(x, p))
            yield "linearreg", (lambda: jr.linearreg(x, p)), (lambda: K.linearreg(x, p))
            yield "cmo", (lambda: jr.cmo(x, p)), (lambda: K.cmo(x, p))
            yield "willr", (lambda: jr.willr(c, p)), (lambda: K.willr(c, p))
            yield "donchian", (lambda: jr.donchian(c, p)), (lambda: K.donchian(c, p))
            yield "bollinger_bands", (lambda: jr.bollinger_bands(x, p, 2.0, 1.5)), \
                (lambda: K.bollinger_bands(x, p, 2.0, 1.5))
            yield "bollinger_bands_last", (lambda: jr.bollinger_bands_last(x, p, 2.0, 1.5)), \
                (lambda: K.bollinger_bands_last(x, p, 2.0, 1.5))
            yield "moving_std", (lambda: jr.moving_std(x, p)), (lambda: K.moving_std(x, p))
            yield "di", (lambda: jr.di(c, p)), (lambda: K.di(c, p))
            yield "adx", (lambda: jr.adx(c, p)), (lambda: K.adx(c, p))
            yield "chande long", (lambda: jr.chande(c, p, 3.0, "long")), (lambda: K.chande(c, p, 3.0, "long"))
            yield "chande short", (lambda: jr.chande(c, p, 2.5, "short")), (lambda: K.chande(c, p, 2.5, "short"))
            yield "supertrend", (lambda: jr.supertrend(c, p, 3.0)), (lambda: K.supertrend(c, p, 3.0))
            ma = jr.ema(x, p)
            yield "keltner_inner", (lambda: jr.keltner_inner(ma, c[:, 3].copy(), c[:, 4].copy(), x, p, 2.0)), \
                (lambda: K.keltner_inner(ma, c[:, 3], c[:, 4], x, p, 2.0))
            yield "srsi", (lambda: jr.srsi(x, p, 14, 3, 3)), (lambda: K.srsi(x, p, 14, 3, 3))
            yield "t3 seq", (lambda: jr.t3(c, p, 0.7, "close", True)), (lambda: K.t3(x, p, 0.7, True))
            yield "t3", (lambda: jr.t3(c, p, 0.0, "close", False)), (lambda: K.t3(x, p, 0.0, False))
            if n > 2 * p + 2:
                yield "correlation_cycle", (lambda: jr.correlation_cycle(x, p, 9.0)), \
                    (lambda: K.correlation_cycle(x, p, 9.0))
            yield "shift", (lambda: jr.shift(x, p)), (lambda: K.shift(x, p))
            yield "shift-", (lambda: jr.shift(x, -p)), (lambda: K.shift(x, -p))
        # [SMA-NAN] series with NaN values (a K or D line of an indicator feeds them back into an average)
        holes = [x.copy() for _ in range(3)]
        holes[0][:min(n, 4)] = np.nan
        holes[1][n // 2:n // 2 + 2] = np.nan
        holes[2][-1:] = np.nan
        for xn in holes:
            for p in (2, 3, 5, 14):
                for f in ("sma", "sma_last", "ema", "ema_last", "wma", "rma", "smma", "linearreg", "cmo", "rsi",
                          "rsi_last", "moving_std"):
                    yield f + " nan", (lambda: getattr(jr, f)(xn, p)), (lambda: getattr(K, f)(xn, p))
        for f, s, g in ((12, 26, 9), (5, 35, 5), (3, 10, 16)):
            yield "macd", (lambda: jr.macd(x, f, s, g)), (lambda: K.macd(x, f, s, g))
        yield "alligator", (lambda: jr.alligator(x)), (lambda: K.alligator(x))
        if n >= 80:
            w = np.ascontiguousarray(c[-80:])
            # [ICHIMOKU-WINDOWS] windows that reach before the first candle, displacement 0/1, period 0, negative
            for a in ((9, 26, 52, 26), (20, 30, 120, 60), (9, 26, 52, 29), (9, 26, 52, 30), (80, 26, 52, 2),
                      (81, 26, 52, 2), (9, 90, 52, 10), (1, 1, 1, 1), (1, 1, 1, 2), (9, 26, 52, 0), (0, 26, 52, 26),
                      (9, 0, 52, 26), (9, 26, 0, 26), (9, 26, 52, 81), (9, 26, 52, -1), (-9, 26, 52, 26)):
                yield "ichimoku_cloud", (lambda: jr.ichimoku_cloud(w, *a)), (lambda: K.ichimoku_cloud(w, *a))


def where_differs(want, got) -> str:
    if isinstance(want, dict):
        want, got = [want[k] for k in sorted(want)], [got[k] for k in sorted(want)]
    if not isinstance(want, (tuple, list)) or (len(want) == 2 and isinstance(want[0], str)):
        want, got = [want], [got]
    for part, (a, b) in enumerate(zip(want, got)):
        try:
            a = np.atleast_1d(np.asarray(a, dtype=np.float64))
            b = np.atleast_1d(np.asarray(b, dtype=np.float64))
        except (TypeError, ValueError):
            return f"part {part}: reference {a!r} shim {b!r}"
        if a.shape != b.shape:
            return f"part {part}: shape reference {a.shape} shim {b.shape}"
        bad = np.flatnonzero(~((np.isnan(a) & np.isnan(b)) | (a.view(np.int64) == b.view(np.int64))))
        if len(bad):
            i = bad[0]
            return (f"part {part} n={len(a)}: {len(bad)} cells, first at {i}: reference {a[i]!r} shim {b[i]!r}"
                    f" (prev ref {a[i - 1] if i else None!r} shim {b[i - 1] if i else None!r})")
    return "?"


def main() -> int:
    first = {}
    count = {}
    for name, ref, own in checks():
        count[name] = count.get(name, 0) + 1
        try:
            want = ref()
        except BaseException as e:  # noqa: BLE001
            want = ("raises", type(e).__name__)
        try:
            got = own()
        except BaseException as e:  # noqa: BLE001
            got = ("raises", type(e).__name__)
        want_raised = isinstance(want, tuple) and len(want) == 2 and isinstance(want[0], str) and want[0] == "raises"
        got_raised = isinstance(got, tuple) and len(got) == 2 and isinstance(got[0], str) and got[0] == "raises"
        ok = (want == got) if want_raised or got_raised else same(want, got)
        if not ok and name not in first:
            first[name] = (want, got)
    bad = 0
    for name in count:
        if name in first:
            bad += 1
            want, got = first[name]
            print(f"DIFF  {name}: {where_differs(want, got)}")
        else:
            print(f"equal {name} ({count[name]} cases)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

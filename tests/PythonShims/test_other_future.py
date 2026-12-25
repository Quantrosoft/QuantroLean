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
"""[OTHER-FUTURE]: with BarSource.other_future every bar that ends later has another price, what is known then stays."""
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
from quantrolean_shims.bars import BarSource  # noqa: E402

T0, N = 1735689600, 24 * 40


def write(folder):
    rng = np.random.default_rng(1)
    c = 100 * np.exp(np.cumsum(rng.normal(0, .002, N)))
    o = np.concatenate(([100.], c[:-1])) * (1 + rng.normal(0, .0003, N))
    h, lo = np.maximum(o, c) * 1.001, np.minimum(o, c) * .999
    t = T0 + 3600 * np.arange(N, dtype=np.int64)
    for tf, k in (("1h", 1), ("4h", 4), ("1d", 24)):
        g = np.arange(0, N, k)
        np.savez(folder / f"BTCUSD_{tf}.npz", time=t[g], o=o[g], h=np.maximum.reduceat(h, g), l=np.minimum.reduceat(lo, g),
                 c=c[g + k - 1], v=np.ones(len(g)))


def epoch(dates):
    return (dates.dt.tz_localize(None).to_numpy().astype("datetime64[s]")).astype(np.int64)


def main():
    size = {"1h": 3600, "2h": 7200, "4h": 14400, "1d": 86400}
    with tempfile.TemporaryDirectory() as d:
        write(Path(d))
        real = {tf: BarSource(d, "BTCUSD").frame("BTCUSD", tf) for tf in size}
        cut = T0 + 3600 * (24 * 20 + 6)        # inside a 4h and a daily bar
        BarSource.other_future = cut
        try:
            other = {tf: BarSource(d, "BTCUSD").frame("BTCUSD", tf) for tf in size}
        finally:
            BarSource.other_future = None
        for tf, a in real.items():
            b, past = other[tf], epoch(real[tf]["date"]) + size[tf] <= cut
            i = int(past.sum())
            assert 0 < i < len(a) and a[past].equals(b[past]), tf
            assert abs(a["open"][i] - b["open"][i]) < 1e-9, tf                      # the open of the running bar is known
            assert (abs(a["close"][i:] - b["close"][i:]) > 0).all(), tf
            assert (b["high"] >= b[["open", "close"]].max(axis=1) - 1e-9).all(), tf
            assert (b["low"] <= b[["open", "close"]].min(axis=1) + 1e-9).all(), tf
        a, b = real["1h"], other["1h"]
        i = int((epoch(a["date"]) + 3600 <= cut).sum())
        assert np.allclose(np.diff(np.log(a["close"][i:])), -np.diff(np.log(b["close"][i:])))
        assert BarSource(d, "BTCUSD").frame("BTCUSD", "1h").equals(real["1h"])      # off again
    print("test_other_future: ok")


if __name__ == "__main__":
    main()

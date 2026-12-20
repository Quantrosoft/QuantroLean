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
"""zipline probe 17: what three corpus files of the first full run (zip_shim1 against zip_ref1, 20.12.2026) call -
the daily summaries of a factor (mean, stddev, max, min, median, sum, notnull_count; with a mask, with a mask that
holds nothing) inside expressions and as a column, a number compared with a factor and its truth value, the type of
a column's latest value, data.current / can_trade with a symbol string, continuous_future of an unknown root - and
where SingleAsset / SimpleBeta raise NonExistentAssetInTimeFrame: assets that start with the bundle's first session,
and DDD, which lives from session 0 to session 15 only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import attach_pipeline, continuous_future, pipeline_output, symbol  # noqa: E402
from zipline.pipeline import Pipeline  # noqa: E402
from zipline.pipeline.data import USEquityPricing  # noqa: E402
from zipline.pipeline.factors import Returns, SimpleBeta, SimpleMovingAverage  # noqa: E402

try:
    from zipline.pipeline.filters import SingleAsset  # noqa: E402
except ImportError as _e:
    print("! import SingleAsset", type(_e).__name__, str(_e)[:200])
    SingleAsset = None
try:
    from zipline.pipeline import Factor  # noqa: E402
except ImportError as _e:
    print("! import Factor", type(_e).__name__, str(_e)[:200])
    Factor = None

S = _zh.setup({1: "AAA", 2: "BBB", 3: "CCC", 4: "DDD"}, start="2024-01-02", end="2024-02-09", minute_sessions=1,
              lives={4: (0, 15)})
SUMS = ("mean", "stddev", "max", "min", "median", "sum", "notnull_count")

# ------------------------------------------------------------------ terms without a run
sma = SimpleMovingAverage(inputs=[USEquityPricing.close], window_length=3)
lat = USEquityPricing.close.latest
_zh.show("latest is a Factor", lambda: isinstance(lat, Factor))
_zh.show("latest + 1 is a Factor", lambda: isinstance(lat + 1, Factor))
_zh.show("type lat > 112.0", lambda: type(lat > 112.0).__name__)
for _n in SUMS:
    _zh.show("sma.%s() is a Factor" % _n, lambda n=_n: isinstance(getattr(sma, n)(), Factor))
_zh.show("ndim sma.mean()", lambda: getattr(sma.mean(), "ndim", "absent"))
_zh.show("ndim sma", lambda: getattr(sma, "ndim", "absent"))
_zh.show("sma - sma.mean() is a Factor", lambda: isinstance(sma - sma.mean(), Factor))
_zh.show("type 5.0 > sma", lambda: type(5.0 > sma).__name__)
_zh.show("bool(5.0 > sma)", lambda: bool(5.0 > sma))
_zh.show("bool(5.0 < sma.mean())", lambda: bool(5.0 < sma.mean()))
_zh.show("bool(sma)", lambda: bool(sma))
_zh.show("Pipeline with a mean column", lambda: type(Pipeline(columns={"m": sma.mean()})).__name__)
_zh.show("Pipeline add mean column", lambda: Pipeline().add(sma.mean(), "m"))
_zh.show("Pipeline screen mean > 0", lambda: type(Pipeline(screen=sma.mean() > 0)).__name__)

N = {"d": 0}


def initialize(context):
    m = USEquityPricing.close.latest > 112.0
    none = USEquityPricing.close.latest > 1e9
    s = SimpleMovingAverage(inputs=[USEquityPricing.close], window_length=3)
    context.sma = s
    cols = {"sma": s, "d_mean": s - s.mean(), "d_std": s / s.stddev(), "d_max": s - s.max(), "d_min": s - s.min(),
            "d_med": s - s.median(), "d_sum": s / s.sum(), "d_nn": s * 0 + s.notnull_count(),
            "above": s > s.mean(), "m_mean": s - s.mean(mask=m), "m_sum": s * 0 + s.sum(mask=m),
            "m_nn": s * 0 + s.notnull_count(mask=m), "m_std": s * 0 + s.stddev(mask=m),
            "z_mean": s * 0 + s.mean(mask=none), "z_sum": s * 0 + s.sum(mask=none),
            "z_nn": s * 0 + s.notnull_count(mask=none), "z_max": s * 0 + s.max(mask=none)}
    _zh.guarded(lambda: attach_pipeline(Pipeline(columns={"mean": s.mean()}), "bad"))
    attach_pipeline(Pipeline(columns=cols), "p")
    _zh.show("continuous_future ZZ", lambda: continuous_future("ZZ"))
    _zh.show("continuous_future ZZ args", lambda: continuous_future("ZZ", offset=0, roll="volume", adjustment="mul"))
    _zh.show("continuous_future AAA", lambda: continuous_future("AAA"))


def handle_data(context, data):
    d = N["d"]
    N["d"] += 1
    if d in (0, 1, 15, 16, 17):
        _zh.show("day %d pipeline_output" % d, lambda: pipeline_output("p").T)
    if d in (0, 4):
        _zh.show("day %d current str price" % d, lambda: data.current("AAA", "price"))
        _zh.show("day %d current str fields" % d, lambda: data.current("AAA", ["price", "volume"]))
        _zh.show("day %d current unknown str" % d, lambda: data.current("ZZZ", "price"))
        _zh.show("day %d current str > 25000" % d, lambda: data.current("AAA", "price") > 25000)
        for f in ("close", "volume", "last_traded", "open"):
            _zh.show("day %d current str %s" % (d, f), lambda f=f: data.current("AAA", f))
        _zh.show("day %d current list of str" % d, lambda: data.current(["AAA", "BBB"], "price"))


_zh.guarded(lambda: _zh.run(initialize, handle_data))


# ------------------------------------------------------------------ NonExistentAssetInTimeFrame
def term_run(label, make, start_index, days=2):
    out = {"n": 0}

    def init(context):
        attach_pipeline(make(), "b")

    def hd(context, data):
        if out["n"] < days:
            _zh.show("%s day %d" % (label, out["n"]), lambda: pipeline_output("b").T)
        out["n"] += 1

    print("run", label, "from", str(S[start_index])[:10])
    _zh.guarded(lambda: _zh.run(init, hd, start=S[start_index]))
    print("run", label, "days", out["n"])


def single(sym):
    return lambda: Pipeline(columns={"c": USEquityPricing.close.latest}, screen=SingleAsset(symbol(sym)))


def single_mask(sym, n):
    return lambda: Pipeline(columns={"r": Returns(window_length=n, mask=SingleAsset(symbol(sym)))})


def beta(sym, n):
    return lambda: Pipeline(columns={"beta": SimpleBeta(target=symbol(sym), regression_length=n)})


for _i in (0, 1, 2):
    term_run("single BBB", single("BBB"), _i, 1)
for _i in (8, 9, 10, 11):
    term_run("single mask BBB r10", single_mask("BBB", 10), _i, 1)
for _i in (3, 4, 5, 6, 7):
    term_run("beta AAA 5", beta("AAA", 5), _i, 1)
for _i in (2, 9, 10, 11):
    term_run("single DDD", single("DDD"), _i, 30)
for _i in (8, 12):
    term_run("beta DDD 5", beta("DDD", 5), _i, 1)


# ------------------------------------------------------------------ last: the original ends the process here
def _last(name, call):
    def hd(context, data):
        if not hd.done:
            hd.done = True
            print("last", name, "called", flush=True)
            _zh.show("last " + name, lambda: call(data))
    hd.done = False
    _zh.guarded(lambda: _zh.run(lambda c: None, hd, start=S[4]))


_last("history str", lambda data: data.history("AAA", "price", 2, "1d"))
_last("is_stale str", lambda data: data.is_stale("AAA"))
print("after can_trade str", flush=True)

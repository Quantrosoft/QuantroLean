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
"""zipline probe 11: pipelines the corpus uses - latest close, SimpleMovingAverage, DailyReturns, Returns, RSI,
AverageDollarVolume, a CustomFactor, StaticAssets as screen; output in before_trading_start and in handle_data,
over the first days (windows longer than the data) and later."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

import numpy as np  # noqa: E402
from zipline.api import attach_pipeline, get_datetime, pipeline_output, symbol  # noqa: E402
from zipline.pipeline import CustomFactor, Pipeline  # noqa: E402
from zipline.pipeline.data import USEquityPricing  # noqa: E402
from zipline.pipeline.factors import RSI, AverageDollarVolume, DailyReturns, Returns, SimpleMovingAverage  # noqa: E402
from zipline.pipeline.filters import StaticAssets  # noqa: E402

_zh.setup({1: "AAA", 2: "BBB", 3: "CCC"}, start="2024-01-02", end="2024-01-26", minute_sessions=1)
N = {"d": 0}


class MeanClose(CustomFactor):
    inputs = [USEquityPricing.close]
    window_length = 2

    def compute(self, today, assets, out, close):
        out[:] = np.nanmean(close, axis=0)


def initialize(context):
    a, b = symbol("AAA"), symbol("BBB")
    cols = {"close": USEquityPricing.close.latest,
            "sma3": SimpleMovingAverage(inputs=[USEquityPricing.close], window_length=3),
            "dret": DailyReturns(), "ret2": Returns(window_length=2), "rsi": RSI(window_length=4),
            "adv": AverageDollarVolume(window_length=2), "mean2": MeanClose()}
    attach_pipeline(Pipeline(columns=cols, screen=StaticAssets([a, b])), "p1")
    attach_pipeline(Pipeline(columns={"vol": USEquityPricing.volume.latest}), "p2")
    _zh.show("pipeline_output in initialize", lambda: pipeline_output("p1"))


def bts(context, data):
    N["d"] += 1
    if N["d"] in (1, 2, 3, 5, 12):
        print("bts", N["d"], get_datetime())
        _zh.show("  p1", lambda: "\n" + pipeline_output("p1").to_string())
        _zh.show("  p1 index", lambda: (repr(pipeline_output("p1").index), list(pipeline_output("p1").dtypes)))
        _zh.show("  p2", lambda: "\n" + pipeline_output("p2").to_string())
        _zh.show("  nope", lambda: pipeline_output("nope"))


def handle_data(context, data):
    if N["d"] == 2:
        _zh.show("  hd p1", lambda: "\n" + pipeline_output("p1").to_string())


_zh.guarded(lambda: _zh.run(initialize, handle_data, bts))

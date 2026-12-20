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
"""zipline probe 07: commission and slippage models - default, each model with its own parameters, volume limits
with partial fills, two orders in one bar, a short, the keyword forms, a minute run."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import order, set_commission, set_slippage, symbol  # noqa: E402
from zipline.finance import commission, slippage  # noqa: E402

_zh.setup({1: "AAA"}, start="2024-01-02", end="2024-01-12", minute_sessions=2)


def case(label, amounts, comm=None, slip=None, freq="daily", rows=None):
    def initialize(context):
        context.a = symbol("AAA")
        context.n = 0
        if comm is not None:
            set_commission(**comm) if isinstance(comm, dict) else set_commission(comm)
        if slip is not None:
            set_slippage(**slip) if isinstance(slip, dict) else set_slippage(slip)

    def handle_data(context, data):
        context.n += 1
        for amount in amounts.get(context.n, ()):
            order(context.a, amount)

    perf = _zh.guarded(lambda: _zh.run(initialize, handle_data, freq=freq))
    if perf is not None:
        _zh.show_ledger(perf if rows is None else perf.iloc[:rows], label)


case("default10", {1: [10]}, rows=4)
case("default1", {1: [1]}, rows=3)
case("defaultbig", {1: [100000]})
case("pershare", {1: [10], 3: [-3]}, commission.PerShare(cost=0.005, min_trade_cost=1.0), rows=6)
case("pertrade", {1: [10], 3: [-3]}, commission.PerTrade(cost=5.0), rows=6)
case("perdollar", {1: [10]}, commission.PerDollar(cost=0.0015), rows=3)
case("nocomm", {1: [10]}, commission.NoCommission(), rows=3)
case("fixedslip", {1: [10], 3: [-10]}, slip=slippage.FixedSlippage(spread=0.1), rows=6)
case("volshare", {1: [30000]}, slip=slippage.VolumeShareSlippage())
case("volshare2", {1: [300000], 2: [-1000]}, slip=slippage.VolumeShareSlippage(volume_limit=0.5, price_impact=0.2))
case("fixedbp", {1: [10000]}, slip=slippage.FixedBasisPointsSlippage(basis_points=10, volume_limit=0.01))
case("noslip", {1: [10]}, slip=slippage.NoSlippage(), rows=3)
case("short", {1: [-10], 4: [10]}, rows=6)
case("kwcomm", {1: [10]}, {"us_equities": commission.PerShare(cost=0.002)}, rows=3)
case("kwslip", {1: [10]}, slip={"us_equities": slippage.FixedSlippage(spread=0.5)}, rows=3)
case("twoorders", {1: [50000, 50000]})
case("minute", {1: [500], 2: [-200]}, freq="minute")

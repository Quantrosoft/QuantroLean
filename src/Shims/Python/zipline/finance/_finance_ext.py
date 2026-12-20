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
"""zipline.finance._finance_ext: position statistics."""
from collections import namedtuple

from ..assets._assets import Future

PositionStats = namedtuple("PositionStats", "gross_exposure gross_value long_exposure long_value net_exposure "
                                            "net_value short_exposure short_value longs_count shorts_count "
                                            "position_exposure_array position_exposure_series")


def calculate_position_tracker_stats(positions, stats=None):
    long_value = short_value = long_exposure = short_exposure = 0.0
    longs_count = shorts_count = 0
    for outer in positions.values():
        position = outer.inner_position if hasattr(outer, "inner_position") else outer
        if isinstance(position.asset, Future):
            value = 0.0
            exposure = position.amount * position.last_sale_price * position.asset.price_multiplier
        else:
            value = exposure = position.amount * position.last_sale_price
        if exposure > 0:
            longs_count += 1
            long_value += value
            long_exposure += exposure
        elif exposure < 0:
            shorts_count += 1
            short_value += value
            short_exposure += exposure
    net_value = long_value + short_value
    gross_exposure = long_exposure - short_exposure
    net_exposure = long_exposure + short_exposure
    return PositionStats(gross_exposure=gross_exposure, gross_value=long_value - short_value,
                         long_exposure=long_exposure, long_value=long_value, net_exposure=net_exposure,
                         net_value=net_value, short_exposure=short_exposure, short_value=short_value,
                         longs_count=longs_count, shorts_count=shorts_count, position_exposure_array=None,
                         position_exposure_series=None)


def update_position_last_sale_prices(positions, get_price, dt):
    for outer in positions.values():
        inner = outer.inner_position
        last_sale_price = get_price(inner.asset)
        if last_sale_price == last_sale_price:
            inner.last_sale_price = last_sale_price
            inner.last_sale_date = dt

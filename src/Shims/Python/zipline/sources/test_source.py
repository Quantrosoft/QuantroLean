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
"""zipline.sources.test_source: a source of synthetic equity trades."""
from itertools import cycle

import pandas as pd

from ..protocol import DATASOURCE_TYPE, Event


def create_trade(sid, price, amount, datetime, source_id="test_factory"):
    trade = Event()
    trade.source_id = source_id
    trade.type = DATASOURCE_TYPE.TRADE
    trade.sid = sid
    trade.dt = datetime
    trade.price = price
    trade.close_price = price
    trade.open_price = price
    trade.low = price * 0.95
    trade.high = price * 1.05
    trade.volume = amount
    return trade


class SpecificEquityTrades:
    """yields trades of the given assets, one per period, prices and volumes cycling through the given lists"""

    def __init__(self, trading_calendar, asset_finder, sids=None, start=None, end=None, delta=None, count=500,
                 filter=None, event_list=None, concurrent=False, price=10.0, volume=100):
        self.trading_calendar = trading_calendar
        self.asset_finder = asset_finder
        self.count = count
        self.start = pd.Timestamp(start) if start is not None else pd.Timestamp("2008-01-02", tz="UTC")
        self.end = pd.Timestamp(end) if end is not None else None
        self.delta = delta if delta is not None else pd.Timedelta(minutes=1)
        self.concurrent = concurrent
        self.sids = list(sids) if sids is not None else [1, 2]
        self.event_list = event_list
        self.price = price
        self.volume = volume
        self.source_id = "SpecificEquityTrades"

    @property
    def mapping(self):
        return {"dt": (lambda x: x, "dt"), "sid": (lambda x: x, "sid"), "price": (float, "price"),
                "volume": (int, "volume")}

    def __iter__(self):
        if self.event_list is not None:
            yield from self.event_list
            return
        prices = cycle([self.price] if not isinstance(self.price, (list, tuple)) else self.price)
        volumes = cycle([self.volume] if not isinstance(self.volume, (list, tuple)) else self.volume)
        dt = self.start
        sids = cycle(self.sids)
        for i in range(self.count):
            yield create_trade(next(sids), next(prices), next(volumes), dt, self.source_id)
            if not self.concurrent or (i + 1) % len(self.sids) == 0:
                dt = dt + self.delta

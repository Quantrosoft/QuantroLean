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
"""Binance perpetual liquidations; offline in a backtest (liquidations_base.py [HB-OFFLINE-FEEDS])."""
from typing import Optional, Set

from hummingbot.data_feed.liquidations_feed.liquidations_base import LiquidationsBase

REST_URL = "https://fapi.binance.com"
WSS_URL = "wss://fstream.binance.com"
HEALTH_CHECK_ENDPOINT = "/fapi/v1/ping"


class BinancePerpetualLiquidations(LiquidationsBase):
    def __init__(self, trading_pairs: Optional[Set[str]], max_retention_seconds: int):
        super().__init__(trading_pairs, max_retention_seconds)

    @property
    def name(self):
        return "binance_liquidations"

    @property
    def rest_url(self):
        return REST_URL

    @property
    def wss_url(self):
        return WSS_URL

    @property
    def health_check_url(self):
        return self.rest_url + HEALTH_CHECK_ENDPOINT

    @property
    def rate_limits(self):
        return []

    def get_exchange_trading_pair(self, trading_pair):
        # the exchange's pair names come from its symbol list, which an offline feed never fetches
        return None

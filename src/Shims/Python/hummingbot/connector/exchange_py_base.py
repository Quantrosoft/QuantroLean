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
"""ExchangePyBase: the base of hummingbot's live exchange connectors written in Python (REST and websocket
clients, order tracking, balance polling). [HB-NO-CLIENT] A QuantroLean backtest trades on its paper exchange and
reaches no exchange; connector code subclassing this base still defines, building one is not modeled."""
from abc import ABC

from hummingbot.connector.exchange_base import ExchangeBase


class ExchangePyBase(ExchangeBase, ABC):
    _logger = None

    SHORT_POLL_INTERVAL = 5.0
    LONG_POLL_INTERVAL = 120.0
    TRADING_RULES_INTERVAL = 30 * 60.0      # 30 minutes
    TRADING_FEES_INTERVAL = 12 * 3600.0     # 12 hours
    TICK_INTERVAL_LIMIT = 60.0

    def __init__(self, *args, **kwargs):
        raise NotImplementedError(
            f"[HB-NO-CLIENT] {type(self).__name__} is a live exchange connector; a backtest builds none")

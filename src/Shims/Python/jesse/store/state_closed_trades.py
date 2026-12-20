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
"""Closed trades and the trade being built per route (store.closed_trades)."""
import jesse.helpers as jh
from jesse.models.ClosedTrade import ClosedTrade


class ClosedTrades:
    def __init__(self) -> None:
        self.trades = []
        self.tempt_trades = {}
        self.just_closed = {}

    def _get_current_trade(self, exchange: str, symbol: str) -> ClosedTrade:
        key = jh.key(exchange, symbol)
        t = self.tempt_trades.get(key)
        if t is None:
            t = ClosedTrade()
            self.tempt_trades[key] = t
        if not t.id:
            t.id = jh.generate_unique_id()
        return t

    def _reset_current_trade(self, exchange: str, symbol: str) -> None:
        self.tempt_trades[jh.key(exchange, symbol)] = ClosedTrade()

    def record_closure(self, trade: ClosedTrade) -> None:
        self.just_closed[jh.key(trade.exchange, trade.symbol)] = trade

    def pop_closure(self, exchange: str, symbol: str):
        return self.just_closed.pop(jh.key(exchange, symbol), None)

    @property
    def count(self) -> int:
        return len(self.trades)

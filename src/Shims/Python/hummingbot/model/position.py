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
from hummingbot.model import HummingbotBase


class Position(HummingbotBase):
    """a position a controller holds (net amount, break-even price, PnL)"""
    __tablename__ = "Position"
    _columns = ("id", "controller_id", "connector_name", "side", "trading_pair", "timestamp", "volume_traded_quote",
                "amount", "breakeven_price", "unrealized_pnl_quote", "cum_fees_quote")

    def __repr__(self) -> str:
        return (f"Position(id='{self.id}', controller_id='{self.controller_id}', "
                f"connector_name='{self.connector_name}', trading_pair='{self.trading_pair}', "
                f"trading_pair='{self.trading_pair}', timestamp={self.timestamp}, "
                f"volume_traded_quote={self.volume_traded_quote}, amount={self.amount}, "
                f"breakeven_price={self.breakeven_price}, unrealized_pnl_quote={self.unrealized_pnl_quote}, "
                f"cum_fees_quote={self.cum_fees_quote})")

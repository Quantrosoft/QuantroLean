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
"""nautilus_trader.model: identifiers, value types, data and the enums, also importable from here [MODEL-EXPORTS]
(the names the original package exports and this one has: `from nautilus_trader.model import Venue, Price ...`;
until 19.12.2026 the package exported none, so corpus files the original runs called a placeholder module)"""
from nautilus_trader._second import flat
from nautilus_trader.model.book import BookLevel, OrderBook  # noqa: F401
from nautilus_trader.model.data import (Bar, BarSpecification, BarType, BookOrder, CustomData,  # noqa: F401
                                        DataType, FundingRateUpdate, InstrumentClose, InstrumentStatus,
                                        MarkPriceUpdate, OrderBookDelta, OrderBookDeltas, OrderBookDepth10, QuoteTick,
                                        TradeTick)
from nautilus_trader.model.identifiers import (AccountId, ClientId, ClientOrderId, ComponentId,  # noqa: F401
                                               ExecAlgorithmId, InstrumentId, OrderListId, PositionId, StrategyId,
                                               Symbol, TradeId, TraderId, Venue, VenueOrderId)
from nautilus_trader.model.objects import (FIXED_PRECISION, AccountBalance, Currency, MarginBalance,  # noqa: F401
                                           Money, Price, Quantity)
from nautilus_trader.model.position import Position  # noqa: F401

__getattr__ = flat(__name__, *("nautilus_trader.model." + m for m in ("enums", "data", "objects", "identifiers", "orders", "events", "instruments", "position", "book", "custom", "currencies")),
                   StandardMarginModel="nautilus_trader.backtest.models:StandardMarginModel", LeveragedMarginModel="nautilus_trader.backtest.models:LeveragedMarginModel", MarginAccount="nautilus_trader.accounting.accounts.margin:MarginAccount",
                   CashAccount="nautilus_trader.accounting.accounts.cash:CashAccount")

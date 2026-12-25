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
"""ManyOrdersExecutor: what the DCA and the grid executor share - one position built and closed by many orders, its result
after fees relative to the value opened, a trailing stop on it, and the way it ends: orders cancelled, the rest closed at
the market, done when as much is closed as was opened."""
from decimal import Decimal
from typing import Dict, List, Optional

from hummingbot.core.data_type.common import OrderType, PositionAction, PriceType, TradeType
from hummingbot.strategy_v2.executors.executor_base import ExecutorBase
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executors import CloseType, TrackedOrder

ZERO = Decimal("0")


class ManyOrdersExecutor(ExecutorBase):
    def _prepare(self, max_retries: int):
        self.trading_rules = self.get_trading_rules(self.config.connector_name, self.config.trading_pair)
        self._opening: Dict[str, TrackedOrder] = {}              # orders that are not settled yet, by id
        self._closing: Dict[str, TrackedOrder] = {}
        self._settled = {k: ZERO for k in ("open_base", "open_quote", "close_base", "close_quote", "fees")}
        self._order_ids: List[str] = []
        self._failed_orders: List[TrackedOrder] = []
        self._trailing_stop_trigger_pct: Optional[Decimal] = None
        self._current_retries = 0
        self._max_retries = max_retries

    # ---- the position ----
    @property
    def _direction(self) -> int:
        return 1 if self.config.side == TradeType.BUY else -1

    def _sum(self, kind: str) -> Decimal:
        side, what = kind.split("_")
        orders = (self._opening if side == "open" else self._closing).values()
        return self._settled[kind] + sum((o.executed_amount_base if what == "base" else o.executed_amount_quote
                                          for o in orders), ZERO)

    @property
    def open_filled_amount(self) -> Decimal:
        return self._sum("open_base")

    @property
    def close_filled_amount(self) -> Decimal:
        return self._sum("close_base")

    @property
    def amount_to_close(self) -> Decimal:
        return self.open_filled_amount - self.close_filled_amount

    @property
    def filled_amount_quote(self) -> Decimal:
        return self._sum("open_quote") + self._sum("close_quote")

    @property
    def is_trading(self):
        return self.is_active and self.open_filled_amount > 0

    @property
    def current_position_average_price(self) -> Decimal:
        base = self.open_filled_amount
        return self._sum("open_quote") / base if base > 0 else ZERO

    @property
    def current_market_price(self) -> Decimal:
        kind = PriceType.BestBid if self.config.side == TradeType.BUY else PriceType.BestAsk
        return self.get_price(self.config.connector_name, self.config.trading_pair, price_type=kind)

    @property
    def mid_price(self) -> Decimal:
        return self.get_price(self.config.connector_name, self.config.trading_pair, price_type=PriceType.MidPrice)

    @property
    def close_side(self) -> TradeType:
        return TradeType.SELL if self.config.side == TradeType.BUY else TradeType.BUY

    @property
    def trade_pnl_quote(self) -> Decimal:
        rest = self.amount_to_close
        value = self._sum("close_quote") + (rest * self.current_market_price if rest > 0 else ZERO)
        return self._direction * (value - self._sum("open_quote"))

    def get_cum_fees_quote(self) -> Decimal:
        return self._settled["fees"] + sum((o.cum_fees_quote for d in (self._opening, self._closing) for o in d.values()), ZERO)

    def get_net_pnl_quote(self) -> Decimal:
        return self.trade_pnl_quote - self.cum_fees_quote if self.open_filled_amount > 0 else ZERO

    def get_net_pnl_pct(self) -> Decimal:
        value = self._sum("open_quote")
        return self.net_pnl_quote / value if value > 0 else ZERO

    # ---- orders ----
    def _enough(self, amount: Decimal) -> bool:
        return amount >= max(self.trading_rules.min_order_size, Decimal("1e-7"))

    def _send(self, opening: bool, amount: Decimal, order_type: OrderType, price: Decimal = Decimal("NaN")) -> TrackedOrder:
        order_id = self.place_order(connector_name=self.config.connector_name, trading_pair=self.config.trading_pair,
                                    order_type=order_type, amount=amount, price=price,
                                    side=self.config.side if opening else self.close_side,
                                    position_action=PositionAction.OPEN if opening else PositionAction.CLOSE)
        tracked = TrackedOrder(order_id=order_id)
        (self._opening if opening else self._closing)[order_id] = tracked
        self._order_ids.append(order_id)
        return tracked

    def _refresh(self):
        """orders the exchange knows by now get their order object; finished ones go into the totals"""
        for side, book in (("open", self._opening), ("close", self._closing)):
            for order_id, tracked in list(book.items()):
                if tracked.order is None:
                    tracked.order = self.get_in_flight_order(self.config.connector_name, order_id)
                if tracked.order is not None and tracked.is_done:
                    self._settled[side + "_base"] += tracked.executed_amount_base
                    self._settled[side + "_quote"] += tracked.executed_amount_quote
                    self._settled["fees"] += tracked.cum_fees_quote
                    del book[order_id]

    def _cancel(self, *books):
        for book in books or (self._opening, self._closing):
            for order_id, tracked in book.items():
                if tracked.order is not None and tracked.is_open and tracked.order.order_type != OrderType.MARKET:
                    self._strategy.cancel(connector_name=self.config.connector_name,
                                          trading_pair=self.config.trading_pair, order_id=order_id)

    async def validate_sufficient_balance(self):
        pass                                                     # an order without cover fails on the exchange and is counted

    # ---- the end ----
    def _finish(self, close_type: CloseType):
        self.close_type = close_type
        self._status = RunnableStatus.SHUTTING_DOWN
        self._cancel()

    def early_stop(self, keep_position: bool = False):
        self._finish(CloseType.POSITION_HOLD if keep_position else CloseType.EARLY_STOP)

    def _control_shutdown(self):
        if self._opening or self._closing:                       # wait for the cancellations and for the closing order
            self._cancel()
        elif self.close_type == CloseType.POSITION_HOLD or not self._enough(self.amount_to_close):
            self.stop()
        else:
            self._send(False, self.amount_to_close, OrderType.MARKET)

    def _trailed(self, trailing_stop) -> bool:
        """has the result fallen back to the trailing trigger?"""
        if not trailing_stop:
            return False
        net = self.net_pnl_pct
        if self._trailing_stop_trigger_pct is None:
            if net > trailing_stop.activation_price:
                self._trailing_stop_trigger_pct = net - trailing_stop.trailing_delta
            return False
        if net < self._trailing_stop_trigger_pct:
            return True
        self._trailing_stop_trigger_pct = max(self._trailing_stop_trigger_pct, net - trailing_stop.trailing_delta)
        return False

    async def control_task(self):
        self._refresh()
        if self.status == RunnableStatus.RUNNING:
            self._control()
        elif self.status == RunnableStatus.SHUTTING_DOWN:
            self._control_shutdown()
        if self._current_retries > self._max_retries and self.status != RunnableStatus.TERMINATED:
            self.close_type = CloseType.FAILED
            self.stop()

    def _control(self):
        raise NotImplementedError

    def process_order_failed_event(self, _, market, event):
        for book in (self._opening, self._closing):
            if event.order_id in book:
                self._failed_orders.append(book.pop(event.order_id))
                self._current_retries += 1

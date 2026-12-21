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
"""nautilus_trader.risk.engine: the checks an order passes before it goes to its venue.

[RISK] Measured on nautilus_trader 1.231.0 (spec11): an order that fails a check gets OrderDenied at once, inside the
strategy's submit_order, with the reason 'Instrument for X not found', 'quantity Q invalid (precision P > S)',
'quantity Q invalid (< minimum trade size of M)', 'quantity Q invalid (> maximum trade size of M)' or 'price X invalid
(precision P > S)'; a margin account is never denied for missing margin."""
from decimal import Decimal

from nautilus_trader.common.component import Component
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import OrderSide, OrderType, TradingState, TrailingOffsetType, TriggerType
from nautilus_trader.model.events.order import OrderDenied
from nautilus_trader.model.objects import Money


def _plain(value) -> str:
    return str(value).replace("_", "")


class RiskEngine(Component):
    def __init__(self, portfolio, msgbus, cache, clock, config=None):
        super().__init__(clock=clock, component_id="RiskEngine", msgbus=msgbus, config=config)
        self._portfolio = portfolio
        self._cache = cache
        self.is_bypassed = bool(getattr(config, "bypass", False)) if config is not None else False
        self.trading_state = TradingState.ACTIVE
        self.command_count = 0
        self.event_count = 0
        self._max_notional = {}
        self._ql_state = ComponentState.READY
        msgbus.register("RiskEngine.execute", self.execute)
        msgbus.register("RiskEngine.process", self.process)

    def set_trading_state(self, state) -> None:
        self.trading_state = state

    def set_max_notional_per_order(self, instrument_id, new_value) -> None:
        self._max_notional[instrument_id] = new_value

    def max_notional_per_order(self, instrument_id):
        return self._max_notional.get(instrument_id)

    def max_notionals_per_order(self) -> dict:
        return dict(self._max_notional)

    def max_order_submit_rate(self) -> tuple:
        return 100, 1_000_000_000

    def max_order_modify_rate(self) -> tuple:
        return 100, 1_000_000_000

    def process(self, event) -> None:
        self.event_count += 1

    def _check(self, order):
        inst = self._cache.instrument(order.instrument_id)
        if inst is None:
            return f"Instrument for {order.instrument_id} not found"
        if self.is_bypassed:
            return None
        q = order.quantity
        if q.precision > inst.size_precision:
            return f"quantity {_plain(q)} invalid (precision {q.precision} > {inst.size_precision})"
        if not order.is_quote_quantity:   # measured (spec51): a quote quantity meets no size limit
            if inst.max_quantity is not None and q > inst.max_quantity:
                return f"quantity {_plain(q)} invalid (> maximum trade size of {_plain(inst.max_quantity)})"
            if inst.min_quantity is not None and q < inst.min_quantity:
                return f"quantity {_plain(q)} invalid (< minimum trade size of {_plain(inst.min_quantity)})"
        for name in ("price", "trigger_price"):
            px = getattr(order, name, None)
            if px is None:
                continue
            if px.precision > inst.price_precision:
                label = "price" if name == "price" else "trigger price"
                return f"{label} {_plain(px)} invalid (precision {px.precision} > {inst.price_precision})"
        return None

    def _check_orders_risk(self, orders):
        """[RISK-NOTIONAL] measured (spec51): the notional checks of a cash account, order by order: (order, reason)
        of the first that fails, else None. A margin account, a venue without account and a bypassed engine check
        nothing. The price of a market order is the cached quote's ask (buy) or bid (sell), else the last trade,
        else the order is not checked; once a price is set for the submit it serves every later market order; a stop
        or if-touched order takes its trigger (a trailing order without one is not checked), every other its limit
        price. A quote quantity counts at that price as base. Checks: max notional per order, the instrument's min
        and max notional, the balance impact against the free balance, then the summed buys (quote) or the summed
        non-reduce-only sells (base) against the free balance; a sell of an instrument with a base currency makes
        that base's free balance the one later orders of the submit are checked against; without a free balance
        (no such currency) the balance checks are skipped"""
        if self.is_bypassed or not orders:
            return None
        inst = self._cache.instrument(orders[0].instrument_id)
        if inst is None:
            return None
        account = self._cache.account_for_venue(inst.id.venue)
        if account is None or account.is_margin_account:
            return None
        quote = inst.quote_currency
        setting = self._max_notional.get(inst.id)
        max_notional = Money(float(setting), quote) if setting else None
        free = account.balance_free(quote)
        last_px = None
        cum_buy = None
        cum_sell = None
        for order in orders:
            t = order.order_type
            if t in (OrderType.MARKET, OrderType.MARKET_TO_LIMIT):
                if last_px is None:
                    tick = self._cache.quote_tick(inst.id)
                    if tick is not None:
                        last_px = tick.ask_price if order.side == OrderSide.BUY else tick.bid_price
                    else:
                        trade = self._cache.trade_tick(inst.id)
                        if trade is None:
                            continue
                        last_px = trade.price
            elif t in (OrderType.STOP_MARKET, OrderType.MARKET_IF_TOUCHED):
                last_px = order.trigger_price
            elif t in (OrderType.TRAILING_STOP_MARKET, OrderType.TRAILING_STOP_LIMIT):
                last_px = order.trigger_price if order.trigger_price is not None else self._trail_trigger(inst, order)
                if last_px is None:
                    continue
            else:
                last_px = order.price
            conv_px = last_px
            if order.is_quote_quantity and t in (OrderType.LIMIT, OrderType.STOP_LIMIT):
                # [QUOTE-CONV-MARKETABLE] measured (spec88): a limit or stop-limit order converts its quote quantity
                # at the price it would get now - a sell at the higher of limit and bid, a buy at the lower of limit
                # and ask (the trigger plays no part); its notional and balance impact stay at the limit price. A
                # limit-if-touched order converts at its limit, also when its trigger is in the market
                tick = self._cache.quote_tick(inst.id)
                if tick is not None:
                    if order.side == OrderSide.BUY:
                        conv_px = tick.ask_price if tick.ask_price.as_decimal() < last_px.as_decimal() else last_px
                    else:
                        conv_px = tick.bid_price if tick.bid_price.as_decimal() > last_px.as_decimal() else last_px
            qty = inst.make_qty(order.quantity.as_decimal() / conv_px.as_decimal()) if order.is_quote_quantity \
                else order.quantity
            notional = inst.notional_value(qty, last_px, use_quote_for_inverse=True)
            if max_notional is not None and notional.raw > max_notional.raw:
                return order, (f"NOTIONAL_EXCEEDS_MAX_PER_ORDER: max_notional={max_notional}, "
                               f"notional={notional}")
            if inst.min_notional is not None and notional.raw < inst.min_notional.raw:
                return order, (f"NOTIONAL_LESS_THAN_MIN_FOR_INSTRUMENT: min_notional={inst.min_notional} , "
                               f"notional={notional}")
            if inst.max_notional is not None and notional.raw > inst.max_notional.raw:
                return order, (f"NOTIONAL_GREATER_THAN_MAX_FOR_INSTRUMENT: max_notional={inst.max_notional}, "
                               f"notional={notional}")
            impact = account.balance_impact(inst, qty, last_px, order.side)
            if free is not None and free.raw + impact.raw < 0:
                return order, f"NOTIONAL_EXCEEDS_FREE_BALANCE: free={free}, balance_impact={impact}"
            if order.side == OrderSide.BUY:
                cum_buy = (cum_buy or 0) - impact.raw
                if free is not None and cum_buy > free.raw:
                    return order, (f"CUM_NOTIONAL_EXCEEDS_FREE_BALANCE: free={free}, "
                                   f"cum_notional={Money.from_raw(cum_buy, impact.currency)}")
            elif not order.is_reduce_only:
                base = getattr(inst, "base_currency", None)
                if base is not None:
                    free = account.balance_free(base)
                    cum_sell = (cum_sell or 0) + Money(qty.as_decimal(), base).raw
                    if free is not None and cum_sell > free.raw:
                        return order, (f"CUM_NOTIONAL_EXCEEDS_FREE_BALANCE: free={free}, "
                                       f"cum_notional={Money.from_raw(cum_sell, base)}")
        return None

    def _trail_trigger(self, inst, order):
        """[TRAIL-RISK-PX] measured (spec88): a trailing order without a trigger price is checked at the trigger it
        would get now - the reference price less the offset (sell) or plus it (buy), the offset as a price, in basis
        points of that price or in ticks. The reference: BID_ASK the bid (sell) / ask (buy); DEFAULT, LAST_PRICE and
        LAST_OR_BID_ASK the last trade; without a trade LAST_OR_BID_ASK takes the bid / ask and DEFAULT is not checked
        (LAST_PRICE without a trade: not measured, the venue stops the run on it, [TRAIL-NO-LAST]). MID_POINT (only
        measured without trades) and the other trigger types are not checked."""
        sell = order.side == OrderSide.SELL
        trig = order.trigger_type
        last = (TriggerType.DEFAULT, TriggerType.LAST_PRICE, TriggerType.LAST_OR_BID_ASK)
        if trig != TriggerType.BID_ASK and trig not in last:
            return None
        ref = None
        if trig in last:
            trade = self._cache.trade_tick(inst.id)
            ref = None if trade is None else trade.price
        if ref is None and trig in (TriggerType.BID_ASK, TriggerType.LAST_OR_BID_ASK):
            tick = self._cache.quote_tick(inst.id)
            ref = None if tick is None else (tick.bid_price if sell else tick.ask_price)
        if ref is None:
            return None
        r = ref.as_decimal()
        off = Decimal(str(order.trailing_offset))
        if order.trailing_offset_type == TrailingOffsetType.BASIS_POINTS:
            off = r * off / Decimal(10000)
        elif order.trailing_offset_type == TrailingOffsetType.TICKS:
            off = off * inst.price_increment.as_decimal()
        return inst.make_price(r - off if sell else r + off)

    def _deny(self, order, reason: str) -> None:
        ts = self._ql_clock.timestamp_ns()
        self._ql_msgbus.send("ExecEngine.process", OrderDenied(order.trader_id, order.strategy_id,
                                                            order.instrument_id, order.client_order_id, reason,
                                                            UUID4(), ts))

    def execute(self, command) -> None:
        self.command_count += 1
        kind = command[0]
        if kind == "submit":
            order = command[2]
            reason = self._check(order)
            if reason is not None:
                self._deny(order, reason)
                return
            failed = self._check_orders_risk([order])
            if failed is not None:
                self._deny(*failed)
                return
        elif kind == "submit_list":
            # measured (spec51): an order that fails its own checks is denied and the others stay as they are; one
            # that fails the notional checks is denied first, then every other open one of the list with
            # 'OrderList <id> DENIED'
            order_list = command[2]
            orders = order_list.orders
            for o in orders:
                reason = self._check(o)
                if reason is not None:
                    self._deny(o, reason)
                    return
            failed = self._check_orders_risk(orders)
            if failed is not None:
                self._deny(*failed)
                for o in orders:
                    if not o.is_closed:
                        self._deny(o, f"OrderList {order_list.id} DENIED")
                return
        self._ql_msgbus.send("ExecEngine.execute", command)

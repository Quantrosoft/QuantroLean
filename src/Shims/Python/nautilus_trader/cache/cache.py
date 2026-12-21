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
"""nautilus_trader.cache.cache: the in-memory store of a trading node.

[CACHE] Measured on nautilus_trader 1.231.0: order and position lists come sorted by their id TEXT
(O-...-1, O-...-10, O-...-11, O-...-2), whatever the order they were added in; quote / trade ticks and bars are kept
newest first (index 0 = the latest, an index past the end gives None; capacity 10000 each); price(MID) of a quote
has one more decimal than the instrument (1.100100); price(LAST) needs a trade tick, else None; strategy_ids() is
empty in a backtest. A NETTING position's id is <instrument id>-<strategy id>."""
from collections import deque
from decimal import Decimal

from nautilus_trader.model.enums import OrderSide, PositionSide, PriceType

_CAPACITY = 10_000


def _sorted(items, key):
    return sorted(items, key=lambda x: str(key(x)))


class Cache:
    def __init__(self, database=None, config=None):
        self.tick_capacity = getattr(config, "tick_capacity", _CAPACITY) if config is not None else _CAPACITY
        self.bar_capacity = getattr(config, "bar_capacity", _CAPACITY) if config is not None else _CAPACITY
        self.has_backing = False
        self.persist_account_events = True
        self.reset()

    def reset(self) -> None:
        self._general = {}
        self._currencies = {}
        self._instruments = {}
        self._synthetics = {}
        self._accounts = {}
        self._venue_account = {}
        self._orders = {}
        self._order_lists = {}
        self._positions = {}
        self._position_snapshots = {}
        self._quotes = {}
        self._trades = {}
        self._bars = {}
        self._bar_close = {}           # (instrument id, price type) -> close of the latest bar of that price type
        self._books = {}
        self._own_books = {}
        self._mark_prices = {}
        self._index_prices = {}
        self._funding_rates = {}
        self._statuses = {}
        self._xrates = {}
        self._greeks = {}
        self._yield_curves = {}
        self._order_position = {}      # client order id -> position id
        self._order_client = {}        # client order id -> client id
        self._venue_ids = {}           # client order id -> venue order id
        self._venue_to_client = {}     # venue order id -> client order id
        self._order_strategy = {}      # client order id -> strategy id
        self._position_strategy = {}   # position id -> strategy id
        self._position_orders = {}     # position id -> set of client order ids
        self._pending_cancel_local = set()
        self._strategies = set()
        self._actors = set()
        self._exec_algorithms = set()

    def dispose(self) -> None:
        self.reset()

    # -- general key/value
    def add(self, key: str, value: bytes) -> None:
        self._general[key] = value

    def get(self, key: str):
        return self._general.get(key)

    # -- currencies and instruments
    def add_currency(self, currency) -> None:
        self._currencies[currency.code] = currency

    def load_currency(self, code):
        return self._currencies.get(code)

    def add_instrument(self, instrument) -> None:
        self._instruments[instrument.id] = instrument
        for cur in (getattr(instrument, "quote_currency", None), getattr(instrument, "base_currency", None)):
            if cur is not None:
                self._currencies.setdefault(cur.code, cur)

    def instrument(self, instrument_id):
        return self._instruments.get(instrument_id)

    def load_instrument(self, instrument_id):
        return self._instruments.get(instrument_id)

    def instrument_ids(self, venue=None) -> list:
        return [i for i in _sorted(self._instruments, str) if venue is None or i.venue == venue]

    def instruments(self, venue=None, underlying=None) -> list:
        out = []
        for iid in self.instrument_ids(venue):
            inst = self._instruments[iid]
            if underlying is not None and getattr(inst, "underlying", None) != underlying:
                continue
            out.append(inst)
        return out

    def purge_instrument(self, instrument_id, purge_from_database=False) -> None:
        self._instruments.pop(instrument_id, None)

    def add_synthetic(self, synthetic) -> None:
        self._synthetics[synthetic.id] = synthetic

    def synthetic(self, instrument_id):
        return self._synthetics.get(instrument_id)

    def synthetic_ids(self) -> list:
        return list(self._synthetics)

    def synthetics(self) -> list:
        return list(self._synthetics.values())

    def load_synthetic(self, instrument_id):
        return self._synthetics.get(instrument_id)

    # -- market data, newest first
    def _push(self, store, key, item) -> None:
        q = store.get(key)
        if q is None:
            q = store[key] = deque(maxlen=self.tick_capacity)
        q.appendleft(item)

    def add_quote_tick(self, tick) -> None:
        self._push(self._quotes, tick.instrument_id, tick)

    def add_quote_ticks(self, ticks) -> None:
        for t in ticks:
            self.add_quote_tick(t)

    def add_trade_tick(self, tick) -> None:
        self._push(self._trades, tick.instrument_id, tick)

    def add_trade_ticks(self, ticks) -> None:
        for t in ticks:
            self.add_trade_tick(t)

    def add_bar(self, bar) -> None:
        q = self._bars.get(bar.bar_type)
        if q is None:
            q = self._bars[bar.bar_type] = deque(maxlen=self.bar_capacity)
        q.appendleft(bar)
        self._bar_close[(bar.bar_type.instrument_id, bar.bar_type.spec.price_type)] = bar.close

    def add_bars(self, bars) -> None:
        for b in bars:
            self.add_bar(b)

    def add_mark_price(self, mark_price) -> None:
        self._push(self._mark_prices, mark_price.instrument_id, mark_price)

    def add_index_price(self, index_price) -> None:
        self._push(self._index_prices, index_price.instrument_id, index_price)

    def add_funding_rate(self, funding_rate) -> None:
        self._push(self._funding_rates, funding_rate.instrument_id, funding_rate)

    def add_instrument_status(self, status) -> None:
        self._push(self._statuses, status.instrument_id, status)

    def add_order_book(self, order_book) -> None:
        self._books[order_book.instrument_id] = order_book

    def add_own_order_book(self, own_order_book) -> None:
        self._own_books[own_order_book.instrument_id] = own_order_book

    def add_greeks(self, greeks) -> None:
        self._greeks[greeks.instrument_id] = greeks

    def add_yield_curve(self, yield_curve) -> None:
        self._yield_curves[getattr(yield_curve, "curve_name", None)] = yield_curve

    @staticmethod
    def _at(q, index):
        if not q or index < 0 or index >= len(q):
            return None
        return q[index]

    def quote_ticks(self, instrument_id) -> list:
        return list(self._quotes.get(instrument_id, ()))

    def trade_ticks(self, instrument_id) -> list:
        return list(self._trades.get(instrument_id, ()))

    def bars(self, bar_type) -> list:
        return list(self._bars.get(bar_type, ()))

    def mark_prices(self, instrument_id) -> list:
        return list(self._mark_prices.get(instrument_id, ()))

    def index_prices(self, instrument_id) -> list:
        return list(self._index_prices.get(instrument_id, ()))

    def funding_rates(self, instrument_id) -> list:
        return list(self._funding_rates.get(instrument_id, ()))

    def instrument_statuses(self, instrument_id) -> list:
        return list(self._statuses.get(instrument_id, ()))

    def quote_tick(self, instrument_id, index: int = 0):
        return self._at(self._quotes.get(instrument_id), index)

    def trade_tick(self, instrument_id, index: int = 0):
        return self._at(self._trades.get(instrument_id), index)

    def bar(self, bar_type, index: int = 0):
        return self._at(self._bars.get(bar_type), index)

    def mark_price(self, instrument_id, index: int = 0):
        return self._at(self._mark_prices.get(instrument_id), index)

    def index_price(self, instrument_id, index: int = 0):
        return self._at(self._index_prices.get(instrument_id), index)

    def funding_rate(self, instrument_id, index: int = 0):
        return self._at(self._funding_rates.get(instrument_id), index)

    def instrument_status(self, instrument_id, index: int = 0):
        return self._at(self._statuses.get(instrument_id), index)

    def quote_tick_count(self, instrument_id) -> int:
        return len(self._quotes.get(instrument_id, ()))

    def trade_tick_count(self, instrument_id) -> int:
        return len(self._trades.get(instrument_id, ()))

    def bar_count(self, bar_type) -> int:
        return len(self._bars.get(bar_type, ()))

    def mark_price_count(self, instrument_id) -> int:
        return len(self._mark_prices.get(instrument_id, ()))

    def index_price_count(self, instrument_id) -> int:
        return len(self._index_prices.get(instrument_id, ()))

    def funding_rate_count(self, instrument_id) -> int:
        return len(self._funding_rates.get(instrument_id, ()))

    def instrument_status_count(self, instrument_id) -> int:
        return len(self._statuses.get(instrument_id, ()))

    def book_update_count(self, instrument_id) -> int:
        book = self._books.get(instrument_id)
        return getattr(book, "update_count", 0) if book is not None else 0

    def has_quote_ticks(self, instrument_id) -> bool:
        return self.quote_tick_count(instrument_id) > 0

    def has_trade_ticks(self, instrument_id) -> bool:
        return self.trade_tick_count(instrument_id) > 0

    def has_bars(self, bar_type) -> bool:
        return self.bar_count(bar_type) > 0

    def has_mark_prices(self, instrument_id) -> bool:
        return self.mark_price_count(instrument_id) > 0

    def has_index_prices(self, instrument_id) -> bool:
        return self.index_price_count(instrument_id) > 0

    def has_funding_rates(self, instrument_id) -> bool:
        return self.funding_rate_count(instrument_id) > 0

    def has_instrument_statuses(self, instrument_id) -> bool:
        return self.instrument_status_count(instrument_id) > 0

    def has_order_book(self, instrument_id) -> bool:
        return instrument_id in self._books

    def order_book(self, instrument_id):
        return self._books.get(instrument_id)

    def own_order_book(self, instrument_id):
        return self._own_books.get(instrument_id)

    def greeks(self, instrument_id):
        return self._greeks.get(instrument_id)

    def yield_curve(self, curve_name):
        return self._yield_curves.get(curve_name)

    def bar_types(self, instrument_id=None, price_type=None, aggregation_source=None) -> list:
        out = []
        for bt in self._bars:
            if instrument_id is not None and bt.instrument_id != instrument_id:
                continue
            if price_type is not None and bt.spec.price_type != price_type:
                continue
            if aggregation_source is not None and bt.aggregation_source != aggregation_source:
                continue
            out.append(bt)
        return out

    def price(self, instrument_id, price_type):
        """the latest price of the instrument: BID / ASK / MID from its last quote, LAST from its last trade
        (MID = (bid + ask) / 2 at one more decimal); None when there is none [CACHE].
        [PRICE-FROM-BARS] measured (spec46): with no quote (BID / ASK / MID) or no trade (LAST) cached, the close of
        the latest bar of that price type"""
        if price_type == PriceType.LAST:
            t = self.trade_tick(instrument_id)
            return t.price if t is not None else self._bar_close.get((instrument_id, price_type))
        if price_type == PriceType.MARK:
            m = self.mark_price(instrument_id)
            return getattr(m, "value", None) if m is not None else None
        q = self.quote_tick(instrument_id)
        if q is None:
            return self._bar_close.get((instrument_id, price_type))
        if price_type == PriceType.BID:
            return q.bid_price
        if price_type == PriceType.ASK:
            return q.ask_price
        return q.extract_price(PriceType.MID)

    def prices(self, price_type) -> dict:
        out = {}
        for iid in set(self._quotes) | set(self._trades) | {k[0] for k in self._bar_close}:   # [PRICE-FROM-BARS]
            p = self.price(iid, price_type)
            if p is not None:
                out[iid] = p
        return out

    # -- exchange rates
    def get_xrate(self, venue, from_currency, to_currency, price_type=PriceType.MID):
        if from_currency == to_currency:
            return Decimal(1)
        for inst in self._instruments.values():
            if inst.id.venue != venue:
                continue
            base, quote = getattr(inst, "base_currency", None), inst.quote_currency
            p = self.price(inst.id, price_type)
            if p is None or base is None:
                continue
            if base == from_currency and quote == to_currency:
                return p.as_decimal()
            if base == to_currency and quote == from_currency:
                return Decimal(1) / p.as_decimal()
        return None

    def set_mark_xrate(self, from_currency, to_currency, xrate) -> None:
        self._xrates[(from_currency, to_currency)] = float(xrate)
        self._xrates[(to_currency, from_currency)] = 1.0 / float(xrate)

    def get_mark_xrate(self, from_currency, to_currency):
        return self._xrates.get((from_currency, to_currency))

    def clear_mark_xrate(self, from_currency, to_currency) -> None:
        self._xrates.pop((from_currency, to_currency), None)

    def clear_mark_xrates(self) -> None:
        self._xrates.clear()

    # -- accounts
    def add_account(self, account) -> None:
        self._accounts[account.id] = account
        self._venue_account[account.id.get_issuer()] = account.id

    def update_account(self, account) -> None:
        self._accounts[account.id] = account

    def account(self, account_id):
        return self._accounts.get(account_id)

    def load_account(self, account_id):
        return self._accounts.get(account_id)

    def account_for_venue(self, venue=None, account_id=None):
        if account_id is not None:
            return self._accounts.get(account_id)
        if venue is None:
            return None
        aid = self._venue_account.get(str(venue))
        return self._accounts.get(aid) if aid is not None else None

    def account_id(self, venue):
        return self._venue_account.get(str(venue))

    def accounts(self) -> list:
        return list(self._accounts.values())

    def set_account_id_for_venue(self, venue, account_id) -> None:
        self._venue_account[str(venue)] = account_id

    # -- orders
    def add_order(self, order, position_id=None, client_id=None, overwrite=False) -> None:
        cid = order.client_order_id
        if cid in self._orders and not overwrite:
            raise ValueError(f"`client_order_id` {cid} already exists")
        self._orders[cid] = order
        self._order_strategy[cid] = order.strategy_id
        if client_id is not None:
            self._order_client[cid] = client_id
        if position_id is not None:
            self.add_position_id(position_id, order.instrument_id.venue, cid, order.strategy_id)

    def add_order_list(self, order_list) -> None:
        self._order_lists[order_list.id] = order_list

    def update_order(self, order) -> None:
        if order.venue_order_id is not None:
            self.add_venue_order_id(order.client_order_id, order.venue_order_id, overwrite=True)
        if order.is_closed:
            self._pending_cancel_local.discard(order.client_order_id)

    def update_order_pending_cancel_local(self, order) -> None:
        self._pending_cancel_local.add(order.client_order_id)

    def is_order_pending_cancel_local(self, client_order_id) -> bool:
        return client_order_id in self._pending_cancel_local

    def add_venue_order_id(self, client_order_id, venue_order_id, overwrite=False) -> None:
        self._venue_ids[client_order_id] = venue_order_id
        self._venue_to_client[venue_order_id] = client_order_id

    def venue_order_id(self, client_order_id):
        return self._venue_ids.get(client_order_id)

    def client_order_id(self, venue_order_id):
        return self._venue_to_client.get(venue_order_id)

    def client_id(self, client_order_id):
        return self._order_client.get(client_order_id)

    def order(self, client_order_id):
        return self._orders.get(client_order_id)

    def load_order(self, client_order_id):
        return self._orders.get(client_order_id)

    def order_exists(self, client_order_id) -> bool:
        return client_order_id in self._orders

    def order_list(self, order_list_id):
        return self._order_lists.get(order_list_id)

    def order_list_exists(self, order_list_id) -> bool:
        return order_list_id in self._order_lists

    def order_lists(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> list:
        out = []
        for ol in self._order_lists.values():
            first = ol.first
            if venue is not None and first.instrument_id.venue != venue:
                continue
            if instrument_id is not None and first.instrument_id != instrument_id:
                continue
            if strategy_id is not None and first.strategy_id != strategy_id:
                continue
            out.append(ol)
        return _sorted(out, lambda x: x.id)

    def order_list_ids(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> list:
        return [ol.id for ol in self.order_lists(venue, instrument_id, strategy_id, account_id)]

    @staticmethod
    def _match(order, venue, instrument_id, strategy_id, side, account_id) -> bool:
        if venue is not None and order.instrument_id.venue != venue:
            return False
        if instrument_id is not None and order.instrument_id != instrument_id:
            return False
        if strategy_id is not None and order.strategy_id != strategy_id:
            return False
        if side is not None and side != OrderSide.NO_ORDER_SIDE and order.side != side:
            return False
        if account_id is not None and order.account_id != account_id:
            return False
        return True

    def _orders_where(self, flag, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                      account_id=None) -> list:
        out = [o for o in self._orders.values()
               if (flag is None or flag(o)) and self._match(o, venue, instrument_id, strategy_id, side, account_id)]
        return _sorted(out, lambda o: o.client_order_id)

    def orders(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
               account_id=None) -> list:
        return self._orders_where(None, venue, instrument_id, strategy_id, side, account_id)

    def orders_open(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                    account_id=None) -> list:
        return self._orders_where(lambda o: o.is_open, venue, instrument_id, strategy_id, side, account_id)

    def orders_closed(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                      account_id=None) -> list:
        return self._orders_where(lambda o: o.is_closed, venue, instrument_id, strategy_id, side, account_id)

    def orders_inflight(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                        account_id=None) -> list:
        return self._orders_where(lambda o: o.is_inflight, venue, instrument_id, strategy_id, side, account_id)

    def orders_emulated(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                        account_id=None) -> list:
        return self._orders_where(lambda o: o.is_emulated, venue, instrument_id, strategy_id, side, account_id)

    def orders_open_count(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                          account_id=None) -> int:
        return len(self.orders_open(venue, instrument_id, strategy_id, side, account_id))

    def orders_closed_count(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                            account_id=None) -> int:
        return len(self.orders_closed(venue, instrument_id, strategy_id, side, account_id))

    def orders_inflight_count(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                              account_id=None) -> int:
        return len(self.orders_inflight(venue, instrument_id, strategy_id, side, account_id))

    def orders_emulated_count(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                              account_id=None) -> int:
        return len(self.orders_emulated(venue, instrument_id, strategy_id, side, account_id))

    def orders_total_count(self, venue=None, instrument_id=None, strategy_id=None, side=OrderSide.NO_ORDER_SIDE,
                           account_id=None) -> int:
        return len(self.orders(venue, instrument_id, strategy_id, side, account_id))

    def _ids(self, orders) -> set:
        return {o.client_order_id for o in orders}

    def client_order_ids(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> set:
        return self._ids(self.orders(venue, instrument_id, strategy_id, OrderSide.NO_ORDER_SIDE, account_id))

    def client_order_ids_open(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> set:
        return self._ids(self.orders_open(venue, instrument_id, strategy_id, OrderSide.NO_ORDER_SIDE, account_id))

    def client_order_ids_closed(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> set:
        return self._ids(self.orders_closed(venue, instrument_id, strategy_id, OrderSide.NO_ORDER_SIDE, account_id))

    def client_order_ids_inflight(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> set:
        return self._ids(self.orders_inflight(venue, instrument_id, strategy_id, OrderSide.NO_ORDER_SIDE,
                                              account_id))

    def client_order_ids_emulated(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> set:
        return self._ids(self.orders_emulated(venue, instrument_id, strategy_id, OrderSide.NO_ORDER_SIDE,
                                              account_id))

    def is_order_open(self, client_order_id) -> bool:
        o = self._orders.get(client_order_id)
        return bool(o is not None and o.is_open)

    def is_order_closed(self, client_order_id) -> bool:
        o = self._orders.get(client_order_id)
        return bool(o is not None and o.is_closed)

    def is_order_inflight(self, client_order_id) -> bool:
        o = self._orders.get(client_order_id)
        return bool(o is not None and o.is_inflight)

    def is_order_emulated(self, client_order_id) -> bool:
        o = self._orders.get(client_order_id)
        return bool(o is not None and o.is_emulated)

    def orders_for_position(self, position_id) -> list:
        ids = self._position_orders.get(position_id, set())
        return _sorted([self._orders[i] for i in ids if i in self._orders], lambda o: o.client_order_id)

    def orders_for_exec_algorithm(self, exec_algorithm_id, venue=None, instrument_id=None, strategy_id=None,
                                  side=OrderSide.NO_ORDER_SIDE, account_id=None) -> list:
        return [o for o in self.orders(venue, instrument_id, strategy_id, side, account_id)
                if o.exec_algorithm_id == exec_algorithm_id]

    def orders_for_exec_spawn(self, exec_spawn_id) -> list:
        return [o for o in self.orders() if o.exec_spawn_id == exec_spawn_id]

    def _spawn_sum(self, exec_spawn_id, active_only, attr):
        orders = self.orders_for_exec_spawn(exec_spawn_id)
        if active_only:
            orders = [o for o in orders if not o.is_closed]
        if not orders:
            return None
        total = sum(getattr(o, attr).as_decimal() for o in orders)
        return type(getattr(orders[0], attr))(total, orders[0].quantity.precision)

    def exec_spawn_total_quantity(self, exec_spawn_id, active_only=False):
        return self._spawn_sum(exec_spawn_id, active_only, "quantity")

    def exec_spawn_total_filled_qty(self, exec_spawn_id, active_only=False):
        return self._spawn_sum(exec_spawn_id, active_only, "filled_qty")

    def exec_spawn_total_leaves_qty(self, exec_spawn_id, active_only=False):
        return self._spawn_sum(exec_spawn_id, active_only, "leaves_qty")

    def own_bid_orders(self, instrument_id, status=None, accepted_buffer_ns=0, ts_now=0) -> dict:
        return self._own_side(instrument_id, OrderSide.BUY, status)

    def own_ask_orders(self, instrument_id, status=None, accepted_buffer_ns=0, ts_now=0) -> dict:
        return self._own_side(instrument_id, OrderSide.SELL, status)

    def _own_side(self, instrument_id, side, status) -> dict:
        out = {}
        for o in self.orders_open(instrument_id=instrument_id, side=side):
            if status is not None and o.status not in status:
                continue
            px = getattr(o, "price", None)
            if px is None:
                continue
            out.setdefault(px.as_decimal(), []).append(o)
        return dict(sorted(out.items(), reverse=(side == OrderSide.BUY)))

    def audit_own_order_books(self) -> None:
        pass

    def force_remove_from_own_order_book(self, client_order_id) -> None:
        pass

    def update_own_order_book(self, order) -> None:
        pass

    def strategy_id_for_order(self, client_order_id):
        return self._order_strategy.get(client_order_id)

    def purge_order(self, client_order_id, purge_from_database=False) -> None:
        self._orders.pop(client_order_id, None)

    def purge_closed_orders(self, ts_now, buffer_secs=0, purge_from_database=False) -> None:
        for cid in [c for c, o in self._orders.items() if o.is_closed]:
            del self._orders[cid]

    def snapshot_order_state(self, order) -> None:
        pass

    # -- positions
    def add_position_id(self, position_id, venue, client_order_id, strategy_id) -> None:
        self._order_position[client_order_id] = position_id
        self._position_orders.setdefault(position_id, set()).add(client_order_id)
        self._position_strategy[position_id] = strategy_id

    def add_position(self, position, oms_type) -> None:
        self._positions[position.id] = position
        self._position_strategy[position.id] = position.strategy_id
        for cid in position.client_order_ids:
            self.add_position_id(position.id, position.instrument_id.venue, cid, position.strategy_id)

    def update_position(self, position) -> None:
        """[OPENING-ORDERS-ONLY] an order that adds to, reduces or closes a position is not indexed to it: measured
        (spec82), the original gives position_id / position_for_order None for such an order of a netting position -
        in on_order_filled and still at the run's end - and orders_for_position lists only the orders that opened it
        (add_position) or were submitted with its id (add_order)."""
        self._positions[position.id] = position

    def snapshot_position(self, position) -> None:
        """measured (spec89): position_snapshots gives Position objects (the closed cycle of a reused position id);
        the execution engine opens a new Position object after the snapshot, so the closed one stays as it was"""
        self._position_snapshots.setdefault(position.id, []).append(position)

    def snapshot_position_state(self, position, ts_snapshot, unrealized_pnl=None, open_only=True) -> None:
        pass

    def position_snapshots(self, position_id=None, account_id=None) -> list:
        if position_id is not None:
            return list(self._position_snapshots.get(position_id, []))
        return [s for v in self._position_snapshots.values() for s in v]

    def position_snapshot_ids(self, instrument_id=None, account_id=None) -> set:
        return set(self._position_snapshots)

    def position_snapshot_bytes(self, position_id):
        return None

    def position(self, position_id):
        return self._positions.get(position_id)

    def load_position(self, position_id):
        return self._positions.get(position_id)

    def position_exists(self, position_id) -> bool:
        return position_id in self._positions

    def position_id(self, client_order_id):
        return self._order_position.get(client_order_id)

    def position_for_order(self, client_order_id):
        pid = self._order_position.get(client_order_id)
        return self._positions.get(pid) if pid is not None else None

    def strategy_id_for_position(self, position_id):
        return self._position_strategy.get(position_id)

    @staticmethod
    def _pmatch(p, venue, instrument_id, strategy_id, side, account_id) -> bool:
        if venue is not None and p.instrument_id.venue != venue:
            return False
        if instrument_id is not None and p.instrument_id != instrument_id:
            return False
        if strategy_id is not None and p.strategy_id != strategy_id:
            return False
        if side is not None and side != PositionSide.NO_POSITION_SIDE and p.side != side:
            return False
        if account_id is not None and p.account_id != account_id:
            return False
        return True

    def _positions_where(self, flag, venue=None, instrument_id=None, strategy_id=None,
                         side=PositionSide.NO_POSITION_SIDE, account_id=None) -> list:
        out = [p for p in self._positions.values()
               if (flag is None or flag(p)) and self._pmatch(p, venue, instrument_id, strategy_id, side, account_id)]
        return _sorted(out, lambda p: p.id)

    def positions(self, venue=None, instrument_id=None, strategy_id=None, side=PositionSide.NO_POSITION_SIDE,
                  account_id=None) -> list:
        return self._positions_where(None, venue, instrument_id, strategy_id, side, account_id)

    def positions_open(self, venue=None, instrument_id=None, strategy_id=None, side=PositionSide.NO_POSITION_SIDE,
                       account_id=None) -> list:
        return self._positions_where(lambda p: p.is_open, venue, instrument_id, strategy_id, side, account_id)

    def positions_closed(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> list:
        return self._positions_where(lambda p: p.is_closed, venue, instrument_id, strategy_id,
                                     PositionSide.NO_POSITION_SIDE, account_id)

    def positions_open_count(self, venue=None, instrument_id=None, strategy_id=None,
                             side=PositionSide.NO_POSITION_SIDE, account_id=None) -> int:
        return len(self.positions_open(venue, instrument_id, strategy_id, side, account_id))

    def positions_closed_count(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> int:
        return len(self.positions_closed(venue, instrument_id, strategy_id, account_id))

    def positions_total_count(self, venue=None, instrument_id=None, strategy_id=None,
                              side=PositionSide.NO_POSITION_SIDE, account_id=None) -> int:
        return len(self.positions(venue, instrument_id, strategy_id, side, account_id))

    def position_ids(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> set:
        return {p.id for p in self.positions(venue, instrument_id, strategy_id, PositionSide.NO_POSITION_SIDE,
                                             account_id)}

    def position_open_ids(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> set:
        return {p.id for p in self.positions_open(venue, instrument_id, strategy_id, PositionSide.NO_POSITION_SIDE,
                                                  account_id)}

    def position_closed_ids(self, venue=None, instrument_id=None, strategy_id=None, account_id=None) -> set:
        return {p.id for p in self.positions_closed(venue, instrument_id, strategy_id, account_id)}

    def is_position_open(self, position_id) -> bool:
        p = self._positions.get(position_id)
        return bool(p is not None and p.is_open)

    def is_position_closed(self, position_id) -> bool:
        p = self._positions.get(position_id)
        return bool(p is not None and p.is_closed)

    def purge_position(self, position_id, purge_from_database=False) -> None:
        self._positions.pop(position_id, None)

    def purge_closed_positions(self, ts_now, buffer_secs=0, purge_from_database=False) -> None:
        for pid in [k for k, p in self._positions.items() if p.is_closed]:
            del self._positions[pid]

    def purge_account_events(self, ts_now, lookback_secs=0, purge_from_database=False) -> None:
        for a in self._accounts.values():
            a.purge_account_events(ts_now, lookback_secs)

    def calculate_unrealized_pnl(self, position):
        q = self.quote_tick(position.instrument_id)
        if q is None:
            t = self.trade_tick(position.instrument_id)
            if t is None:
                return None
            return position.unrealized_pnl(t.price)
        return position.unrealized_pnl(q.ask_price if position.is_long else q.bid_price)

    # -- components
    def strategy_ids(self) -> set:
        return set(self._strategies)

    def actor_ids(self) -> set:
        return set(self._actors)

    def exec_algorithm_ids(self) -> set:
        return set(self._exec_algorithms)

    def update_strategy(self, strategy) -> None:
        pass

    def update_actor(self, actor) -> None:
        pass

    def load_strategy(self, strategy) -> None:
        pass

    def load_actor(self, actor) -> None:
        pass

    def delete_strategy(self, strategy) -> None:
        pass

    def delete_actor(self, actor) -> None:
        pass

    # -- database (none in a backtest)
    def cache_all(self) -> None:
        pass

    cache_general = cache_currencies = cache_instruments = cache_synthetics = cache_accounts = cache_all
    cache_orders = cache_order_lists = cache_positions = cache_all

    def build_index(self) -> None:
        pass

    def clear_index(self) -> None:
        pass

    def check_integrity(self) -> bool:
        return True

    def check_residuals(self) -> bool:
        return False

    def flush_db(self) -> None:
        pass

    def heartbeat(self, timestamp) -> None:
        pass

    def set_specific_venue(self, venue) -> None:
        pass


__all__ = ["Cache"]

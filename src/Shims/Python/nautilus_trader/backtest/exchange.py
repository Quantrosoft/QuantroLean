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
"""nautilus_trader.backtest.exchange: a simulated venue - one top-of-book per instrument, its resting orders, the
account.

[MATCHING] Measured on nautilus_trader 1.231.0 (L1_MBP books, spec11 / spec18 / spec26):
- a quote tick sets bid / ask and their sizes; a trade tick sets bid = ask = its price, both sizes = its size, for
  the fills; [TRADE-CORE] (spec84) the prices a trade matches the resting orders with and later orders are checked
  against move with its aggressor side only (BUYER: ask = max(ask, p), bid = max(bid, p) for the pass, then the bid
  goes back to the last quote's; SELLER the mirror; no aggressor: both p);
- commands queue up and run after the handler that sent them, in the order they were sent; a new data point first
  updates the book and matches the resting orders, then reaches the strategies; [COMMAND-REMATCH] (spec84) once the
  commands of a time are done, the checked prices are set to the book's bid / ask and the resting orders are matched
  again (after a trade: at its price on both sides);
- a market order (no Accepted event) takes the top size at the top price, the rest in ONE fill one tick worse;
- a marketable limit is Accepted, then fills like a market order (TAKER); a resting limit fills when the ask (BUY) /
  bid (SELL) reaches its price, at the limit price, MAKER, top size first then the rest at the same price;
- a stop market triggers at ask >= trigger (BUY) / bid <= trigger (SELL) and fills like a market order, without an
  OrderTriggered event; one already in the market on submit is Rejected "STOP_MARKET BUY order stop px of X was in
  the market: bid=B, ask=A"; stop limit and limit-if-touched emit OrderTriggered and go on as a limit; market-if-touched
  (BUY ask <= trigger, SELL bid >= trigger) fills as a taker;
- a trailing stop takes its trigger from the bid (SELL) / ask (BUY) at acceptance and on each better price, each with
  an OrderUpdated; with an activation price it waits until the market reaches it; [TRAIL-AFTER] (spec84) in a
  matching pass the trails move after every order was matched; [TRAIL-NO-LAST] (spec41) one on LAST_PRICE without a
  last price (only quotes fed, only BID / ASK bars) stops the run before it is Accepted;
- bars into the venue as open, high, low, close points (spec41, spec84): a MID or LAST bar sets the bid, the ask and
  the last price; [BAR-PAIRS] a BID and an ASK bar with the same ts_init are applied together, point by point, when
  the second of them arrives; a BID or ASK bar without its partner is never applied, so until a pair came a market
  order is Rejected "no market for <id>" and nothing is matched; an order that was accepted before the market was
  two-sided fills later at its limit price (MAKER); [BAR-ORDER] bar_adaptive_high_low_ordering: open, low, high,
  close unless the high is nearer the open than the low (the BID bar of a pair decides); [BAR-TRIGGER-PX] a stop
  market, trailing stop market or market-if-touched order triggered by the high, low or close fills at its trigger
  price (the top size there, the rest one tick worse); triggered by the open, at the market;
- [SIZE-PRECISION] (spec41) an order whose quantity precision differs from the instrument's stops the run when it
  would fill;
- post-only limits that would take, and reduce-only orders that would open or grow a position, are Rejected; a
  reduce-only order bigger than the position is cut down to it (OrderUpdated) before it fills;
- GTD orders expire at the first data point at or after their expire time;
- [CONTRACT-DATES] an order on an expiring instrument before its activation or after its expiration is Rejected;
  [CONTRACT-EXPIRY] at the expiration the venue cancels the instrument's open orders and closes its open positions
  with a reduce-only MARKET order that only reaches the cache (the fill reaches the position and the strategy);
- bracket children wait for the entry fill (then Accepted, after the fill and position events); OUO / OCO: a fill or
  cancel of one cancels the others; a canceled parent cancels its waiting children, whose events carry new venue order
  ids while the order objects keep none; [REJECTED-PARENT] (spec84) the children of a rejected entry go on like new
  orders (a reduce-only stop loss is Rejected for growing the position); [CONTINGENT-CLOSED] an OCO / OUO order whose
  partner is already closed is Rejected "Contingent order <id> already closed";
- [L2-VENUE] measured (spec39): an L2_MBP / L3_MBO venue keeps a book from the deltas / depth it is fed; a market
  order takes each level of the other side at the level's price and size until it is filled; what the book cannot
  fill stays open (PARTIALLY_FILLED) and is not matched again;
- the L1 size is not consumed by own fills; venue order ids <venue>-<n>-<nnn> count per instrument (rejections take
  none), trade ids T-<16 hex>-<nnn>.

[ACCOUNT] MARGIN: balance = start - commissions + realized pnl of each closing fill; margin init = the sum over the
open orders of quantity x price (else trigger) x margin_init / leverage, maintenance = the sum over the open positions
of quantity x avg open (rounded to the price precision) x margin_maint / leverage, both rounded once; locked =
min(total, init + maintenance), never a denial for missing margin. Default leverage 10 when none is given. Every
accept, cancel, expiry, update and fill sends an AccountState. CASH: buys spend the quote currency and add the base,
sells the reverse, commissions in the quote currency."""
import hashlib
from decimal import Decimal

from nautilus_trader.accounting.accounts.base import _plain_decimal
from nautilus_trader.accounting.accounts.cash import cash_balance_locked
from nautilus_trader.accounting.error import AccountBalanceNegative
from nautilus_trader.accounting.factory import AccountFactory
from nautilus_trader.backtest.models import FillModel, MakerTakerFeeModel
from nautilus_trader.common.component import Logger
from nautilus_trader.core.datetime import unix_nanos_to_dt, unix_nanos_to_iso8601
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.book import OrderBook
from nautilus_trader.model.enums import (AccountType, AggressorSide, BookType, ContingencyType, LiquiditySide, OmsType,
                                         OptionKind, OrderSide, OrderStatus, OrderType, PriceType, TimeInForce,
                                         TrailingOffsetType, TriggerType)
from nautilus_trader.model.events.account import AccountState
from nautilus_trader.model.events.order import (OrderAccepted, OrderCanceled, OrderCancelRejected, OrderExpired,
                                                 OrderFilled, OrderModifyRejected, OrderRejected, OrderTriggered,
                                                 OrderUpdated)
from nautilus_trader.model.identifiers import (AccountId, ClientOrderId, InstrumentId, PositionId, Symbol, TradeId,
                                                VenueOrderId)
from nautilus_trader.model.instruments import BinaryOption, Equity, OptionContract
from nautilus_trader.model.objects import AccountBalance, MarginBalance, Money, Price, Quantity
from nautilus_trader.model.orders.base import MarketOrder

S = OrderStatus
_RESTING = {S.ACCEPTED, S.TRIGGERED, S.PENDING_UPDATE, S.PENDING_CANCEL, S.PARTIALLY_FILLED}
_LIMIT_LIKE = {OrderType.LIMIT, OrderType.MARKET_TO_LIMIT}
_TRIGGERED_LIMIT = {OrderType.STOP_LIMIT, OrderType.LIMIT_IF_TOUCHED, OrderType.TRAILING_STOP_LIMIT}
_TRAILING = {OrderType.TRAILING_STOP_MARKET, OrderType.TRAILING_STOP_LIMIT}
_TRIGGER_PX = {OrderType.STOP_LIMIT, OrderType.LIMIT_IF_TOUCHED}   # [TRIGGERED-LIMIT-PX] the measured kinds


def _enum(cls, value):
    if value is None or isinstance(value, cls):
        return value
    if isinstance(value, str):
        return cls[value.upper()]
    return cls(int(value))


class _Book:
    """the top of book of one instrument, its resting and waiting orders and its id counters"""
    __slots__ = ("inst", "raw_id", "bid", "ask", "bid_size", "ask_size", "last", "orders", "held", "n_orders",
                 "n_trades", "n_positions", "tick", "inc", "depth", "core_bid", "core_ask", "in_pass", "q_bid", "q_ask",
                 "pend", "bar_pt")

    def __init__(self, inst, raw_id: int, book_type=BookType.L1_MBP):
        self.inst = inst
        self.depth = None if book_type == BookType.L1_MBP else OrderBook(inst.id, book_type)   # [L2-VENUE]
        self.raw_id = raw_id
        self.bid = self.ask = self.bid_size = self.ask_size = self.last = None
        # [MATCH-CORE] measured (spec48, spec49, spec52): the prices triggers, marketability, post-only and quote
        # conversion are checked against, and the bid / ask the rejections print; set from every market update; a
        # fill of a resting order in the matching pass of an update moves it to the fill price (a buy fill the ask, a
        # sell fill the bid) for the orders after it; when the pass leaves an order open it is set back to the
        # update's prices, else the moved price stays until the next update; fills of orders on arrival do not move
        # it, and taker fills keep taking bid / ask
        self.core_bid = self.core_ask = None
        self.in_pass = False
        self.q_bid = self.q_ask = None   # [TRADE-CORE] the bid / ask of the last quote (L2: book top)
        self.pend = {}       # [BAR-PAIRS] price type -> the BID / ASK bar waiting for its partner
        self.bar_pt = False  # [BAR-TRIGGER-PX] matching a bar point after the open
        self.orders = []     # resting orders in acceptance order
        self.held = {}       # parent client order id -> children waiting for the parent's fill
        self.n_orders = 0
        self.n_trades = 0
        self.n_positions = 0   # [HEDGE-IDS] hedging position ids made so far
        self.inc = inst.price_increment
        self.tick = float(inst.price_increment)

    def price(self, value: float) -> Price:
        return Price(value, self.inst.price_precision)


class SimulatedExchange:
    any_precision = False      # a runner of programs of all releases: sizes of any precision
    last_from_bid = False      # [LAST-OF-BARS] a runner that feeds quotes made of bars: the bars' last price is the bid

    def __init__(self, venue, oms_type, account_type, starting_balances, base_currency=None, default_leverage=None,
                 leverages=None, margin_model=None, modules=None, fill_model=None, fee_model=None, latency_model=None,
                 book_type=BookType.L1_MBP, routing=False, reject_stop_orders=True, support_gtd_orders=True,
                 support_contingent_orders=True, use_position_ids=True, use_random_ids=False, use_reduce_only=True,
                 use_market_order_acks=False, bar_execution=True, bar_adaptive_high_low_ordering=False,
                 trade_execution=True, frozen_account=False, allow_cash_borrowing=False, **_ignored):
        self.id = venue
        self.oms_type = _enum(OmsType, oms_type)
        self.account_type = _enum(AccountType, account_type)
        self.base_currency = base_currency
        self.starting_balances = list(starting_balances)
        self.default_leverage = Decimal(str(default_leverage)) if default_leverage is not None else Decimal(10)
        self.leverages = dict(leverages or {})
        self.margin_model = margin_model
        self.modules = list(modules or [])
        self.fill_model = fill_model if fill_model is not None else FillModel()
        self.fee_model = fee_model if fee_model is not None else MakerTakerFeeModel()
        self.latency_model = latency_model
        self.book_type = _enum(BookType, book_type)
        self.reject_stop_orders = bool(reject_stop_orders)
        self.support_gtd_orders = bool(support_gtd_orders)
        self.support_contingent_orders = bool(support_contingent_orders)
        self.use_reduce_only = bool(use_reduce_only)
        self.use_market_order_acks = bool(use_market_order_acks)
        self.bar_execution = bool(bar_execution)
        self.bar_adaptive_high_low_ordering = bool(bar_adaptive_high_low_ordering)
        self.trade_execution = bool(trade_execution)
        self.frozen_account = bool(frozen_account)
        self.allow_cash_borrowing = bool(allow_cash_borrowing)
        self.account_id = AccountId(f"{venue}-001")
        self._portfolio_log = Logger("Portfolio")
        self.instruments = {}
        self._books = {}
        self._queue = []
        self._cache = self._clock = self._exec = self._msgbus = None
        self._trader_id = None
        self._total = {}
        self._locks = {}   # instrument id -> {currency: raw locked} ([CASH-LOCK])
        self._live_margins = {}   # instrument id -> margin object of the last account state ([MARGIN-LIVE-OBJECTS])
        self._generated_positions = {}   # strategy id -> generated hedging position ids so far (spec80)

    def __repr__(self) -> str:
        return f"SimulatedExchange(id={self.id}, oms_type={self.oms_type.name}, account_type={self.account_type.name})"

    # -- wiring
    def register(self, cache, clock, exec_engine, msgbus, trader_id) -> None:
        self._cache, self._clock, self._exec, self._msgbus = cache, clock, exec_engine, msgbus
        self._trader_id = trader_id

    def add_instrument(self, instrument) -> None:
        if instrument.id.venue != self.id:
            raise ValueError(f"Venue of instrument id {instrument.id} not equal to venue {self.id}")
        self.instruments[instrument.id] = instrument
        self._books[instrument.id] = _Book(instrument, len(self._books) + 1, self.book_type)

    def get_account(self):
        return self._cache.account(self.account_id) if self._cache is not None else None

    def get_book(self, instrument_id):
        return self._books.get(instrument_id)

    def best_bid_price(self, instrument_id):
        b = self._books.get(instrument_id)
        return b.bid if b is not None else None

    def best_ask_price(self, instrument_id):
        b = self._books.get(instrument_id)
        return b.ask if b is not None else None

    # -- account
    def initialize_account(self) -> None:
        self._total = {}
        self._locks = {}   # instrument id -> {currency: raw locked} ([CASH-LOCK])
        self._live_margins = {}   # instrument id -> margin object of the last account state ([MARGIN-LIVE-OBJECTS])
        for m in self.starting_balances:
            self._total[m.currency] = m.as_decimal()
        state = self._state(self._clock.timestamp_ns())   # measured (spec20): the first event carries the run start
        existing = self._cache.account(self.account_id)
        if existing is not None:
            # [RERUN-FIRST-ITERATION] measured (spec76): a run that starts over keeps the account and appends a state
            # with the starting balances
            existing.apply(state)
            self._msgbus.publish(f"events.account.{self.account_id}", state)
            return
        account = AccountFactory.create(state)
        if self.account_type == AccountType.CASH:
            account.allow_borrowing = self.allow_cash_borrowing
        if self.account_type == AccountType.MARGIN:
            account.set_default_leverage(self.default_leverage)
            for iid in self.instruments:
                account.set_leverage(iid, self._leverage(iid))
            for iid, lev in self.leverages.items():
                account.set_leverage(iid, Decimal(str(lev)))
        self._cache.add_account(account)

    def _leverage(self, iid) -> Decimal:
        lev = self.leverages.get(iid)
        return Decimal(str(lev)) if lev is not None else self.default_leverage

    def _margins(self) -> dict:
        """instrument id -> (currency, init Decimal, maintenance Decimal)"""
        out = {}
        if self.account_type != AccountType.MARGIN:
            return out
        for iid, book in self._books.items():
            inst = book.inst
            lev = self._leverage(iid)
            mult = Decimal(str(inst.multiplier))
            init = Decimal(0)
            for o in book.orders:
                if not o.is_open:   # a filled order waits in the book until it is dropped
                    continue
                px = getattr(o, "price", None)
                if px is None:
                    px = getattr(o, "trigger_price", None)
                if px is None:
                    continue
                # [INIT-FULL-QTY] measured (account probe): a partly filled order keeps its full quantity
                init += o.quantity.as_decimal() * px.as_decimal() * mult
            init = init * Decimal(str(inst.margin_init)) / lev
            maint = Decimal(0)
            for p in self._cache.positions_open(instrument_id=iid):
                avg = Decimal(str(round(p.avg_px_open, inst.price_precision)))
                maint += p.quantity.as_decimal() * avg * mult
            maint = maint * Decimal(str(inst.margin_maint)) / lev
            if init or maint:
                out[iid] = (inst.get_settlement_currency(), init, maint)
        return out

    def _lock_instrument(self, instrument_id) -> None:
        """[CASH-LOCK] measured (spec53): after an order event of an instrument has reached the order, what the
        instrument's open orders (accepted, triggered, pending, partly filled) lock is made new, each rounded once:
        a buy its full quantity (not the rest of a partly filled order) x its limit price, or its trigger price when
        it has none, x the multiplier in the quote currency; a sell its quantity in the base currency (an instrument
        without one: that amount of the quote currency); a currency without a balance locks nothing and prints
        'Cannot recalculate balance when no current balance'; a reduce-only order locks nothing (spec53)"""
        inst = self.instruments.get(instrument_id)
        if inst is None:
            return
        out = {}
        missing = False
        for o in self._cache.orders_open(instrument_id=instrument_id):
            if o.is_reduce_only:
                continue
            px = getattr(o, "price", None)
            if px is None:
                px = getattr(o, "trigger_price", None)
            if px is None and o.side == OrderSide.BUY:
                continue
            m = cash_balance_locked(inst, o.side, o.quantity, px)
            if m.currency not in self._total:
                missing = True
                continue
            out[m.currency] = out.get(m.currency, 0) + m.raw
        if missing:
            print("Cannot recalculate balance when no current balance")
        self._locks[instrument_id] = out

    def _cash_locks(self) -> dict:
        """currency -> the raw sum of the instruments' locks ([CASH-LOCK])"""
        out = {}
        for per in self._locks.values():
            for cur, raw in per.items():
                out[cur] = out.get(cur, 0) + raw
        return out

    def _state(self, ts: int) -> AccountState:
        margins = self._margins()
        used = {}
        for cur, init, maint in margins.values():   # [LOCKED-ROUNDED] measured (spec19, spec26): locked is the sum
            used[cur] = used.get(cur, Decimal(0)) + Money(init, cur).as_decimal() + Money(maint, cur).as_decimal()
            # of the margins as rounded Money (33.17 + 33.02 = 66.19, not the rounded raw sum 66.18)
        cash = self._cash_locks() if self.account_type == AccountType.CASH else {}
        balances = []
        for cur, total in self._total.items():
            t = Money(total, cur)
            if cur in cash:   # [CASH-LOCK] capped at the total (spec53)
                locked = Money.from_raw(min(t.raw, cash[cur]), cur) if t.raw > 0 else Money(0, cur)
            else:
                locked = Money(min(total, used.get(cur, Decimal(0))), cur) if total > 0 else Money(0, cur)
            balances.append(AccountBalance(t, locked, Money.from_raw(t.raw - locked.raw, cur)))
        mbs = [MarginBalance(Money(i, c), Money(m, c), iid) for iid, (c, i, m) in margins.items()]
        return AccountState(self.account_id, self.account_type, self.base_currency, False, balances, mbs, {},
                            UUID4(), ts, ts)

    def _account_event(self, ts: int, instrument_id=None) -> None:
        account = self._cache.account(self.account_id)
        if account is None or self.frozen_account:   # measured: a frozen account keeps its one starting state
            return
        if instrument_id is not None and self.account_type == AccountType.CASH:
            self._lock_instrument(instrument_id)
        state = self._state(ts)
        self._carry_margins(state)
        account.apply(state)
        self._msgbus.publish(f"events.account.{self.account_id}", state)

    def _carry_margins(self, state) -> None:
        """[MARGIN-LIVE-OBJECTS] measured (spec20, spec23, account probe): the margin objects of the last account state
        stay the account's own and take each change before the next state is made - first the initial margin (the
        orders), then the maintenance (the positions); an instrument left with no open position and no initial margin
        loses its entry without its maintenance being set. A state's margins therefore show the values of the next
        change; the new state gets new objects."""
        new = {mb.instrument_id: mb for mb in state.margins}
        for iid, obj in self._live_margins.items():
            nm = new.get(iid)
            zero = Money(0, obj.currency)
            obj.initial = nm.initial if nm is not None else zero
            if self._cache.positions_open(instrument_id=iid):
                obj.maintenance = nm.maintenance if nm is not None else zero
            elif obj.initial.raw != 0:
                obj.maintenance = zero
        self._live_margins = new

    def _refresh_margins(self) -> None:
        """the margins and locked balances after a position changed, without an event"""
        account = self._cache.account(self.account_id)
        if account is None:
            return
        state = self._state(self._clock.timestamp_ns())
        account.update_balances(state.balances)
        if hasattr(account, "update_margin"):
            for mb in state.margins:
                account.update_margin(mb)
            for iid in list(getattr(account, "margins", lambda: {})()):
                if iid not in {mb.instrument_id for mb in state.margins}:
                    account.clear_margin(iid)

    def _fill_negative(self, account, fill, deltas) -> None:
        """[BALANCE-NEGATIVE] measured (spec53): the fill reaches the order (FILLED, in the cache) but no strategy
        and no position; the balances change in order (base, then quote with the commission) up to the one that
        would go below zero, which raises AccountBalanceNegative; no account state is made"""
        balances = []
        for cur, d in deltas:
            total = Money(self._total.get(cur, Decimal(0)) + d, cur)
            old = account.balance(cur) if account is not None else None
            locked = old.locked if old is not None else Money(0, cur)
            balances.append(AccountBalance(total, locked, Money.from_raw(total.raw - locked.raw, cur)))
        for cur, d in deltas[:-1]:
            self._total[cur] = self._total.get(cur, Decimal(0)) + d
        self._exec.apply_fill(fill)
        account.update_balances(balances)
        raise AccountBalanceNegative(_plain_decimal(balances[-1].total.as_decimal()), deltas[-1][0])

    def _book_fill_balance(self, book, order, qty, px, commission):
        """the fill's balance changes into the venue's totals; a cash fill that would take a balance below zero
        changes nothing and returns the changes up to that one ([BALANCE-NEGATIVE])"""
        inst = book.inst
        if self.frozen_account:
            return None
        if self.account_type == AccountType.CASH:
            # [CASH-FILL] measured (spec53): the base currency (if any) by the quantity, then the quote currency by
            # quantity x price x multiplier, the commission in its currency; a change below zero in a currency
            # without a balance logs an error and changes no balance; one above zero opens the balance
            base, quote = getattr(inst, "base_currency", None), inst.quote_currency
            notional = qty.as_decimal() * px.as_decimal() * Decimal(str(inst.multiplier))
            sign = 1 if order.side == OrderSide.BUY else -1
            deltas = {}
            if base is not None:
                deltas[base] = sign * qty.as_decimal()
            deltas[quote] = deltas.get(quote, Decimal(0)) - sign * notional
            if commission is not None:
                deltas[commission.currency] = deltas.get(commission.currency, Decimal(0)) - commission.as_decimal()
            for cur, d in deltas.items():
                if cur not in self._total and d < 0:
                    self._portfolio_log.error(f"Cannot complete transaction: no {cur} to deduct a {Money(d, cur).to_formatted_str()} "
                                              f"realized PnL from")
                    return None
            if not self.allow_cash_borrowing:
                items = list(deltas.items())
                for i, (cur, d) in enumerate(items):
                    if self._total.get(cur, Decimal(0)) + d < 0:
                        return items[:i + 1]
            for cur, d in deltas.items():
                self._total[cur] = self._total.get(cur, Decimal(0)) + d
            return None
        elif isinstance(inst, (OptionContract, BinaryOption)):
            # [OPTION-PREMIUM] measured (optacct probe, spec79): on a margin account an option or a binary option
            # pays its premium like a cash fill - a buy takes quantity x price x multiplier, a sell adds it; no
            # realized pnl reaches the balance
            notional = qty.as_decimal() * px.as_decimal() * Decimal(str(inst.multiplier))
            cur = inst.quote_currency
            self._total[cur] = self._total.get(cur, Decimal(0)) + (-notional if order.side == OrderSide.BUY
                                                                   else notional)
        else:
            account = self._cache.account(self.account_id)
            position = self._cache.position(self._position_id(book, order)) if self.oms_type == OmsType.NETTING \
                else self._hedge_position(order)
            if position is not None and not position.is_closed and account is not None:
                fill = _FillView(order.side, qty, px)
                for pnl in account.calculate_pnls(inst, fill, position):
                    self._total[pnl.currency] = self._total.get(pnl.currency, Decimal(0)) + pnl.as_decimal()
        if commission is not None:
            c = commission.currency
            self._total[c] = self._total.get(c, Decimal(0)) - commission.as_decimal()

    # -- ids
    def _venue_order_id(self, book) -> VenueOrderId:
        book.n_orders += 1
        return VenueOrderId(f"{self.id}-{book.raw_id}-{book.n_orders:03d}")

    def _trade_id(self, book, ts: int) -> TradeId:
        book.n_trades += 1
        h = hashlib.blake2b(f"{self.id}|{book.inst.id}|{ts}|{book.n_trades}".encode(), digest_size=8).hexdigest()
        return TradeId(f"T-{h}-{book.n_trades:03d}")

    def _hedge_order_position_id(self, order):
        """the position a hedging order works on: its own, else the one given to submit_order"""
        if order.position_id is not None:
            return order.position_id
        return self._cache.position_id(order.client_order_id)

    def _hedge_position(self, order):
        pid = self._hedge_order_position_id(order)
        return self._cache.position(pid) if pid is not None else None

    def _position_id(self, book, order):
        """[HEDGE-IDS] measured (hedgeid probe, spec81): netting '<instrument>-<strategy>'; hedging the order's
        position (or the one given to submit_order), else a new '<venue>-<instrument raw id>-<nnn>' counted per
        instrument"""
        if self.oms_type == OmsType.NETTING:
            return PositionId(f"{order.instrument_id}-{order.strategy_id}")
        pid = self._hedge_order_position_id(order)
        if pid is not None:
            return pid
        book.n_positions += 1
        return PositionId(f"{self.id}-{book.raw_id}-{book.n_positions:03d}")

    # -- events
    def _ids(self, order) -> tuple:
        return self._trader_id, order.strategy_id, order.instrument_id, order.client_order_id

    def _emit(self, event, ts=None) -> None:
        """ts given: [STATE-BEFORE-EVENT] the account state is made once the order took the event, before the
        strategy gets it"""
        self._exec.process(event, None if ts is None else (lambda: self._account_event(ts, event.instrument_id)))

    def _accept(self, book, order, ts: int, vid=None) -> None:
        vid = vid if vid is not None else self._venue_order_id(book)
        book.orders.append(order)
        self._emit(OrderAccepted(*self._ids(order), vid, self.account_id, UUID4(), ts, ts), ts)

    def _reject(self, order, reason: str, ts: int, due_post_only: bool = False) -> None:
        self._emit(OrderRejected(*self._ids(order), self.account_id, reason, UUID4(), ts, ts,
                                 due_post_only=due_post_only))

    def _drop(self, book, order) -> None:
        if order in book.orders:
            book.orders.remove(order)

    def _cancel(self, book, order, ts: int, cascade: bool = True) -> None:
        vid = order.venue_order_id if order.venue_order_id is not None else self._venue_order_id(book)
        self._drop(book, order)
        self._emit(OrderCanceled(*self._ids(order), vid, self.account_id, UUID4(), ts, ts), ts)
        if cascade:
            self._cancel_children(book, order, ts)
            self._cancel_linked(book, order, ts)

    def _cancel_children(self, book, order, ts: int) -> None:
        for child in book.held.pop(order.client_order_id, []):
            if not child.is_closed:
                self._cancel(book, child, ts, cascade=False)

    def _cancel_linked(self, book, order, ts: int) -> None:
        if order.contingency_type not in (ContingencyType.OCO, ContingencyType.OUO):
            return
        for cid in order.linked_order_ids or []:
            other = self._cache.order(cid)
            if other is not None and not other.is_closed and other.status != S.SUBMITTED:
                ob = self._books.get(other.instrument_id, book)
                self._cancel(ob, other, ts, cascade=False)

    def _expire(self, book, order, ts: int) -> None:
        self._drop(book, order)
        self._emit(OrderExpired(*self._ids(order), order.venue_order_id, self.account_id, UUID4(), ts, ts), ts)
        self._cancel_children(book, order, ts)
        self._cancel_linked(book, order, ts)

    def _update(self, order, ts: int, quantity=None, price=None, trigger_price=None, venue_order_id="keep"):
        vid = order.venue_order_id if venue_order_id == "keep" else venue_order_id
        self._emit(OrderUpdated(*self._ids(order), vid, self.account_id,
                                quantity if quantity is not None else order.quantity,
                                price if price is not None else getattr(order, "price", None),
                                trigger_price if trigger_price is not None else getattr(order, "trigger_price", None),
                                UUID4(), ts, ts), ts)   # measured (spec53): every OrderUpdated makes a state

    def _quote_to_base(self, book, order, px, ts: int) -> None:
        """[QUOTE-QTY] measured (spec47, spec48): a quote-quantity order gets its base quantity (quote amount / price,
        rounded to the size increment) in an OrderUpdated without price and trigger: an order with a limit price on
        arrival at that price, before its acceptance; a market-type order (market, stop-market, market-if-touched,
        trailing stop) right before its first fill, at the fill price"""
        base = book.inst.make_qty(order.quantity.as_decimal() / px.as_decimal())
        self._emit(OrderUpdated(*self._ids(order), order.venue_order_id, self.account_id, base, None, None,
                                UUID4(), ts, ts), ts)

    def _top_px(self, book, order):
        """the best price on the other side: the first level a taker fill of the order would take"""
        buy = order.side == OrderSide.BUY
        if book.depth is not None:
            levels = book.depth.asks() if buy else book.depth.bids()
            return levels[0].price if levels else None
        return book.core_ask if buy else book.core_bid   # [MATCH-CORE] measured (spec48): converted at the core price

    # -- commands
    def send(self, command) -> None:
        self._queue.append(command)

    def process(self, ts: int) -> None:
        q = self._queue
        if not q:
            return
        self._drain(ts)
        # [COMMAND-REMATCH] measured (spec84): once the commands of a time are done, the checked prices are set to the
        # book's bid / ask (after a trade tick: its price, both sides; the next trade moves from there) and every
        # resting order is matched again
        for book in self._books.values():
            if book.bid is not None and book.ask is not None:
                book.core_bid, book.core_ask = book.bid, book.ask
                if book.orders:
                    self._iterate(book, ts)

    def _drain(self, ts: int) -> None:
        q = self._queue
        while q:
            command = q.pop(0)
            kind = command[0]
            if kind == "submit":
                self._submit(command[1], ts)
            elif kind == "submit_list":
                self._submit_list(command[1], ts)
            elif kind == "modify":
                self._modify(command[1], command[2], command[3], command[4], ts)
            elif kind == "cancel":
                self._cancel_command(command[1], ts)
            elif kind == "cancel_all":
                self._cancel_all(command[1], command[2], command[3], ts)

    def _submit_list(self, order_list, ts: int) -> None:
        orders = list(order_list.orders)
        ids = {o.client_order_id for o in orders}
        for o in orders:
            if o.parent_order_id is not None and o.parent_order_id in ids:
                parent = self._cache.order(o.parent_order_id)
                # [REJECTED-PARENT] measured (spec84): the children of a rejected entry go on like new orders
                if parent is not None and parent.contingency_type == ContingencyType.OTO and \
                        parent.status not in (S.FILLED, S.REJECTED):
                    book = self._books.get(o.instrument_id)
                    if book is not None:
                        book.held.setdefault(o.parent_order_id, []).append(o)
                        continue
            self._submit(o, ts)

    def _submit(self, order, ts: int) -> None:
        if order.is_closed:
            return
        book = self._books.get(order.instrument_id)
        if book is None:
            self._reject(order, f"Instrument {order.instrument_id} not found", ts)
            return
        if not self._contract_live(book, order, ts):
            return
        if order.contingency_type in (ContingencyType.OCO, ContingencyType.OUO):
            # [CONTINGENT-CLOSED] measured (spec84): an order whose OCO / OUO partner is already closed is Rejected
            for cid in order.linked_order_ids or []:
                other = self._cache.order(cid)
                if other is not None and other.is_closed:
                    self._reject(order, f"Contingent order {cid} already closed", ts)
                    return
        if order.time_in_force == TimeInForce.GTD and not self.support_gtd_orders:
            self._reject(order, "GTD orders not supported", ts)
            return
        t = order.order_type
        side = order.side
        if self.account_type == AccountType.CASH and side == OrderSide.SELL and isinstance(book.inst, Equity):
            # [CASH-NO-SHORT] measured (spec53): an equity sell on a cash account needs a long position of at least
            # its quantity (each order on its own); FX, crypto and futures may go short
            if self.oms_type == OmsType.NETTING:
                position = self._cache.position(PositionId(f"{order.instrument_id}-{order.strategy_id}"))
            else:
                position = self._hedge_position(order)
            if position is None or not position.is_long or position.quantity < order.quantity:
                self._reject(order, f"SHORT SELLING not permitted on a CASH account with position {position!r} "
                                    f"and order {order!r}", ts)
                return
        if self.use_reduce_only and order.is_reduce_only and self._would_increase(book, order):
            self._reject(order, f"REDUCE_ONLY {t.name} {side.name} order would have increased position", ts)
            return
        if order.is_quote_quantity and getattr(order, "price", None) is not None:
            self._quote_to_base(book, order, order.price, ts)   # [QUOTE-QTY] on arrival, at the limit price
        if t == OrderType.MARKET:
            if book.bid is None or book.ask is None:   # measured (spec51): a quote quantity says what failed
                self._reject(order, f"no market for {order.instrument_id}" +
                             (" to convert quote quantity to base" if order.is_quote_quantity else ""), ts)
                return
            self._fill_taker(book, order, ts)
            return
        if t == OrderType.MARKET_TO_LIMIT:
            if book.bid is None or book.ask is None:
                self._reject(order, f"no market for {order.instrument_id}", ts)
                return
            # [MTL-ARRIVAL] measured (spec19, spec44): the price is set first (OrderUpdated without a venue order id),
            # then the taker fill; only a rest that stays open is accepted after it, under the fill's venue order id
            self._update(order, ts, None, self._taker_chunks(book, order, None)[0][0], None, venue_order_id=None)
            self._fill_taker(book, order, ts, market_to_limit=True)
            if not order.is_closed:
                self._accept(book, order, ts, order.venue_order_id)
                # [REST-IN-PASS] measured (spec44, spec53): a marketable rest fills as MAKER in the pass after all
                # commands of the time ([COMMAND-REMATCH]), not at its acceptance - after the market orders
                # submitted with it
            return
        if t in _LIMIT_LIKE:
            if order.is_post_only and book.bid is not None and book.ask is not None and \
                    self._limit_marketable(book, order, order.price):
                bid, ask = book.core_bid, book.core_ask   # [MATCH-CORE] measured (spec52)
                self._reject(order, f"POST_ONLY {t.name} {side.name} order limit px of {order.price} would have "
                                    f"been a TAKER: bid={bid}, ask={ask}", ts, due_post_only=True)
                return
            self._accept(book, order, ts)
            if book.bid is not None and book.ask is not None and self._limit_marketable(book, order, order.price):
                self._fill_taker(book, order, ts, limit=order.price)
            return
        if t in (OrderType.STOP_MARKET, OrderType.STOP_LIMIT):
            if self._stop_hit(book, side, order.trigger_price, order):
                if self.reject_stop_orders:
                    what = "stop px" if t == OrderType.STOP_MARKET else "trigger px"
                    self._reject(order, f"{t.name} {side.name} order {what} of {order.trigger_price} was in the "
                                        f"market: bid={book.core_bid}, ask={book.core_ask}", ts)   # [MATCH-CORE]
                    return
            self._accept(book, order, ts)
            self._match_one(book, order, ts)
            return
        if t in _TRAILING:
            if order.trigger_type == TriggerType.LAST_PRICE and book.last is None:
                self._trail(book, order, ts, accepting=True)   # [TRAIL-NO-LAST] raises before the acceptance
            self._accept(book, order, ts)
            self._trail(book, order, ts, accepting=True)
            # [REST-IN-PASS] measured (spec88): a trailing stop in the market at its acceptance fills in the pass after
            # all commands of the time, after the stop orders submitted with it were rejected
            return
        self._accept(book, order, ts)
        self._match_one(book, order, ts)

    @staticmethod
    def _contract_dates(inst) -> tuple:
        """(activation_ns, expiration_ns) of an expiring instrument (futures, options), else (None, None); a binary
        option has neither check nor expiration (measured, expkinds / expclose probes, spec79)"""
        if isinstance(inst, BinaryOption):
            return None, None
        act = getattr(inst, "activation_ns", None)
        exp = getattr(inst, "expiration_ns", None)
        if not isinstance(exp, int) or exp <= 0:
            return None, None
        return (act if isinstance(act, int) else None), exp

    def _contract_live(self, book, order, ts: int) -> bool:
        """[CONTRACT-DATES] measured (spec77): an order before the activation or after the expiration is Rejected
        (at either time itself it is taken)"""
        act, exp = self._contract_dates(book.inst)
        if exp is None:
            return True
        iid = book.inst.id
        if act is not None and ts < act:
            self._reject(order, f"Contract {iid} not yet active, activation {unix_nanos_to_iso8601(act)}", ts)
            return False
        if ts > exp:
            self._reject(order, f"Contract {iid} has expired, expiration {unix_nanos_to_iso8601(exp)}", ts)
            return False
        return True

    def expirations(self) -> list:
        """(expiration_ns, instrument id) of the expiring instruments of this venue"""
        out = []
        for iid, book in self._books.items():
            exp = self._contract_dates(book.inst)[1]
            if exp is not None:
                out.append((exp, iid))
        return out

    def expire_instrument(self, instrument_id, ts: int) -> None:
        """[CONTRACT-EXPIRY] measured (spec77): at the expiration time (once the data or the run end reach it) the
        venue cancels the instrument's open orders in the order they rest, then closes each open position with a
        reduce-only GTC MARKET order 'EXPIRATION-LEG-<uuid>' tagged EXPIRATION_<venue>_CLOSE that only enters the
        cache (it stays INITIALIZED): a TAKER fill at the bid (long) or the ask (short) under a new venue order id
        reaches the strategy and closes the position; nothing happens without orders or positions"""
        book = self._books.get(instrument_id)
        if book is None:
            return
        for order in list(book.orders):
            if not order.is_closed:
                self._cancel(book, order, ts)
        if isinstance(book.inst, OptionContract):
            for position in list(self._cache.positions_open(instrument_id=instrument_id)):
                self._expire_option(book, position, ts)
            return
        for position in list(self._cache.positions_open(instrument_id=instrument_id)):
            long = position.is_long
            px = book.bid if long else book.ask
            if px is None:
                continue
            order = MarketOrder(self._trader_id, position.strategy_id, instrument_id,
                                ClientOrderId(f"EXPIRATION-LEG-{UUID4()}"), OrderSide.SELL if long else OrderSide.BUY,
                                position.quantity, UUID4(), ts, time_in_force=TimeInForce.GTC, reduce_only=True,
                                tags=[f"EXPIRATION_{self.id}_CLOSE"])
            self._cache.add_order(order, position.id)
            order.position_id = position.id   # the fill closes this position (hedging included)
            self._fill(book, order, px, position.quantity, LiquiditySide.TAKER, ts)

    def _expire_option(self, book, position, ts: int) -> None:
        """[OPTION-EXPIRY] measured (optex probe, spec80): an open option position at its expiration needs the
        underlying '<underlying>.<this venue>' (else the error 'No underlying instrument') and its last price from
        trade ticks or bars (else 'No underlying price'; both keep the position open). In the money (a call above,
        a put below the strike) a MARKET '<venue>-LEG-EX-<8 hex>-CLOSE' (reduce-only, tag
        EXPIRATION_<venue>_PHYSICAL_CLOSE) closes the option at 0 and '...-OPEN' (tag EXPIRATION_<venue>_PHYSICAL_OPEN)
        takes quantity x multiplier of the underlying at the strike: a long call and a short put buy, a short call
        and a long put sell. Otherwise (at the strike too) '<venue>-LEG-OTM-<8 hex>' (tag EXPIRATION_<venue>_OTM)
        closes it at 0. Each order is accepted (all accepts first) and then filled as a TAKER; its venue order id
        and trade id are its client order id; the strategy is the position's; a hedging underlying position gets a
        generated id P-<yyyymmdd>-<hhmmss>-<trader tag>-<strategy tag>-<n>"""
        inst = book.inst
        under_id = InstrumentId(Symbol(str(inst.underlying)), self.id)
        under = self._cache.instrument(under_id)
        log = Logger(f"OrderMatchingEngine({self.id})")
        if under is None:
            log.error(f"No underlying instrument for option {inst.id}")
            return
        ub = self._books.get(under_id)
        last = ub.last if ub is not None else None
        if last is None:
            log.error(f"No underlying price for option {inst.id}")
            return
        long = position.is_long
        strike = inst.strike_price.as_double()
        itm = last.as_double() > strike if inst.option_kind == OptionKind.CALL else last.as_double() < strike
        tag = str(UUID4())[:8]
        close_side = OrderSide.SELL if long else OrderSide.BUY

        def market(iid, cid, side, qty, reduce_only, label):
            o = MarketOrder(self._trader_id, position.strategy_id, iid, ClientOrderId(cid), side, qty, UUID4(), ts,
                            time_in_force=TimeInForce.GTC, reduce_only=reduce_only,
                            tags=[f"EXPIRATION_{self.id}_{label}"])
            return o

        legs = []
        if itm:
            close = market(inst.id, f"{self.id}-LEG-EX-{tag}-CLOSE", close_side, position.quantity, True,
                           "PHYSICAL_CLOSE")
            buy = long == (inst.option_kind == OptionKind.CALL)
            qty = Quantity.from_str(str(float(position.quantity) * float(inst.multiplier)))
            open_ = market(under_id, f"{self.id}-LEG-EX-{tag}-OPEN", OrderSide.BUY if buy else OrderSide.SELL, qty,
                           False, "PHYSICAL_OPEN")
            legs = [(book, close, Price(0, inst.price_precision), position.id),
                    (ub, open_, inst.strike_price, None)]
        else:
            close = market(inst.id, f"{self.id}-LEG-OTM-{tag}", close_side, position.quantity, True, "OTM")
            legs = [(book, close, Price(0, inst.price_precision), position.id)]
        for leg_book, order, _px, pid in legs:
            if pid is None and self.oms_type == OmsType.HEDGING:
                pid = self._generated_position_id(position.strategy_id, ts)
            self._cache.add_order(order, pid)
            order.position_id = pid
        for leg_book, order, _px, _pid in legs:
            self._emit(OrderAccepted(*self._ids(order), VenueOrderId(order.client_order_id.value), self.account_id,
                                     UUID4(), ts, ts), ts)
        for leg_book, order, px, _pid in legs:
            self._fill(leg_book, order, px, order.quantity, LiquiditySide.TAKER, ts,
                       trade_id=TradeId(order.client_order_id.value))

    def _generated_position_id(self, strategy_id, ts: int) -> PositionId:
        """the position id the original generates for a fill without one on a hedging venue (spec80)"""
        n = self._generated_positions.get(strategy_id, 0) + 1
        self._generated_positions[strategy_id] = n
        stamp = unix_nanos_to_dt(ts).strftime("%Y%m%d-%H%M%S")
        return PositionId(f"P-{stamp}-{self._trader_id.get_tag()}-{strategy_id.get_tag()}-{n}")

    def _would_increase(self, book, order) -> bool:
        position = self._cache.position(self._position_id(book, order)) if self.oms_type == OmsType.NETTING \
            else self._hedge_position(order)
        if position is None or position.is_closed or position.quantity.as_double() == 0:
            return True
        return (position.is_long and order.side == OrderSide.BUY) or \
               (position.is_short and order.side == OrderSide.SELL)

    def _modify(self, order, quantity, price, trigger_price, ts: int) -> None:
        if order.is_closed:
            self._emit(OrderModifyRejected(*self._ids(order), order.venue_order_id, self.account_id,
                                           f"{order.client_order_id} already closed", UUID4(), ts, ts))
            return
        book = self._books.get(order.instrument_id)
        self._update(order, ts, quantity, price, trigger_price)
        if book is not None and order in book.orders:
            self._match_one(book, order, ts)

    def _cancel_command(self, order, ts: int) -> None:
        book = self._books.get(order.instrument_id)
        if order.is_closed or book is None:
            self._emit(OrderCancelRejected(*self._ids(order), order.venue_order_id, self.account_id,
                                           f"{order.client_order_id} already closed", UUID4(), ts, ts))
            return
        for parent, children in list(book.held.items()):
            if order in children:
                children.remove(order)
        self._cancel(book, order, ts)

    def _cancel_all(self, strategy_id, instrument_id, order_side, ts: int) -> None:
        book = self._books.get(instrument_id)
        if book is None:
            return
        for o in list(book.orders):
            if o.strategy_id == strategy_id and not o.is_closed and \
                    (order_side in (None, OrderSide.NO_ORDER_SIDE) or o.side == order_side):
                self._cancel(book, o, ts)

    # -- market data
    def process_quote_tick(self, tick) -> None:
        book = self._books.get(tick.instrument_id)
        if book is None:
            return
        book.bid, book.ask = tick.bid_price, tick.ask_price
        book.bid_size, book.ask_size = tick.bid_size, tick.ask_size
        book.core_bid, book.core_ask = book.bid, book.ask
        book.q_bid, book.q_ask = book.bid, book.ask
        if self.last_from_bid:
            book.last = book.bid
        if book.orders:
            self._iterate(book, tick.ts_init)

    def process_order_book(self, data) -> None:
        """[L2-VENUE] deltas / depth into the venue's book, its top into bid / ask, then the resting orders"""
        book = self._books.get(data.instrument_id)
        if book is None or book.depth is None:
            return
        book.depth.apply(data)
        top = book.depth
        book.bid, book.bid_size = top.best_bid_price(), top.best_bid_size()
        book.ask, book.ask_size = top.best_ask_price(), top.best_ask_size()
        book.core_bid, book.core_ask = book.bid, book.ask
        book.q_bid, book.q_ask = book.bid, book.ask
        if book.orders and book.bid is not None and book.ask is not None:
            self._iterate(book, data.ts_init)

    def process_trade_tick(self, tick) -> None:
        book = self._books.get(tick.instrument_id)
        if book is None:
            return
        book.last = tick.price
        if not self.trade_execution:
            return
        p = tick.price
        book.bid = book.ask = p   # the fills take the trade price, both sides
        book.bid_size = book.ask_size = tick.size
        # [TRADE-CORE] measured (spec84, a quote and trades of each aggressor side, then orders checked on arrival):
        # the checked prices move with the aggressor only. A BUYER trade at p matches the resting orders with
        # ask = max(ask, p) and bid = max(bid, p), then keeps that ask and sets the bid back to the last quote's; a
        # SELLER trade matches with bid = min(bid, p) and ask = min(ask, p), then keeps that bid and sets the ask
        # back to the last quote's; without a quote so far the other side takes the kept side's price; a trade
        # without aggressor sets both to p. So a BUYER trade fills resting sell limits up to p (at their price),
        # triggers buy stops and sell if-touched orders and moves sell trails, never sell stops or buy limits.
        side = tick.aggressor_side
        cb, ca = book.core_bid, book.core_ask
        if side == AggressorSide.BUYER:
            ask = p if ca is None or p > ca else ca
            bid = p if cb is None or p > cb else cb
            after = (book.q_bid if book.q_bid is not None else ask), ask
        elif side == AggressorSide.SELLER:
            bid = p if cb is None or p < cb else cb
            ask = p if ca is None or p < ca else ca
            after = bid, (book.q_ask if book.q_ask is not None else bid)
        else:
            bid = ask = p
            after = p, p
        book.core_bid, book.core_ask = bid, ask
        if book.orders:
            self._iterate(book, tick.ts_init)
        book.core_bid, book.core_ask = after

    def process_bar(self, bar) -> None:
        book = self._books.get(bar.bar_type.instrument_id)
        if book is None or not self.bar_execution:
            return
        pt = bar.bar_type.spec.price_type
        if pt in (PriceType.BID, PriceType.ASK):
            # [BAR-PAIRS] measured (spec84): a BID or ASK bar waits for the other side's bar with the same ts_init
            # (either may come first; a later one of the same side replaces the waiting one); the pair is applied
            # point by point as (bid, ask); a bar without its partner is never applied
            other = PriceType.ASK if pt == PriceType.BID else PriceType.BID
            mate = book.pend.get(other)
            if mate is None or mate.ts_init != bar.ts_init:
                book.pend[pt] = bar
                return
            book.pend.clear()
            bid_bar, ask_bar = (bar, mate) if pt == PriceType.BID else (mate, bar)
        else:
            bid_bar = ask_bar = bar
        prec = book.inst.size_precision
        bid_size = Quantity(max(float(bid_bar.volume) / 4.0, 10 ** -prec), prec)
        ask_size = Quantity(max(float(ask_bar.volume) / 4.0, 10 ** -prec), prec)
        # [BAR-ORDER] open, high, low, close; with bar_adaptive_high_low_ordering open, low, high, close unless the
        # high is nearer the open than the low (a tie goes low first); the BID bar of a pair decides (spec84)
        o, h, lo = bid_bar.open.as_double(), bid_bar.high.as_double(), bid_bar.low.as_double()
        order = (0, 1, 2, 3) if not self.bar_adaptive_high_low_ordering or (h - o) < (o - lo) else (0, 2, 1, 3)
        bids = (bid_bar.open, bid_bar.high, bid_bar.low, bid_bar.close)
        asks = (ask_bar.open, ask_bar.high, ask_bar.low, ask_bar.close)
        for n, i in enumerate(order):
            book.bid, book.bid_size = bids[i], bid_size
            book.ask, book.ask_size = asks[i], ask_size
            if pt in (PriceType.MID, PriceType.LAST):
                book.last = bids[i]
            book.core_bid, book.core_ask = book.bid, book.ask
            if book.orders:
                book.bar_pt = n > 0   # [BAR-TRIGGER-PX]
                try:
                    self._iterate(book, bar.ts_init)
                finally:
                    book.bar_pt = False

    # -- matching
    @staticmethod
    def _match_key(order) -> tuple:
        """[MATCH-ORDER] measured (spec49): the buy side first, highest price first, then the sell side, lowest price
        first; the price is the limit price, or the trigger price while a stop / if-touched / trailing order waits for
        its trigger; equal prices in the order they rested (a stable sort of the resting list)"""
        t = order.order_type
        if t in _LIMIT_LIKE or (t in _TRIGGERED_LIMIT and getattr(order, "is_triggered", False)):
            px = order.price
        else:
            px = getattr(order, "trigger_price", None)
        buy = order.side == OrderSide.BUY
        if px is None:
            return (0 if buy else 1, 1, 0.0)
        v = px.as_double()
        return (0, 0, -v) if buy else (1, 0, v)

    def _iterate(self, book, ts: int) -> None:
        start = book.core_bid, book.core_ask
        book.in_pass = True
        try:
            for order in sorted(book.orders, key=self._match_key):
                if order.is_closed or order not in book.orders:
                    continue
                exp = getattr(order, "expire_time_ns", 0)
                if exp and ts >= exp:
                    self._expire(book, order, ts)
                    continue
                self._match_one(book, order, ts)
            # [TRAIL-AFTER] measured (spec84): the trailing stops move after the pass has matched every order
            for order in sorted(book.orders, key=self._match_key):
                if order.order_type in _TRAILING and not order.is_closed and order in book.orders:
                    self._trail(book, order, ts)
        finally:
            book.in_pass = False
        if any(not o.is_closed for o in book.orders):   # [MATCH-CORE] measured (spec52)
            book.core_bid, book.core_ask = start

    def _limit_marketable(self, book, order, price) -> bool:
        if order.side == OrderSide.BUY:
            return book.core_ask is not None and book.core_ask <= price   # [MATCH-CORE]
        return book.core_bid is not None and book.core_bid >= price

    def _stop_hit(self, book, side, trigger, order=None) -> bool:
        """[STOP-AT-CORE] measured (spec88): every trigger type is checked against the core bid / ask - a stop market
        BUY at 94050 on LAST_PRICE with the last trade at 94000 and the ask at 95210 is Rejected "in the market", a
        trailing stop BUY on LAST_PRICE given 94050 at acceptance fills at the ask ([REST-IN-PASS])"""
        if trigger is None:
            return False
        if side == OrderSide.BUY:
            return book.core_ask is not None and book.core_ask >= trigger   # [MATCH-CORE]
        return book.core_bid is not None and book.core_bid <= trigger

    def _touched(self, book, side, trigger) -> bool:
        if side == OrderSide.BUY:
            return book.core_ask is not None and book.core_ask <= trigger   # [MATCH-CORE]
        return book.core_bid is not None and book.core_bid >= trigger

    @staticmethod
    def _triggered_fill_px(book, order, immediate: bool):
        """[TRIGGERED-LIMIT-PX] measured (spec48, spec49): a stop-limit / limit-if-touched order that is marketable
        the moment it triggers fills at the better of trigger and limit price (buy the lower, sell the higher); once
        it rests triggered, a later fill takes the trigger price kept within the market and the limit (buy: no lower
        than the ask, no higher than the limit; sell: no higher than the bid, no lower than the limit)"""
        t, lim = order.trigger_price, order.price
        if order.side == OrderSide.BUY:
            px = min(t, lim)
            return px if immediate else min(lim, max(book.core_ask, t))
        px = max(t, lim)
        return px if immediate else max(lim, min(book.core_bid, t))

    def _triggered(self, book, order, ts: int) -> None:
        self._emit(OrderTriggered(*self._ids(order), order.venue_order_id, self.account_id, UUID4(), ts, ts))

    def _match_one(self, book, order, ts: int) -> None:
        if order.is_closed or order not in book.orders:
            return
        if book.bid is None or book.ask is None:   # [BAR-PAIRS] no two-sided market, no matching
            return
        t = order.order_type
        if t in _LIMIT_LIKE:
            if self._limit_marketable(book, order, order.price) and self.fill_model.is_limit_filled():
                self._fill_maker(book, order, ts)
        elif t in (OrderType.STOP_MARKET, OrderType.TRAILING_STOP_MARKET):
            if getattr(order, "is_activated", True) is False:
                return
            if self._stop_hit(book, order.side, order.trigger_price, order):
                self._fill_taker(book, order, ts, top=self._bar_top(book, order))
        elif t == OrderType.MARKET_IF_TOUCHED:
            if self._touched(book, order.side, order.trigger_price):
                self._fill_taker(book, order, ts, top=self._bar_top(book, order))
        elif t in _TRIGGERED_LIMIT:
            if not getattr(order, "is_triggered", False):
                if getattr(order, "is_activated", True) is False:
                    return
                hit = self._touched(book, order.side, order.trigger_price) if t == OrderType.LIMIT_IF_TOUCHED \
                    else self._stop_hit(book, order.side, order.trigger_price, order)
                if not hit:
                    return
                self._triggered(book, order, ts)
                if self._limit_marketable(book, order, order.price):
                    if t in _TRIGGER_PX and book.depth is None:   # [TRIGGERED-LIMIT-PX]
                        self._fill_at(book, order, self._triggered_fill_px(book, order, True), LiquiditySide.TAKER,
                                      ts)
                    else:
                        self._fill_taker(book, order, ts, limit=order.price)
                return
            if self._limit_marketable(book, order, order.price) and self.fill_model.is_limit_filled():
                if t in _TRIGGER_PX and book.depth is None:   # [TRIGGERED-LIMIT-PX]
                    self._fill_maker(book, order, ts, self._triggered_fill_px(book, order, False))
                else:
                    self._fill_maker(book, order, ts)

    @staticmethod
    def _bar_top(book, order):
        """[BAR-TRIGGER-PX] measured (spec84): a stop market, trailing stop market or market-if-touched order that a
        bar's high, low or close triggers fills at its trigger price, as the top of book (the top size there, the rest
        one tick worse); triggered by the bar's open it fills at the market like on a quote"""
        return order.trigger_price if book.bar_pt else None

    def _trail(self, book, order, ts: int, accepting: bool = False) -> None:
        sell = order.side == OrderSide.SELL
        ref = book.core_bid if sell else book.core_ask   # [TRADE-CORE] (spec84): trades move the trail one-sided
        if order.trigger_type == TriggerType.MID_POINT:   # [TRAIL-MID] measured (spec88): the run stops
            raise RuntimeError("cannot process trailing stop, `TriggerType.MID_POINT` not currently supported")
        if order.trigger_type == TriggerType.LAST_PRICE:
            if book.last is None:   # [TRAIL-NO-LAST] measured (spec41): only quotes fed -> the run stops
                raise RuntimeError(f"cannot process trailing stop, no market price for {order.instrument_id} "
                                   f"(add quotes, trades, or bars)")
            ref = book.last
        elif order.trigger_type == TriggerType.LAST_OR_BID_ASK and book.last is not None and ref is not None:
            # [TRAIL-LAST-OR-BID-ASK] measured (spec88): the tighter of the two - last trade 94000, quote 95200 /
            # 95210, offset 50: a sell gets 95150 (from the bid), a buy 94050 (from the last trade)
            ref = max(ref, book.last) if sell else min(ref, book.last)
        if ref is None:
            return
        act = getattr(order, "activation_price", None)
        if not order.is_activated:
            if act is None:
                order.activation_price = ref
            elif (sell and ref < act) or (not sell and ref > act):
                return
            order.is_activated = True
        r = ref.as_double()
        off = float(order.trailing_offset)
        kind = order.trailing_offset_type
        if kind == TrailingOffsetType.BASIS_POINTS:
            off = r * off / 10000.0
        elif kind == TrailingOffsetType.TICKS:
            off = off * book.tick
        new_trigger = book.price(r - off if sell else r + off)
        cur = order.trigger_price
        if cur is not None and ((sell and new_trigger <= cur) or (not sell and new_trigger >= cur)):
            return
        new_price = None
        if order.order_type == OrderType.TRAILING_STOP_LIMIT:
            lo = float(order.limit_offset)
            if kind == TrailingOffsetType.BASIS_POINTS:
                lo = r * lo / 10000.0
            elif kind == TrailingOffsetType.TICKS:
                lo = lo * book.tick
            new_price = book.price(r - lo if sell else r + lo)
        quote = order.is_quote_quantity
        self._update(order, ts, None, new_price, new_trigger)
        order.is_quote_quantity = quote   # [QUOTE-QTY] measured (spec47, spec48): the venue's trail moves keep the flag

    # -- fills
    def _taker_chunks(self, book, order, limit=None, top=None) -> list:
        if book.depth is not None:
            return self._depth_chunks(book, order, limit)
        buy = order.side == OrderSide.BUY
        px, size = (book.ask, book.ask_size) if buy else (book.bid, book.bid_size)
        if top is not None:   # [BAR-TRIGGER-PX]
            px = top
        step = book.tick if buy else -book.tick
        if self.fill_model.is_slipped():
            px = book.price(px.as_double() + step)
        leaves = order.leaves_qty
        if size is None or leaves <= size:
            return [(px, leaves)]
        second = book.price(px.as_double() + step)
        if limit is not None and ((buy and second > limit) or (not buy and second < limit)):
            return [(px, size)]
        return [(px, size), (second, Quantity.from_raw(leaves.raw - size.raw, leaves.precision))]

    def _depth_chunks(self, book, order, limit=None) -> list:
        """[L2-VENUE] the levels of the other side, best first, at their price and size, up to the leaves"""
        buy = order.side == OrderSide.BUY
        levels = book.depth.asks() if buy else book.depth.bids()
        left = order.leaves_qty.raw
        prec = order.leaves_qty.precision
        out = []
        for level in levels:
            if left <= 0:
                break
            if limit is not None and ((buy and level.price > limit) or (not buy and level.price < limit)):
                break
            size = Quantity(level.size(), prec).raw
            take = min(size, left)
            if take <= 0:
                continue
            out.append((level.price, Quantity.from_raw(take, prec)))
            left -= take
        return out

    def _fill_taker(self, book, order, ts: int, limit=None, market_to_limit: bool = False, top=None) -> None:
        if book.bid is None or book.ask is None:
            return
        if order.is_quote_quantity:   # [QUOTE-QTY] a market-type order: before its first fill, at the fill price
            px = self._top_px(book, order)
            if px is None:
                return
            self._quote_to_base(book, order, px, ts)
        prec = book.inst.size_precision
        if order.leaves_qty.precision != prec and not self.any_precision:   # [SIZE-PRECISION] measured (spec41): the run stops
            raise RuntimeError(f"Invalid size precision for order leaves quantity {order.leaves_qty.precision} when "
                               f"instrument size precision is {prec}. Check order quantity precision matches the "
                               f"{order.instrument_id} instrument")
        self._reduce_only_cap(book, order, ts)
        if order.is_closed:
            return
        chunks = self._taker_chunks(book, order, limit, top)
        if market_to_limit:
            chunks = chunks[:1]
        for px, qty in chunks:
            if order.is_closed or qty.raw <= 0:
                break
            self._fill(book, order, px, qty, LiquiditySide.TAKER, ts)

    def _fill_maker(self, book, order, ts: int, px=None) -> None:
        self._reduce_only_cap(book, order, ts)
        if order.is_closed:
            return
        size = book.ask_size if order.side == OrderSide.BUY else book.bid_size
        leaves = order.leaves_qty
        chunks = [leaves] if size is None or leaves <= size else \
            [size, Quantity.from_raw(leaves.raw - size.raw, leaves.precision)]
        touch = book.core_ask if order.side == OrderSide.BUY else book.core_bid
        if px is None and len(chunks) == 2 and touch == order.price:
            # [MAKER-AT-TOUCH] measured (spec44): a limit only touched (the ask at a buy's limit) fills the touch's
            # size and rests with the rest; one the market went through (spec23) fills the rest at its limit too
            chunks = chunks[:1]
        for qty in chunks:
            if order.is_closed or qty.raw <= 0:
                break
            self._fill(book, order, order.price if px is None else px, qty, LiquiditySide.MAKER, ts)

    def _fill_at(self, book, order, px, liquidity, ts: int) -> None:
        """the whole rest of the order at one price ([TRIGGERED-LIMIT-PX])"""
        self._reduce_only_cap(book, order, ts)
        if order.is_closed:
            return
        self._fill(book, order, px, order.leaves_qty, liquidity, ts)

    def _reduce_only_cap(self, book, order, ts: int) -> None:
        if not (self.use_reduce_only and order.is_reduce_only):
            return
        position = self._cache.position(self._position_id(book, order)) if self.oms_type == OmsType.NETTING \
            else self._hedge_position(order)
        if position is None or position.is_closed:
            self._cancel(book, order, ts) if order in book.orders else None
            return
        if order.leaves_qty > position.quantity:
            new_qty = Quantity.from_raw(order.filled_qty.raw + position.quantity.raw, order.quantity.precision)
            self._update(order, ts, new_qty, None, None)

    def _fill(self, book, order, px, qty, liquidity, ts: int, trade_id=None) -> None:
        inst = book.inst
        if order.venue_order_id is None:
            vid = self._venue_order_id(book)
        else:
            vid = order.venue_order_id
        prev_side = order.liquidity_side
        order.liquidity_side = liquidity
        commission = self.fee_model.get_commission(order, qty, px, inst)
        order.liquidity_side = prev_side
        pid = self._position_id(book, order)
        negative = self._book_fill_balance(book, order, qty, px, commission)
        account = self._cache.account(self.account_id)
        if account is not None and not self.frozen_account:   # [ACCOUNT-COMMISSIONS] measured: the account sums
            account.update_commissions(commission)              # the fills' commissions, a frozen one none
        tid = trade_id if trade_id is not None else self._trade_id(book, ts)
        fill = OrderFilled(*self._ids(order), vid, self.account_id, tid, pid, order.side,
                           order.order_type, qty, px, inst.quote_currency, commission, liquidity, UUID4(), ts, ts)
        if book.in_pass:   # [MATCH-CORE] measured (spec49, spec52): a fill in the pass moves that side's price
            # [CORE-AT-LIMIT] measured (spec47): to the order's limit price where it has one, also when it filled
            # better - a limit-if-touched sell triggered and filled at its trigger 95250 above its limit 95200 leaves
            # the bid at 95200 for the trailing stop moved after it
            mv = order.price if order.has_price else px
            if order.side == OrderSide.BUY:
                book.core_ask = mv
            else:
                book.core_bid = mv
        if negative is not None:
            self._fill_negative(account, fill, negative)   # raises AccountBalanceNegative
        if self.account_type == AccountType.CASH:
            self._emit(fill, ts)   # [STATE-BEFORE-EVENT] the state sees the order filled (its lock gone)
        else:
            flip = False
            if self.oms_type == OmsType.NETTING:
                position = self._cache.position(pid)
                flip = position is not None and position.is_open and qty > position.quantity and \
                    ((position.is_long and order.side == OrderSide.SELL) or
                     (position.is_short and order.side == OrderSide.BUY))
            mid_done = []

            def mid():
                # [FLIP-STATE] measured (hedgeid / flipfx probes, spec81, spec20): a netting flip makes two states,
                # the first once the old position is closed (before the new one opens)
                mid_done.append(True)
                self._account_event(ts)

            def after():
                # [MARGIN-STATE-AFTER-POSITION] measured (account probe, spec11): the fill's state holds the margins
                # after the fill (the position with it, the order's own initial margin gone once it is filled) and
                # is there when the strategy gets the fill
                if flip and not mid_done:
                    self._account_event(ts)
                self._account_event(ts)
            self._exec.process(fill, None, after, mid if flip else None)
        if order.order_type != OrderType.MARKET and order.status == S.FILLED:
            self._drop(book, order)
        self._refresh_margins()
        if order.status == S.FILLED:
            self._after_fill(book, order, ts)

    def _after_fill(self, book, order, ts: int) -> None:
        children = book.held.pop(order.client_order_id, [])
        for child in children:
            if not child.is_closed:
                self._submit(child, ts)
        if order.contingency_type in (ContingencyType.OCO, ContingencyType.OUO):
            for cid in order.linked_order_ids or []:
                other = self._cache.order(cid)
                if other is not None and not other.is_closed and other.status != S.SUBMITTED:
                    ob = self._books.get(other.instrument_id, book)
                    self._cancel(ob, other, ts, cascade=False)

    def reset(self) -> None:
        self._queue.clear()
        for iid, book in list(self._books.items()):
            self._books[iid] = _Book(book.inst, book.raw_id)
        self._total = {}
        self._locks = {}   # instrument id -> {currency: raw locked} ([CASH-LOCK])
        self._live_margins = {}   # instrument id -> margin object of the last account state ([MARGIN-LIVE-OBJECTS])
        self._generated_positions = {}   # strategy id -> generated hedging position ids so far (spec80)


class _FillView:
    """what Account.calculate_pnls reads of a fill, before the OrderFilled exists"""
    __slots__ = ("order_side", "last_qty", "last_px")

    def __init__(self, order_side, last_qty, last_px):
        self.order_side = order_side
        self.last_qty = last_qty
        self.last_px = last_px

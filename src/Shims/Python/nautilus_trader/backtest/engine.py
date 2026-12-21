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
"""nautilus_trader.backtest.engine: the backtest loop - venues, data, engines, trader and clocks in one process.

[BACKTEST-LOOP] Measured on nautilus_trader 1.231.0 (spec26, spec27, spec28):
- every clock is set to the first data point's time before the actors and strategies start (0 without data);
  actors start before strategies;
- per data point: timers due BEFORE its time fire first (each callback sees its own time, the venues process what it
  submitted right after it); [TIMER-WINDOW] (spec41) the events of every timer up to and including that time are made
  at once, so a timer canceled in a callback still fires the events already made in the gap (cancel_timer then raises
  KeyError), and a timer or alert set in a callback gets its events up to that time right after the callback, all in
  (time, name) order; the venue updates its book and matches the resting orders; the data reaches the cache
  and the subscribers; the venue processes the commands queued since (an order submitted in on_start fills at the
  first quote, after the handlers saw that quote); then, after the LAST data point of that time, the timers due AT
  that time fire (a time bar closing at the boundary holds the data at the boundary; a book snapshot at a time sees
  every delta of that time - spec39);
- after the last data point the remaining timers up to the end time fire; then the strategies stop (on_stop at the
  last time), and the venues process once more, so the orders of on_stop (cancel_all_orders, close_all_positions)
  are executed; nothing reaches a stopped strategy;
- the engine closes no position at the end; an exception in a handler leaves run()."""
from __future__ import annotations   # [ENGINE-SIGNATURES] the annotations stay text, as the original shows them

import datetime as _dt
import heapq as _heapq
import socket as _socket
import uuid as _uuid

import pandas as pd

from nautilus_trader.accounting.error import AccountError
from nautilus_trader.backtest.config import BacktestEngineConfig  # noqa: F401  [ENGINE-CONFIG] the original exports it here
from nautilus_trader.backtest.exchange import SimulatedExchange
from nautilus_trader.backtest.results import BacktestResult
from nautilus_trader.cache.cache import Cache
from nautilus_trader.common.component import LogGuard, Logger, MessageBus, TestClock, _IdleTimeEventHandler
from nautilus_trader.common.component import init_logging, is_logging_initialized, set_logging_clock
from nautilus_trader.common.config import LoggingConfig
from nautilus_trader.common.config import InvalidConfiguration
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.data.engine import DataEngine
from nautilus_trader.execution.emulator import OrderEmulator
from nautilus_trader.execution.engine import ExecutionEngine
from nautilus_trader.model.data import Bar, OrderBookDelta, OrderBookDeltas, OrderBookDepth10, QuoteTick, TradeTick
from nautilus_trader.model.enums import BookType, OtoTriggerMode
from nautilus_trader.model.identifiers import InstrumentId, TraderId, Venue
from nautilus_trader.portfolio.portfolio import Portfolio
from nautilus_trader.risk.engine import RiskEngine
from nautilus_trader.trading.trader import Trader


def _ns(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return int(ts.value)


_BOOK_DATA = (OrderBookDelta, OrderBookDeltas, OrderBookDepth10)


def _instrument_id_of(data):
    iid = getattr(data, "instrument_id", None)
    if iid is None:
        bt = getattr(data, "bar_type", None)
        iid = bt.instrument_id if bt is not None else None
    return iid


class BacktestEngine:
    def __init__(self, config=None):
        from nautilus_trader.backtest.config import BacktestEngineConfig
        if config is None:
            config = BacktestEngineConfig()
        if not isinstance(config, BacktestEngineConfig):
            raise TypeError(f"The 'config' argument was not of type 'BacktestEngineConfig', was "
                            f"{type(config).__name__}")
        self._config = config
        self._trader_id = TraderId(str(config.trader_id))
        self._instance_id = UUID4()
        self._machine_id = _socket.gethostname()   # [MACHINE-ID] measured (spec26): the computer's host name
        self._log = Logger("BacktestEngine")
        self._clock = TestClock()
        # [LOG-ONCE] measured (spec53): the first engine of a process sets up logging from its LoggingConfig (none:
        # the defaults); later engines keep it; the log time is the engine's clock while it runs, else the wall clock
        lc = config.logging if config.logging is not None else LoggingConfig()
        if is_logging_initialized():
            self._log_guard = LogGuard()
        else:
            self._log_guard = init_logging(self._trader_id, level_stdout=lc.log_level, bypass=lc.bypass_logging,
                                           colors=lc.log_colors, component_levels=lc.log_component_levels,
                                           log_components_only=lc.log_components_only)
        self._clocks = [self._clock]
        self._timer_queue = []   # [TIMER-WINDOW] events made but not yet run
        self._msgbus = MessageBus(trader_id=self._trader_id, clock=self._clock)
        self._cache = Cache(config=getattr(config, "cache", None))
        self._portfolio = Portfolio(msgbus=self._msgbus, cache=self._cache, clock=self._clock)
        self._data_engine = DataEngine(self._msgbus, self._cache, self._clock, getattr(config, "data_engine", None))
        self._risk_engine = RiskEngine(self._portfolio, self._msgbus, self._cache, self._clock,
                                       getattr(config, "risk_engine", None))
        self._exec_engine = ExecutionEngine(self._msgbus, self._cache, self._clock,
                                            getattr(config, "exec_engine", None))
        self._emulator = OrderEmulator(self._portfolio, self._msgbus, self._cache, self._clock,
                                       getattr(config, "emulator", None))   # [ORDER-EMULATOR]
        self._trader = Trader(self._trader_id, self._instance_id, self._msgbus, self._cache, self._portfolio,
                              self._data_engine, self._risk_engine, self._exec_engine, self._clock)
        self._trader._clock_factory = self._new_clock
        self._venues = {}
        self._data = []
        self._book_data_iids = set()   # [L2-NEEDS-BOOK-DATA]
        self._iteration = 0
        self._run_config_id = None
        self._run_id = None
        self._run_started = None
        self._run_finished = None
        self._backtest_start = None
        self._backtest_end = None
        self._end_ns = 0
        self._started = False
        self._accounts_ready = False
        self._expired = set()   # [CONTRACT-EXPIRY] instruments whose expiration was made
        self._disposed = False

    def _new_clock(self) -> TestClock:
        c = TestClock()
        c.set_time(self._clock.timestamp_ns())
        self._clocks.append(c)
        return c

    # -- properties
    @property
    def trader_id(self) -> TraderId:
        return self._trader_id

    @property
    def machine_id(self) -> str:
        return self._machine_id

    @property
    def instance_id(self) -> UUID4:
        return self._instance_id

    @property
    def kernel(self):
        return self

    @property
    def logger(self):
        return self._log

    @property
    def clock(self):
        return self._clock

    @property
    def msgbus(self):
        return self._msgbus

    @property
    def run_config_id(self):
        return self._run_config_id

    @property
    def run_id(self):
        return self._run_id

    @property
    def iteration(self) -> int:
        return self._iteration

    @property
    def run_started(self):
        return self._run_started

    @property
    def run_finished(self):
        return self._run_finished

    @property
    def backtest_start(self):
        return self._backtest_start

    @property
    def backtest_end(self):
        return self._backtest_end

    @property
    def trader(self) -> Trader:
        return self._trader

    @property
    def cache(self) -> Cache:
        return self._cache

    @property
    def data(self) -> list:
        return list(self._data)

    @property
    def portfolio(self) -> Portfolio:
        return self._portfolio

    @property
    def data_engine(self):
        return self._data_engine

    @property
    def risk_engine(self):
        return self._risk_engine

    @property
    def exec_engine(self):
        return self._exec_engine

    @property
    def emulator(self):
        return self._emulator

    def get_log_guard(self):
        return self._log_guard

    def list_venues(self) -> list:
        return list(self._venues)

    # -- set up
    # [ENGINE-SIGNATURES] measured (spec18): the parameters, defaults and (text) annotations of the original
    def add_venue(self, venue: Venue, oms_type: OmsType, account_type: AccountType, starting_balances: list[Money],
                  base_currency: Currency | None = None, default_leverage: Decimal | None = None,
                  leverages: dict[InstrumentId, Decimal] | None = None, margin_model: MarginModel = None,
                  modules: list[SimulationModule] | None = None, fill_model: FillModel | None = None,
                  fee_model: FeeModel | None = None, latency_model: LatencyModel | None = None,
                  book_type: BookType = BookType.L1_MBP, routing: bool = False, reject_stop_orders: bool = True,
                  support_gtd_orders: bool = True, support_contingent_orders: bool = True,
                  oto_trigger_mode: OtoTriggerMode = OtoTriggerMode.PARTIAL, use_position_ids: bool = True,
                  use_random_ids: bool = False, use_reduce_only: bool = True, use_message_queue: bool = True,
                  use_market_order_acks: bool = False, bar_execution: bool = True,
                  bar_adaptive_high_low_ordering: bool = False, trade_execution: bool = True,
                  liquidity_consumption: bool = False, queue_position: bool = False,
                  allow_cash_borrowing: bool = False, frozen_account: bool = False, price_protection_points=None,
                  settlement_prices: dict[InstrumentId, float] | None = None) -> None:
        if not isinstance(venue, Venue):
            venue = Venue(str(venue))
        if venue in self._venues:
            raise KeyError(f"Venue {venue} already added")
        if not starting_balances:
            raise ValueError("The 'starting_balances' list was empty")
        from nautilus_trader.model.enums import BookType
        ex = SimulatedExchange(venue, oms_type, account_type, starting_balances, base_currency=base_currency,
                               default_leverage=default_leverage, leverages=leverages, margin_model=margin_model,
                               modules=modules, fill_model=fill_model, fee_model=fee_model,
                               latency_model=latency_model,
                               book_type=book_type if book_type is not None else BookType.L1_MBP, routing=routing,
                               reject_stop_orders=reject_stop_orders, support_gtd_orders=support_gtd_orders,
                               support_contingent_orders=support_contingent_orders,
                               use_position_ids=use_position_ids, use_random_ids=use_random_ids,
                               use_reduce_only=use_reduce_only, use_market_order_acks=use_market_order_acks,
                               bar_execution=bar_execution,
                               bar_adaptive_high_low_ordering=bar_adaptive_high_low_ordering,
                               trade_execution=trade_execution, frozen_account=frozen_account,
                               allow_cash_borrowing=allow_cash_borrowing)
        ex.register(self._cache, self._clock, self._exec_engine, self._msgbus, self._trader_id)
        self._exec_engine.register_venue(ex)
        self._venues[venue] = ex

    def change_fill_model(self, venue, model) -> None:
        self._venues[venue].fill_model = model

    def add_instrument(self, instrument) -> None:
        venue = instrument.id.venue
        ex = self._venues.get(venue)
        if ex is None:
            raise ValueError(f"Cannot add an `Instrument` object without first adding its associated venue. "
                             f"Add the {venue} venue using the `add_venue` method.")
        self._cache.add_instrument(instrument)
        ex.add_instrument(instrument)

    def add_data(self, data, client_id=None, validate=True, sort=True) -> None:
        data = list(data)
        if not data:
            raise ValueError("data was empty")
        if isinstance(data[0], _BOOK_DATA):   # [L2-NEEDS-BOOK-DATA] the first element as given decides
            self._book_data_iids.add(data[0].instrument_id)
        if validate:
            seen = set()
            for d in data:
                iid = _instrument_id_of(d)
                if iid is None or iid in seen:
                    continue
                if self._cache.instrument(iid) is None:
                    raise ValueError(f"`Instrument` {iid} for the given data not found in the cache. Add the "
                                     f"instrument through `add_instrument()` prior to adding related data.")
                seen.add(iid)
        self._data.extend(data)
        if sort:
            self._data.sort(key=lambda x: x.ts_init)

    def _check_book_data(self) -> None:
        """[L2-NEEDS-BOOK-DATA] measured (spec39): an L2_MBP / L3_MBO venue needs, for each of its instruments, one
        add_data call whose FIRST element (as given, before sorting) is book data (OrderBookDelta, OrderBookDeltas,
        OrderBookDepth10); otherwise run() stops before anything starts"""
        for ex in self._venues.values():
            if ex.book_type == BookType.L1_MBP:
                continue
            for iid in ex.instruments:
                if iid not in self._book_data_iids:
                    raise InvalidConfiguration(
                        f"No order book data found for instrument '{iid}' when `book_type` is '{ex.book_type.name}'. "
                        "Set the venue `book_type` to 'L1_MBP' (for top-of-book data like quotes, trades, and bars) "
                        "or provide order book data for this instrument.")

    def sort_data(self) -> None:
        self._data.sort(key=lambda x: x.ts_init)

    def clear_data(self) -> None:
        self._data = []

    def add_actor(self, actor) -> None:
        self._trader.add_actor(actor)

    def add_actors(self, actors) -> None:
        for a in actors:
            self.add_actor(a)

    def add_strategy(self, strategy) -> None:
        self._trader.add_strategy(strategy)

    def add_strategies(self, strategies) -> None:
        for s in strategies:
            self.add_strategy(s)

    def add_exec_algorithm(self, exec_algorithm) -> None:
        self._trader.add_exec_algorithm(exec_algorithm)

    def clear_actors(self) -> None:
        self._trader.clear_actors()

    def clear_strategies(self) -> None:
        self._trader.clear_strategies()

    def clear_exec_algorithms(self) -> None:
        self._trader.clear_exec_algorithms()

    # -- the loop
    def _set_time(self, ts: int) -> None:
        for c in self._clocks:
            c.set_time(ts)

    def _process_venues(self, ts: int) -> None:
        for ex in self._venues.values():
            ex.process(ts)

    def _fire_timers(self, until_ns: int, inclusive: bool) -> None:
        """[TIMER-WINDOW] make every timer event up to and including until_ns, then run those before (inclusive: at
        or before) it in (time, name) order, each followed by the venues and by making the events of the timers its
        callback set"""
        queue = self._timer_queue
        self._make_timer_events(until_ns)
        limit = until_ns if inclusive else until_ns - 1
        while queue and queue[0].event.ts_event <= limit:
            h = _heapq.heappop(queue)
            ts = h.event.ts_event
            if type(h) is _IdleTimeEventHandler:
                # [IDLE-TIMER] while its event would do nothing and no venue holds a command, the event and the
                # timer's further events before the next other queued event (or the window's end) are skipped
                t = h.timer
                t.queued = False
                if t.idle() and self._venues_idle():
                    h.clock._skip_idle(t, min(queue[0].event.ts_event, limit + 1) if queue else limit + 1)
                    self._make_timer_events(until_ns)
                    continue
            self._set_time(ts)
            h.handle()
            self._process_venues(ts)
            self._make_timer_events(until_ns)

    def _venues_idle(self) -> bool:
        """no venue holds a command: processing the venues would do nothing ([IDLE-TIMER])"""
        return all(not ex._queue for ex in self._venues.values())

    def _make_timer_events(self, until_ns: int) -> None:
        queue = self._timer_queue
        for c in self._clocks:
            for h in c._due(until_ns):
                _heapq.heappush(queue, h)

    def _initialize_venues(self) -> None:
        """each venue's account from its starting balances; [RERUN-FIRST-ITERATION] a second run that starts over
        gives an existing account a further state with the starting balances (initialize_account)"""
        for ex in self._venues.values():
            ex.initialize_account()
        self._portfolio.initialized = True
        self._accounts_ready = True

    def run(self, start: datetime | str | int | None = None, end: datetime | str | int | None = None,
            run_config_id: str | None = None, streaming: bool = False) -> None:
        try:
            self._run(start, end, run_config_id, streaming)
        except AccountError as e:
            # [ACCOUNT-ERROR-STOP] measured (spec53): an account error (a cash balance below zero) ends the run at
            # the clock's time, without counting that data point, and the run ends normally
            self._log.error(f"Stopping backtest from {e}")
            self._end_ns = self._clock.timestamp_ns()
        if not streaming:
            self.end()

    def _run(self, start=None, end=None, run_config_id=None, streaming=False) -> None:
        if self._disposed:
            raise RuntimeError("the engine was disposed")
        data = self._data
        start_ns = _ns(start)
        end_ns = _ns(end)
        if start_ns is None:
            start_ns = data[0].ts_init if data else 0
        if end_ns is None:
            end_ns = data[-1].ts_init if data else start_ns
        if end_ns < start_ns:
            raise ValueError(f"end {end_ns} was < start {start_ns}")
        self._run_config_id = run_config_id
        if self._run_id is None or not streaming:
            self._run_id = UUID4()
        self._run_started = pd.Timestamp(_dt.datetime.now(_dt.timezone.utc))
        set_logging_clock(self._clock)   # [LOG-ONCE]
        if self._backtest_start is None:
            self._backtest_start = pd.Timestamp(start_ns, unit="ns", tz="UTC")
        if self._iteration == 0:
            # [RERUN-FIRST-ITERATION] measured (rerun probe, spec76): a run starts over (the time, the accounts, the
            # components) only while the engine has no iteration yet: a second run after one that iterated goes on
            # without starting anything (a stopped trader gets no data, no log); after a run that ended on its first
            # data point (an account error) the accounts get their starting balances again and the stopped
            # components log their invalid START
            self._check_book_data()
            self._set_time(start_ns)
            self._initialize_venues()
            self._data_engine.start()
            self._risk_engine.start()
            self._exec_engine.start()
            self._emulator.start()
            self._trader.start()
        self._started = True
        venues = self._venues
        de_process = self._data_engine.process
        expiries = self._pending_expiries()
        n = len(data)
        for i, d in enumerate(data):
            ts = d.ts_init
            if ts < start_ns:
                continue
            if ts > end_ns:
                break
            if expiries and expiries[0][0] <= ts:
                self._run_expiries(expiries, ts)
            self._fire_timers(ts, inclusive=False)
            self._set_time(ts)
            t = type(d)
            iid = _instrument_id_of(d)
            ex = venues.get(iid.venue) if iid is not None else None
            if ex is not None:
                if t is QuoteTick:
                    ex.process_quote_tick(d)
                elif t is TradeTick:
                    ex.process_trade_tick(d)
                elif t is Bar:
                    ex.process_bar(d)
                elif t in _BOOK_DATA:
                    ex.process_order_book(d)
            de_process(d)
            self._process_venues(ts)
            if i + 1 >= n or data[i + 1].ts_init != ts:
                self._fire_timers(ts, inclusive=True)
            self._iteration += 1
        if expiries and expiries[0][0] <= end_ns:
            self._run_expiries(expiries, end_ns)
        self._fire_timers(end_ns, inclusive=True)
        self._set_time(end_ns)
        self._end_ns = end_ns

    def _pending_expiries(self) -> list:
        """(expiration_ns, venue id, instrument id) of the venues' expiring instruments not yet expired and not
        before the clock, in time order"""
        now = self._clock.timestamp_ns()
        out = [(exp, str(vid), iid) for vid, ex in self._venues.items() for exp, iid in ex.expirations()
               if exp >= now and iid not in self._expired]
        out.sort(key=lambda x: (x[0], x[1], str(x[2])))
        return out

    def _run_expiries(self, expiries: list, ts: int) -> None:
        """[CONTRACT-EXPIRY] measured (spec77): an expiration at or before the next data point (or the run end) is
        made at its own time, before that data point: the timers before it fire first"""
        while expiries and expiries[0][0] <= ts:
            exp, vid, iid = expiries.pop(0)
            self._fire_timers(exp, inclusive=False)
            self._set_time(exp)
            self._expired.add(iid)
            ex = self._venues.get(iid.venue)
            if ex is not None:
                ex.expire_instrument(iid, exp)
                self._process_venues(exp)

    def end(self) -> None:
        if not self._started:
            return
        ts = self._end_ns
        self._set_time(ts)
        # measured (rerun probe, spec76): the end stops only a running trader (no log for a stopped one), and only
        # the end sets backtest_end (a streaming run has none until end())
        if self._trader.state == ComponentState.RUNNING:
            self._trader.stop()
        self._process_venues(ts)
        for e in (self._exec_engine, self._emulator, self._risk_engine, self._data_engine):
            if e.state == ComponentState.RUNNING:
                e.stop()
        self._started = False
        self._backtest_end = pd.Timestamp(ts, unit="ns", tz="UTC")
        self._run_finished = pd.Timestamp(_dt.datetime.now(_dt.timezone.utc))
        # measured (spec89): after the run the analyzer already holds the statistics (returns() before get_result)
        positions = self._cache.positions() + self._cache.position_snapshots()
        for ex in self._venues.values():
            account = self._cache.account(ex.account_id)
            if account is not None:
                self._portfolio.analyzer.calculate_statistics(account, positions)
        set_logging_clock(None)   # [LOG-ONCE] after the run the wall clock

    def get_result(self) -> BacktestResult:
        positions = self._cache.positions() + self._cache.position_snapshots()
        stats_pnls = {}
        stats_returns = {}
        for ex in self._venues.values():
            account = self._cache.account(ex.account_id)
            if account is None:
                continue
            self._portfolio.analyzer.calculate_statistics(account, positions)
            for cur in account.currencies():
                stats_pnls[cur.code] = self._portfolio.analyzer.get_performance_stats_pnls(cur)
            stats_returns = self._portfolio.analyzer.get_performance_stats_returns()
        elapsed = 0.0
        if self._backtest_start is not None and self._backtest_end is not None:
            # [RESULT-ELAPSED] measured (spec26): the span of the data run (backtest_end - backtest_start), seconds
            elapsed = (self._backtest_end - self._backtest_start).total_seconds()
        return BacktestResult(
            trader_id=str(self._trader_id), machine_id=self._machine_id, run_config_id=self._run_config_id,
            instance_id=str(self._instance_id), run_id=str(self._run_id) if self._run_id else None,
            run_started=self._run_started.value if self._run_started is not None else None,
            run_finished=self._run_finished.value if self._run_finished is not None else None,
            backtest_start=self._backtest_start.value if self._backtest_start is not None else None,
            backtest_end=self._backtest_end.value if self._backtest_end is not None else None,
            elapsed_time=elapsed, iterations=self._iteration, total_events=self._exec_engine.event_count,
            total_orders=self._cache.orders_total_count(), total_positions=len(positions),
            summary=self._summary(), stats_pnls=stats_pnls, stats_returns=stats_returns)

    def _summary(self) -> dict:
        """[RESULT-SUMMARY] measured (spec26): counts of the run, the orders, the positions and the venues, then per
        venue its account (id, type, base currency, event count, per currency the balance total / free / locked), all
        as text"""
        c = self._cache
        n_pos = c.positions_total_count()
        n_snap = len(c.position_snapshots())
        out = {"iterations": str(self._iteration), "total_events": str(self._exec_engine.event_count),
               "orders.total": str(c.orders_total_count()), "orders.open": str(c.orders_open_count()),
               "orders.closed": str(c.orders_closed_count()), "orders.emulated": str(c.orders_emulated_count()),
               "orders.inflight": str(c.orders_inflight_count()), "positions.total": str(n_pos),
               "positions.open": str(c.positions_open_count()), "positions.closed": str(c.positions_closed_count()),
               "positions.snapshots": str(n_snap), "positions.total_with_snapshots": str(n_pos + n_snap),
               "venues.total": str(len(self._venues))}
        for venue, ex in self._venues.items():
            account = c.account(ex.account_id)
            if account is None:
                continue
            key = f"account.{venue}"
            out[f"{key}.id"] = str(account.id)
            out[f"{key}.type"] = account.type.name
            out[f"{key}.base_currency"] = str(account.base_currency)
            out[f"{key}.event_count"] = str(account.event_count)
            for cur in account.currencies():
                out[f"{key}.balance.{cur.code}.total"] = str(account.balance_total(cur))
                out[f"{key}.balance.{cur.code}.free"] = str(account.balance_free(cur))
                out[f"{key}.balance.{cur.code}.locked"] = str(account.balance_locked(cur))
        return out

    def reset(self) -> None:
        if self._started:
            self.end()
        self._trader.reset() if self._trader.state == ComponentState.STOPPED else None
        for e in (self._exec_engine, self._emulator, self._risk_engine, self._data_engine):
            if e.state == ComponentState.STOPPED:
                e.reset()
        instruments = self._cache.instruments()
        self._cache.reset()
        for inst in instruments:
            self._cache.add_instrument(inst)
        for ex in self._venues.values():
            ex.reset()
        self._accounts_ready = False
        self._expired = set()   # [CONTRACT-EXPIRY] instruments whose expiration was made
        for h in self._timer_queue:
            if type(h) is _IdleTimeEventHandler:
                h.timer.queued = False
        self._timer_queue.clear()
        self._iteration = 0
        self._run_id = None
        self._run_started = self._run_finished = None
        self._backtest_start = self._backtest_end = None

    def dispose(self) -> None:
        if self._disposed:
            return
        # [DISPOSE-NO-END] measured (spec53): dispose never ends a run (a streaming run or one that raised): the
        # trader's dispose from RUNNING is an invalid trigger (two errors, the trader and its strategies keep
        # running), the data, risk and execution engines and the emulator are disposed even while running, no log
        if self._trader.state != ComponentState.DISPOSED:
            self._trader.dispose()
        for e in (self._exec_engine, self._emulator, self._risk_engine, self._data_engine):
            if e.state in (ComponentState.READY, ComponentState.STOPPED):
                e.dispose()
            elif e.state == ComponentState.RUNNING:
                e._ql_state = ComponentState.DISPOSED
        self._msgbus.dispose()
        self._disposed = True


_ = (_uuid, InstrumentId)

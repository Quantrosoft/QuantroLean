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
"""nautilus_trader.common.actor: the base of every component that reacts to data and events.

[ACTOR] Measured on nautilus_trader 1.231.0 (spec16, spec21, spec27): data reaches on_* only while the actor is
RUNNING (not in on_start, not after stop()); indicators registered for a bar type are updated before on_bar, by every
bar of the same instrument, step, aggregation and price type, internal or external; publish_signal is synchronous and
builds a class "Signal" + name.capitalize() with value / ts_event / ts_init; request_* in a backtest returns a UUID4 and
delivers nothing; an exception in a handler propagates out of the run. Before registration the actor has a plain Clock,
no cache / portfolio / msgbus; an actor's id is its config's component_id or its class name."""
from nautilus_trader._second import OpenConfig
from nautilus_trader.common.component import Clock, Component, Logger, read_only
from nautilus_trader.common.config import ActorConfig, ImportableActorConfig
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.core.data import Data
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import BookType
from nautilus_trader.model.identifiers import ComponentId

_REQUIRED = object()   # [REQUEST-ARGS] an argument the caller did not give


def _ts_ns(value) -> int:
    import pandas as _pd
    ts = _pd.Timestamp(value)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return int(ts.value)


def _bar_key(bar_type):
    spec = bar_type.spec
    return (bar_type.instrument_id, spec.step, spec.aggregation, spec.price_type)


_SIGNAL_CLASSES = {}


def generate_signal_class(name: str, value_type: type):
    """the Data class a signal of this name and value type is published as: Signal<Name> (value, ts_event, ts_init)"""
    key = (name, value_type)
    cls = _SIGNAL_CLASSES.get(key)
    if cls is not None:
        return cls

    def __init__(self, value, ts_event: int, ts_init: int):
        self.value = value
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    def __repr__(self):
        return f"{type(self).__name__}(value={self.value!r}, ts_event={self._ts_event}, ts_init={self._ts_init})"

    cls = type(f"Signal{name.capitalize()}", (Data,), {
        "__init__": __init__, "__repr__": __repr__,
        "ts_event": property(lambda s: s._ts_event), "ts_init": property(lambda s: s._ts_init)})
    _SIGNAL_CLASSES[key] = cls
    return cls


def _venue_symbol(instrument_id) -> str:
    return f"{instrument_id.venue}.{instrument_id.symbol}"


class Actor(Component):
    def __init__(self, config=None):
        if config is None:
            config = ActorConfig()
        if not isinstance(config, (ActorConfig, OpenConfig)):
            raise TypeError(f"Argument 'config' has incorrect type (expected ActorConfig, got "
                            f"{type(config).__name__})")
        cid = getattr(config, "component_id", None)
        component_id = ComponentId(cid if cid is not None else type(self).__name__)
        super().__init__(clock=Clock(), component_id=component_id, component_name=type(self).__name__,
                         config=config)
        self._ql_config = config
        self._ql_cache = None
        self._ql_portfolio = None
        self._ql_indicators = []
        self._ql_indicators_for_bars = {}
        self._ql_indicators_for_quotes = {}
        self._ql_indicators_for_trades = {}
        self._ql_warning_events = set()
        self._ql_pending_requests = {}
        self._ql_signal_classes = {}
        # [READY-ON-REGISTER] measured (spec50): a constructed actor / strategy stays PRE_INITIALIZED until register_base

    # [READ-ONLY-ATTRS] measured (spec83): readable, not writable from a strategy
    @read_only
    def config(self):
        return self._ql_config

    @read_only
    def msgbus(self):
        return self._ql_msgbus

    @read_only
    def cache(self):
        return self._ql_cache

    @read_only
    def portfolio(self):
        return self._ql_portfolio

    @read_only
    def clock(self):
        return self._ql_clock

    @read_only
    def log(self):
        return self.__dict__.get("_ql_log") or Logger(type(self).__name__)      # a program may write before super().__init__()

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._ql_component_id})"

    def __str__(self) -> str:
        return str(self._ql_component_id)

    # -- registration
    def register_base(self, portfolio, msgbus, cache, clock) -> None:
        self._ql_portfolio = portfolio
        self._ql_msgbus = msgbus
        self._ql_cache = cache
        self._ql_clock = clock
        if clock is not None and hasattr(clock, "register_default_handler"):
            # measured (spec16): a timer set without a callback sends its TimeEvent to the actor's on_event
            clock.register_default_handler(self.handle_event)
        self._ql_log = Logger(type(self).__name__)
        if self._ql_state == ComponentState.PRE_INITIALIZED:
            self._ql_initialize()   # [READY-ON-REGISTER] measured: register_base (direct, add_actor, add_strategy) -> READY

    def register_executor(self, loop, executor) -> None:
        pass

    def register_warning_event(self, event) -> None:
        self._ql_warning_events.add(event)

    def deregister_warning_event(self, event) -> None:
        self._ql_warning_events.discard(event)

    def to_importable_config(self):
        return ImportableActorConfig(actor_path=self.fully_qualified_name(),
                                     config_path=type(self._ql_config).__module__ + ":" + type(self._ql_config).__name__,
                                     config={})

    # -- user hooks
    def on_save(self) -> dict:
        return {}

    def on_load(self, state: dict) -> None:
        pass

    # [DEFAULT-HANDLER-WARN] measured (spec53): a start, stop, resume or reset handler that a subclass does not
    # override logs a warning (the actor's stop text ends with a period, the strategy's does not)
    _ql_KIND = "actor"

    def _ql_not_overridden(self, handler: str, what: str) -> None:
        self._ql_log.warning(f"The `{'Strategy' if self._ql_KIND == 'strategy' else 'Actor'}.{handler}` handler was "
                         f"called when not overridden. It's expected that any actions required when {what}")

    def on_start(self) -> None:
        self._ql_not_overridden("on_start", f"starting the {self._ql_KIND} occur here, such as subscribing/requesting data")

    def on_stop(self) -> None:
        self._ql_not_overridden("on_stop", f"stopping the {self._ql_KIND} occur here, such as unsubscribing from data"
                                        + ("" if self._ql_KIND == "strategy" else "."))

    def on_resume(self) -> None:
        self._ql_not_overridden("on_resume", f"resuming the {self._ql_KIND} following a stop occur here")

    def on_reset(self) -> None:
        self._ql_not_overridden("on_reset", f"resetting the {self._ql_KIND} occur here, such as resetting indicators and "
                                         f"other state")

    def on_dispose(self) -> None:
        pass

    def on_degrade(self) -> None:
        pass

    def on_fault(self) -> None:
        pass

    def on_instrument_status(self, data) -> None:
        pass

    def on_instrument_close(self, update) -> None:
        pass

    def on_instrument(self, instrument) -> None:
        pass

    def on_order_book(self, order_book) -> None:
        self._ql_second("on_book", order_book)

    def on_order_book_deltas(self, deltas) -> None:
        self._ql_second("on_book_deltas", deltas)

    def on_order_book_depth(self, depth) -> None:
        pass

    def _ql_second(self, name: str, data) -> None:
        """[SECOND-EDITION] the handler of that name, when the program is written for the second edition"""
        handler = getattr(self, name, None)
        if handler is not None:
            handler(data)

    def on_quote_tick(self, tick) -> None:
        self._ql_second("on_quote", tick)

    def on_trade_tick(self, tick) -> None:
        self._ql_second("on_trade", tick)

    def on_mark_price(self, mark_price) -> None:
        pass

    def on_index_price(self, index_price) -> None:
        pass

    def on_funding_rate(self, funding_rate) -> None:
        pass

    def on_option_greeks(self, option_greeks):
        pass

    def on_bar(self, bar) -> None:
        pass

    def on_data(self, data) -> None:
        pass

    def on_signal(self, signal) -> None:
        pass

    def on_historical_data(self, data) -> None:
        if type(data).__name__ == "Bar":
            self._ql_second("on_historical_bars", [data])

    def on_event(self, event) -> None:
        pass

    def on_option_chain(self, chain) -> None:
        pass

    # -- lifecycle
    def _start(self):
        self.on_start()

    def _stop(self):
        self.on_stop()
        self._ql_clock.cancel_timers()

    def _resume(self):
        self.on_resume()

    def _reset(self):
        self.on_reset()
        for ind in self._ql_indicators:
            ind.reset()

    def _dispose(self):
        self.on_dispose()

    def _degrade(self):
        self.on_degrade()

    def _fault(self):
        self.on_fault()

    def save(self) -> dict:
        return self.on_save()

    def load(self, state: dict) -> None:
        self.on_load(state)

    # -- indicators
    @read_only
    def registered_indicators(self) -> list:
        return list(self._ql_indicators)

    def indicators_initialized(self) -> bool:
        return bool(self._ql_indicators) and all(i.initialized for i in self._ql_indicators)

    def _ql_add_indicator(self, store, key, indicator) -> None:
        if indicator not in self._ql_indicators:
            self._ql_indicators.append(indicator)
        lst = store.setdefault(key, [])
        if indicator in lst:
            self._ql_log.error(f"Indicator {indicator} already registered for {key}")
            return
        lst.append(indicator)

    def register_indicator_for_bars(self, bar_type, indicator) -> None:
        self._ql_add_indicator(self._ql_indicators_for_bars, _bar_key(bar_type), indicator)

    def register_indicator_for_quote_ticks(self, instrument_id, indicator) -> None:
        self._ql_add_indicator(self._ql_indicators_for_quotes, instrument_id, indicator)

    def register_indicator_for_trade_ticks(self, instrument_id, indicator) -> None:
        self._ql_add_indicator(self._ql_indicators_for_trades, instrument_id, indicator)

    # -- subscriptions
    def _ql_data_command(self, action: str, kind: str, key, **params) -> None:
        if self._ql_msgbus is None:
            raise RuntimeError("The actor has not been registered")
        self._ql_msgbus.send("DataEngine.execute", (action, kind, key, params))

    def subscribe_data(self, data_type, client_id=None, instrument_id=None, update_catalog=False, params=None):
        self._ql_msgbus.subscribe(f"data.{data_type.topic}", self.handle_data)

    def unsubscribe_data(self, data_type, client_id=None, instrument_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.{data_type.topic}", self.handle_data)

    def subscribe_instruments(self, venue, client_id=None, update_catalog=False, params=None):
        self._ql_msgbus.subscribe(f"data.instrument.{venue}.*", self.handle_instrument)

    def unsubscribe_instruments(self, venue, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.instrument.{venue}.*", self.handle_instrument)

    def subscribe_instrument(self, instrument_id, client_id=None, update_catalog=False, params=None):
        self._ql_msgbus.subscribe(f"data.instrument.{_venue_symbol(instrument_id)}", self.handle_instrument)

    def unsubscribe_instrument(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.instrument.{_venue_symbol(instrument_id)}", self.handle_instrument)

    def subscribe_order_book_deltas(self, instrument_id, book_type=BookType.L2_MBP, depth=0, client_id=None,
                                    managed=True, pyo3_conversion=False, params=None):
        self._ql_msgbus.subscribe(f"data.book.deltas.{_venue_symbol(instrument_id)}", self.handle_order_book_deltas)
        self._ql_data_command("subscribe", "book", instrument_id, book_type=book_type)

    def unsubscribe_order_book_deltas(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.book.deltas.{_venue_symbol(instrument_id)}", self.handle_order_book_deltas)

    def subscribe_order_book_depth(self, instrument_id, book_type=BookType.L2_MBP, depth=0, client_id=None,
                                   managed=True, pyo3_conversion=False, update_catalog=False, params=None):
        self._ql_msgbus.subscribe(f"data.book.depth.{_venue_symbol(instrument_id)}", self.handle_order_book_depth)
        self._ql_data_command("subscribe", "book_depth", instrument_id, book_type=book_type)

    def unsubscribe_order_book_depth(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.book.depth.{_venue_symbol(instrument_id)}", self.handle_order_book_depth)

    def subscribe_order_book_at_interval(self, instrument_id, book_type=BookType.L2_MBP, depth=0, interval_ms=1000,
                                         client_id=None, params=None):
        topic = f"data.book.snapshots.{_venue_symbol(instrument_id)}.{int(interval_ms)}"
        self._ql_msgbus.subscribe(topic, self.handle_order_book)
        self._ql_data_command("subscribe", "book_snapshots", instrument_id, book_type=book_type,
                           interval_ms=int(interval_ms))

    def unsubscribe_order_book_at_interval(self, instrument_id, interval_ms=1000, client_id=None, params=None):
        topic = f"data.book.snapshots.{_venue_symbol(instrument_id)}.{int(interval_ms)}"
        self._ql_msgbus.unsubscribe(topic, self.handle_order_book)

    def subscribe_quote_ticks(self, instrument_id, client_id=None, update_catalog=False,
                              aggregate_spread_quotes=False, params=None):
        self._ql_msgbus.subscribe(f"data.quotes.{_venue_symbol(instrument_id)}", self.handle_quote_tick)

    def unsubscribe_quote_ticks(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.quotes.{_venue_symbol(instrument_id)}", self.handle_quote_tick)

    def subscribe_trade_ticks(self, instrument_id, client_id=None, update_catalog=False, params=None):
        self._ql_msgbus.subscribe(f"data.trades.{_venue_symbol(instrument_id)}", self.handle_trade_tick)

    def unsubscribe_trade_ticks(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.trades.{_venue_symbol(instrument_id)}", self.handle_trade_tick)

    # [SECOND-EDITION] the shorter names
    def subscribe_quotes(self, instrument_id, client_id=None, params=None) -> None:
        self.subscribe_quote_ticks(instrument_id, client_id=client_id, params=params)

    def unsubscribe_quotes(self, instrument_id, client_id=None, params=None) -> None:
        self.unsubscribe_quote_ticks(instrument_id, client_id=client_id, params=params)

    def subscribe_trades(self, instrument_id, client_id=None, params=None) -> None:
        self.subscribe_trade_ticks(instrument_id, client_id=client_id, params=params)

    def unsubscribe_trades(self, instrument_id, client_id=None, params=None) -> None:
        self.unsubscribe_trade_ticks(instrument_id, client_id=client_id, params=params)

    def subscribe_book_deltas(self, instrument_id, book_type=BookType.L2_MBP, depth=0, client_id=None, **_) -> None:
        self.subscribe_order_book_deltas(instrument_id, book_type=book_type, depth=depth or 0, client_id=client_id)

    def subscribe_book_at_interval(self, instrument_id, book_type=BookType.L2_MBP, interval_ms=1000, depth=0, client_id=None, **_) -> None:
        self.subscribe_order_book_at_interval(instrument_id, book_type=book_type, depth=depth or 0, interval_ms=int(interval_ms), client_id=client_id)

    def subscribe_mark_prices(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.subscribe(f"data.mark_prices.{_venue_symbol(instrument_id)}", self.handle_mark_price)

    def unsubscribe_mark_prices(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.mark_prices.{_venue_symbol(instrument_id)}", self.handle_mark_price)

    def subscribe_option_greeks(self, instrument_id, client_id=None, params=None):
        # [OPTION-GREEKS] the topic measured (spec86): data.option_greeks.<venue>.<symbol>
        self._ql_msgbus.subscribe(f"data.option_greeks.{_venue_symbol(instrument_id)}", self.handle_option_greeks)

    def unsubscribe_option_greeks(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.option_greeks.{_venue_symbol(instrument_id)}", self.handle_option_greeks)

    def subscribe_index_prices(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.subscribe(f"data.index_prices.{_venue_symbol(instrument_id)}", self.handle_index_price)

    def unsubscribe_index_prices(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.index_prices.{_venue_symbol(instrument_id)}", self.handle_index_price)

    def subscribe_funding_rates(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.subscribe(f"data.funding_rates.{_venue_symbol(instrument_id)}", self.handle_funding_rate)

    def unsubscribe_funding_rates(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.funding_rates.{_venue_symbol(instrument_id)}", self.handle_funding_rate)

    def subscribe_bars(self, bar_type, client_id=None, update_catalog=False, params=None):
        # [COMPOSITE-BARS] a composite type (A@B) is heard on its standard type's topic (spec35)
        self._ql_msgbus.subscribe(f"data.bars.{bar_type.standard()}", self.handle_bar)
        self._ql_data_command("subscribe", "bars", bar_type)

    def unsubscribe_bars(self, bar_type, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.bars.{bar_type.standard()}", self.handle_bar)
        self._ql_data_command("unsubscribe", "bars", bar_type)

    def subscribe_instrument_status(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.subscribe(f"data.status.{_venue_symbol(instrument_id)}", self.handle_instrument_status)

    def unsubscribe_instrument_status(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.status.{_venue_symbol(instrument_id)}", self.handle_instrument_status)

    def subscribe_instrument_close(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.subscribe(f"data.close.{_venue_symbol(instrument_id)}", self.handle_instrument_close)

    def unsubscribe_instrument_close(self, instrument_id, client_id=None, params=None):
        self._ql_msgbus.unsubscribe(f"data.close.{_venue_symbol(instrument_id)}", self.handle_instrument_close)

    def subscribe_option_chain(self, *args, **kwargs):
        pass

    def unsubscribe_option_chain(self, *args, **kwargs):
        pass

    def subscribe_signal(self, name: str = "") -> None:
        topic = f"data.Signal{name.capitalize()}" if name else "data.Signal*"
        self._ql_msgbus.subscribe(topic, self.handle_signal)

    # -- publishing
    def publish_data(self, data_type, data) -> None:
        self._ql_msgbus.publish(f"data.{data_type.topic}", data)

    def publish_signal(self, name: str, value, ts_event: int = 0) -> None:
        cls = generate_signal_class(name, type(value))
        now = self._ql_clock.timestamp_ns()
        signal = cls(value, ts_event or now, now)
        self._ql_msgbus.publish(f"data.Signal{name.capitalize()}", signal)

    # -- requests: nothing is delivered in a backtest [ACTOR]
    @staticmethod
    def _ql_required(method: str, name: str, value) -> None:
        """[REQUEST-ARGS] measured (spec41): request_bars / _quote_ticks / _trade_ticks / _aggregated_bars need a start,
        request_data a client_id: missing -> "<method>() takes at least 2 positional arguments (1 given)", None ->
        "'start' argument was `None`\""""
        if value is _REQUIRED:
            raise TypeError(f"{method}() takes at least 2 positional arguments (1 given)")
        if value is None:
            raise TypeError(f"'{name}' argument was `None`")

    def _ql_request(self, callback=None, request_id=None):
        rid = request_id if request_id is not None else UUID4()
        if callback is not None:
            callback(rid)
        return rid

    def request_data(self, data_type, client_id=_REQUIRED, instrument_id=None, start=None, end=None, limit=0,
                     callback=None, update_catalog=False, join_request=False, request_id=None, params=None):
        self._ql_required("request_data", "client_id", client_id)
        return self._ql_request(callback, request_id)

    def request_instrument(self, instrument_id, start=None, end=None, client_id=None, callback=None,
                           update_catalog=False, join_request=False, request_id=None, params=None):
        return self._ql_request(callback, request_id)

    def request_instruments(self, venue, start=None, end=None, client_id=None, callback=None, update_catalog=False,
                            join_request=False, request_id=None, params=None):
        return self._ql_request(callback, request_id)

    def request_order_book_snapshot(self, instrument_id, limit=0, client_id=None, callback=None, request_id=None,
                                    params=None):
        return self._ql_request(callback, request_id)

    def request_order_book_deltas(self, *args, callback=None, request_id=None, **kwargs):
        return self._ql_request(callback, request_id)

    def request_order_book_depth(self, *args, callback=None, request_id=None, **kwargs):
        return self._ql_request(callback, request_id)

    def request_quote_ticks(self, instrument_id, start=_REQUIRED, end=None, limit=0, client_id=None, callback=None,
                            update_catalog=False, aggregate_spread_quotes=False, join_request=False, request_id=None,
                            params=None):
        self._ql_required("request_quote_ticks", "start", start)
        return self._ql_request(callback, request_id)

    def request_trade_ticks(self, instrument_id, start=_REQUIRED, end=None, limit=0, client_id=None, callback=None,
                            update_catalog=False, join_request=False, request_id=None, params=None):
        self._ql_required("request_trade_ticks", "start", start)
        return self._ql_request(callback, request_id)

    def request_funding_rates(self, *args, callback=None, request_id=None, **kwargs):
        return self._ql_request(callback, request_id)

    def request_bars(self, bar_type, start=_REQUIRED, end=None, limit=0, client_id=None, callback=None,
                     update_catalog=False, join_request=False, request_id=None, params=None):
        self._ql_required("request_bars", "start", start)
        if end is not None and _ts_ns(start) > _ts_ns(end):
            raise ValueError("start was > end")
        return self._ql_request(callback, request_id)

    def request_aggregated_bars(self, bar_types, start=_REQUIRED, end=None, limit=0, client_id=None, callback=None,
                                include_external_data=False, update_subscriptions=False, update_catalog=False,
                                join_request=False, request_id=None, params=None):
        self._ql_required("request_aggregated_bars", "start", start)
        return self._ql_request(callback, request_id)

    def request_join(self, request_ids, start=None, end=None, client_id=None, callback=None, request_id=None,
                     params=None):
        return self._ql_request(callback, request_id)

    def is_pending_request(self, request_id) -> bool:
        return False

    def has_pending_requests(self) -> bool:
        return False

    def pending_requests(self) -> set:
        return set()

    # -- executor (none in a backtest)
    def queue_for_executor(self, func, args=None, kwargs=None):
        func(*(args or ()), **(kwargs or {}))
        return UUID4()

    def run_in_executor(self, func, args=None, kwargs=None):
        func(*(args or ()), **(kwargs or {}))
        return UUID4()

    def queued_task_ids(self) -> list:
        return []

    def active_task_ids(self) -> list:
        return []

    def has_queued_tasks(self) -> bool:
        return False

    def has_active_tasks(self) -> bool:
        return False

    def has_any_tasks(self) -> bool:
        return False

    def cancel_task(self, task_id) -> None:
        pass

    def cancel_all_tasks(self) -> None:
        pass

    # -- synthetic instruments and greeks
    def add_synthetic(self, synthetic) -> None:
        self._ql_cache.add_synthetic(synthetic)

    def update_synthetic(self, synthetic) -> None:
        self._ql_cache.add_synthetic(synthetic)

    @read_only
    def greeks(self):
        return None

    # -- handlers (called by the engine; on_* only while RUNNING) [ACTOR]
    def _ql_live(self) -> bool:
        return self._ql_state == ComponentState.RUNNING

    def handle_instrument(self, instrument) -> None:
        if self._ql_live():
            self.on_instrument(instrument)

    def _ql_handle_instruments(self, instruments) -> None:
        for i in instruments:
            self.handle_instrument(i)

    def handle_order_book_deltas(self, deltas) -> None:
        if self._ql_live():
            self.on_order_book_deltas(deltas)

    def handle_order_book_depth(self, depth) -> None:
        if self._ql_live():
            self.on_order_book_depth(depth)

    def handle_order_book(self, order_book) -> None:
        if self._ql_live():
            self.on_order_book(order_book)

    def _ql_guarded(self, handler, data) -> None:
        """[HANDLER-ERROR] measured (spec53): an exception in a data handler logs 'Error on handling <data>' with
        the exception and its traceback, then goes on up"""
        try:
            handler(data)
        except Exception as e:
            self._ql_log.exception(f"Error on handling {data!r}", e)
            raise

    def handle_quote_tick(self, tick) -> None:
        for ind in self._ql_indicators_for_quotes.get(tick.instrument_id, ()):
            ind.handle_quote_tick(tick)
        if self._ql_live():
            self._ql_guarded(self.on_quote_tick, tick)

    def _ql_handle_quote_ticks(self, ticks) -> None:
        for t in ticks:
            for ind in self._ql_indicators_for_quotes.get(t.instrument_id, ()):
                ind.handle_quote_tick(t)

    def handle_historical_quote_tick(self, tick) -> None:
        for ind in self._ql_indicators_for_quotes.get(tick.instrument_id, ()):
            ind.handle_quote_tick(tick)

    def handle_trade_tick(self, tick) -> None:
        for ind in self._ql_indicators_for_trades.get(tick.instrument_id, ()):
            ind.handle_trade_tick(tick)
        if self._ql_live():
            self._ql_guarded(self.on_trade_tick, tick)

    def _ql_handle_trade_ticks(self, ticks) -> None:
        for t in ticks:
            for ind in self._ql_indicators_for_trades.get(t.instrument_id, ()):
                ind.handle_trade_tick(t)

    def handle_historical_trade_tick(self, tick) -> None:
        for ind in self._ql_indicators_for_trades.get(tick.instrument_id, ()):
            ind.handle_trade_tick(tick)

    def handle_mark_price(self, mark_price) -> None:
        if self._ql_live():
            self.on_mark_price(mark_price)

    def handle_index_price(self, index_price) -> None:
        if self._ql_live():
            self.on_index_price(index_price)

    def handle_funding_rate(self, funding_rate) -> None:
        if self._ql_live():
            self.on_funding_rate(funding_rate)

    def handle_option_greeks(self, option_greeks):
        if self._ql_live():
            self.on_option_greeks(option_greeks)

    def handle_historical_funding_rate(self, funding_rate) -> None:
        pass

    def handle_bar(self, bar, historical=False) -> None:
        for ind in self._ql_indicators_for_bars.get(_bar_key(bar.bar_type), ()):
            ind.handle_bar(bar)
        if historical:
            self.on_historical_data(bar)
        elif self._ql_live():
            self._ql_guarded(self.on_bar, bar)

    def _ql_handle_bars(self, bars) -> None:
        for b in bars:
            for ind in self._ql_indicators_for_bars.get(_bar_key(b.bar_type), ()):
                ind.handle_bar(b)

    def handle_historical_bar(self, bar) -> None:
        self.handle_bar(bar, historical=True)

    def handle_historical_order_book_deltas(self, deltas) -> None:
        pass

    def handle_historical_order_book_depth(self, depth) -> None:
        pass

    def handle_instrument_status(self, data) -> None:
        if self._ql_live():
            self.on_instrument_status(data)

    def handle_instrument_close(self, update) -> None:
        if self._ql_live():
            self.on_instrument_close(update)

    def handle_option_chain(self, chain) -> None:
        if self._ql_live():
            self.on_option_chain(chain)

    def handle_data(self, data) -> None:
        if self._ql_live():
            self._ql_guarded(self.on_data, data)

    def handle_historical_data(self, data) -> None:
        self.on_historical_data(data)

    def handle_signal(self, signal) -> None:
        if self._ql_live():
            self.on_signal(signal)

    def handle_event(self, event) -> None:
        if self._ql_live():
            self.on_event(event)


__all__ = ["Actor", "ActorConfig", "ImportableActorConfig", "generate_signal_class"]

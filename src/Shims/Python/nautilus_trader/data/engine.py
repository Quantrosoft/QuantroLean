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
"""nautilus_trader.data.engine: market data into the cache and out to the subscribers; bars the engine builds itself.

[DATA-ENGINE] Each data point goes into the cache, then to the aggregators of its instrument, then to the subscribers of its topic
(data.quotes.<venue>.<symbol>, data.trades..., data.bars.<bar type>, data.<class name>) - [BAR-BEFORE-TICK] measured
on nautilus_trader 1.231.0 (spec8): a tick bar the tick completes reaches on_bar before the tick reaches its handler. A subscription to
an INTERNAL bar type starts one aggregator per bar type (data.aggregation); its bars travel the same way.
[BOOK-SUBSCRIPTIONS] measured (spec39): a subscription to book deltas, book snapshots or book depth puts an empty book
of the subscribed type into the cache at once (the first subscription's type); deltas update it when deltas or
snapshots are subscribed, depth when depth is subscribed, before the handlers run; each OrderBookDelta reaches
on_order_book_deltas as OrderBookDeltas of one delta; a snapshot subscription sends the cache's book every interval
from the subscription time on, skipped while the book has had no update (quotes and trades never update it).
[IDLE-TIMER] that skipped stretch costs no time: the backtest loop jumps the snapshot timer over it while no venue
holds a command (a 1-s snapshot timer over two years of quotes without a book: 63 million events, more than 600 s in
a corpus run; nautilus_trader itself 118 s).
[COMPOSITE-BARS] measured (spec35): one aggregator per STANDARD bar type - the first subscription decides what feeds
it; a composite type A@B builds A from the bars of type B only (no ticks; a later plain subscription to A gets those
bars and starts no tick aggregator); its bars carry A and go out on A's topic, which a subscription to A@B hears."""
from nautilus_trader.common.actor import _venue_symbol
from nautilus_trader.common.component import Component
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.data.aggregation import make_aggregator
from nautilus_trader.model.book import OrderBook
from nautilus_trader.model.data import (Bar, CustomData, OrderBookDelta, OrderBookDeltas, OrderBookDepth10, QuoteTick,
                                        TradeTick)
from nautilus_trader.model.enums import BookType
from nautilus_trader.model.instruments import Instrument
from typing import Any, Callable, Generator

# [TIME-RANGE-GENERATOR] in the original a typing alias, not a class (measured: its repr); a corpus stub file
# annotates with it
TimeRangeGenerator = Callable[[int, dict[str, Any]], Generator[int, bool, None]]


class DataEngine(Component):
    def __init__(self, msgbus, cache, clock, config=None):
        super().__init__(clock=clock, component_id="DataEngine", msgbus=msgbus, config=config)
        self._cache = cache
        self._aggregators = {}
        self._quote_aggs = {}
        self._trade_aggs = {}
        self._bar_aggs = {}   # [COMPOSITE-BARS] source bar type text -> aggregators fed by its bars
        self._book_by_deltas = set()   # [BOOK-SUBSCRIPTIONS] instruments whose cache book follows the deltas
        self._book_by_depth = set()    # ... follows the depth snapshots
        self._book_timers = set()
        self.command_count = 0
        self.data_count = 0
        self.request_count = 0
        self.response_count = 0
        self._ql_state = ComponentState.READY
        msgbus.register("DataEngine.execute", self.execute)
        msgbus.register("DataEngine.process", self.process)
        msgbus.register("DataEngine.request", self.request)
        msgbus.register("DataEngine.response", self.response)

    @property
    def clock(self):
        return self._ql_clock

    def registered_clients(self) -> list:
        return []

    def subscribed_bars(self) -> list:
        return [a.bar_type for a in self._aggregators.values()]

    # -- commands
    def execute(self, command) -> None:
        self.command_count += 1
        action, kind, key, params = command
        if kind in ("book", "book_depth", "book_snapshots"):
            self._book_command(action, kind, key, params)
            return
        if kind != "bars":
            return
        bar_type = key
        standard = bar_type.standard()
        name = str(standard)
        if action == "subscribe":
            if not bar_type.is_internally_aggregated() or name in self._aggregators:
                return
            inst = self._cache.instrument(bar_type.instrument_id)
            if inst is None:
                return
            agg = make_aggregator(inst, standard, self._handle_bar, self._ql_clock)
            if agg is None:
                return
            self._aggregators[name] = agg
            if bar_type.is_composite():
                self._bar_aggs.setdefault(str(bar_type.composite()), []).append(agg)
                return
            iid = bar_type.instrument_id
            self._quote_aggs.setdefault(iid, []).append(agg)
            self._trade_aggs.setdefault(iid, []).append(agg)

    def _book_command(self, action, kind, iid, params) -> None:
        if action != "subscribe":
            return
        if not self._cache.has_order_book(iid):
            self._cache.add_order_book(OrderBook(iid, BookType(params.get("book_type", BookType.L2_MBP))))
        if kind == "book_depth":
            self._book_by_depth.add(iid)
            return
        self._book_by_deltas.add(iid)
        if kind == "book_snapshots":
            interval_ms = int(params.get("interval_ms", 1000))
            name = f"OrderBook|{iid}|{interval_ms}"
            if name in self._book_timers:
                return
            self._book_timers.add(name)
            topic = f"data.book.snapshots.{_venue_symbol(iid)}.{interval_ms}"

            def snapshot(event, iid=iid, topic=topic):
                book = self._cache.order_book(iid)
                if book is not None and book.update_count > 0:
                    self._ql_msgbus.publish(topic, book)

            self._ql_clock.set_timer_ns(name, interval_ms * 1_000_000, 0, 0, snapshot, True, False)

            def idle(iid=iid):
                book = self._cache.order_book(iid)
                return book is None or book.update_count == 0

            self._ql_clock._mark_idle(name, idle)   # [IDLE-TIMER] a book without an update sends nothing

    def request(self, request) -> None:
        self.request_count += 1

    def response(self, response) -> None:
        self.response_count += 1

    # -- data
    def process(self, data) -> None:
        self.data_count += 1
        t = type(data)
        if t is QuoteTick:
            self._cache.add_quote_tick(data)
            iid = data.instrument_id
            for agg in self._quote_aggs.get(iid, ()):
                agg.handle_quote_tick(data)
            self._ql_msgbus.publish(f"data.quotes.{_venue_symbol(iid)}", data)
        elif t is TradeTick:
            self._cache.add_trade_tick(data)
            iid = data.instrument_id
            for agg in self._trade_aggs.get(iid, ()):
                agg.handle_trade_tick(data)
            self._ql_msgbus.publish(f"data.trades.{_venue_symbol(iid)}", data)
        elif t is Bar:
            for agg in self._bar_aggs.get(str(data.bar_type), ()):
                agg.handle_bar(data)
            self._handle_bar(data)
        elif t is OrderBookDelta or t is OrderBookDeltas:
            iid = data.instrument_id
            if iid in self._book_by_deltas:
                book = self._cache.order_book(iid)
                if book is not None:
                    book.apply(data)
            if t is OrderBookDelta:
                data = OrderBookDeltas(iid, [data])
            self._ql_msgbus.publish(f"data.book.deltas.{_venue_symbol(iid)}", data)
        elif t is OrderBookDepth10:
            iid = data.instrument_id
            if iid in self._book_by_depth:
                book = self._cache.order_book(iid)
                if book is not None:
                    book.apply_depth(data)
            self._ql_msgbus.publish(f"data.book.depth.{_venue_symbol(iid)}", data)
        elif isinstance(data, Instrument):
            self._cache.add_instrument(data)
            self._ql_msgbus.publish(f"data.instrument.{_venue_symbol(data.id)}", data)
        elif isinstance(data, CustomData):
            self._ql_msgbus.publish(f"data.{data.data_type.topic}", data)
        else:
            self._ql_msgbus.publish(f"data.{t.__name__}", data)

    def _handle_bar(self, bar) -> None:
        self._cache.add_bar(bar)
        self._ql_msgbus.publish(f"data.bars.{bar.bar_type}", bar)

    def _reset(self):
        for agg in self._aggregators.values():
            agg.stop()
        self._aggregators.clear()
        self._quote_aggs.clear()
        self._trade_aggs.clear()
        self._bar_aggs.clear()
        self._book_by_deltas.clear()
        self._book_by_depth.clear()
        for name in self._book_timers:
            if name in self._ql_clock.timer_names:
                self._ql_clock.cancel_timer(name)
        self._book_timers.clear()

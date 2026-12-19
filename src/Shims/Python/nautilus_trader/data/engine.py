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
[COMPOSITE-BARS] measured (spec35): one aggregator per STANDARD bar type - the first subscription decides what feeds
it; a composite type A@B builds A from the bars of type B only (no ticks; a later plain subscription to A gets those
bars and starts no tick aggregator); its bars carry A and go out on A's topic, which a subscription to A@B hears."""
from nautilus_trader.common.actor import _venue_symbol
from nautilus_trader.common.component import Component
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.data.aggregation import make_aggregator
from nautilus_trader.model.data import Bar, CustomData, QuoteTick, TradeTick
from nautilus_trader.model.instruments import Instrument


class DataEngine(Component):
    def __init__(self, msgbus, cache, clock, config=None):
        super().__init__(clock=clock, component_id="DataEngine", msgbus=msgbus, config=config)
        self._cache = cache
        self._aggregators = {}
        self._quote_aggs = {}
        self._trade_aggs = {}
        self._bar_aggs = {}   # [COMPOSITE-BARS] source bar type text -> aggregators fed by its bars
        self.command_count = 0
        self.data_count = 0
        self.request_count = 0
        self.response_count = 0
        self._state = ComponentState.READY
        msgbus.register("DataEngine.execute", self.execute)
        msgbus.register("DataEngine.process", self.process)
        msgbus.register("DataEngine.request", self.request)
        msgbus.register("DataEngine.response", self.response)

    @property
    def clock(self):
        return self._clock

    def registered_clients(self) -> list:
        return []

    def subscribed_bars(self) -> list:
        return [a.bar_type for a in self._aggregators.values()]

    # -- commands
    def execute(self, command) -> None:
        self.command_count += 1
        action, kind, key, params = command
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
            agg = make_aggregator(inst, standard, self._handle_bar, self._clock)
            if agg is None:
                return
            self._aggregators[name] = agg
            if bar_type.is_composite():
                self._bar_aggs.setdefault(str(bar_type.composite()), []).append(agg)
                return
            iid = bar_type.instrument_id
            self._quote_aggs.setdefault(iid, []).append(agg)
            self._trade_aggs.setdefault(iid, []).append(agg)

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
            self._msgbus.publish(f"data.quotes.{_venue_symbol(iid)}", data)
        elif t is TradeTick:
            self._cache.add_trade_tick(data)
            iid = data.instrument_id
            for agg in self._trade_aggs.get(iid, ()):
                agg.handle_trade_tick(data)
            self._msgbus.publish(f"data.trades.{_venue_symbol(iid)}", data)
        elif t is Bar:
            for agg in self._bar_aggs.get(str(data.bar_type), ()):
                agg.handle_bar(data)
            self._handle_bar(data)
        elif isinstance(data, Instrument):
            self._cache.add_instrument(data)
            self._msgbus.publish(f"data.instrument.{_venue_symbol(data.id)}", data)
        elif isinstance(data, CustomData):
            self._msgbus.publish(f"data.{data.data_type.topic}", data)
        else:
            self._msgbus.publish(f"data.{t.__name__}", data)

    def _handle_bar(self, bar) -> None:
        self._cache.add_bar(bar)
        self._msgbus.publish(f"data.bars.{bar.bar_type}", bar)

    def _reset(self):
        for agg in self._aggregators.values():
            agg.stop()
        self._aggregators.clear()
        self._quote_aggs.clear()
        self._trade_aggs.clear()
        self._bar_aggs.clear()

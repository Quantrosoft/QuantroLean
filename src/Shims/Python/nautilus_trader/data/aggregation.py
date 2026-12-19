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
"""nautilus_trader.data.aggregation: bars built inside the engine from quote or trade ticks.

[AGGREGATION] Measured on nautilus_trader 1.231.0 (spec16, spec26, spec28, spec32, spec33): a time bar closes by a timer
at its boundary (aligned to the epoch, days to midnight UTC); data at the boundary itself belongs to the bar that closes
there; the first bar closes at the first boundary at or after the first update; an interval without updates gives a flat
bar at the last close with volume 0; BID / ASK bars take the bid / ask price and size of the quotes, MID the mean price
(one more decimal) and mean size, LAST the trade ticks; the volume is the exact sum of the sizes, rounded half away from
zero to the instrument's size precision when the bar is built (MID too: 1.5 + 1.5 give 3). Tick bars close at every
step-th update, volume bars when the step's volume is full (a tick's size is split across bars).
[COMPOSITE-BARS] a time bar built from bars (A@B, spec35): open of the first, highest high, lowest low, close of the
last, volume the sum; tick / volume / value aggregation from bars is not measured and refused."""
from nautilus_trader.model.data import Bar
from nautilus_trader.model.enums import BarAggregation, PriceType
from nautilus_trader.model.objects import FIXED_SCALAR, Price, Quantity, _round_raw

_UNIT_NS = {BarAggregation.MILLISECOND: 1_000_000, BarAggregation.SECOND: 1_000_000_000,
            BarAggregation.MINUTE: 60_000_000_000, BarAggregation.HOUR: 3_600_000_000_000,
            BarAggregation.DAY: 86_400_000_000_000, BarAggregation.WEEK: 7 * 86_400_000_000_000}


class BarBuilder:
    def __init__(self, instrument, bar_type):
        self._bar_type = bar_type
        self.price_precision = instrument.price_precision + (1 if bar_type.spec.price_type == PriceType.MID else 0)
        self.size_precision = instrument.size_precision   # [MID-VOLUME] a MID bar's volume too (spec32)
        self.initialized = False
        self.ts_last = 0
        self.count = 0
        self._last_close = None
        self._open = self._high = self._low = self._close = None
        self._volume_raw = 0   # exact sum of the sizes in fixed-point raw units, rounded only when read

    @property
    def volume(self) -> Quantity:
        """[MID-VOLUME] the exact sum rounded half away from zero to the size precision (spec32: MID sizes 1.5 + 1.5
        give 3, 0.5 + 0.5 give 1, 1 + 3.5 give 5)"""
        return Quantity.from_raw(_round_raw(self._volume_raw, self.size_precision), self.size_precision)

    def set_partial(self, partial_bar) -> None:
        pass

    def update(self, price, size, ts_event: int) -> None:
        if ts_event < self.ts_last:
            return
        if self._open is None:
            self._open = self._high = self._low = price
            self.initialized = True
        elif price > self._high:
            self._high = price
        elif price < self._low:
            self._low = price
        self._close = price
        self._volume_raw += size.raw
        self.count += 1
        self.ts_last = ts_event

    def update_bar(self, bar, ts_event: int) -> None:
        """[COMPOSITE-BARS] a source bar into the bar being built (spec35)"""
        if ts_event < self.ts_last:
            return
        if self._open is None:
            self._open, self._high, self._low = bar.open, bar.high, bar.low
            self.initialized = True
        else:
            if bar.high > self._high:
                self._high = bar.high
            if bar.low < self._low:
                self._low = bar.low
        self._close = bar.close
        self._volume_raw += bar.volume.raw
        self.count += 1
        self.ts_last = ts_event

    def reset(self) -> None:
        self._open = self._high = self._low = None
        self._volume_raw = 0
        self.count = 0

    def build_now(self) -> Bar:
        return self.build(self.ts_last, self.ts_last)

    def build(self, ts_event: int, ts_init: int) -> Bar:
        if self._open is None:
            o = h = lo = c = self._last_close
        else:
            o, h, lo, c = self._open, self._high, self._low, self._close
        bar = Bar(self._bar_type, o, h, lo, c, self.volume, ts_event, ts_init)
        self._last_close = c
        self.reset()
        return bar

    @property
    def has_close(self) -> bool:
        return self._last_close is not None or self._open is not None


class BarAggregator:
    def __init__(self, instrument, bar_type, handler):
        self.bar_type = bar_type
        self._instrument = instrument
        self._handler = handler
        self._builder = BarBuilder(instrument, bar_type)
        self.is_running = True
        pt = bar_type.spec.price_type
        self._price_type = pt

    def handle_quote_tick(self, tick) -> None:
        if self._price_type == PriceType.LAST:
            return
        self._apply(tick.extract_price(self._price_type), tick.extract_size(self._price_type), tick.ts_init)

    def handle_trade_tick(self, tick) -> None:
        if self._price_type != PriceType.LAST:
            return
        self._apply(tick.price, tick.size, tick.ts_init)

    def handle_bar(self, bar) -> None:
        raise NotImplementedError(f"{self.bar_type} from bars: only time bars are measured (spec35) [COMPOSITE-BARS]")

    def _apply(self, price, size, ts: int) -> None:
        self._builder.update(price, size, ts)

    def set_await_partial(self, value: bool) -> None:
        pass

    def stop(self) -> None:
        self.is_running = False


class TickBarAggregator(BarAggregator):
    def _apply(self, price, size, ts: int) -> None:
        self._builder.update(price, size, ts)
        if self._builder.count >= self.bar_type.spec.step:
            self._handler(self._builder.build_now())


class VolumeBarAggregator(BarAggregator):
    def _apply(self, price, size, ts: int) -> None:
        step_raw = int(self.bar_type.spec.step) * FIXED_SCALAR   # in raw units, exact
        left = size.raw
        while left > 0:
            part = min(left, step_raw - self._builder._volume_raw)
            self._builder.update(price, Quantity.from_raw(part, size.precision), ts)
            left -= part
            if self._builder._volume_raw >= step_raw:
                self._handler(self._builder.build_now())


class ValueBarAggregator(BarAggregator):
    def __init__(self, instrument, bar_type, handler):
        super().__init__(instrument, bar_type, handler)
        self._value = 0.0

    def _apply(self, price, size, ts: int) -> None:
        self._builder.update(price, size, ts)
        self._value += price.as_double() * size.as_double()
        if self._value >= float(self.bar_type.spec.step):
            self._value = 0.0
            self._handler(self._builder.build_now())


class TimeBarAggregator(BarAggregator):
    def __init__(self, instrument, bar_type, handler, clock, **kwargs):
        super().__init__(instrument, bar_type, handler)
        self._clock = clock
        spec = bar_type.spec
        self.interval_ns = int(spec.step) * _UNIT_NS[spec.aggregation]
        self._timer_name = str(bar_type)
        self.next_close_ns = 0
        self._started = False

    def _start(self, ts: int) -> None:
        if not self._started:
            step = self.interval_ns
            first = -(-ts // step) * step
            self.next_close_ns = first
            self._clock.set_timer_ns(self._timer_name, step, first - step, 0, self._on_timer, True, False)
            self._started = True

    def _apply(self, price, size, ts: int) -> None:
        self._start(ts)
        self._builder.update(price, size, ts)

    def handle_bar(self, bar) -> None:
        self._start(bar.ts_init)
        self._builder.update_bar(bar, bar.ts_init)

    def _on_timer(self, event) -> None:
        self.next_close_ns = event.ts_event + self.interval_ns
        if not self._builder.has_close:
            return
        self._handler(self._builder.build(event.ts_event, event.ts_event))

    def stop(self) -> None:
        super().stop()
        if self._timer_name in self._clock.timer_names:
            self._clock.cancel_timer(self._timer_name)


def make_aggregator(instrument, bar_type, handler, clock):
    agg = bar_type.spec.aggregation
    if agg == BarAggregation.TICK:
        return TickBarAggregator(instrument, bar_type, handler)
    if agg == BarAggregation.VOLUME:
        return VolumeBarAggregator(instrument, bar_type, handler)
    if agg == BarAggregation.VALUE:
        return ValueBarAggregator(instrument, bar_type, handler)
    if agg in _UNIT_NS:
        return TimeBarAggregator(instrument, bar_type, handler, clock)
    return None


_ = Price

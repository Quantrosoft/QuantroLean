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
"""nautilus_trader.model.data: BarSpecification, BarType, Bar, QuoteTick, TradeTick, DataType and the order book /
status data types, with the parsing rules, validation messages and text forms measured on nautilus_trader 1.231:
- [BAR-STEPS] BarType.from_str accepts MILLISECOND steps dividing 1000 (below 1000), SECOND and MINUTE steps dividing
  60 (below 60), HOUR steps dividing 24 (below 24), MONTH steps dividing 12, any DAY / WEEK / YEAR / threshold step;
  BarSpecification() itself (and .timedelta) wants MILLISECOND | 1000, SECOND | 60, MINUTE | 60, HOUR | 24, DAY and
  WEEK step 1 ("Invalid step in bar_type.spec.step: ..."); MONTH is 30 days per step, YEAR 365 days per step;
- tokens are case-insensitive; a missing part reads "invalid token: '' at position 0";
- BarSpecification.aggregation is a plain int (12 for MINUTE), price_type a PriceType;
- QuoteTick.extract_price(MID) / extract_size(MID) is the mean at one more decimal (1.10000 / 1.10011 -> 1.100055);
- == of BarSpecification, QuoteTick and TradeTick gives 1 / 0, of BarType and Bar True / False; == of a BarType with
  a str raises TypeError."""
import builtins

import pandas as pd

from ..core.data import Data
from .enums import AggregationSource, AggressorSide, BarAggregation, BookAction, OrderSide, PriceType
from .identifiers import InstrumentId, TradeId
from .objects import Price, Quantity

_TIME_AGGS = {BarAggregation.MILLISECOND, BarAggregation.SECOND, BarAggregation.MINUTE, BarAggregation.HOUR,
              BarAggregation.DAY, BarAggregation.WEEK, BarAggregation.MONTH, BarAggregation.YEAR}
_THRESHOLD_AGGS = {BarAggregation.TICK, BarAggregation.VOLUME, BarAggregation.VALUE}
_INFORMATION_AGGS = {BarAggregation.TICK_IMBALANCE, BarAggregation.TICK_RUNS, BarAggregation.VOLUME_IMBALANCE,
                     BarAggregation.VOLUME_RUNS, BarAggregation.VALUE_IMBALANCE, BarAggregation.VALUE_RUNS}
# [BAR-STEPS] what a spec step must evenly divide, per time aggregation (MONTH / YEAR: any step)
_SPEC_DIVIDES = {BarAggregation.MILLISECOND: 1000, BarAggregation.SECOND: 60, BarAggregation.MINUTE: 60,
                 BarAggregation.HOUR: 24, BarAggregation.DAY: 1, BarAggregation.WEEK: 1}
# [BAR-STEPS] what BarType.from_str accepts
_PARSE_BELOW = {BarAggregation.MILLISECOND: 1000, BarAggregation.SECOND: 60, BarAggregation.MINUTE: 60,
                BarAggregation.HOUR: 24}
_NS = {BarAggregation.MILLISECOND: 1_000_000, BarAggregation.SECOND: 1_000_000_000,
       BarAggregation.MINUTE: 60_000_000_000, BarAggregation.HOUR: 3_600_000_000_000,
       BarAggregation.DAY: 86_400_000_000_000, BarAggregation.WEEK: 7 * 86_400_000_000_000,
       BarAggregation.MONTH: 30 * 86_400_000_000_000, BarAggregation.YEAR: 365 * 86_400_000_000_000}


def _type_error(arg: str, expected: str, got) -> TypeError:
    return TypeError(f"Argument '{arg}' has incorrect type (expected {expected}, got {type(got).__name__})")


def _check_step_periodic(step: int, agg: BarAggregation):
    base = _SPEC_DIVIDES.get(agg)
    if base is not None and base % step:
        raise ValueError(f"Invalid step in bar_type.spec.step: {step} for aggregation={int(agg)}. "
                         f"step must evenly divide {base} (so it is periodic).")


class BarSpecification:
    """step - aggregation - price type"""
    __slots__ = ("_step", "_aggregation", "_price_type")

    def __init__(self, step: int, aggregation, price_type, _check: bool = True):
        if not isinstance(step, int) or step <= 0:
            raise ValueError(f"'step' not a positive integer, was {step}")
        agg = BarAggregation(int(aggregation))
        if _check:
            _check_step_periodic(step, agg)
        self._step = step
        self._aggregation = agg
        self._price_type = PriceType(int(price_type))

    @property
    def step(self) -> int:
        return self._step

    @property
    def aggregation(self) -> int:
        return int(self._aggregation)

    @property
    def price_type(self) -> PriceType:
        return self._price_type

    @property
    def timedelta(self) -> pd.Timedelta:
        return pd.Timedelta(self.get_interval_ns(), unit="ns")

    def get_interval_ns(self) -> int:
        if self._aggregation not in _TIME_AGGS:
            raise ValueError(f"Aggregation not time based, was {self._aggregation.name}")
        _check_step_periodic(self._step, self._aggregation)
        return self._step * _NS[self._aggregation]

    @staticmethod
    def from_str(value: str):
        parts = value.split("-")
        if len(parts) != 3:
            raise ValueError(f"The `BarSpecification` string value was malformed, was {value}")
        try:
            agg = BarAggregation[parts[1].upper()]
            pt = PriceType[parts[2].upper()]
            step = int(parts[0])
        except (KeyError, ValueError):
            raise ValueError(f"The `BarSpecification` string value was malformed, was {value}") from None
        return BarSpecification(step, agg, pt)

    @staticmethod
    def from_timedelta(duration, price_type):
        """the largest unit the duration is a whole multiple of; ambiguous when it also reaches the next larger unit
        (90 s), measured"""
        ns = int(pd.Timedelta(duration).value)
        units = (BarAggregation.WEEK, BarAggregation.DAY, BarAggregation.HOUR, BarAggregation.MINUTE,
                 BarAggregation.SECOND, BarAggregation.MILLISECOND)
        for i, agg in enumerate(units):
            unit = _NS[agg]
            if ns >= unit and ns % unit == 0:
                if i and ns >= _NS[units[i - 1]]:
                    break
                return BarSpecification(ns // unit, agg, price_type)
        raise ValueError(f"Duration {pd.Timedelta(duration)!r} is ambiguous.")

    @staticmethod
    def check_time_aggregated(aggregation) -> bool:
        return BarAggregation(int(aggregation)) in _TIME_AGGS

    @staticmethod
    def check_threshold_aggregated(aggregation) -> bool:
        return BarAggregation(int(aggregation)) in _THRESHOLD_AGGS

    @staticmethod
    def check_information_aggregated(aggregation) -> bool:
        return BarAggregation(int(aggregation)) in _INFORMATION_AGGS

    def is_time_aggregated(self) -> bool:
        return self._aggregation in _TIME_AGGS

    def is_threshold_aggregated(self) -> bool:
        return self._aggregation in _THRESHOLD_AGGS

    def is_information_aggregated(self) -> bool:
        return self._aggregation in _INFORMATION_AGGS

    def __str__(self) -> str:
        return f"{self._step}-{self._aggregation.name}-{self._price_type.name}"

    def __repr__(self) -> str:
        return f"BarSpecification({self})"

    def __eq__(self, other):
        if not isinstance(other, BarSpecification):
            return NotImplemented
        return int(self._step == other._step and self._aggregation == other._aggregation
                   and self._price_type == other._price_type)

    def __ne__(self, other):
        r = self.__eq__(other)
        return r if r is NotImplemented else not r

    def __hash__(self) -> int:
        return hash((self._step, int(self._aggregation), int(self._price_type)))

    def __reduce__(self):
        return BarSpecification, (self._step, int(self._aggregation), int(self._price_type), False)


def _bad_token(value: str, token: str, pos: int) -> ValueError:
    return ValueError(f"Error parsing `BarType` from '{value}', invalid token: '{token}' at position {pos}")


def _parse_standard(value: str, text: str):
    """(instrument id, step, aggregation, price type, source) of 'ID-STEP-AGG-PRICE-SOURCE'"""
    parts = text.rsplit("-", 4)
    if len(parts) != 5:
        raise _bad_token(value, "", 0)
    iid_s, step_s, agg_s, pt_s, src_s = parts
    try:
        step = int(step_s)
    except ValueError:
        raise _bad_token(value, step_s, 1) from None
    try:
        agg = BarAggregation[agg_s.upper()]
    except KeyError:
        raise _bad_token(value, agg_s, 2) from None
    if step <= 0:
        raise _bad_token(value, step_s, 1)
    below = _PARSE_BELOW.get(agg)
    if (below is not None and (step >= below or below % step)) or (agg == BarAggregation.MONTH and 12 % step):
        raise _bad_token(value, step_s, 1)
    try:
        pt = PriceType[pt_s.upper()]
    except KeyError:
        raise _bad_token(value, pt_s, 3) from None
    try:
        src = AggregationSource[src_s.upper()]
    except KeyError:
        raise _bad_token(value, src_s, 4) from None
    try:
        iid = InstrumentId.from_str(iid_s)
    except ValueError:
        raise _bad_token(value, iid_s, 0) from None
    return iid, step, agg, pt, src


class BarType:
    """instrument id - bar specification - aggregation source, optionally @ a composite (source) step"""
    __slots__ = ("_instrument_id", "_spec", "_source", "_composite")

    def __init__(self, instrument_id: InstrumentId, bar_spec: BarSpecification,
                 aggregation_source=AggregationSource.EXTERNAL):
        if not isinstance(instrument_id, InstrumentId):
            raise _type_error("instrument_id", f"{InstrumentId.__module__}.InstrumentId", instrument_id)
        if not isinstance(bar_spec, BarSpecification):
            raise _type_error("bar_spec", f"{__name__}.BarSpecification", bar_spec)
        self._instrument_id = instrument_id
        self._spec = bar_spec
        self._source = AggregationSource(int(aggregation_source))
        self._composite = None    # (step, aggregation, source) of the bars this one is built from

    @staticmethod
    def from_str(value: str):
        if not isinstance(value, str):
            raise _type_error("value", "str", value)
        text, _, comp = value.partition("@")
        iid, step, agg, pt, src = _parse_standard(value, text)
        bt = BarType(iid, BarSpecification(step, agg, pt, _check=False), src)
        if comp:
            cparts = comp.split("-")
            if len(cparts) != 3:
                raise _bad_token(value, "", 0)
            try:
                cstep, cagg, csrc = int(cparts[0]), BarAggregation[cparts[1].upper()], \
                    AggregationSource[cparts[2].upper()]
            except (KeyError, ValueError):
                raise _bad_token(value, comp, 0) from None
            bt._composite = (cstep, cagg, csrc)
        return bt

    @staticmethod
    def new_composite(instrument_id, bar_spec, aggregation_source, composite_step, composite_aggregation,
                      composite_aggregation_source):
        bt = BarType(instrument_id, bar_spec, aggregation_source)
        bt._composite = (int(composite_step), BarAggregation(int(composite_aggregation)),
                         AggregationSource(int(composite_aggregation_source)))
        return bt

    @property
    def instrument_id(self) -> InstrumentId:
        return self._instrument_id

    @property
    def spec(self) -> BarSpecification:
        return self._spec

    @property
    def aggregation_source(self) -> AggregationSource:
        return self._source

    def is_externally_aggregated(self) -> bool:
        return self._source == AggregationSource.EXTERNAL

    def is_internally_aggregated(self) -> bool:
        return self._source == AggregationSource.INTERNAL

    def is_composite(self) -> bool:
        return self._composite is not None

    def is_standard(self) -> bool:
        return self._composite is None

    def standard(self):
        return BarType(self._instrument_id, self._spec, self._source)

    def composite(self):
        if self._composite is None:
            return self
        step, agg, src = self._composite
        return BarType(self._instrument_id, BarSpecification(step, agg, self._spec.price_type, _check=False), src)

    def id_spec_key(self) -> tuple:
        return self._instrument_id, self._spec

    def __str__(self) -> str:
        s = f"{self._instrument_id}-{self._spec}-{self._source.name}"
        if self._composite is not None:
            step, agg, src = self._composite
            s += f"@{step}-{agg.name}-{src.name}"
        return s

    def __repr__(self) -> str:
        return f"BarType({self})"

    def __eq__(self, other) -> bool:
        if other is None:
            return False
        if not isinstance(other, BarType):
            raise _type_error("other", f"{__name__}.BarType", other)
        return str(self) == str(other)

    def __ne__(self, other) -> bool:
        return not self.__eq__(other)

    def __lt__(self, other) -> bool:
        return str(self) < str(other)

    def __hash__(self) -> int:
        return hash(str(self))

    def __reduce__(self):
        return BarType.from_str, (str(self),)


def _need(arg: str, value, cls):
    if not isinstance(value, cls):
        raise _type_error(arg, f"{cls.__module__}.{cls.__name__}", value)


class Bar(Data):
    """an OHLCV bar of a bar type, stamped at its close (ts_event)"""
    __slots__ = ("bar_type", "open", "high", "low", "close", "volume", "_ts_event", "_ts_init", "is_revision")

    def __init__(self, bar_type: BarType, open: Price, high: Price, low: Price, close: Price,  # noqa: A002
                 volume: Quantity, ts_event: int, ts_init: int, is_revision: bool = False):
        _need("bar_type", bar_type, BarType)
        for name, v in (("open", open), ("high", high), ("low", low), ("close", close)):
            _need(name, v, Price)
        _need("volume", volume, Quantity)
        if high < open:
            raise ValueError("high was < open")
        if low > open:
            raise ValueError("low was > open")
        if high < close:
            raise ValueError("high was < close")
        if low > close:
            raise ValueError("low was > close")
        self.bar_type = bar_type
        self.open = open
        self.high = high
        self.low = low
        self.close = close
        self.volume = volume
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)
        self.is_revision = bool(is_revision)

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def is_single_price(self) -> bool:
        return self.open == self.high == self.low == self.close

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "Bar", "bar_type": str(obj.bar_type), "open": str(obj.open), "high": str(obj.high),
                "low": str(obj.low), "close": str(obj.close), "volume": str(obj.volume), "ts_event": obj.ts_event,
                "ts_init": obj.ts_init}

    @staticmethod
    def from_dict(values: dict):
        return Bar(BarType.from_str(values["bar_type"]), Price.from_str(values["open"]),
                   Price.from_str(values["high"]), Price.from_str(values["low"]), Price.from_str(values["close"]),
                   Quantity.from_str(values["volume"]), values["ts_event"], values["ts_init"],
                   values.get("is_revision", False))

    @staticmethod
    def from_raw(bar_type, open, high, low, close, price_prec, volume, size_prec, ts_event, ts_init):  # noqa: A002
        return Bar(bar_type, Price.from_raw(open, price_prec), Price.from_raw(high, price_prec),
                   Price.from_raw(low, price_prec), Price.from_raw(close, price_prec),
                   Quantity.from_raw(volume, size_prec), ts_event, ts_init)

    def __eq__(self, other) -> bool:
        if not isinstance(other, Bar):
            return NotImplemented
        return (self.bar_type == other.bar_type and self.open.raw == other.open.raw
                and self.high.raw == other.high.raw and self.low.raw == other.low.raw
                and self.close.raw == other.close.raw and self.volume.raw == other.volume.raw
                and self._ts_event == other._ts_event and self._ts_init == other._ts_init)

    def __hash__(self) -> int:
        return hash((str(self.bar_type), self._ts_event))

    def __str__(self) -> str:
        return (f"{self.bar_type},{self.open},{self.high},{self.low},{self.close},{self.volume},"
                f"{self._ts_event}")

    def __repr__(self) -> str:
        return f"Bar({self})"


class QuoteTick(Data):
    """the best bid / ask with their sizes"""
    __slots__ = ("instrument_id", "bid_price", "ask_price", "bid_size", "ask_size", "_ts_event", "_ts_init")

    def __init__(self, instrument_id: InstrumentId, bid_price: Price, ask_price: Price, bid_size: Quantity,
                 ask_size: Quantity, ts_event: int, ts_init: int):
        _need("instrument_id", instrument_id, InstrumentId)
        _need("bid_price", bid_price, Price)
        _need("ask_price", ask_price, Price)
        _need("bid_size", bid_size, Quantity)
        _need("ask_size", ask_size, Quantity)
        if bid_price.precision != ask_price.precision:
            raise ValueError(f"'bid_price.precision' <class 'int'> of {bid_price.precision} was not equal to "
                             f"'ask_price.precision' <class 'int'> of {ask_price.precision}")
        if bid_size.precision != ask_size.precision:
            raise ValueError(f"'bid_size.precision' <class 'int'> of {bid_size.precision} was not equal to "
                             f"'ask_size.precision' <class 'int'> of {ask_size.precision}")
        self.instrument_id = instrument_id
        self.bid_price = bid_price
        self.ask_price = ask_price
        self.bid_size = bid_size
        self.ask_size = ask_size
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def extract_price(self, price_type) -> Price:
        pt = PriceType(int(price_type))
        if pt == PriceType.BID:
            return self.bid_price
        if pt == PriceType.ASK:
            return self.ask_price
        if pt == PriceType.MID:
            return Price.from_raw((self.bid_price.raw + self.ask_price.raw) // 2, self.bid_price.precision + 1)
        raise ValueError(f"Cannot extract with PriceType {pt.name}")

    def extract_size(self, price_type) -> Quantity:
        pt = PriceType(int(price_type))
        if pt == PriceType.BID:
            return self.bid_size
        if pt == PriceType.ASK:
            return self.ask_size
        if pt == PriceType.MID:
            return Quantity.from_raw((self.bid_size.raw + self.ask_size.raw) // 2, self.bid_size.precision + 1)
        raise ValueError(f"Cannot extract with PriceType {pt.name}")

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "QuoteTick", "instrument_id": str(obj.instrument_id), "bid_price": str(obj.bid_price),
                "ask_price": str(obj.ask_price), "bid_size": str(obj.bid_size), "ask_size": str(obj.ask_size),
                "ts_event": obj.ts_event, "ts_init": obj.ts_init}

    @staticmethod
    def from_dict(values: dict):
        return QuoteTick(InstrumentId.from_str(values["instrument_id"]), Price.from_str(values["bid_price"]),
                         Price.from_str(values["ask_price"]), Quantity.from_str(values["bid_size"]),
                         Quantity.from_str(values["ask_size"]), values["ts_event"], values["ts_init"])

    @staticmethod
    def from_raw(instrument_id, bid_price_raw, ask_price_raw, bid_price_prec, ask_price_prec, bid_size_raw,
                 ask_size_raw, bid_size_prec, ask_size_prec, ts_event, ts_init):
        return QuoteTick(instrument_id, Price.from_raw(bid_price_raw, bid_price_prec),
                         Price.from_raw(ask_price_raw, ask_price_prec), Quantity.from_raw(bid_size_raw, bid_size_prec),
                         Quantity.from_raw(ask_size_raw, ask_size_prec), ts_event, ts_init)

    def __eq__(self, other):
        if not isinstance(other, QuoteTick):
            return NotImplemented
        return int(self.instrument_id == other.instrument_id and self.bid_price.raw == other.bid_price.raw
                   and self.ask_price.raw == other.ask_price.raw and self.bid_size.raw == other.bid_size.raw
                   and self.ask_size.raw == other.ask_size.raw and self._ts_event == other._ts_event
                   and self._ts_init == other._ts_init)

    def __ne__(self, other):
        r = self.__eq__(other)
        return r if r is NotImplemented else not r

    def __hash__(self) -> int:
        return hash((str(self.instrument_id), self._ts_event))

    def __str__(self) -> str:
        return (f"{self.instrument_id},{self.bid_price},{self.ask_price},{self.bid_size},{self.ask_size},"
                f"{self._ts_event}")

    def __repr__(self) -> str:
        return f"QuoteTick({self})"


class TradeTick(Data):
    """one trade: price, size, aggressor side, trade id"""
    __slots__ = ("instrument_id", "price", "size", "aggressor_side", "trade_id", "_ts_event", "_ts_init")

    def __init__(self, instrument_id: InstrumentId, price: Price, size: Quantity, aggressor_side,
                 trade_id: TradeId, ts_event: int, ts_init: int):
        _need("instrument_id", instrument_id, InstrumentId)
        _need("price", price, Price)
        _need("size", size, Quantity)
        _need("trade_id", trade_id, TradeId)
        if size.raw <= 0:
            raise ValueError(f"'size' not a positive integer, was {size.raw}")
        self.instrument_id = instrument_id
        self.price = price
        self.size = size
        self.aggressor_side = AggressorSide(int(aggressor_side))
        self.trade_id = trade_id
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "TradeTick", "instrument_id": str(obj.instrument_id), "price": str(obj.price),
                "size": str(obj.size), "aggressor_side": obj.aggressor_side.name, "trade_id": str(obj.trade_id),
                "ts_event": obj.ts_event, "ts_init": obj.ts_init}

    @staticmethod
    def from_dict(values: dict):
        return TradeTick(InstrumentId.from_str(values["instrument_id"]), Price.from_str(values["price"]),
                         Quantity.from_str(values["size"]), AggressorSide[values["aggressor_side"]],
                         TradeId(values["trade_id"]), values["ts_event"], values["ts_init"])

    @staticmethod
    def from_raw(instrument_id, price_raw, price_prec, size_raw, size_prec, aggressor_side, trade_id, ts_event,
                 ts_init):
        return TradeTick(instrument_id, Price.from_raw(price_raw, price_prec), Quantity.from_raw(size_raw, size_prec),
                         aggressor_side, trade_id, ts_event, ts_init)

    def __eq__(self, other):
        if not isinstance(other, TradeTick):
            return NotImplemented
        return int(self.instrument_id == other.instrument_id and self.trade_id == other.trade_id
                   and self._ts_event == other._ts_event)

    def __ne__(self, other):
        r = self.__eq__(other)
        return r if r is NotImplemented else not r

    def __hash__(self) -> int:
        return hash((str(self.instrument_id), str(self.trade_id)))

    def __str__(self) -> str:
        return (f"{self.instrument_id},{self.price},{self.size},{self.aggressor_side.name},{self.trade_id},"
                f"{self._ts_event}")

    def __repr__(self) -> str:
        return f"TradeTick({self})"


class DataType:
    """a data class with metadata; the topic is the class name with the metadata as .key=value"""
    __slots__ = ("type", "metadata", "topic", "identifier", "_key")

    def __init__(self, type, metadata: dict | None = None, identifier: str | None = None):  # noqa: A002
        if builtins.type(type) is not builtins.type:   # [DATATYPE-CHECKS] measured (spec41): a class with its
            raise _type_error("type", "type", type)       # own metaclass is refused like a non-type
        if not issubclass(type, Data):
            raise TypeError("`type` was not a subclass of `Data`")
        self.type = type
        self.metadata = dict(metadata or {})
        self.identifier = identifier
        self.topic = (type.__name__ + "".join(f".{k}={v}" for k, v in self.metadata.items())) if self.metadata \
            else type.__name__ + "*"   # measured: no metadata -> "<name>*"
        self._key = (type, frozenset((k, str(v)) for k, v in self.metadata.items()))

    def __eq__(self, other) -> bool:
        return isinstance(other, DataType) and self._key == other._key

    def __hash__(self) -> int:
        return hash(self._key)

    def __str__(self) -> str:
        return f"{self.type.__name__}{self.metadata}" if self.metadata else self.type.__name__

    def __repr__(self) -> str:
        return f"DataType(type={self.type.__name__}, metadata={self.metadata!r})"


class CustomData(Data):
    """a user Data object wrapped with its DataType"""

    def __init__(self, data_type: DataType, data: Data):
        self.data_type = data_type
        self.data = data

    @property
    def ts_event(self) -> int:
        return self.data.ts_event

    @property
    def ts_init(self) -> int:
        return self.data.ts_init

    def __repr__(self) -> str:
        return f"CustomData(data_type={self.data_type!r}, data={self.data!r})"


class _Stamped(Data):
    """data types the corpus runs never feed: they exist so that files importing them load"""

    def __init__(self, *args, ts_event: int = 0, ts_init: int = 0, **kwargs):
        self.args = args
        for k, v in kwargs.items():
            setattr(self, k, v)
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init


_F_LAST = 128   # RecordFlag.F_LAST: the last delta of an event
_NOARG = object()


def _exactly(n: int, args) -> None:
    """the original's message for missing positional arguments (spec38)"""
    given = sum(a is not _NOARG for a in args)
    if given < n:
        raise TypeError(f"__init__() takes exactly {n} positional arguments ({given} given)")


class BookOrder:
    """[BOOK-DATA] an order in a book (spec37): repr / to_dict with the side's name, == gives 1 / 0, exposure() =
    price x size, signed_size() + for BUY and - for SELL"""

    __slots__ = ("side", "price", "size", "order_id")

    def __init__(self, side=_NOARG, price: Price = _NOARG, size: Quantity = _NOARG, order_id: int = _NOARG):
        _exactly(4, (side, price, size, order_id))
        self.side = OrderSide(side)
        self.price = price
        self.size = size
        self.order_id = int(order_id)

    def exposure(self) -> float:
        return self.price.as_double() * self.size.as_double()

    def signed_size(self) -> float:
        if self.side == OrderSide.BUY:
            return self.size.as_double()
        if self.side == OrderSide.SELL:
            return -self.size.as_double()
        return 0.0

    def __eq__(self, other):
        if not isinstance(other, BookOrder):
            return NotImplemented
        return int(self.side == other.side and self.price == other.price and self.size == other.size
                   and self.order_id == other.order_id)

    def __hash__(self) -> int:
        return hash((int(self.side), self.price.raw, self.size.raw, self.order_id))

    def __repr__(self) -> str:
        return f"BookOrder(side={self.side.name}, price={self.price}, size={self.size}, order_id={self.order_id})"

    __str__ = __repr__

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "BookOrder", "side": obj.side.name, "price": str(obj.price), "size": str(obj.size),
                "order_id": obj.order_id}

    @staticmethod
    def from_dict(values: dict):
        return BookOrder(OrderSide[values["side"]], Price.from_str(str(values["price"])),
                         Quantity.from_str(str(values["size"])), values["order_id"])

    @staticmethod
    def from_raw(side, price_raw: int, price_prec: int, size_raw: int, size_prec: int, order_id: int):
        return BookOrder(side, Price.from_raw(price_raw, price_prec), Quantity.from_raw(size_raw, size_prec), order_id)


def _null_order() -> BookOrder:
    return BookOrder(OrderSide.NO_ORDER_SIDE, Price(0, 0), Quantity(0, 0), 0)


class OrderBookDelta(Data):
    """[BOOK-DATA] one change of a book (spec37): all seven arguments are required; an ADD / UPDATE needs an order
    with a positive size ("'size' not a positive integer, was 0"), a DELETE / CLEAR without an order carries the null
    order (NO_ORDER_SIDE, price 0, size 0, id 0)"""

    def __init__(self, instrument_id: InstrumentId = _NOARG, action=_NOARG, order=_NOARG, flags: int = _NOARG,
                 sequence: int = _NOARG, ts_event: int = _NOARG, ts_init: int = _NOARG):
        _exactly(7, (instrument_id, action, order, flags, sequence, ts_event, ts_init))
        action = BookAction(action)
        if order is None:
            order = _null_order()
        if action in (BookAction.ADD, BookAction.UPDATE) and order.size.raw <= 0:
            raise ValueError(f"'size' not a positive integer, was {order.size.raw}")
        self.instrument_id = instrument_id
        self.action = action
        self.order = order
        self.flags = int(flags)
        self.sequence = int(sequence)
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def __eq__(self, other):
        if not isinstance(other, OrderBookDelta):
            return NotImplemented
        return int(self.instrument_id == other.instrument_id and self.action == other.action
                   and bool(self.order == other.order) and self.flags == other.flags
                   and self.sequence == other.sequence and self._ts_event == other._ts_event
                   and self._ts_init == other._ts_init)

    def __hash__(self) -> int:
        return hash((self.instrument_id, int(self.action), hash(self.order), self.flags, self.sequence,
                     self._ts_event, self._ts_init))

    def __repr__(self) -> str:
        return (f"OrderBookDelta(instrument_id={self.instrument_id}, action={self.action.name}, order={self.order!r}, "
                f"flags={self.flags}, sequence={self.sequence}, ts_event={self._ts_event}, ts_init={self._ts_init})")

    @staticmethod
    def clear(instrument_id: InstrumentId, sequence: int, ts_event: int, ts_init: int):
        return OrderBookDelta(instrument_id, BookAction.CLEAR, None, 0, sequence, ts_event, ts_init)

    @staticmethod
    def to_dict(obj) -> dict:
        order = BookOrder.to_dict(obj.order)
        del order["type"]
        return {"type": "OrderBookDelta", "instrument_id": str(obj.instrument_id), "action": obj.action.name,
                "order": order, "flags": obj.flags, "sequence": obj.sequence, "ts_event": obj.ts_event,
                "ts_init": obj.ts_init}

    @staticmethod
    def from_dict(values: dict):
        order = values.get("order")
        return OrderBookDelta(InstrumentId.from_str(values["instrument_id"]), BookAction[values["action"]],
                              BookOrder.from_dict(order) if order else None, values["flags"], values["sequence"],
                              values["ts_event"], values["ts_init"])


class OrderBookDeltas(Data):
    """[BOOK-DATA] a batch of deltas (spec37): never empty; is_snapshot when it starts with a CLEAR; flags,
    sequence and the timestamps are the last delta's. batch() cuts a list after each delta flagged F_LAST (128)"""

    def __init__(self, instrument_id: InstrumentId, deltas: list):
        if not deltas:
            raise ValueError("'deltas' collection was empty")
        self.instrument_id = instrument_id
        self.deltas = list(deltas)
        last = self.deltas[-1]
        self.is_snapshot = self.deltas[0].action == BookAction.CLEAR
        self.flags = last.flags
        self.sequence = last.sequence
        self._ts_event = last.ts_event
        self._ts_init = last.ts_init

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def __repr__(self) -> str:
        inner = ", ".join(repr(d) for d in self.deltas)
        return (f"OrderBookDeltas(instrument_id={self.instrument_id}, [{inner}], is_snapshot={self.is_snapshot}, "
                f"sequence={self.sequence}, ts_event={self._ts_event}, ts_init={self._ts_init})")

    @staticmethod
    def batch(data: list) -> list:
        if not data:
            raise ValueError("'data' collection was empty")
        out, run = [], []
        for d in data:
            run.append(d)
            if d.flags & _F_LAST:
                out.append(OrderBookDeltas(d.instrument_id, run))
                run = []
        if run:
            out.append(OrderBookDeltas(run[-1].instrument_id, run))
        return out

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "OrderBookDeltas", "instrument_id": str(obj.instrument_id),
                "deltas": [OrderBookDelta.to_dict(d) for d in obj.deltas]}

    @staticmethod
    def from_dict(values: dict):
        return OrderBookDeltas(InstrumentId.from_str(values["instrument_id"]),
                               [OrderBookDelta.from_dict(d) for d in values["deltas"]])


class OrderBookDepth10(Data):
    """[BOOK-DATA] the top ten levels of both sides (spec37): shorter lists are filled with null orders and zero
    counts, longer ones raise ValueError; to_quote_tick() is the first level of both sides"""

    def __init__(self, instrument_id: InstrumentId, bids: list, asks: list, bid_counts: list, ask_counts: list,
                 flags: int, sequence: int, ts_event: int, ts_init: int):
        for name, xs in (("bids", bids), ("asks", asks), ("bid_counts", bid_counts), ("ask_counts", ask_counts)):
            if len(xs) > 10:
                raise ValueError(f"{name} length greater than maximum 10, was {len(xs)}")
        self.instrument_id = instrument_id
        self.bids = list(bids) + [_null_order() for _ in range(10 - len(bids))]
        self.asks = list(asks) + [_null_order() for _ in range(10 - len(asks))]
        self.bid_counts = [int(x) for x in bid_counts] + [0] * (10 - len(bid_counts))
        self.ask_counts = [int(x) for x in ask_counts] + [0] * (10 - len(ask_counts))
        self.flags = int(flags)
        self.sequence = int(sequence)
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def __eq__(self, other):
        if not isinstance(other, OrderBookDepth10):
            return NotImplemented
        return int(self.instrument_id == other.instrument_id and self.bids == other.bids
                   and self.asks == other.asks and self.bid_counts == other.bid_counts
                   and self.ask_counts == other.ask_counts and self.flags == other.flags
                   and self.sequence == other.sequence and self._ts_event == other._ts_event
                   and self._ts_init == other._ts_init)

    def __hash__(self) -> int:
        return hash((self.instrument_id, self.sequence, self._ts_event, self._ts_init))

    def __repr__(self) -> str:
        return (f"OrderBookDepth10(instrument_id={self.instrument_id}, bids={self.bids!r}, asks={self.asks!r}, "
                f"bid_counts={self.bid_counts!r}, ask_counts={self.ask_counts!r}, flags={self.flags}, "
                f"sequence={self.sequence}, ts_event={self._ts_event}, ts_init={self._ts_init})")

    def to_quote_tick(self):
        return QuoteTick(self.instrument_id, self.bids[0].price, self.asks[0].price, self.bids[0].size,
                         self.asks[0].size, self._ts_event, self._ts_init)

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "OrderBookDepth10", "instrument_id": str(obj.instrument_id),
                "bids": [BookOrder.to_dict(o) for o in obj.bids], "asks": [BookOrder.to_dict(o) for o in obj.asks],
                "bid_counts": list(obj.bid_counts), "ask_counts": list(obj.ask_counts), "flags": obj.flags,
                "sequence": obj.sequence, "ts_event": obj.ts_event, "ts_init": obj.ts_init}

    @staticmethod
    def from_dict(values: dict):
        return OrderBookDepth10(InstrumentId.from_str(values["instrument_id"]),
                                [BookOrder.from_dict(o) for o in values["bids"]],
                                [BookOrder.from_dict(o) for o in values["asks"]], values["bid_counts"],
                                values["ask_counts"], values["flags"], values["sequence"], values["ts_event"],
                                values["ts_init"])


class InstrumentStatus(_Stamped):
    pass


class InstrumentClose(_Stamped):
    pass


class MarkPriceUpdate(_Stamped):
    pass


class IndexPriceUpdate(_Stamped):
    pass


def _greek(v) -> float:
    """a double argument: int, float or anything with __float__; else the original's TypeError (spec86)"""
    if isinstance(v, (int, float)) or hasattr(type(v), "__float__"):
        return float(v)
    raise TypeError(f"must be real number, not {type(v).__name__}")


def _ns(v) -> int:
    from operator import index
    v = index(v)
    if v < 0:
        raise OverflowError("can't convert negative value to uint64_t")
    return v


_GREEKS_FIELDS = ("instrument_id", "delta", "gamma", "vega", "theta", "rho", "mark_iv", "bid_iv", "ask_iv",
                  "underlying_price", "open_interest", "ts_event", "ts_init", "convention")


class OptionGreeks(Data):
    """[OPTION-GREEKS] measured (spec86): venue Greeks of one instrument. delta .. rho are doubles (TypeError "must be
    real number" otherwise); mark_iv, bid_iv, ask_iv, underlying_price and open_interest are kept as given (None, int,
    even str); ts_event / ts_init are unsigned; convention None is GreeksConvention.BLACK_SCHOLES, anything else is
    kept. All 13 arguments before convention are required; the fields are read-only; == and hash are those of the
    object (two equal readings are not equal). The shim has no Rust bindings: from_pyo3 / to_pyo3 raise."""
    __slots__ = tuple(f"_g_{n}" for n in _GREEKS_FIELDS)

    def __init__(self, instrument_id=_NOARG, delta=_NOARG, gamma=_NOARG, vega=_NOARG, theta=_NOARG, rho=_NOARG,
                 mark_iv=_NOARG, bid_iv=_NOARG, ask_iv=_NOARG, underlying_price=_NOARG, open_interest=_NOARG,
                 ts_event=_NOARG, ts_init=_NOARG, convention=None):
        args = (instrument_id, delta, gamma, vega, theta, rho, mark_iv, bid_iv, ask_iv, underlying_price,
                open_interest, ts_event, ts_init)
        if any(a is _NOARG for a in args):
            given = sum(a is not _NOARG for a in args)
            raise TypeError(f"__init__() takes at least 13 positional arguments ({given} given)")
        if not isinstance(instrument_id, InstrumentId):
            raise _type_error("instrument_id", "nautilus_trader.model.identifiers.InstrumentId", instrument_id)
        if convention is None:
            from ..core.nautilus_pyo3 import GreeksConvention
            convention = GreeksConvention.BLACK_SCHOLES
        values = (instrument_id, _greek(delta), _greek(gamma), _greek(vega), _greek(theta), _greek(rho), mark_iv,
                  bid_iv, ask_iv, underlying_price, open_interest, _ns(ts_event), _ns(ts_init), convention)
        for n, v in zip(_GREEKS_FIELDS, values):
            object.__setattr__(self, f"_g_{n}", v)

    def __setattr__(self, name, value):
        if name in _GREEKS_FIELDS:
            raise AttributeError(f"attribute '{name}' of 'nautilus_trader.model.data.OptionGreeks' objects is not "
                                 "writable")
        object.__setattr__(self, name, value)

    def __repr__(self) -> str:
        return (f"OptionGreeks(instrument_id={self.instrument_id}, delta={self.delta:.4f}, gamma={self.gamma:.4f}, "
                f"vega={self.vega:.4f}, theta={self.theta:.4f}, mark_iv={self.mark_iv})")

    __str__ = __repr__

    @staticmethod
    def from_pyo3(pyo3_greeks):
        raise NotImplementedError("[OPTION-GREEKS] the shim has no Rust bindings (OptionGreeks.from_pyo3)")

    def to_pyo3(self):
        raise NotImplementedError("[OPTION-GREEKS] the shim has no Rust bindings (OptionGreeks.to_pyo3)")


for _n in _GREEKS_FIELDS:
    setattr(OptionGreeks, _n, property(lambda self, _k=f"_g_{_n}": object.__getattribute__(self, _k)))
del _n


class FundingRateUpdate(_Stamped):
    pass


def capsule_to_list(capsule):
    return list(capsule)


__all__ = ["BarSpecification", "BarType", "Bar", "QuoteTick", "TradeTick", "DataType", "CustomData", "BookOrder",
           "OrderBookDelta", "OrderBookDeltas", "OrderBookDepth10", "InstrumentStatus", "InstrumentClose",
           "MarkPriceUpdate", "IndexPriceUpdate", "FundingRateUpdate", "OptionGreeks", "Data"]

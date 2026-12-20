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
"""nautilus_trader.model.instruments: Instrument and its kinds, constructed with the documented keyword names and
written / read by to_dict / from_dict in the original's dict layout (measured per kind).
- [MAKE-PRICE] make_price rounds the exact value (a float's binary value) to the price precision, ties to even
  (4500.125 -> 4500.12, 1.000025 -> 1.00002); make_qty rounds to the size increment the same way, or down with
  round_down=True, and refuses a result of zero ("... was rounded to zero due to size increment ...")."""
from decimal import ROUND_FLOOR, ROUND_HALF_EVEN, Decimal

from ..enums import AssetClass, InstrumentClass, OptionKind
from ..identifiers import InstrumentId, Symbol, Venue
from ..objects import Currency, Money, Price, Quantity
from ...core.data import Data
from ..tick_scheme.base import _check_tick_scheme_name, get_tick_scheme


def _dec(v) -> Decimal:
    if isinstance(v, Decimal):
        return v
    if isinstance(v, (Price, Quantity, Money)):
        return v.as_decimal()
    if isinstance(v, str):
        return Decimal(v)
    return Decimal(v)


def _cur(v):
    if v is None or isinstance(v, Currency):
        return v
    return Currency.from_str(str(v))


def _price(v):
    if v is None or isinstance(v, Price):
        return v
    return Price.from_str(str(v))


def _qty(v):
    if v is None or isinstance(v, Quantity):
        return v
    return Quantity.from_str(str(v))


def _money(v):
    if v is None or isinstance(v, Money):
        return v
    return Money.from_str(str(v))


def _iid(v):
    return v if isinstance(v, InstrumentId) else InstrumentId.from_str(str(v))


def _sym(v):
    return v if isinstance(v, Symbol) else Symbol(str(v))


def _s(v):
    return None if v is None else str(v)


class Instrument(Data):
    """the common fields of every instrument"""

    def __init__(self, instrument_id, raw_symbol, asset_class, instrument_class, quote_currency, is_inverse,
                 price_precision, size_precision, size_increment, multiplier, margin_init, margin_maint, maker_fee,
                 taker_fee, ts_event, ts_init, price_increment=None, lot_size=None, max_quantity=None,
                 min_quantity=None, max_notional=None, min_notional=None, max_price=None, min_price=None,
                 tick_scheme_name=None, info=None):
        self.id = _iid(instrument_id)
        self.raw_symbol = _sym(raw_symbol)
        self.asset_class = AssetClass(int(asset_class)) if not isinstance(asset_class, str) \
            else AssetClass[asset_class]
        self.instrument_class = InstrumentClass(int(instrument_class)) if not isinstance(instrument_class, str) \
            else InstrumentClass[instrument_class]
        self.quote_currency = _cur(quote_currency)
        self.is_inverse = bool(is_inverse)
        self.price_precision = int(price_precision)
        self.size_precision = int(size_precision)
        self.price_increment = _price(price_increment) if price_increment is not None \
            else Price.from_raw(10 ** (9 - self.price_precision), self.price_precision)
        self.size_increment = _qty(size_increment)
        self.multiplier = _qty(multiplier)
        self.lot_size = _qty(lot_size)
        self.max_quantity = _qty(max_quantity)
        self.min_quantity = _qty(min_quantity)
        self.max_notional = _money(max_notional)
        self.min_notional = _money(min_notional)
        self.max_price = _price(max_price)
        self.min_price = _price(min_price)
        self.margin_init = _dec(margin_init if margin_init is not None else 0)
        self.margin_maint = _dec(margin_maint if margin_maint is not None else 0)
        self.maker_fee = _dec(maker_fee if maker_fee is not None else 0)
        self.taker_fee = _dec(taker_fee if taker_fee is not None else 0)
        _check_tick_scheme_name(tick_scheme_name)
        self.tick_scheme_name = tick_scheme_name
        self.info = info
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    @property
    def symbol(self) -> Symbol:
        return self.id.symbol

    @property
    def venue(self):
        return self.id.venue

    @property
    def is_spread(self) -> bool:
        return False

    @property
    def legs(self) -> list:
        return [(self.id, 1)]

    def allows_negative_price(self) -> bool:
        return False

    def get_base_currency(self):
        return getattr(self, "base_currency", None)

    def get_settlement_currency(self):
        return getattr(self, "settlement_currency", None) or self.quote_currency

    def get_cost_currency(self):
        if self.is_inverse:
            return self.get_base_currency()
        return self.quote_currency

    def make_price(self, value) -> Price:
        """[MAKE-PRICE]"""
        d = _dec(value).quantize(Decimal(1).scaleb(-self.price_precision), rounding=ROUND_HALF_EVEN)
        return Price.from_raw(int(d.scaleb(9)), self.price_precision)

    def make_qty(self, value, round_down: bool = False) -> Quantity:
        """[MAKE-PRICE]"""
        d = _dec(value)
        if d < 0:
            Quantity(float(d), self.size_precision)    # raises the original's QUANTITY_MIN error
        inc = self.size_increment.as_decimal()
        steps = (d / inc).quantize(Decimal(1), rounding=ROUND_FLOOR if round_down else ROUND_HALF_EVEN)
        q = steps * inc
        if q == 0 and d > 0:
            raise ValueError(f"Invalid `value` for quantity: {value} was rounded to zero due to size increment "
                             f"{self.size_increment} and size precision {self.size_precision}")
        q = q.quantize(Decimal(1).scaleb(-self.size_precision))
        return Quantity.from_raw(int(q.scaleb(9)), self.size_precision)

    def notional_value(self, quantity: Quantity, price: Price, use_quote_for_inverse: bool = False) -> Money:
        if self.is_inverse:
            if use_quote_for_inverse:
                return Money(float(quantity.as_decimal()), self.quote_currency)
            amount = quantity.as_decimal() * self.multiplier.as_decimal() / price.as_decimal()
            return Money(float(amount), self.get_base_currency())
        amount = quantity.as_decimal() * self.multiplier.as_decimal() * price.as_decimal()
        return Money(float(amount), self.quote_currency)

    def calculate_base_quantity(self, quantity: Quantity, last_px: Price) -> Quantity:
        return Quantity(float(quantity.as_decimal() / last_px.as_decimal()), self.size_precision)

    def _tick_scheme(self):
        """[TICK-SCHEME] measured (spec54): the price grid comes only from the instrument's tick scheme"""
        if self.tick_scheme_name is None:
            raise ValueError(f"No tick scheme for instrument {self.id}. You can specify a tick scheme by passing a "
                             f"`tick_scheme_name` at initialization.")
        return get_tick_scheme(self.tick_scheme_name)

    def set_tick_scheme(self, tick_scheme_name: str) -> None:
        _check_tick_scheme_name(tick_scheme_name)
        self.tick_scheme_name = tick_scheme_name

    def next_bid_price(self, value, num_ticks: int = 0):
        return self._tick_scheme().next_bid_price(value, num_ticks)

    def next_ask_price(self, value, num_ticks: int = 0):
        return self._tick_scheme().next_ask_price(value, num_ticks)

    def next_bid_prices(self, value, num_ticks: int = 100) -> list:
        """measured (spec54): up to num_ticks bids as Decimals of their float values, stopping at the grid's end"""
        return self._prices(self._tick_scheme().next_bid_price, value, num_ticks)

    def next_ask_prices(self, value, num_ticks: int = 100) -> list:
        return self._prices(self._tick_scheme().next_ask_price, value, num_ticks)

    @staticmethod
    def _prices(step, value, num_ticks: int) -> list:
        out = []
        for n in range(int(num_ticks)):
            p = step(value, n)
            if p is None:
                break
            out.append(Decimal(repr(p.as_double())))
        return out

    def __eq__(self, other) -> bool:
        return isinstance(other, Instrument) and other.id == self.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (f"{type(self).__name__}(id={self.id}, raw_symbol={self.raw_symbol}, "
                f"asset_class={self.asset_class.name}, instrument_class={self.instrument_class.name}, "
                f"quote_currency={self.quote_currency}, is_inverse={self.is_inverse}, "
                f"price_precision={self.price_precision}, price_increment={self.price_increment}, "
                f"size_precision={self.size_precision}, size_increment={self.size_increment}, "
                f"multiplier={self.multiplier}, lot_size={self.lot_size}, margin_init={self.margin_init}, "
                f"margin_maint={self.margin_maint}, maker_fee={self.maker_fee}, taker_fee={self.taker_fee}, "
                f"info={self.info})")

    __str__ = __repr__

    def _common_dict(self) -> dict:
        return {"max_quantity": _s(self.max_quantity), "min_quantity": _s(self.min_quantity),
                "max_notional": _s(self.max_notional), "min_notional": _s(self.min_notional),
                "max_price": _s(self.max_price), "min_price": _s(self.min_price),
                "margin_init": str(self.margin_init), "margin_maint": str(self.margin_maint),
                "maker_fee": str(self.maker_fee), "taker_fee": str(self.taker_fee), "ts_event": self._ts_event,
                "ts_init": self._ts_init, "tick_scheme_name": self.tick_scheme_name, "info": self.info}

    @staticmethod
    def base_to_dict(obj) -> dict:
        return obj._common_dict()


class CurrencyPair(Instrument):
    """a spot currency pair (FX or crypto)"""

    def __init__(self, instrument_id, raw_symbol, base_currency, quote_currency, price_precision: int,
                 size_precision: int, price_increment, size_increment, ts_event: int, ts_init: int,
                 multiplier=Quantity.from_int(1), lot_size=None, max_quantity=None, min_quantity=None,
                 max_notional=None, min_notional=None, max_price=None, min_price=None, margin_init=Decimal(0),
                 margin_maint=Decimal(0), maker_fee=Decimal(0), taker_fee=Decimal(0), tick_scheme_name=None,
                 info=None):
        base, quote = _cur(base_currency), _cur(quote_currency)
        fx = base.currency_type.name == "FIAT" and quote.currency_type.name == "FIAT" or base.code in ("XAU", "XAG")
        super().__init__(instrument_id, raw_symbol, AssetClass.FX if fx else AssetClass.CRYPTOCURRENCY,
                         InstrumentClass.SPOT, quote, False, price_precision, size_precision, size_increment,
                         multiplier, margin_init, margin_maint, maker_fee, taker_fee, ts_event, ts_init,
                         price_increment, lot_size, max_quantity, min_quantity, max_notional, min_notional,
                         max_price, min_price, tick_scheme_name, info)
        self.base_currency = base

    @staticmethod
    def to_dict(obj) -> dict:
        d = {"type": "CurrencyPair", "id": str(obj.id), "raw_symbol": str(obj.raw_symbol),
             "base_currency": obj.base_currency.code, "quote_currency": obj.quote_currency.code,
             "price_precision": obj.price_precision, "price_increment": str(obj.price_increment),
             "size_precision": obj.size_precision, "size_increment": str(obj.size_increment),
             "multiplier": str(obj.multiplier), "lot_size": _s(obj.lot_size)}
        d.update(obj._common_dict())
        return d

    @staticmethod
    def from_dict(values: dict):
        v = dict(values)
        return CurrencyPair(v["id"], v["raw_symbol"], v["base_currency"], v["quote_currency"],
                            v["price_precision"], v["size_precision"], v["price_increment"], v["size_increment"],
                            v["ts_event"], v["ts_init"], v.get("multiplier", "1"), v.get("lot_size"),
                            v.get("max_quantity"), v.get("min_quantity"), v.get("max_notional"),
                            v.get("min_notional"), v.get("max_price"), v.get("min_price"), v.get("margin_init", "0"),
                            v.get("margin_maint", "0"), v.get("maker_fee", "0"), v.get("taker_fee", "0"),
                            v.get("tick_scheme_name"), v.get("info"))


class Equity(Instrument):
    """a share: size precision 0, increment 1, multiplier 1"""

    def __init__(self, instrument_id, raw_symbol, currency, price_precision: int, price_increment, lot_size,
                 ts_event: int, ts_init: int, max_quantity=None, min_quantity=None, max_price=None, min_price=None,
                 margin_init=None, margin_maint=None, maker_fee=None, taker_fee=None, tick_scheme_name=None,
                 isin=None, info=None):
        super().__init__(instrument_id, raw_symbol, AssetClass.EQUITY, InstrumentClass.SPOT, currency, False,
                         price_precision, 0, Quantity.from_int(1), Quantity.from_int(1), margin_init, margin_maint,
                         maker_fee, taker_fee, ts_event, ts_init, price_increment, lot_size, max_quantity,
                         min_quantity, None, None, max_price, min_price, tick_scheme_name, info)
        self.isin = isin

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "Equity", "id": str(obj.id), "raw_symbol": str(obj.raw_symbol),
                "currency": obj.quote_currency.code, "price_precision": obj.price_precision,
                "price_increment": str(obj.price_increment), "lot_size": _s(obj.lot_size), "isin": obj.isin,
                "margin_init": str(obj.margin_init), "margin_maint": str(obj.margin_maint),
                "maker_fee": str(obj.maker_fee), "taker_fee": str(obj.taker_fee), "min_price": _s(obj.min_price),
                "max_price": _s(obj.max_price), "max_quantity": _s(obj.max_quantity),
                "min_quantity": _s(obj.min_quantity), "ts_event": obj.ts_event, "ts_init": obj.ts_init,
                "tick_scheme_name": obj.tick_scheme_name, "info": obj.info}

    @staticmethod
    def from_dict(values: dict):
        v = dict(values)
        return Equity(v["id"], v["raw_symbol"], v["currency"], v["price_precision"], v["price_increment"],
                      v.get("lot_size"), v["ts_event"], v["ts_init"], v.get("max_quantity"), v.get("min_quantity"),
                      v.get("max_price"), v.get("min_price"), v.get("margin_init"), v.get("margin_maint"),
                      v.get("maker_fee"), v.get("taker_fee"), v.get("tick_scheme_name"), v.get("isin"),
                      v.get("info"))


class CryptoPerpetual(Instrument):
    """a perpetual swap"""

    def __init__(self, instrument_id, raw_symbol, base_currency, quote_currency, settlement_currency,
                 is_inverse: bool, price_precision: int, size_precision: int, price_increment, size_increment,
                 ts_event: int, ts_init: int, multiplier=Quantity.from_int(1), lot_size=Quantity.from_int(1),
                 max_quantity=None, min_quantity=None, max_notional=None, min_notional=None, max_price=None,
                 min_price=None, margin_init=Decimal(0), margin_maint=Decimal(0), maker_fee=Decimal(0),
                 taker_fee=Decimal(0), tick_scheme_name=None, info=None):
        super().__init__(instrument_id, raw_symbol, AssetClass.CRYPTOCURRENCY, InstrumentClass.SWAP, quote_currency,
                         is_inverse, price_precision, size_precision, size_increment, multiplier, margin_init,
                         margin_maint, maker_fee, taker_fee, ts_event, ts_init, price_increment, lot_size,
                         max_quantity, min_quantity, max_notional, min_notional, max_price, min_price,
                         tick_scheme_name, info)
        self.base_currency = _cur(base_currency)
        self.settlement_currency = _cur(settlement_currency)

    @staticmethod
    def to_dict(obj) -> dict:
        d = {"type": "CryptoPerpetual", "id": str(obj.id), "raw_symbol": str(obj.raw_symbol),
             "base_currency": obj.base_currency.code, "quote_currency": obj.quote_currency.code,
             "settlement_currency": obj.settlement_currency.code, "is_inverse": obj.is_inverse,
             "price_precision": obj.price_precision, "price_increment": str(obj.price_increment),
             "size_precision": obj.size_precision, "size_increment": str(obj.size_increment),
             "multiplier": str(obj.multiplier), "lot_size": _s(obj.lot_size)}
        d.update(obj._common_dict())
        return d

    @staticmethod
    def from_dict(values: dict):
        v = dict(values)
        return CryptoPerpetual(v["id"], v["raw_symbol"], v["base_currency"], v["quote_currency"],
                               v["settlement_currency"], v["is_inverse"], v["price_precision"], v["size_precision"],
                               v["price_increment"], v["size_increment"], v["ts_event"], v["ts_init"],
                               v.get("multiplier", "1"), v.get("lot_size"), v.get("max_quantity"),
                               v.get("min_quantity"), v.get("max_notional"), v.get("min_notional"),
                               v.get("max_price"), v.get("min_price"), v.get("margin_init", "0"),
                               v.get("margin_maint", "0"), v.get("maker_fee", "0"), v.get("taker_fee", "0"),
                               v.get("tick_scheme_name"), v.get("info"))


class FuturesContract(Instrument):
    """a dated futures contract: size precision 0, increment 1"""

    def __init__(self, instrument_id, raw_symbol, asset_class, currency, price_precision: int, price_increment,
                 multiplier, lot_size, underlying: str, activation_ns: int, expiration_ns: int, ts_event: int,
                 ts_init: int, margin_init=Decimal(0), margin_maint=Decimal(0), maker_fee=Decimal(0),
                 taker_fee=Decimal(0), exchange=None, max_quantity=None, min_quantity=Quantity.from_int(1),
                 max_price=None, min_price=None, tick_scheme_name=None, info=None):
        super().__init__(instrument_id, raw_symbol, asset_class, InstrumentClass.FUTURE, currency, False,
                         price_precision, 0, Quantity.from_int(1), multiplier, margin_init, margin_maint, maker_fee,
                         taker_fee, ts_event, ts_init, price_increment, lot_size, max_quantity, min_quantity, None,
                         None, max_price, min_price, tick_scheme_name, info)
        self.underlying = underlying
        self.activation_ns = int(activation_ns)
        self.expiration_ns = int(expiration_ns)
        self.exchange = exchange

    @property
    def activation_utc(self):
        import pandas as pd
        return pd.Timestamp(self.activation_ns, unit="ns", tz="UTC")

    @property
    def expiration_utc(self):
        import pandas as pd
        return pd.Timestamp(self.expiration_ns, unit="ns", tz="UTC")

    def __repr__(self) -> str:
        return _dated_repr(self, f"quote_currency={self.quote_currency}, underlying={self.underlying}")

    __str__ = __repr__

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "FuturesContract", "id": str(obj.id), "raw_symbol": str(obj.raw_symbol),
                "asset_class": obj.asset_class.name, "currency": obj.quote_currency.code,
                "price_precision": obj.price_precision, "price_increment": str(obj.price_increment),
                "size_precision": obj.size_precision, "size_increment": str(obj.size_increment),
                "multiplier": str(obj.multiplier), "max_quantity": _s(obj.max_quantity),
                "min_quantity": _s(obj.min_quantity), "max_price": _s(obj.max_price), "min_price": _s(obj.min_price),
                "lot_size": _s(obj.lot_size), "underlying": obj.underlying, "activation_ns": obj.activation_ns,
                "expiration_ns": obj.expiration_ns, "margin_init": str(obj.margin_init),
                "margin_maint": str(obj.margin_maint), "maker_fee": str(obj.maker_fee),
                "taker_fee": str(obj.taker_fee), "ts_event": obj.ts_event, "ts_init": obj.ts_init,
                "exchange": obj.exchange, "tick_scheme_name": obj.tick_scheme_name, "info": obj.info}

    @staticmethod
    def from_dict(values: dict):
        v = dict(values)
        return FuturesContract(v["id"], v["raw_symbol"], v["asset_class"], v["currency"], v["price_precision"],
                               v["price_increment"], v["multiplier"], v["lot_size"], v["underlying"],
                               v["activation_ns"], v["expiration_ns"], v["ts_event"], v["ts_init"],
                               v.get("margin_init", "0"), v.get("margin_maint", "0"), v.get("maker_fee", "0"),
                               v.get("taker_fee", "0"), v.get("exchange"), v.get("max_quantity"),
                               v.get("min_quantity"), v.get("max_price"), v.get("min_price"),
                               v.get("tick_scheme_name"), v.get("info"))


class Cfd(Instrument):
    """a contract for difference"""

    def __init__(self, instrument_id, raw_symbol, asset_class, quote_currency, price_precision: int,
                 size_precision: int, price_increment, size_increment, ts_event: int, ts_init: int,
                 base_currency=None, lot_size=None, max_quantity=None, min_quantity=None, max_notional=None,
                 min_notional=None, max_price=None, min_price=None, margin_init=Decimal(0), margin_maint=Decimal(0),
                 maker_fee=Decimal(0), taker_fee=Decimal(0), tick_scheme_name=None, info=None):
        super().__init__(instrument_id, raw_symbol, asset_class, InstrumentClass.CFD, quote_currency, False,
                         price_precision, size_precision, size_increment, Quantity.from_int(1), margin_init,
                         margin_maint, maker_fee, taker_fee, ts_event, ts_init, price_increment, lot_size,
                         max_quantity, min_quantity, max_notional, min_notional, max_price, min_price,
                         tick_scheme_name, info)
        self.base_currency = _cur(base_currency)

    @staticmethod
    def to_dict(obj) -> dict:
        d = {"type": "Cfd", "id": str(obj.id), "raw_symbol": str(obj.raw_symbol),
             "asset_class": obj.asset_class.name, "quote_currency": obj.quote_currency.code,
             "price_precision": obj.price_precision, "price_increment": str(obj.price_increment),
             "size_precision": obj.size_precision, "size_increment": str(obj.size_increment),
             "lot_size": _s(obj.lot_size), "base_currency": obj.base_currency.code if obj.base_currency else None}
        d.update(obj._common_dict())
        return d

    @staticmethod
    def from_dict(values: dict):
        v = dict(values)
        return Cfd(v["id"], v["raw_symbol"], v["asset_class"], v["quote_currency"], v["price_precision"],
                   v["size_precision"], v["price_increment"], v["size_increment"], v["ts_event"], v["ts_init"],
                   v.get("base_currency"), v.get("lot_size"), v.get("max_quantity"), v.get("min_quantity"),
                   v.get("max_notional"), v.get("min_notional"), v.get("max_price"), v.get("min_price"),
                   v.get("margin_init", "0"), v.get("margin_maint", "0"), v.get("maker_fee", "0"),
                   v.get("taker_fee", "0"), v.get("tick_scheme_name"), v.get("info"))


class _Generic(Instrument):
    """kinds the corpus runs do not trade: constructed from keywords so that files building them load and run"""
    _ASSET = AssetClass.ALTERNATIVE
    _CLASS = InstrumentClass.SPOT

    def __init__(self, instrument_id, raw_symbol=None, *args, **kwargs):
        currency = kwargs.pop("quote_currency", None) or kwargs.pop("currency", None) or "USD"
        pp = int(kwargs.pop("price_precision", 2))
        sp = int(kwargs.pop("size_precision", 0))
        known = {k: kwargs.pop(k, None) for k in ("price_increment", "lot_size", "max_quantity", "min_quantity",
                                                  "max_notional", "min_notional", "max_price", "min_price",
                                                  "tick_scheme_name", "info")}
        super().__init__(instrument_id, raw_symbol or str(_iid(instrument_id).symbol),
                         kwargs.pop("asset_class", self._ASSET), self._CLASS, currency,
                         kwargs.pop("is_inverse", False), pp, sp,
                         kwargs.pop("size_increment", None) or Quantity.from_raw(10 ** (9 - sp), sp),
                         kwargs.pop("multiplier", None) or Quantity.from_int(1), kwargs.pop("margin_init", 0),
                         kwargs.pop("margin_maint", 0), kwargs.pop("maker_fee", 0), kwargs.pop("taker_fee", 0),
                         kwargs.pop("ts_event", 0), kwargs.pop("ts_init", 0), **known)
        self.args = args
        for k, v in kwargs.items():
            setattr(self, k, _cur(v) if k.endswith("_currency") else v)


class IndexInstrument(_Generic):
    _ASSET = AssetClass.INDEX


class Commodity(_Generic):
    _ASSET = AssetClass.COMMODITY


class CryptoFuture(_Generic):
    _ASSET = AssetClass.CRYPTOCURRENCY
    _CLASS = InstrumentClass.FUTURE


class CryptoOption(_Generic):
    _ASSET = AssetClass.CRYPTOCURRENCY
    _CLASS = InstrumentClass.OPTION


def _dated_repr(obj, middle: str) -> str:
    """[DATED-REPR] measured (spec54): the text of a dated contract, activation and expiration in milliseconds"""
    from ...core.datetime import unix_nanos_to_iso8601
    return (f"{type(obj).__name__}(id={obj.id}, raw_symbol={obj.raw_symbol}, asset_class={obj.asset_class.name}, "
            f"instrument_class={obj.instrument_class.name}, exchange={obj.exchange}, {middle}, "
            f"activation={unix_nanos_to_iso8601(obj.activation_ns, nanos_precision=False)}, "
            f"expiration={unix_nanos_to_iso8601(obj.expiration_ns, nanos_precision=False)}, "
            f"price_precision={obj.price_precision}, price_increment={obj.price_increment}, "
            f"multiplier={obj.multiplier}, lot_size={obj.lot_size}, margin_init={obj.margin_init}, "
            f"margin_maint={obj.margin_maint}, maker_fee={obj.maker_fee}, taker_fee={obj.taker_fee}, "
            f"info={obj.info})")


def _typed(name: str, value, kind, kind_name: str):
    """the compiled argument check of the original (spec54)"""
    if not isinstance(value, kind):
        got = type(value)
        got_name = got.__name__ if got.__module__ == "builtins" else f"{got.__module__}.{got.__qualname__}"
        raise TypeError(f"Argument '{name}' has incorrect type (expected {kind_name}, got {got_name})")
    return value


def _non_negative_decimal(name: str, value) -> Decimal:
    """measured (spec54): margins and fees must be Decimal and not negative"""
    if not isinstance(value, Decimal):
        raise TypeError(f"'{name}' argument not of type <class 'decimal.Decimal'>, was {type(value)}")
    if value < 0:
        raise ValueError(f"'{name}' not greater than or equal to zero (>= 0), was {float(value)}")
    return value


class OptionContract(Instrument):
    """[OPTION-CONTRACT] measured (spec54): a dated option: 22 positional arguments at most, no size limits as
    keywords (size precision 0, increment 1, minimum 1), the strike keeps its own precision, a string option kind
    is refused, the multiplier must be positive and the price increment must have the price precision"""

    def __init__(self, instrument_id, raw_symbol, asset_class, currency, price_precision: int, price_increment,
                 multiplier, lot_size, underlying: str, option_kind, strike_price, activation_ns: int,
                 expiration_ns: int, ts_event: int, ts_init: int, margin_init=None, margin_maint=None,
                 maker_fee=None, taker_fee=None, exchange=None, tick_scheme_name=None, info=None):
        _typed("raw_symbol", raw_symbol, Symbol, "nautilus_trader.model.identifiers.Symbol")
        _typed("currency", currency, Currency, "nautilus_trader.model.objects.Currency")
        _check_tick_scheme_name(tick_scheme_name)
        if isinstance(option_kind, str) or isinstance(option_kind, float):
            raise TypeError("an integer is required")
        if float(multiplier.as_decimal()) <= 0:
            raise ValueError(f"'multiplier' not a positive real, was {float(multiplier.as_decimal())}")
        if int(price_precision) != price_increment.precision:
            raise ValueError(f"'price_precision' <class 'int'> of {int(price_precision)} was not equal to "
                             f"'price_increment.precision' <class 'int'> of {price_increment.precision}")
        fees = [_non_negative_decimal(n, Decimal(0) if v is None else v)
                for n, v in (("margin_init", margin_init), ("margin_maint", margin_maint),
                             ("maker_fee", maker_fee), ("taker_fee", taker_fee))]
        super().__init__(instrument_id, raw_symbol, asset_class, InstrumentClass.OPTION, currency, False,
                         price_precision, 0, Quantity.from_int(1), multiplier, fees[0], fees[1], fees[2], fees[3],
                         ts_event, ts_init, price_increment, lot_size, None, Quantity.from_int(1), None, None,
                         None, None, tick_scheme_name, info)
        self.underlying = str(underlying)
        self.option_kind = OptionKind(int(option_kind))
        self.strike_price = strike_price
        self.activation_ns = int(activation_ns)
        self.expiration_ns = int(expiration_ns)
        self.exchange = exchange

    @property
    def activation_utc(self):
        import pandas as pd
        return pd.Timestamp(self.activation_ns, unit="ns", tz="UTC")

    @property
    def expiration_utc(self):
        import pandas as pd
        return pd.Timestamp(self.expiration_ns, unit="ns", tz="UTC")

    def __repr__(self) -> str:
        return _dated_repr(self, f"underlying={self.underlying}, option_kind={self.option_kind.name}, "
                                 f"strike_price={self.strike_price}, quote_currency={self.quote_currency}")

    __str__ = __repr__

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "OptionContract", "id": str(obj.id), "raw_symbol": str(obj.raw_symbol),
                "asset_class": obj.asset_class.name, "option_kind": obj.option_kind.name,
                "strike_price": str(obj.strike_price), "currency": obj.quote_currency.code,
                "underlying": obj.underlying, "activation_ns": obj.activation_ns,
                "expiration_ns": obj.expiration_ns, "price_precision": obj.price_precision,
                "price_increment": str(obj.price_increment), "size_precision": obj.size_precision,
                "size_increment": str(obj.size_increment), "multiplier": str(obj.multiplier),
                "max_quantity": _s(obj.max_quantity), "min_quantity": _s(obj.min_quantity),
                "max_price": _s(obj.max_price), "min_price": _s(obj.min_price), "lot_size": _s(obj.lot_size),
                "margin_init": str(obj.margin_init), "margin_maint": str(obj.margin_maint),
                "maker_fee": str(obj.maker_fee), "taker_fee": str(obj.taker_fee), "exchange": obj.exchange,
                "ts_event": obj.ts_event, "ts_init": obj.ts_init, "tick_scheme_name": obj.tick_scheme_name,
                "info": obj.info}

    @staticmethod
    def from_dict(values: dict):
        v = dict(values)
        kind = v["option_kind"]
        return OptionContract(_iid(v["id"]), Symbol(v["raw_symbol"]), AssetClass[v["asset_class"]],
                              Currency.from_str(v["currency"]), v["price_precision"],
                              Price.from_str(v["price_increment"]), Quantity.from_str(v["multiplier"]),
                              Quantity.from_str(v["lot_size"]), v["underlying"],
                              OptionKind[kind] if isinstance(kind, str) else kind,
                              Price.from_str(v["strike_price"]), v["activation_ns"], v["expiration_ns"],
                              v["ts_event"], v["ts_init"], Decimal(v.get("margin_init", "0")),
                              Decimal(v.get("margin_maint", "0")), Decimal(v.get("maker_fee", "0")),
                              Decimal(v.get("taker_fee", "0")), v.get("exchange"), None, v.get("info"))


class OptionSpread(_Generic):
    _CLASS = InstrumentClass.OPTION_SPREAD


class FuturesSpread(_Generic):
    _CLASS = InstrumentClass.FUTURES_SPREAD


class CryptoFuturesSpread(_Generic):
    _ASSET = AssetClass.CRYPTOCURRENCY
    _CLASS = InstrumentClass.FUTURES_SPREAD


class CryptoOptionSpread(_Generic):
    _ASSET = AssetClass.CRYPTOCURRENCY
    _CLASS = InstrumentClass.OPTION_SPREAD


class BinaryOption(Instrument):
    """[BINARY-OPTION] a binary option: the original's constructor order, fields and dict as measured (its class doc,
    to_dict and repr): no multiplier / margin / notional arguments, lot size 1, an outcome and a description"""

    def __init__(self, instrument_id, raw_symbol, asset_class, currency, price_precision: int, size_precision: int,
                 price_increment, size_increment, activation_ns: int, expiration_ns: int, ts_event: int,
                 ts_init: int, max_quantity=None, min_quantity=None, maker_fee=None, taker_fee=None, outcome=None,
                 description=None, tick_scheme_name=None, info=None):
        super().__init__(instrument_id, raw_symbol, asset_class, InstrumentClass.BINARY_OPTION, currency, False,
                         price_precision, size_precision, size_increment, Quantity.from_int(1), 0, 0, maker_fee,
                         taker_fee, ts_event, ts_init, price_increment, Quantity.from_int(1), max_quantity,
                         min_quantity, None, None, None, None, tick_scheme_name, info)
        self.activation_ns = int(activation_ns)
        self.expiration_ns = int(expiration_ns)
        self.outcome = outcome
        self.description = description

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "BinaryOption", "id": str(obj.id), "raw_symbol": str(obj.raw_symbol),
                "asset_class": obj.asset_class.name, "currency": obj.quote_currency.code,
                "price_precision": obj.price_precision, "price_increment": str(obj.price_increment),
                "size_precision": obj.size_precision, "size_increment": str(obj.size_increment),
                "activation_ns": obj.activation_ns, "expiration_ns": obj.expiration_ns,
                "max_quantity": _s(obj.max_quantity), "min_quantity": _s(obj.min_quantity),
                "margin_init": str(obj.margin_init), "margin_maint": str(obj.margin_maint),
                "maker_fee": str(obj.maker_fee), "taker_fee": str(obj.taker_fee), "outcome": obj.outcome,
                "description": obj.description, "tick_scheme_name": obj.tick_scheme_name, "info": obj.info,
                "ts_event": obj.ts_event, "ts_init": obj.ts_init}

    @staticmethod
    def from_dict(values: dict):
        v = dict(values)
        return BinaryOption(v["id"], v["raw_symbol"], v["asset_class"], v["currency"], v["price_precision"],
                            v["size_precision"], v["price_increment"], v["size_increment"], v["activation_ns"],
                            v["expiration_ns"], v["ts_event"], v["ts_init"], v.get("max_quantity"),
                            v.get("min_quantity"), v.get("maker_fee"), v.get("taker_fee"), v.get("outcome"),
                            v.get("description"), v.get("tick_scheme_name"), v.get("info"))


class BettingInstrument(_Generic):
    _CLASS = InstrumentClass.SPORTS_BETTING


class PerpetualContract(_Generic):
    _CLASS = InstrumentClass.SWAP


class TokenizedAsset(_Generic):
    pass


class SyntheticInstrument:
    """a price formula over other instruments (not evaluated by the corpus runs)"""

    def __init__(self, symbol, price_precision, components, formula, ts_event=0, ts_init=0):
        self.id = InstrumentId(_sym(symbol), Venue("SYNTH"))
        self.price_precision = price_precision
        self.components = components
        self.formula = formula
        self.ts_event = ts_event
        self.ts_init = ts_init


def instruments_from_pyo3(values):
    return list(values)


__all__ = ["Instrument", "CurrencyPair", "Equity", "CryptoPerpetual", "FuturesContract", "Cfd", "IndexInstrument",
           "Commodity", "CryptoFuture", "CryptoOption", "OptionContract", "OptionSpread", "FuturesSpread",
           "CryptoFuturesSpread", "CryptoOptionSpread", "BinaryOption", "BettingInstrument", "PerpetualContract",
           "TokenizedAsset", "SyntheticInstrument", "OptionKind"]

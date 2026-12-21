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
"""nautilus_trader.model.objects: Price, Quantity, Money, Currency, AccountBalance, MarginBalance.

The value types hold a fixed-point integer `raw` with 9 decimals and a display `precision`, as measured on the
original (Price.from_str("1.1").raw == 1_100_000_000):
- [TWO-STEP-ROUND] a float becomes raw by rounding value * 1e9 half away from zero, then rounding that to the
  precision half away from zero (Money(2.205, USD) == 2.21, Price(1.1245, 3) == 1.125, Quantity(2.5, 0) == 3);
- Price +/- Price stays a Price (Quantity: Quantity, Money: Money of the same currency) with the larger precision;
  any other operation goes through Decimal (Price * 2 -> Decimal, Price / Price -> Decimal), an operand of type
  float makes the result a float; ==, <, ... compare as Decimal (Price("1.5") == 1.5 is True, == 1.1 is False);
- as_decimal() is raw / 10^9 without trailing zeros; round() is Decimal's; bool() of any of them is True;
- a Quantity is never negative (ValueError, also for a subtraction below 0); Money compares only with Money of the
  same currency (TypeError / ValueError otherwise)."""
import math
from decimal import Decimal

from nautilus_trader.core._cyname import CyNamed

from .enums import CurrencyType

FIXED_PRECISION = 9
_RAW_SCALAR = 10 ** FIXED_PRECISION   # the exact int of the raw arithmetic here
# measured (1.231.0): the public constants are the float 1000000000.0, Decimal('1000000000'), 8 and False
FIXED_SCALAR = float(_RAW_SCALAR)
FIXED_DECIMAL_SCALE = Decimal(_RAW_SCALAR)
FIXED_PRECISION_BYTES = 8
HIGH_PRECISION = False
PRICE_MAX = 9_223_372_036.0
PRICE_MIN = -9_223_372_036.0
QUANTITY_MAX = 18_446_744_073.0
QUANTITY_MIN = 0.0
MONEY_MAX = 9_223_372_036.0
MONEY_MIN = -9_223_372_036.0
_DEC_SCALAR = Decimal(_RAW_SCALAR)


def _fmt_num(x: float) -> str:
    """the original prints its limits with digit groups: 9_223_372_036.0"""
    whole = f"{abs(x):,.1f}".replace(",", "_")
    return ("-" if x < 0 else "") + whole


def _half_away(x: float) -> int:
    return int(math.floor(x + 0.5)) if x >= 0 else -int(math.floor(-x + 0.5))


def _round_raw(raw9: int, precision: int) -> int:
    unit = 10 ** (FIXED_PRECISION - precision)
    if unit == 1:
        return raw9
    q, r = divmod(abs(raw9), unit)
    if 2 * r >= unit:
        q += 1
    return (q if raw9 >= 0 else -q) * unit


def _check_precision(precision: int):
    if not isinstance(precision, int) or isinstance(precision, bool):
        raise TypeError(f"Argument 'precision' has incorrect type (expected int, got {type(precision).__name__})")
    if precision > FIXED_PRECISION:
        raise ValueError(f"invalid `precision` greater than max {FIXED_PRECISION}, was {precision}")
    if precision < 0:
        raise ValueError(f"invalid `precision` negative, was {precision}")


def _raw_from_value(value, precision: int, lo: float, hi: float, lo_name: str, hi_name: str) -> int:
    """[TWO-STEP-ROUND]"""
    if isinstance(value, str):
        raise TypeError("must be real number, not str")
    v = float(value)
    if math.isnan(v):
        raise ValueError(f"invalid `value`, was {v}")
    if v > hi:
        raise ValueError(f"invalid `value` greater than `{hi_name}` {_fmt_num(hi)}, was {v!r}")
    if v < lo:
        raise ValueError(f"invalid `value` less than `{lo_name}` {_fmt_num(lo)}, was {v!r}")
    return _round_raw(_half_away(v * _RAW_SCALAR), precision)


def _parse_str(value: str):
    """(Decimal, precision) of a decimal string: the precision is the number of decimals it is written with"""
    if not isinstance(value, str):
        raise TypeError(f"Argument 'value' has incorrect type (expected str, got {type(value).__name__})")
    try:
        d = Decimal(value.strip().replace("_", ""))
    except Exception:  # noqa: BLE001 - re-raised as the original's ValueError
        raise ValueError(f"invalid string for value, was '{value}'") from None
    if not d.is_finite():
        raise ValueError(f"invalid `value`, was {value}")
    exp = d.as_tuple().exponent
    return d, max(0, -exp)


def _to_decimal(raw: int) -> Decimal:
    if raw == 0:
        return Decimal(0)
    return Decimal(raw) / _DEC_SCALAR


def _grouped(text: str) -> str:
    """1234567.89 -> 1_234_567.89"""
    neg = text.startswith("-")
    body = text[1:] if neg else text
    whole, _, frac = body.partition(".")
    grouped = f"{int(whole):,}".replace(",", "_")
    return ("-" if neg else "") + grouped + (("." + frac) if frac else "")


class _Fixed(CyNamed):
    """shared arithmetic of Price / Quantity / Money"""
    __slots__ = ("_raw", "_precision")

    def _text(self) -> str:
        if self._precision == 0:
            q = _round_raw(self._raw, 0) // _RAW_SCALAR
            return str(q)
        unit = 10 ** (FIXED_PRECISION - self._precision)
        scaled = self._raw // unit if self._raw >= 0 else -((-self._raw) // unit)
        neg = scaled < 0
        s = str(abs(scaled)).rjust(self._precision + 1, "0")
        return ("-" if neg else "") + s[:-self._precision] + "." + s[-self._precision:]

    @property
    def raw(self) -> int:
        return self._raw

    @property
    def precision(self) -> int:
        return self._precision

    def as_decimal(self) -> Decimal:
        return _to_decimal(self._raw)

    def as_double(self) -> float:
        return self._raw / _RAW_SCALAR

    def __float__(self) -> float:
        return self.as_double()

    def __int__(self) -> int:
        return int(self.as_decimal())

    def __round__(self, ndigits=None):
        return round(self.as_decimal(), ndigits) if ndigits is not None else round(self.as_decimal())

    def __hash__(self) -> int:
        return hash((type(self).__name__, self._raw))

    # comparisons: as Decimal
    def _cmp_value(self, other):
        if isinstance(other, _Fixed):
            return other.as_decimal()
        if isinstance(other, (int, float, Decimal)) and not isinstance(other, bool):
            return other
        return NotImplemented

    def __eq__(self, other):
        o = self._cmp_value(other)
        return NotImplemented if o is NotImplemented else self.as_decimal() == o

    def __ne__(self, other):
        o = self._cmp_value(other)
        return NotImplemented if o is NotImplemented else self.as_decimal() != o

    def __lt__(self, other):
        o = self._cmp_value(other)
        return NotImplemented if o is NotImplemented else self.as_decimal() < o

    def __le__(self, other):
        o = self._cmp_value(other)
        return NotImplemented if o is NotImplemented else self.as_decimal() <= o

    def __gt__(self, other):
        o = self._cmp_value(other)
        return NotImplemented if o is NotImplemented else self.as_decimal() > o

    def __ge__(self, other):
        o = self._cmp_value(other)
        return NotImplemented if o is NotImplemented else self.as_decimal() >= o

    # arithmetic other than same-type + / -: Decimal (float operand: float)
    def _num(self, other):
        if isinstance(other, _Fixed):
            return other.as_decimal()
        if isinstance(other, float):
            return other
        if isinstance(other, (int, Decimal)):
            return other
        return None

    def _op(self, other, fn, reflected=False):
        o = self._num(other)
        if o is None:
            return NotImplemented
        mine = self.as_double() if isinstance(o, float) else self.as_decimal()
        return fn(o, mine) if reflected else fn(mine, o)

    def __mul__(self, other):
        return self._op(other, lambda a, b: a * b)

    def __rmul__(self, other):
        return self._op(other, lambda a, b: a * b, True)

    def __truediv__(self, other):
        return self._op(other, lambda a, b: a / b)

    def __rtruediv__(self, other):
        return self._op(other, lambda a, b: a / b, True)

    def __floordiv__(self, other):
        return self._op(other, lambda a, b: a // b)

    def __rfloordiv__(self, other):
        return self._op(other, lambda a, b: a // b, True)

    def __mod__(self, other):
        return self._op(other, lambda a, b: a % b)

    def __rmod__(self, other):
        return self._op(other, lambda a, b: a % b, True)

    def __radd__(self, other):
        return self._op(other, lambda a, b: a + b, True)

    def __rsub__(self, other):
        return self._op(other, lambda a, b: a - b, True)


class Price(_Fixed):
    """a price with a precision; may be negative"""
    __slots__ = ()

    def __init__(self, value, precision: int):
        _check_precision(precision)
        self._precision = precision
        self._raw = _raw_from_value(value, precision, PRICE_MIN, PRICE_MAX, "PRICE_MIN", "PRICE_MAX")

    @classmethod
    def from_raw(cls, raw: int, precision: int):
        _check_precision(precision)
        p = cls.__new__(cls)
        p._raw = int(raw)
        p._precision = precision
        return p

    @classmethod
    def from_str(cls, value: str):
        d, precision = _parse_str(value)
        _check_precision(precision)
        if d > Decimal(str(PRICE_MAX)) or d < Decimal(str(PRICE_MIN)):
            raise ValueError(f"invalid `value` outside the price range, was {value}")
        return cls.from_raw(int(d * _DEC_SCALAR), precision)

    @classmethod
    def from_int(cls, value: int):
        return cls.from_raw(int(value) * _RAW_SCALAR, 0)

    @classmethod
    def from_decimal(cls, value: Decimal):
        return cls.from_str(str(value))

    def __str__(self) -> str:
        return self._text()

    def __repr__(self) -> str:
        return f"Price({self._text()})"

    def to_formatted_str(self) -> str:
        return _grouped(self._text())

    def __add__(self, other):
        if isinstance(other, Price):
            return Price.from_raw(self._raw + other._raw, max(self._precision, other._precision))
        return self._op(other, lambda a, b: a + b)

    def __sub__(self, other):
        if isinstance(other, Price):
            return Price.from_raw(self._raw - other._raw, max(self._precision, other._precision))
        return self._op(other, lambda a, b: a - b)

    def __neg__(self):
        return Price.from_raw(-self._raw, self._precision)

    def __pos__(self):
        return self

    def __abs__(self):
        return Price.from_raw(abs(self._raw), self._precision)

    def __reduce__(self):
        return Price.from_raw, (self._raw, self._precision)


class Quantity(_Fixed):
    """a non-negative quantity with a precision"""
    __slots__ = ()

    def __init__(self, value, precision: int):
        _check_precision(precision)
        self._precision = precision
        self._raw = _raw_from_value(value, precision, QUANTITY_MIN, QUANTITY_MAX, "QUANTITY_MIN", "QUANTITY_MAX")

    @classmethod
    def from_raw(cls, raw: int, precision: int):
        _check_precision(precision)
        if raw < 0:
            raise ValueError(f"invalid `raw` negative, was {raw}")
        q = cls.__new__(cls)
        q._raw = int(raw)
        q._precision = precision
        return q

    @classmethod
    def from_str(cls, value: str):
        d, precision = _parse_str(value)
        _check_precision(precision)
        if d < 0:
            raise ValueError(f"invalid `value` less than `QUANTITY_MIN` 0.0, was {value}")
        return cls.from_raw(int(d * _DEC_SCALAR), precision)

    @classmethod
    def from_int(cls, value: int):
        if value < 0:
            raise ValueError(f"invalid `value` less than `QUANTITY_MIN` 0.0, was {value}")
        return cls.from_raw(int(value) * _RAW_SCALAR, 0)

    @classmethod
    def from_decimal(cls, value: Decimal):
        return cls.from_str(str(value))

    @classmethod
    def zero(cls, precision: int = 0):
        return cls.from_raw(0, precision)

    def __str__(self) -> str:
        return self._text()

    def __repr__(self) -> str:
        return f"Quantity({self._text()})"

    def to_formatted_str(self) -> str:
        return _grouped(self._text())

    def __add__(self, other):
        if isinstance(other, Quantity):
            return Quantity.from_raw(self._raw + other._raw, max(self._precision, other._precision))
        return self._op(other, lambda a, b: a + b)

    def __sub__(self, other):
        if isinstance(other, Quantity):
            if other._raw > self._raw:
                raise ValueError(f"Quantity subtraction would result in negative value: {self} - {other}")
            return Quantity.from_raw(self._raw - other._raw, max(self._precision, other._precision))
        return self._op(other, lambda a, b: a - b)

    def __neg__(self):
        return -self.as_decimal()

    def __pos__(self):
        return self

    def __abs__(self):
        return self

    def __reduce__(self):
        return Quantity.from_raw, (self._raw, self._precision)


class Currency:
    """a currency: code, precision, ISO 4217 number, name, type; equal by code"""
    __slots__ = ("code", "precision", "iso4217", "name", "currency_type")

    def __init__(self, code: str, precision: int, iso4217: int, name: str, currency_type):
        if not isinstance(code, str) or not code:
            raise ValueError(f"invalid currency code, was {code!r}")
        _check_precision(precision)
        self.code = code
        self.precision = precision
        self.iso4217 = int(iso4217)
        self.name = name
        self.currency_type = CurrencyType(int(currency_type))

    @staticmethod
    def from_str(code: str, strict: bool = False):
        from . import currencies
        found = currencies.REGISTRY.get(code)
        if found is not None:
            return found
        if strict:
            raise ValueError(f"unknown currency '{code}'")
        return Currency(code, 8, 0, code, CurrencyType.CRYPTO)

    @staticmethod
    def register(currency, overwrite: bool = False):
        from . import currencies
        if overwrite or currency.code not in currencies.REGISTRY:
            currencies.REGISTRY[currency.code] = currency

    @staticmethod
    def is_fiat(code: str) -> bool:
        from . import currencies
        c = currencies.REGISTRY.get(code)
        return c is not None and c.currency_type == CurrencyType.FIAT

    @staticmethod
    def is_crypto(code: str) -> bool:
        from . import currencies
        c = currencies.REGISTRY.get(code)
        return c is not None and c.currency_type == CurrencyType.CRYPTO

    def __eq__(self, other) -> bool:
        return isinstance(other, Currency) and other.code == self.code

    def __hash__(self) -> int:
        return hash(self.code)

    def __str__(self) -> str:
        return self.code

    def __repr__(self) -> str:
        return (f"Currency(code='{self.code}', precision={self.precision}, iso4217={self.iso4217}, "
                f"name='{self.name}', currency_type={self.currency_type.name})")

    def __reduce__(self):
        return Currency, (self.code, self.precision, self.iso4217, self.name, int(self.currency_type))


class Money(_Fixed):
    """an amount in a currency, at the currency's precision"""
    __slots__ = ("_currency",)

    def __init__(self, value, currency: Currency):
        if not isinstance(currency, Currency):
            raise TypeError(f"Argument 'currency' has incorrect type (expected {__name__}.Currency, "
                            f"got {type(currency).__name__})")
        self._currency = currency
        self._precision = currency.precision
        if value is None:
            value = 0
        if isinstance(value, str):
            value = float(value)
        self._raw = _raw_from_value(value, currency.precision, MONEY_MIN, MONEY_MAX, "MONEY_MIN", "MONEY_MAX")

    @classmethod
    def from_raw(cls, raw: int, currency: Currency):
        m = cls.__new__(cls)
        m._raw = int(raw)
        m._currency = currency
        m._precision = currency.precision
        return m

    @classmethod
    def from_str(cls, value: str):
        parts = value.strip().split()
        if len(parts) != 2:
            raise ValueError(f"invalid `Money` string, was '{value}'")
        currency = Currency.from_str(parts[1])
        d, _ = _parse_str(parts[0])
        return cls.from_raw(_round_raw(int(d * _DEC_SCALAR), currency.precision), currency)

    @property
    def currency(self) -> Currency:
        return self._currency

    def __str__(self) -> str:
        return f"{self._text()} {self._currency.code}"

    def __repr__(self) -> str:
        return f"Money({self._text()}, {self._currency.code})"

    def to_formatted_str(self) -> str:
        return f"{_grouped(self._text())} {self._currency.code}"

    def _same(self, other):
        if not isinstance(other, Money):
            raise TypeError(f"Argument 'other' has incorrect type (expected {__name__}.Money, "
                            f"got {type(other).__name__})")
        if other._currency != self._currency:
            raise ValueError(f"currency {self._currency.code} != other.currency {other._currency.code}")

    def __eq__(self, other):
        self._same(other)
        return self._raw == other._raw

    def __ne__(self, other):
        return not self.__eq__(other)

    def __lt__(self, other):
        self._same(other)
        return self._raw < other._raw

    def __le__(self, other):
        self._same(other)
        return self._raw <= other._raw

    def __gt__(self, other):
        self._same(other)
        return self._raw > other._raw

    def __ge__(self, other):
        self._same(other)
        return self._raw >= other._raw

    def __hash__(self) -> int:
        return hash((self._raw, self._currency.code))

    def __add__(self, other):
        if isinstance(other, Money):
            if other._currency != self._currency:
                raise ValueError("currency != other.currency")
            return Money.from_raw(self._raw + other._raw, self._currency)
        return self._op(other, lambda a, b: a + b)

    def __sub__(self, other):
        if isinstance(other, Money):
            if other._currency != self._currency:
                raise ValueError("currency != other.currency")
            return Money.from_raw(self._raw - other._raw, self._currency)
        return self._op(other, lambda a, b: a - b)

    def __radd__(self, other):
        if isinstance(other, int) and other == 0:   # sum() of Money starting at 0 is not Money's own use
            return self._op(other, lambda a, b: a + b, True)
        return self._op(other, lambda a, b: a + b, True)

    def __neg__(self):
        return Money.from_raw(-self._raw, self._currency)

    def __pos__(self):
        return self

    def __abs__(self):
        return Money.from_raw(abs(self._raw), self._currency)

    def __reduce__(self):
        return Money.from_raw, (self._raw, self._currency)


class AccountBalance:
    """total, locked and free money of one currency"""

    def __init__(self, total: Money, locked: Money, free: Money):
        if total.raw - locked.raw != free.raw:
            raise ValueError(f"`total` - `locked` != `free`, {total} - {locked} != {free}")
        self.total = total
        self.locked = locked
        self.free = free
        self.currency = total.currency

    def copy(self):
        return AccountBalance(self.total, self.locked, self.free)

    def __eq__(self, other) -> bool:
        return (isinstance(other, AccountBalance) and other.total == self.total and other.locked == self.locked
                and other.free == self.free)

    def __repr__(self) -> str:
        return (f"AccountBalance(total={self.total.to_formatted_str()}, locked={self.locked.to_formatted_str()}, "
                f"free={self.free.to_formatted_str()})")


class MarginBalance:
    """the initial and maintenance margin of an instrument (or of the account)"""

    def __init__(self, initial: Money, maintenance: Money, instrument_id=None):
        self.initial = initial
        self.maintenance = maintenance
        self.currency = initial.currency
        self.instrument_id = instrument_id

    def copy(self):
        return MarginBalance(self.initial, self.maintenance, self.instrument_id)

    def __repr__(self) -> str:
        return (f"MarginBalance(initial={self.initial.to_formatted_str()}, "
                f"maintenance={self.maintenance.to_formatted_str()}, instrument_id={self.instrument_id})")

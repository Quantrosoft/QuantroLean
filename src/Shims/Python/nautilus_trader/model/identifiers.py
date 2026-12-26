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
"""nautilus_trader.model.identifiers: string identifiers. Each one holds `value`, prints as the value and repr's as
Cls('value'); == with an object of another type raises TypeError as in the original; TraderId, StrategyId and
AccountId need a hyphen"""


class Identifier:
    __slots__ = ("_value",)

    def __init__(self, value: str):
        if not isinstance(value, str):
            raise TypeError(f"Argument 'value' has incorrect type (expected str, got {type(value).__name__})")
        if not value or value.isspace():
            raise ValueError(f"invalid string for 'value', was '{value}'")
        self._value = value

    @classmethod
    def from_str(cls, value: str):      # [SECOND-EDITION]
        return cls(value)

    @property
    def value(self) -> str:
        return self._value

    def __str__(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return f"{type(self).__name__}('{self._value}')"

    def _check(self, other):
        if not isinstance(other, type(self)):
            raise TypeError(f"Argument 'other' has incorrect type (expected {type(self).__module__}."
                            f"{type(self).__name__}, got {type(other).__name__})")

    def __eq__(self, other) -> bool:
        if other is None:
            return False
        self._check(other)
        return self._value == other._value

    def __ne__(self, other) -> bool:
        return not self.__eq__(other)

    def __lt__(self, other) -> bool:
        self._check(other)
        return self._value < other._value

    def __le__(self, other) -> bool:
        self._check(other)
        return self._value <= other._value

    def __gt__(self, other) -> bool:
        self._check(other)
        return self._value > other._value

    def __ge__(self, other) -> bool:
        self._check(other)
        return self._value >= other._value

    def __hash__(self) -> int:
        return hash((type(self).__name__, self._value))

    def __reduce__(self):
        return type(self), (self._value,)


class Symbol(Identifier):
    __slots__ = ()

    def is_composite(self) -> bool:
        return "." in self._value

    def root(self) -> str:
        return self._value.split(".", 1)[0]

    def topic(self) -> str:
        return self.root() + "*" if self.is_composite() else self._value


class Venue(Identifier):
    __slots__ = ()

    @staticmethod
    def from_code(code: str):
        return Venue(code)

    def is_synthetic(self) -> bool:
        return self._value == "SYNTH"


class InstrumentId(Identifier):
    """symbol.venue; the venue is the text after the last '.'"""
    __slots__ = ("_symbol", "_venue")

    def __init__(self, symbol: Symbol, venue: Venue):
        if not isinstance(symbol, Symbol):
            raise TypeError(f"Argument 'symbol' has incorrect type (expected {__name__}.Symbol, "
                            f"got {type(symbol).__name__})")
        if not isinstance(venue, Venue):
            raise TypeError(f"Argument 'venue' has incorrect type (expected {__name__}.Venue, "
                            f"got {type(venue).__name__})")
        super().__init__(f"{symbol.value}.{venue.value}")
        self._symbol = symbol
        self._venue = venue

    @property
    def symbol(self) -> Symbol:
        return self._symbol

    @property
    def venue(self) -> Venue:
        return self._venue

    @staticmethod
    def from_str(value: str):
        if not isinstance(value, str):
            raise TypeError(f"Argument 'value' has incorrect type (expected str, got {type(value).__name__})")
        if "." not in value:
            raise ValueError(f"invalid `InstrumentId` value '{value}': missing '.' separator between symbol "
                             f"and venue components")
        symbol, venue = value.rsplit(".", 1)
        if not symbol or not venue:
            raise ValueError(f"invalid `InstrumentId` value '{value}'")
        return InstrumentId(Symbol(symbol), Venue(venue))

    def is_synthetic(self) -> bool:
        return self._venue.is_synthetic()

    def __reduce__(self):
        return InstrumentId, (self._symbol, self._venue)


def _need_hyphen(cls_name: str, value: str):
    if "-" not in value:
        raise ValueError(f"value was malformed: did not contain a hyphen '-'")


class ComponentId(Identifier):
    __slots__ = ()


class ClientId(Identifier):
    __slots__ = ()


class TraderId(Identifier):
    __slots__ = ()

    def __init__(self, value: str):
        super().__init__(value)
        if "-" not in value:
            raise ValueError(f"Condition failed: invalid string for 'value' did not contain '-', was '{value}'")

    def get_tag(self) -> str:
        return self._value.rsplit("-", 1)[1]


class StrategyId(Identifier):
    __slots__ = ()

    def __init__(self, value: str):
        super().__init__(value)
        if value != "EXTERNAL":
            _need_hyphen("StrategyId", value)

    def get_tag(self) -> str:
        return self._value.rsplit("-", 1)[1]

    def is_external(self) -> bool:
        return self._value == "EXTERNAL"


class ActorId(Identifier):
    __slots__ = ()


class ExecAlgorithmId(Identifier):
    __slots__ = ()


class AccountId(Identifier):
    __slots__ = ()

    def __init__(self, value: str):
        super().__init__(value)
        _need_hyphen("AccountId", value)

    def get_issuer(self) -> str:
        return self._value.split("-", 1)[0]

    def get_id(self) -> str:
        return self._value.split("-", 1)[1]


class ClientOrderId(Identifier):
    __slots__ = ()


class VenueOrderId(Identifier):
    __slots__ = ()


class OrderListId(Identifier):
    __slots__ = ()


class PositionId(Identifier):
    __slots__ = ()

    def is_virtual(self) -> bool:
        return self._value.startswith("P-")


class TradeId(Identifier):
    __slots__ = ()


EXTERNAL_STRATEGY_ID = "EXTERNAL"


def new_generic_spread_id(instrument_ratios) -> InstrumentId:
    """[SPREAD-ID] measured on the original (19.12.2026): the legs sorted by symbol, each "(ratio)symbol", a negative
    ratio "((n))symbol", joined by "___", at the legs' venue; fewer than 2 legs, a zero ratio or a leg at another venue
    than the first raise ValueError"""
    legs = list(instrument_ratios)
    if len(legs) < 2:
        raise ValueError("instrument_ratios list needs to have at least 2 legs")
    venue = legs[0][0].venue
    for iid, ratio in legs:
        if ratio == 0:
            raise ValueError("ratio cannot be zero")
        if iid.venue != venue:
            raise ValueError(f"All venues must match. Expected {venue}, was {iid.venue}")
    parts = sorted(legs, key=lambda leg: leg[0].symbol.value)
    text = "___".join((f"({r})" if r > 0 else f"(({-r}))") + iid.symbol.value for iid, r in parts)
    return InstrumentId(Symbol(text), venue)

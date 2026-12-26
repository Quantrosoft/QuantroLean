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
"""nautilus_trader.core.nautilus_pyo3: the enums of the original's Rust bindings [PYO3-ENUMS], measured on
nautilus_trader 1.231 (corpus files import TimeInForce and others from here):
- each enum is its own class (not an int): repr "TimeInForce.GTC", str "GTC", .name, .value, int() the value;
- == and hash match the model enum of the same value (and the plain int), so the model's functions take them and
  model.enums.TimeInForce(x) gives the model member; == a str is False; < is not supported;
- from_str is case-insensitive ("Matching variant not found" otherwise), variants() iterates in declaration order;
- NANOSECONDS_IN_SECOND = 1000000000.
The other names of the original module (clients, loggers, Rust data types) are not here: in a corpus run they become
the runner's placeholders, as when the whole module was missing; elsewhere they raise AttributeError."""
import sys as _sys

from nautilus_trader.common import enums as _common_enums
from nautilus_trader.model import enums as _model_enums

NANOSECONDS_IN_SECOND = 1_000_000_000

_MODEL = ("AccountType", "AggregationSource", "AggressorSide", "AssetClass", "BarAggregation", "BookAction",
          "BookType", "ContingencyType", "ContinuousFutureAdjustmentType", "CurrencyType", "InstrumentClass",
          "InstrumentCloseType", "LiquiditySide", "MarketStatus", "MarketStatusAction", "OmsType", "OptionKind",
          "OrderSide", "OrderStatus", "OrderType", "OtoTriggerMode", "PositionAdjustmentType", "PositionSide",
          "PriceType", "RecordFlag", "TimeInForce", "TradingState", "TrailingOffsetType", "TriggerType")
_COMMON = ("LogColor", "LogLevel")


class _Pyo3Enum:
    """one member of a binding enum"""
    __slots__ = ("name", "value")

    def __new__(cls, name, value=None):      # BookType("L1_MBP"): the member of that name
        if value is None:
            if not isinstance(name, str):
                raise TypeError(f"'{type(name).__name__}' object is not an instance of 'str'")
            return cls.from_str(name)
        return object.__new__(cls)

    def __init__(self, name: str, value: int | None = None):
        if value is None:
            return
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "value", value)

    def __setattr__(self, key, value):
        raise AttributeError(f"attribute '{key}' of '{type(self).__name__}' objects is not writable")

    def __int__(self) -> int:
        return self.value

    __index__ = __int__

    def __eq__(self, other):
        if isinstance(other, str):
            return False
        try:
            return self.value == int(other)
        except (TypeError, ValueError):
            return NotImplemented

    def __ne__(self, other):
        eq = self.__eq__(other)
        return eq if eq is NotImplemented else not eq

    def __hash__(self) -> int:
        return hash(self.value)

    def __repr__(self) -> str:
        return f"{type(self).__name__}.{self.name}"

    def __str__(self) -> str:
        return self.name

    @classmethod
    def from_str(cls, value: str):
        member = cls._by_name.get(str(value).upper())
        if member is None:
            raise ValueError("Matching variant not found")
        return member

    @classmethod
    def variants(cls):
        return iter(cls._members)


def _make(name: str, source):
    cls = type(name, (_Pyo3Enum,), {"__slots__": (), "__module__": "nautilus_trader.core.nautilus_pyo3.model.enums"})
    members = []
    for m in source:
        member = cls(m.name, int(m.value))
        type.__setattr__(cls, m.name, member)
        members.append(member)
    cls._members = tuple(members)
    cls._by_name = {m.name.upper(): m for m in members}
    return cls


for _name in _MODEL:
    _src = getattr(_model_enums, _name, None)
    if _src is not None and all(isinstance(m.value, int) for m in _src):   # text-valued enums stay out
        globals()[_name] = _make(_name, _src)
for _name in _COMMON:
    globals()[_name] = _make(_name, getattr(_common_enums, _name))


class _Variant:
    __slots__ = ("name", "value")

    def __init__(self, name: str, value: int):
        self.name, self.value = name, value


# [GREEKS-CONVENTION] an enum only the Rust bindings have (no model enum to mirror), measured (spec86): the
# convention of OptionGreeks, BLACK_SCHOLES = 1 (its default), PRICE_ADJUSTED = 2
GreeksConvention = _make("GreeksConvention", (_Variant("BLACK_SCHOLES", 1), _Variant("PRICE_ADJUSTED", 2)))


def __getattr__(name: str):
    """[PYO3-PARTIAL] a name of the original module this one does not have: the corpus runner's placeholder while it
    runs, else AttributeError"""
    runner = _sys.modules.get("quantrolean_shims.runner_common")
    if runner is not None and not name.startswith("__"):
        return runner.placeholder(f"{__name__}.{name}")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

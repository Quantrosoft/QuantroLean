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
"""nautilus_trader.model.enums: the enumerations of nautilus_trader 1.231 with their member names and values as the
package exposes them (int members compare equal to their value, str() gives the value; flags like the original's,
[ENUM-FLAG] in core/_flags.py), and the <enum>_to_str / <enum>_from_str helpers"""
import enum
import sys

from ..core._flags import NautFlag, all_members


class AccountType(NautFlag):
    CASH = 1
    MARGIN = 2
    BETTING = 3
    WALLET = 4


class AggregationSource(NautFlag):
    EXTERNAL = 1
    INTERNAL = 2


class AggressorSide(NautFlag):
    NO_AGGRESSOR = 0
    BUYER = 1
    SELLER = 2


class AssetClass(NautFlag):
    FX = 1
    EQUITY = 2
    COMMODITY = 3
    DEBT = 4
    INDEX = 5
    CRYPTOCURRENCY = 6
    ALTERNATIVE = 7


class BarAggregation(NautFlag):
    TICK = 1
    TICK_IMBALANCE = 2
    TICK_RUNS = 3
    VOLUME = 4
    VOLUME_IMBALANCE = 5
    VOLUME_RUNS = 6
    VALUE = 7
    VALUE_IMBALANCE = 8
    VALUE_RUNS = 9
    MILLISECOND = 10
    SECOND = 11
    MINUTE = 12
    HOUR = 13
    DAY = 14
    WEEK = 15
    MONTH = 16
    YEAR = 17
    RENKO = 18


class BookAction(NautFlag):
    ADD = 1
    UPDATE = 2
    DELETE = 3
    CLEAR = 4


class BookType(NautFlag):
    L1_MBP = 1
    L2_MBP = 2
    L3_MBO = 3


class ContingencyType(NautFlag):
    NO_CONTINGENCY = 0
    OCO = 1
    OTO = 2
    OUO = 3


class ContinuousFutureAdjustmentType(enum.Enum):
    BACKWARD_SPREAD = "backward_spread"
    FORWARD_SPREAD = "forward_spread"
    BACKWARD_RATIO = "backward_ratio"
    FORWARD_RATIO = "forward_ratio"


class CurrencyType(NautFlag):
    CRYPTO = 1
    FIAT = 2
    COMMODITY_BACKED = 3


class InstrumentClass(NautFlag):
    SPOT = 1
    SWAP = 2
    FUTURE = 3
    FUTURES_SPREAD = 4
    FORWARD = 5
    CFD = 6
    BOND = 7
    OPTION = 8
    OPTION_SPREAD = 9
    WARRANT = 10
    SPORTS_BETTING = 11
    BINARY_OPTION = 12


class InstrumentCloseType(NautFlag):
    END_OF_SESSION = 1
    CONTRACT_EXPIRED = 2


class LiquiditySide(NautFlag):
    NO_LIQUIDITY_SIDE = 0
    MAKER = 1
    TAKER = 2


class MarketStatus(NautFlag):
    OPEN = 1
    CLOSED = 2
    PAUSED = 3
    SUSPENDED = 5
    NOT_AVAILABLE = 6


class MarketStatusAction(NautFlag):
    NONE = 0
    PRE_OPEN = 1
    PRE_CROSS = 2
    QUOTING = 3
    CROSS = 4
    ROTATION = 5
    NEW_PRICE_INDICATION = 6
    TRADING = 7
    HALT = 8
    PAUSE = 9
    SUSPEND = 10
    PRE_CLOSE = 11
    CLOSE = 12
    POST_CLOSE = 13
    SHORT_SELL_RESTRICTION_CHANGE = 14
    NOT_AVAILABLE_FOR_TRADING = 15


class OmsType(NautFlag):
    UNSPECIFIED = 0
    NETTING = 1
    HEDGING = 2


class OptionKind(NautFlag):
    CALL = 1
    PUT = 2


class OrderSide(NautFlag):
    NO_ORDER_SIDE = 0
    BUY = 1
    SELL = 2


class OrderStatus(NautFlag):
    INITIALIZED = 1
    DENIED = 2
    EMULATED = 3
    RELEASED = 4
    SUBMITTED = 5
    ACCEPTED = 6
    REJECTED = 7
    CANCELED = 8
    EXPIRED = 9
    TRIGGERED = 10
    PENDING_UPDATE = 11
    PENDING_CANCEL = 12
    PARTIALLY_FILLED = 13
    FILLED = 14
    VOIDED = 15


class OrderType(NautFlag):
    MARKET = 1
    LIMIT = 2
    STOP_MARKET = 3
    STOP_LIMIT = 4
    MARKET_TO_LIMIT = 5
    MARKET_IF_TOUCHED = 6
    LIMIT_IF_TOUCHED = 7
    TRAILING_STOP_MARKET = 8
    TRAILING_STOP_LIMIT = 9


class OtoTriggerMode(NautFlag):
    PARTIAL = 0
    FULL = 1


class PositionAdjustmentType(NautFlag):
    COMMISSION = 1
    FUNDING = 2


class PositionSide(NautFlag):
    NO_POSITION_SIDE = 0
    FLAT = 1
    LONG = 2
    SHORT = 3


class PriceType(NautFlag):
    BID = 1
    ASK = 2
    MID = 3
    LAST = 4
    MARK = 5


class RecordFlag(NautFlag):
    F_LAST = 128
    F_TOB = 64
    F_SNAPSHOT = 32
    F_MBP = 16
    RESERVED_2 = 8
    RESERVED_1 = 4


class TimeInForce(NautFlag):
    GTC = 1
    IOC = 2
    FOK = 3
    GTD = 4
    DAY = 5
    AT_THE_OPEN = 6
    AT_THE_CLOSE = 7


class TradingState(NautFlag):
    ACTIVE = 1
    HALTED = 2
    REDUCING = 3


class TrailingOffsetType(NautFlag):
    NO_TRAILING_OFFSET = 0
    PRICE = 1
    BASIS_POINTS = 2
    TICKS = 3
    PRICE_TIER = 4


class TriggerType(NautFlag):
    NO_TRIGGER = 0
    DEFAULT = 1
    LAST_PRICE = 2
    MARK_PRICE = 3
    INDEX_PRICE = 4
    BID_ASK = 5
    DOUBLE_LAST = 6
    DOUBLE_BID_ASK = 7
    LAST_OR_BID_ASK = 8
    MID_POINT = 9


_ENUMS = [AccountType, AggregationSource, AggressorSide, AssetClass, BarAggregation, BookAction, BookType,
          ContingencyType, CurrencyType, InstrumentClass, InstrumentCloseType, LiquiditySide, MarketStatus,
          MarketStatusAction, OmsType, OptionKind, OrderSide, OrderStatus, OrderType, OtoTriggerMode,
          PositionAdjustmentType, PositionSide, PriceType, RecordFlag, TimeInForce, TradingState, TrailingOffsetType,
          TriggerType]


def _snake(name: str) -> str:
    out = []
    for i, c in enumerate(name):
        if c.isupper() and i and (not name[i - 1].isupper() or (i + 1 < len(name) and name[i + 1].islower())):
            out.append("_")
        out.append(c.lower())
    return "".join(out)


def _helpers(cls):
    def to_str(value, _cls=cls) -> str:
        return _cls(value).name

    def from_str(value: str, _cls=cls):
        try:
            return _cls[value.upper()]
        except KeyError:
            raise ValueError(f"invalid `{_cls.__name__}` string, was '{value}'") from None

    return to_str, from_str


_module = sys.modules[__name__]
for _cls in _ENUMS:
    _to, _from = _helpers(_cls)
    setattr(_module, f"{_snake(_cls.__name__)}_to_str", _to)
    setattr(_module, f"{_snake(_cls.__name__)}_from_str", _from)
del _module, _cls, _to, _from


all_members(globals())   # [ENUM-FLAG]
del NautFlag, all_members   # not names of the original module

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
"""Trade fees: a percentage (of the traded value) and flat amounts per token. AddedToCostTradeFee is paid on top
of the order's cost, DeductedFromReturnsTradeFee is taken from what the order returns. TradeFeeSchema is what an
exchange charges (maker and taker percent, flat fees, whether a buy's fee comes out of the bought asset)."""
import typing
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Type

from hummingbot.connector.utils import combine_to_hb_trading_pair, split_hb_trading_pair
from hummingbot.core.data_type.common import PositionAction, PriceType, TradeType

if typing.TYPE_CHECKING:
    from hummingbot.connector.exchange_base import ExchangeBase
    from hummingbot.core.data_type.order_candidate import OrderCandidate
    from hummingbot.core.rate_oracle.rate_oracle import RateOracle

S_DECIMAL_0 = Decimal(0)

# tokens hummingbot treats as the same asset when it converts a fee
_INTERCHANGEABLE = [
    {"WETH", "ETH"}, {"WBNB", "BNB"}, {"WPOL", "POL"}, {"WAVAX", "AVAX"}, {"WONE", "ONE"}, {"USDC", "USDC.E"},
    {"WBTC", "BTC"}, {"USOL", "SOL"}, {"UETH", "ETH"}, {"UBTC", "BTC"},
]


@dataclass
class TokenAmount:
    token: str
    amount: Decimal

    def __iter__(self):
        return iter((self.token, self.amount))

    def to_json(self) -> Dict[str, Any]:
        return {"token": self.token, "amount": str(self.amount)}

    @classmethod
    def from_json(cls, data: Dict[str, Any]):
        return TokenAmount(token=data["token"], amount=Decimal(data["amount"]))


@dataclass
class TradeFeeSchema:
    percent_fee_token: Optional[str] = None
    maker_percent_fee_decimal: Decimal = S_DECIMAL_0
    taker_percent_fee_decimal: Decimal = S_DECIMAL_0
    buy_percent_fee_deducted_from_returns: bool = False
    maker_fixed_fees: List[TokenAmount] = field(default_factory=list)
    taker_fixed_fees: List[TokenAmount] = field(default_factory=list)

    def __post_init__(self):
        self.validate_schema()

    def validate_schema(self):
        if self.percent_fee_token is not None:
            assert not self.buy_percent_fee_deducted_from_returns
        self.maker_percent_fee_decimal = Decimal(self.maker_percent_fee_decimal)
        self.taker_percent_fee_decimal = Decimal(self.taker_percent_fee_decimal)
        self.taker_fixed_fees[:] = [TokenAmount(f.token, Decimal(f.amount)) for f in self.taker_fixed_fees]
        self.maker_fixed_fees[:] = [TokenAmount(f.token, Decimal(f.amount)) for f in self.maker_fixed_fees]


@dataclass
class TradeFeeBase(ABC):
    percent: Decimal = S_DECIMAL_0
    percent_token: Optional[str] = None
    flat_fees: List[TokenAmount] = field(default_factory=list)

    @classmethod
    @abstractmethod
    def type_descriptor_for_json(cls) -> str:
        ...

    @classmethod
    def fee_class_for_type(cls, type_descriptor: str):
        return {c.type_descriptor_for_json(): c for c in (AddedToCostTradeFee, DeductedFromReturnsTradeFee)}[
            type_descriptor]

    @classmethod
    def new_spot_fee(cls, fee_schema: TradeFeeSchema, trade_type: TradeType, percent: Decimal = S_DECIMAL_0,
                     percent_token: Optional[str] = None,
                     flat_fees: Optional[List[TokenAmount]] = None) -> "TradeFeeBase":
        """a buy pays its fee on top, unless the schema takes it from the bought asset (and names no fee token);
        a sell's fee comes out of the returns"""
        added = trade_type == TradeType.BUY and (not fee_schema.buy_percent_fee_deducted_from_returns
                                                 or fee_schema.percent_fee_token is not None)
        fee_cls: Type[TradeFeeBase] = AddedToCostTradeFee if added else DeductedFromReturnsTradeFee
        return fee_cls(percent=percent, percent_token=percent_token, flat_fees=flat_fees or [])

    @classmethod
    def new_perpetual_fee(cls, fee_schema: TradeFeeSchema, position_action: PositionAction,
                          percent: Decimal = S_DECIMAL_0, percent_token: Optional[str] = None,
                          flat_fees: Optional[List[TokenAmount]] = None) -> "TradeFeeBase":
        """opening a position pays on top, closing takes it from the returns"""
        added = position_action == PositionAction.OPEN or fee_schema.percent_fee_token is not None
        fee_cls: Type[TradeFeeBase] = AddedToCostTradeFee if added else DeductedFromReturnsTradeFee
        return fee_cls(percent=percent, percent_token=percent_token, flat_fees=flat_fees or [])

    @classmethod
    def from_json(cls, data: Dict[str, Any]):
        fee_class = cls.fee_class_for_type(data["fee_type"])
        return fee_class(percent=Decimal(data["percent"]), percent_token=data["percent_token"],
                         flat_fees=[TokenAmount.from_json(f) for f in data["flat_fees"]])

    def to_json(self) -> Dict[str, any]:
        return {"fee_type": self.type_descriptor_for_json(), "percent": str(self.percent),
                "percent_token": self.percent_token, "flat_fees": [f.to_json() for f in self.flat_fees]}

    @property
    def fee_asset(self):
        first_flat = self.flat_fees[0].token if len(self.flat_fees) > 0 else None
        return self.percent_token or first_flat

    @abstractmethod
    def get_fee_impact_on_order_cost(self, order_candidate: "OrderCandidate",
                                     exchange: "ExchangeBase") -> Optional[TokenAmount]:
        ...

    @abstractmethod
    def get_fee_impact_on_order_returns(self, order_candidate: "OrderCandidate",
                                        exchange: "ExchangeBase") -> Optional[Decimal]:
        ...

    @staticmethod
    def _get_exchange_rate(trading_pair: str, exchange: Optional["ExchangeBase"] = None,
                           rate_source: Optional["RateOracle"] = None) -> Decimal:
        """the exchange's mid price when it has a book for the pair, else the rate oracle's rate"""
        from hummingbot.core.rate_oracle.rate_oracle import RateOracle
        books = getattr(exchange, "order_books", None) if exchange is not None else None
        if books is not None and trading_pair in books:
            return exchange.get_price_by_type(trading_pair, PriceType.MidPrice)
        source = rate_source or RateOracle.get_instance()
        rate = source.get_pair_rate(trading_pair)
        if rate is None:
            raise ValueError(f"Could not find the exchange rate for {trading_pair} using the rate source "
                             f"{source} (please verify it has been correctly configured)")
        return rate

    def fee_amount_in_token(self, trading_pair: str, price: Decimal, order_amount: Decimal, token: str,
                            exchange: Optional["ExchangeBase"] = None,
                            rate_source: Optional["RateOracle"] = None) -> Decimal:
        base, quote = split_hb_trading_pair(trading_pair)
        total = S_DECIMAL_0
        if self.percent != S_DECIMAL_0:
            from_percent = (price * order_amount) * self.percent
            if self._are_tokens_interchangeable(quote, token):
                total += from_percent
            else:
                rate = self._get_exchange_rate(trading_pair, exchange, rate_source)
                if rate == S_DECIMAL_0:
                    rate = price if price > S_DECIMAL_0 else Decimal("1")
                total += from_percent / rate
        for flat in self.flat_fees:
            if self._are_tokens_interchangeable(flat.token, token):
                total += flat.amount
            elif self._are_tokens_interchangeable(flat.token, base) and self._are_tokens_interchangeable(quote, token):
                total += flat.amount * price
            else:
                pair = combine_to_hb_trading_pair(base=flat.token, quote=token)
                total += flat.amount * self._get_exchange_rate(pair, exchange, rate_source)
        return total

    def _are_tokens_interchangeable(self, first_token: str, second_token: str):
        if first_token == second_token:
            return True
        pair = {first_token, second_token}
        return any(pair <= group for group in _INTERCHANGEABLE)


class AddedToCostTradeFee(TradeFeeBase):
    @classmethod
    def type_descriptor_for_json(cls) -> str:
        return "AddedToCost"

    def get_fee_impact_on_order_cost(self, order_candidate: "OrderCandidate",
                                     exchange: "ExchangeBase") -> Optional[TokenAmount]:
        """the percent fee in its token: of the collateral when the fee is paid in the collateral token, else of
        the order size converted at the exchange's buy price"""
        if self.percent == S_DECIMAL_0:
            return None
        collateral = order_candidate.order_collateral
        fee_token = self.percent_token or collateral.token
        if collateral is None or fee_token != collateral.token:
            token, size = order_candidate.get_size_token_and_order_size()
            if fee_token == token:
                rate = Decimal("1")
            else:
                rate = exchange.get_price(combine_to_hb_trading_pair(token, fee_token), is_buy=True)
            amount = size * rate * self.percent
        else:
            amount = collateral.amount * self.percent
        return TokenAmount(fee_token, amount)

    def get_fee_impact_on_order_returns(self, order_candidate: "OrderCandidate",
                                        exchange: "ExchangeBase") -> Optional[Decimal]:
        return None


class DeductedFromReturnsTradeFee(TradeFeeBase):
    @classmethod
    def type_descriptor_for_json(cls) -> str:
        return "DeductedFromReturns"

    def get_fee_impact_on_order_cost(self, order_candidate: "OrderCandidate",
                                     exchange: "ExchangeBase") -> Optional[TokenAmount]:
        return None

    def get_fee_impact_on_order_returns(self, order_candidate: "OrderCandidate",
                                        exchange: "ExchangeBase") -> Optional[Decimal]:
        return order_candidate.potential_returns.amount * self.percent


@dataclass(frozen=True)
class MakerTakerExchangeFeeRates:
    maker: Decimal
    taker: Decimal
    maker_flat_fees: List[TokenAmount]
    taker_flat_fees: List[TokenAmount]

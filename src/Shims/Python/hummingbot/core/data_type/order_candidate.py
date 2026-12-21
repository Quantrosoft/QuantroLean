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
"""OrderCandidate: an order a strategy proposes, with what it would lock (collateral, percent fee, flat fees) and
what it would return; the budget checker fills these in and scales the order down to the balances.

Spot: a buy locks quote (amount x price) and returns base; a sell locks base and returns quote (amount x price).
A fee added to cost is locked in its token; a fee deducted from returns lowers the returns. Scaling multiplies the
amount and every filled-in value by the same factor; an order scaled to zero loses them all.
PerpetualOrderCandidate: opening locks amount x price / leverage in the exchange's collateral token and returns
nothing; closing locks nothing and returns that collateral.

Kept as hummingbot has it: before populate_collateral_entries, fixed_fee_collaterals is the list type itself, so
collateral_dict fails on an unpopulated candidate."""
import typing
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional

from hummingbot.connector.utils import combine_to_hb_trading_pair, split_hb_trading_pair
from hummingbot.core.data_type.common import OrderType, PositionAction, TradeType
from hummingbot.core.data_type.trade_fee import TokenAmount, TradeFeeBase
from hummingbot.core.utils.estimate_fee import build_perpetual_trade_fee, build_trade_fee

if typing.TYPE_CHECKING:
    from hummingbot.connector.exchange_base import ExchangeBase

_ZERO = Decimal("0")
_ONE = Decimal("1")


@dataclass
class OrderCandidate:
    trading_pair: str
    is_maker: bool
    order_type: OrderType
    order_side: TradeType
    amount: Decimal
    price: Decimal
    order_collateral: Optional[TokenAmount] = field(default=None, init=False)
    percent_fee_collateral: Optional[TokenAmount] = field(default=None, init=False)
    percent_fee_value: Optional[TokenAmount] = field(default=None, init=False)
    fixed_fee_collaterals: List[TokenAmount] = field(default=list, init=False)
    potential_returns: Optional[TokenAmount] = field(default=None, init=False)
    resized: bool = field(default=False, init=False)
    from_total_balances: bool = False

    @property
    def collateral_dict(self) -> Dict:
        """token -> everything the order locks in it"""
        locked = defaultdict(lambda: Decimal("0"))
        if self.order_collateral is not None:
            locked[self.order_collateral.token] += self.order_collateral.amount
        if self.percent_fee_collateral is not None:
            locked[self.percent_fee_collateral.token] += self.percent_fee_collateral.amount
        for entry in self.fixed_fee_collaterals:
            locked[entry.token] += entry.amount
        return locked

    @property
    def is_zero_order(self) -> bool:
        return self.amount == _ZERO

    def get_size_token_and_order_size(self) -> TokenAmount:
        """a buy's size in quote (amount x price), a sell's in base"""
        base, quote = split_hb_trading_pair(self.trading_pair)
        if self.order_side == TradeType.BUY:
            return TokenAmount(quote, self.amount * self.price)
        return TokenAmount(base, self.amount)

    def set_to_zero(self):
        self._scale_order(scaler=Decimal("0"))

    def populate_collateral_entries(self, exchange: "ExchangeBase"):
        self._populate_order_collateral_entry(exchange)
        fee = self._get_fee(exchange)
        self._populate_percent_fee_collateral_entry(exchange, fee)
        self._populate_fixed_fee_collateral_entries(fee)
        self._populate_potential_returns_entry(exchange)
        self._populate_percent_fee_value(exchange, fee)
        self._apply_fee_impact_on_potential_returns(exchange, fee)

    def adjust_from_balances(self, available_balances: Dict[str, Decimal]):
        """scale down for the order collateral, then the percent fee, then the flat fees"""
        for step in (self._adjust_for_order_collateral, self._adjust_for_percent_fee_collateral,
                     self._adjust_for_fixed_fee_collaterals):
            if not self.is_zero_order:
                step(available_balances)

    # --- filling in
    def _populate_order_collateral_entry(self, exchange: "ExchangeBase"):
        token = self._get_order_collateral_token(exchange)
        if token is not None:
            self.order_collateral = TokenAmount(token, self._get_order_collateral_amount(exchange, token))

    def _get_order_collateral_token(self, exchange: "ExchangeBase") -> Optional[str]:
        base, quote = split_hb_trading_pair(self.trading_pair)
        return quote if self.order_side == TradeType.BUY else base

    def _get_order_collateral_amount(self, exchange: "ExchangeBase", order_collateral_token: str) -> Decimal:
        _, size = self.get_size_token_and_order_size()
        return size * self._get_size_collateral_price(exchange, order_collateral_token)

    def _populate_percent_fee_collateral_entry(self, exchange: "ExchangeBase", fee: TradeFeeBase):
        impact = fee.get_fee_impact_on_order_cost(self, exchange)
        if impact is not None:
            token, amount = impact
            self.percent_fee_collateral = TokenAmount(token, amount)

    def _populate_fixed_fee_collateral_entries(self, fee: TradeFeeBase):
        self.fixed_fee_collaterals = [TokenAmount(token, amount) for token, amount in fee.flat_fees]

    def _populate_potential_returns_entry(self, exchange: "ExchangeBase"):
        token = self._get_returns_token(exchange)
        if token is not None:
            self.potential_returns = TokenAmount(token, self._get_returns_amount(exchange))

    def _populate_percent_fee_value(self, exchange: "ExchangeBase", fee: TradeFeeBase):
        cost_impact = fee.get_fee_impact_on_order_cost(self, exchange)
        if cost_impact is not None:
            self.percent_fee_value = cost_impact
            return
        returns_impact = fee.get_fee_impact_on_order_returns(self, exchange)
        if returns_impact is not None:
            self.percent_fee_value = TokenAmount(self.potential_returns.token, returns_impact)

    def _apply_fee_impact_on_potential_returns(self, exchange: "ExchangeBase", fee: TradeFeeBase):
        if self.potential_returns is not None:
            impact = fee.get_fee_impact_on_order_returns(self, exchange)
            if impact is not None:
                self.potential_returns.amount -= impact

    def _get_returns_token(self, exchange: "ExchangeBase") -> Optional[str]:
        base, quote = split_hb_trading_pair(self.trading_pair)
        return base if self.order_side == TradeType.BUY else quote

    def _get_returns_amount(self, exchange: "ExchangeBase") -> Decimal:
        return self.amount if self.order_side == TradeType.BUY else self.amount * self.price

    def _get_size_collateral_price(self, exchange: "ExchangeBase", order_collateral_token: str) -> Decimal:
        size_token, _ = self.get_size_token_and_order_size()
        base, quote = split_hb_trading_pair(self.trading_pair)
        if order_collateral_token == size_token:
            return Decimal("1")
        if order_collateral_token == base:
            return Decimal("1") / self.price
        if order_collateral_token == quote:
            return self.price
        return exchange.get_price(combine_to_hb_trading_pair(size_token, order_collateral_token), is_buy=True)

    # --- scaling to the balances
    def _adjust_for_order_collateral(self, available_balances: Dict[str, Decimal]):
        if self.order_collateral is None:
            return
        token, amount = self.order_collateral
        if not amount.is_nan() and available_balances[token] < amount:
            self._scale_order(available_balances[token] / amount)

    def _adjust_for_percent_fee_collateral(self, available_balances: Dict[str, Decimal]):
        if self.percent_fee_collateral is None:
            return
        token, amount = self.percent_fee_collateral
        if token == self.order_collateral.token:
            amount += self.order_collateral.amount
        if available_balances[token] < amount:
            self._scale_order(available_balances[token] / amount)

    def _adjust_for_fixed_fee_collaterals(self, available_balances: Dict[str, Decimal]):
        oc_token = self.order_collateral.token if self.order_collateral is not None else None
        pfc_token = self.percent_fee_collateral.token if self.percent_fee_collateral is not None else None
        oc_amount, pfc_amount = self._get_order_and_pf_collateral_amounts_for_ff_adjustment()
        for entry in self.fixed_fee_collaterals:
            ffc_token, ffc_amount = entry
            available = available_balances[ffc_token]
            if available < ffc_amount:
                self._scale_order(scaler=Decimal("0"))
                break
            if oc_token is not None and ffc_token == oc_token and available < ffc_amount + oc_amount:
                self._scale_order((available - ffc_amount) / oc_amount)
                oc_amount, pfc_amount = self._get_order_and_pf_collateral_amounts_for_ff_adjustment()
            if pfc_token is not None and ffc_token == pfc_token and available < ffc_amount + pfc_amount:
                self._scale_order((available - ffc_amount) / pfc_amount)
                oc_amount, pfc_amount = self._get_order_and_pf_collateral_amounts_for_ff_adjustment()
            if self.is_zero_order:
                break

    def _get_order_and_pf_collateral_amounts_for_ff_adjustment(self) -> TokenAmount:
        """(order collateral, percent fee collateral) amounts; a percent fee in the collateral token counts with
        the collateral (hummingbot returns the pair in a TokenAmount)"""
        if self.order_collateral is not None:
            oc_token, oc_amount = self.order_collateral
        else:
            oc_token, oc_amount = None, Decimal("0")
        if self.percent_fee_collateral is not None:
            pfc_token, pfc_amount = self.percent_fee_collateral
            if oc_token is not None and pfc_token == oc_token:
                oc_amount += pfc_amount
                pfc_amount = Decimal("0")
        else:
            pfc_amount = Decimal("0")
        return TokenAmount(oc_amount, pfc_amount)

    def _get_fee(self, exchange: "ExchangeBase") -> TradeFeeBase:
        base, quote = split_hb_trading_pair(self.trading_pair)
        return build_trade_fee(exchange.name, self.is_maker, base, quote, self.order_type, self.order_side,
                               self.amount, self.price)

    def _scale_order(self, scaler: Decimal):
        self.amount *= scaler
        for entry in (self.order_collateral, self.percent_fee_collateral, self.percent_fee_value,
                      self.potential_returns):
            if entry is not None:
                entry.amount *= scaler
        if self.is_zero_order:
            self.order_collateral = None
            self.percent_fee_collateral = None
            self.percent_fee_value = None
            self.fixed_fee_collaterals = []
            self.potential_returns = None
        self.resized = True


@dataclass
class PerpetualOrderCandidate(OrderCandidate):
    leverage: Decimal = Decimal("1")
    position_close: bool = False

    def _get_order_collateral_token(self, exchange: "ExchangeBase") -> Optional[str]:
        return None if self.position_close else self._get_collateral_token(exchange)

    def _get_order_collateral_amount(self, exchange: "ExchangeBase", order_collateral_token: str) -> Decimal:
        return Decimal("0") if self.position_close else self._get_collateral_amount(exchange)

    def _populate_percent_fee_collateral_entry(self, exchange: "ExchangeBase", fee: TradeFeeBase):
        if self.position_close:
            return
        super()._populate_percent_fee_collateral_entry(exchange, fee)
        if self.percent_fee_collateral is not None and self.percent_fee_collateral.token == self.order_collateral.token:
            self.percent_fee_collateral.amount *= self.leverage

    def _populate_percent_fee_value(self, exchange: "ExchangeBase", fee: TradeFeeBase):
        if self.position_close:
            return
        super()._populate_percent_fee_value(exchange, fee)
        if self.percent_fee_value is not None and self.percent_fee_value.token == self.order_collateral.token:
            self.percent_fee_value.amount *= self.leverage

    def _get_returns_token(self, exchange: "ExchangeBase") -> Optional[str]:
        return self._get_collateral_token(exchange) if self.position_close else None

    def _get_returns_amount(self, exchange: "ExchangeBase") -> Decimal:
        return self._get_collateral_amount(exchange) if self.position_close else Decimal("0")

    def _get_collateral_amount(self, exchange: "ExchangeBase") -> Decimal:
        """the order's size (seen from the opening side when it closes) in the collateral token, over leverage"""
        if self.position_close:
            self._flip_order_side()
        _, size = self.get_size_token_and_order_size()
        if self.position_close:
            self._flip_order_side()
        token = self._get_collateral_token(exchange)
        return size * self._get_size_collateral_price(exchange, token) / self.leverage

    def _get_collateral_token(self, exchange: "ExchangeBase") -> str:
        if self.order_side == TradeType.BUY:
            return exchange.get_buy_collateral_token(self.trading_pair)
        return exchange.get_sell_collateral_token(self.trading_pair)

    def _flip_order_side(self):
        self.order_side = TradeType.BUY if self.order_side == TradeType.SELL else TradeType.SELL

    def _get_fee(self, exchange: "ExchangeBase") -> TradeFeeBase:
        base, quote = split_hb_trading_pair(self.trading_pair)
        action = PositionAction.CLOSE if self.position_close else PositionAction.OPEN
        return build_perpetual_trade_fee(exchange.name, self.is_maker, action, base, quote, self.order_type,
                                         self.order_side, self.amount, self.price)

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
"""build_trade_fee / build_perpetual_trade_fee: the fee of a trade from the connector's configured fee schema
(maker or taker percent and flat fees)."""
import warnings
from decimal import Decimal
from typing import List, Optional

from hummingbot.client.config.trade_fee_schema_loader import TradeFeeSchemaLoader
from hummingbot.core.data_type.common import OrderType, PositionAction, TradeType
from hummingbot.core.data_type.trade_fee import TokenAmount, TradeFeeBase, TradeFeeSchema


def build_trade_fee(exchange: str, is_maker: bool, base_currency: str, quote_currency: str, order_type: OrderType,
                    order_side: TradeType, amount: Decimal, price: Decimal = Decimal("NaN"),
                    extra_flat_fees: Optional[List[TokenAmount]] = None) -> TradeFeeBase:
    schema: TradeFeeSchema = TradeFeeSchemaLoader.configured_schema_for_exchange(exchange_name=exchange)
    percent = schema.maker_percent_fee_decimal if is_maker else schema.taker_percent_fee_decimal
    flat = list(schema.maker_fixed_fees if is_maker else schema.taker_fixed_fees)
    if extra_flat_fees:
        flat = flat + extra_flat_fees
    return TradeFeeBase.new_spot_fee(fee_schema=schema, trade_type=order_side, percent=percent,
                                     percent_token=schema.percent_fee_token, flat_fees=flat)


def build_perpetual_trade_fee(exchange: str, is_maker: bool, position_action: PositionAction, base_currency: str,
                              quote_currency: str, order_type: OrderType, order_side: TradeType, amount: Decimal,
                              price: Decimal = Decimal("NaN")) -> TradeFeeBase:
    schema = TradeFeeSchemaLoader.configured_schema_for_exchange(exchange_name=exchange)
    percent = schema.maker_percent_fee_decimal if is_maker else schema.taker_percent_fee_decimal
    flat = schema.maker_fixed_fees if is_maker else schema.taker_fixed_fees
    return TradeFeeBase.new_perpetual_fee(fee_schema=schema, position_action=position_action, percent=percent,
                                          percent_token=schema.percent_fee_token, flat_fees=flat)


def estimate_fee(exchange: str, is_maker: bool) -> TradeFeeBase:
    """deprecated in hummingbot: a limit buy's fee"""
    warnings.warn("The 'estimate_fee' method is deprecated, use 'build_trade_fee' and 'build_perpetual_trade_fee' "
                  "instead.", DeprecationWarning, stacklevel=2)
    return build_trade_fee(exchange, is_maker, base_currency="", quote_currency="", order_type=OrderType.LIMIT,
                           order_side=TradeType.BUY, amount=Decimal("0"), price=Decimal("0"))

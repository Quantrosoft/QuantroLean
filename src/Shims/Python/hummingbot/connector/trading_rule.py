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
"""TradingRule: an exchange's limits for one trading pair."""
from decimal import Decimal
from typing import Optional

from hummingbot.connector.utils import split_hb_trading_pair

s_decimal_0 = Decimal(0)
s_decimal_max = Decimal("1e56")
s_decimal_min = Decimal(1) / s_decimal_max


class TradingRule:
    def __init__(self, trading_pair: str, min_order_size: Decimal = s_decimal_0,
                 max_order_size: Decimal = s_decimal_max, min_price_increment: Decimal = s_decimal_min,
                 min_base_amount_increment: Decimal = s_decimal_min,
                 min_quote_amount_increment: Decimal = s_decimal_min, min_notional_size: Decimal = s_decimal_0,
                 min_order_value: Decimal = s_decimal_0, max_price_significant_digits: Decimal = s_decimal_max,
                 supports_limit_orders: bool = True, supports_market_orders: bool = True,
                 buy_order_collateral_token: Optional[str] = None, sell_order_collateral_token: Optional[str] = None):
        self.trading_pair = trading_pair
        self.min_order_size = min_order_size
        self.max_order_size = max_order_size
        self.min_price_increment = min_price_increment
        self.min_base_amount_increment = min_base_amount_increment
        self.min_quote_amount_increment = min_quote_amount_increment
        self.min_notional_size = min_notional_size
        self.min_order_value = min_order_value
        self.max_price_significant_digits = max_price_significant_digits
        self.supports_limit_orders = supports_limit_orders
        self.supports_market_orders = supports_market_orders
        quote = split_hb_trading_pair(self.trading_pair)[1]
        self.buy_order_collateral_token = buy_order_collateral_token or quote
        self.sell_order_collateral_token = sell_order_collateral_token or quote

    def __repr__(self) -> str:
        return (f"TradingRule(trading_pair='{self.trading_pair}', min_order_size={self.min_order_size}, "
                f"max_order_size={self.max_order_size}, min_price_increment={self.min_price_increment}, "
                f"min_base_amount_increment={self.min_base_amount_increment}, "
                f"min_quote_amount_increment={self.min_quote_amount_increment}, "
                f"min_notional_size={self.min_notional_size}, min_order_value={self.min_order_value}, "
                f"max_price_significant_digits={self.max_price_significant_digits}, "
                f"supports_limit_orders={self.supports_limit_orders}, "
                f"supports_market_orders={self.supports_market_orders}, "
                f"buy_order_collateral_token={self.buy_order_collateral_token}, "
                f"sell_order_collateral_token={self.sell_order_collateral_token},)")

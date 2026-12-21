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
"""InFlightOrderBase: the legacy record of an order sent to an exchange and not yet finished."""
import asyncio
from decimal import Decimal
from typing import Any, Dict, List, Optional

from hummingbot.core.data_type.common import OrderType, TradeType
from hummingbot.core.data_type.limit_order import LimitOrder

s_decimal_0 = Decimal(0)
GET_EX_ORDER_ID_TIMEOUT = 10


class InFlightOrderBase:
    def __init__(self, client_order_id: str, exchange_order_id: Optional[str], trading_pair: str,
                 order_type: OrderType, trade_type: TradeType, price: Decimal, amount: Decimal,
                 creation_timestamp: float, initial_state: str):
        self.client_order_id = client_order_id
        self.exchange_order_id = exchange_order_id
        self.trading_pair = trading_pair
        self.order_type = order_type
        self.trade_type = trade_type
        self.price = price
        self.amount = amount
        self.executed_amount_base = s_decimal_0
        self.executed_amount_quote = s_decimal_0
        self.fee_asset = None
        self.fee_paid = s_decimal_0
        self.last_state = initial_state
        self.exchange_order_id_update_event = asyncio.Event()
        if self.exchange_order_id is not None:
            self.exchange_order_id_update_event.set()
        self.completely_filled_event = asyncio.Event()
        self._creation_timestamp = creation_timestamp

    def __repr__(self) -> str:
        return (f"InFlightOrder(client_order_id='{self.client_order_id}', "
                f"exchange_order_id='{self.exchange_order_id}', creation_timestamp={self._creation_timestamp}, "
                f"trading_pair='{self.trading_pair}', order_type={self.order_type}, trade_type={self.trade_type}, "
                f"price={self.price}, amount={self.amount}, executed_amount_base={self.executed_amount_base}, "
                f"executed_amount_quote={self.executed_amount_quote}, fee_asset='{self.fee_asset}', "
                f"fee_paid={self.fee_paid}, last_state='{self.last_state}')")

    @property
    def is_done(self) -> bool:
        raise NotImplementedError

    @property
    def is_cancelled(self) -> bool:
        raise NotImplementedError

    @property
    def is_failure(self) -> bool:
        raise NotImplementedError

    @property
    def base_asset(self) -> str:
        return self.trading_pair.split("-")[0]

    @property
    def quote_asset(self) -> str:
        return self.trading_pair.split("-")[1]

    @property
    def creation_timestamp(self) -> float:
        """the stored timestamp, else the one in the last 16 digits of the order id"""
        if self._creation_timestamp > 0:
            return self._creation_timestamp
        return self._creation_timestamp_from_order_id()

    def update_exchange_order_id(self, exchange_id: str):
        self.exchange_order_id = exchange_id
        self.exchange_order_id_update_event.set()

    async def get_exchange_order_id(self):
        if self.exchange_order_id is None:
            await asyncio.wait_for(self.exchange_order_id_update_event.wait(), GET_EX_ORDER_ID_TIMEOUT)
        return self.exchange_order_id

    def to_limit_order(self) -> LimitOrder:
        return LimitOrder(self.client_order_id, self.trading_pair, self.trade_type is TradeType.BUY,
                          self.base_asset, self.quote_asset, self.price, self.amount,
                          creation_timestamp=int(self.creation_timestamp * 1e6))

    def to_json(self) -> Dict[str, Any]:
        return {"client_order_id": self.client_order_id, "exchange_order_id": self.exchange_order_id,
                "trading_pair": self.trading_pair, "order_type": self.order_type.name,
                "trade_type": self.trade_type.name, "price": str(self.price), "amount": str(self.amount),
                "executed_amount_base": str(self.executed_amount_base),
                "executed_amount_quote": str(self.executed_amount_quote), "fee_asset": self.fee_asset,
                "fee_paid": str(self.fee_paid), "creation_timestamp": self.creation_timestamp,
                "last_state": self.last_state}

    @classmethod
    def _instance_creation_parameters_from_json(cls, data: Dict[str, Any]) -> List[Any]:
        return [data["client_order_id"], data["exchange_order_id"], data["trading_pair"],
                getattr(OrderType, data["order_type"]), getattr(TradeType, data["trade_type"]),
                Decimal(data["price"]), Decimal(data["amount"]), data.get("creation_timestamp", -1),
                data["last_state"]]

    @classmethod
    def _basic_from_json(cls, data: Dict[str, Any]) -> "InFlightOrderBase":
        order = cls(*cls._instance_creation_parameters_from_json(data))
        order.executed_amount_base = Decimal(data["executed_amount_base"])
        order.executed_amount_quote = Decimal(data["executed_amount_quote"])
        order.fee_asset = data["fee_asset"]
        order.fee_paid = Decimal(data["fee_paid"])
        return order

    @classmethod
    def from_json(cls, data: Dict[str, Any]) -> "InFlightOrderBase":
        return cls._basic_from_json(data)

    def check_filled_condition(self):
        if (abs(self.amount) - self.executed_amount_base).quantize(Decimal("1e-8")) <= 0:
            self.completely_filled_event.set()

    async def wait_until_completely_filled(self):
        await self.completely_filled_event.wait()

    def _creation_timestamp_from_order_id(self) -> int:
        if len(self.client_order_id) > 16:
            digits = self.client_order_id[-16:]
            if digits.isnumeric():
                return float(f"{digits[:10]}.{digits[-6:]}")
        return -1

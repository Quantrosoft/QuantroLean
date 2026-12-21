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
"""ExecutorConfigBase: the common fields of every executor configuration (an id from the timestamp and one random
draw, when none is given); ConnectorPair; PositionSummary."""
import random
import time
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, field_validator, model_validator

from hummingbot.client.settings import AllConnectorSettings
from hummingbot.core.data_type.common import TradeType
from hummingbot.strategy_v2.utils.common import id_from


class ExecutorConfigBase(BaseModel):
    id: str = None
    type: Literal["position_executor", "dca_executor", "grid_executor", "order_executor",
                  "xemm_executor", "arbitrage_executor", "twap_executor"]
    timestamp: Optional[float] = None
    controller_id: str = "main"

    @field_validator("timestamp", mode="before")
    @classmethod
    def validate_timestamp(cls, value: Optional[float]) -> float:
        return time.time() if value is None else value

    @model_validator(mode="after")
    def set_id(self):
        if self.id is None:
            self.id = id_from(self.timestamp, random.randint(0, 99999))
        return self


class ConnectorPair(BaseModel):
    connector_name: str
    trading_pair: str

    def is_amm_connector(self) -> bool:
        return self.connector_name in sorted(AllConnectorSettings.get_gateway_amm_connector_names())

    class Config:
        frozen = True

    def __iter__(self):
        yield self.connector_name
        yield self.trading_pair


class PositionSummary(BaseModel):
    connector_name: str
    trading_pair: str
    volume_traded_quote: Decimal
    side: TradeType
    amount: Decimal
    breakeven_price: Decimal
    unrealized_pnl_quote: Decimal
    realized_pnl_quote: Decimal
    cum_fees_quote: Decimal

    @property
    def amount_quote(self) -> Decimal:
        return self.amount * self.breakeven_price

    @property
    def global_pnl_quote(self) -> Decimal:
        return self.unrealized_pnl_quote + self.realized_pnl_quote - self.cum_fees_quote

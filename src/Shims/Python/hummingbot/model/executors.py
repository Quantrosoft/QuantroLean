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
from decimal import Decimal

from hummingbot.model import HummingbotBase
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executors import CloseType
from hummingbot.strategy_v2.models.executors_info import ExecutorInfo


class Executors(HummingbotBase):
    """the stored report of one executor"""
    __tablename__ = "Executors"
    _columns = ("id", "timestamp", "type", "close_type", "close_timestamp", "status", "config", "net_pnl_pct",
                "net_pnl_quote", "cum_fees_quote", "filled_amount_quote", "is_active", "is_trading", "custom_info",
                "controller_id")

    def to_executor_info(self) -> ExecutorInfo:
        return ExecutorInfo(id=self.id, timestamp=self.timestamp, type=self.type,
                            close_type=CloseType(self.close_type) if self.close_type else None,
                            close_timestamp=self.close_timestamp, status=RunnableStatus(self.status),
                            config=self.config, net_pnl_pct=Decimal(self.net_pnl_pct),
                            net_pnl_quote=Decimal(self.net_pnl_quote), cum_fees_quote=Decimal(self.cum_fees_quote),
                            filled_amount_quote=Decimal(self.filled_amount_quote), is_active=self.is_active,
                            is_trading=self.is_trading, custom_info=self.custom_info,
                            controller_id=self.controller_id)

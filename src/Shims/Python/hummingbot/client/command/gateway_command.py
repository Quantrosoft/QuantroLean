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
"""GatewayCommand: the client's "gateway" command family (status, balances, wallets, pools, config).
[HB-NO-CLIENT] [HB-NO-GATEWAY] Without a client and a gateway the commands report the gateway as offline."""
import logging
from decimal import Decimal
from typing import Any, Dict, Optional

from hummingbot.client.command.gateway_api_manager import GatewayChainApiManager, begin_placeholder_mode  # noqa: F401
from hummingbot.core.gateway.gateway_http_client import GatewayHttpClient, GatewayStatus


def ensure_gateway_online(func):
    def wrapper(self, *args, **kwargs):
        if self.trading_core.gateway_monitor.gateway_status is GatewayStatus.OFFLINE:
            self.logger().error("Gateway is offline")
            return
        return func(self, *args, **kwargs)
    return wrapper


class GatewayCommand(GatewayChainApiManager):
    _market: Dict[str, Any] = {}

    def __init__(self, client_config_map):
        super().__init__(client_config_map)
        self.client_config_map = client_config_map

    def gateway(self):
        self.notify("Gateway commands need a running gateway; none runs in a backtest.")

    def gateway_status(self):
        self.notify("Gateway is offline.")

    async def ping_gateway_api(self, max_wait: int) -> bool:
        return await GatewayHttpClient.get_instance().ping_gateway()

    @staticmethod
    async def _update_balances(market) -> Optional[str]:
        try:
            await market._update_balances()
        except Exception as e:
            logging.getLogger().debug(f"Failed to update balances for {market}", exc_info=True)
            return str(e)
        return None

    def all_balance(self, exchange) -> Dict[str, Decimal]:
        if exchange not in self._market:
            return {}
        return self._market[exchange].get_all_balances()

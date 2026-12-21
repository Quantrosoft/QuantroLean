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
"""WalletTrackerDataFeed: token balances of on-chain wallets from hummingbot's gateway, refreshed every
update_interval. See core/gateway/gateway_http_client.py [HB-NO-GATEWAY]: in a backtest no balance arrives, the
balance table stays empty and the feed never gets ready."""
import asyncio
import logging
from decimal import Decimal
from typing import Dict, Optional, Set

import pandas as pd

from hummingbot.core.gateway.gateway_http_client import GatewayHttpClient
from hummingbot.core.network_base import NetworkBase
from hummingbot.core.network_iterator import NetworkStatus
from hummingbot.core.utils.async_utils import safe_ensure_future


class WalletTrackerDataFeed(NetworkBase):
    dex_logger = None
    _gateway_client = None

    @property
    def gateway_client(self):
        if self._gateway_client is None:
            self._gateway_client = GatewayHttpClient.get_instance()
        return self._gateway_client

    def __init__(self, chain: str, network: str, wallets: Set[str], tokens: Set[str],
                 update_interval: float = 1.0) -> None:
        super().__init__()
        self._ev_loop = asyncio.get_event_loop()
        self._chain = chain
        self._network = network
        self._tokens = tokens
        self._wallet_balances: Dict[str, Dict[str, float]] = {wallet: {} for wallet in wallets}
        self._update_interval = update_interval
        self.fetch_data_loop_task: Optional[asyncio.Task] = None

    @classmethod
    def logger(cls):
        if cls.dex_logger is None:
            cls.dex_logger = logging.getLogger(__name__)
        return cls.dex_logger

    @property
    def name(self) -> str:
        return f"WalletTrackerDataFeed[{self.chain}-{self.network}]"

    @property
    def chain(self) -> str:
        return self._chain

    @property
    def network(self) -> str:
        return self._network

    @property
    def tokens(self) -> Set[str]:
        return self._tokens

    @property
    def wallet_balances(self) -> Dict[str, Dict[str, float]]:
        return self._wallet_balances

    @property
    def wallet_balances_df(self) -> pd.DataFrame:
        """one row per wallet, one column per token"""
        return pd.DataFrame(self._wallet_balances).T

    def is_ready(self) -> bool:
        return all(len(balances) > 0 for balances in self._wallet_balances.values())

    async def check_network(self) -> NetworkStatus:
        online = await self.gateway_client.ping_gateway()
        if not online:
            self.logger().warning("Gateway is not online. Please check your gateway connection.")
        return NetworkStatus.CONNECTED if online else NetworkStatus.NOT_CONNECTED

    async def start_network(self) -> None:
        await self.stop_network()
        self.fetch_data_loop_task = safe_ensure_future(self._fetch_data_loop())

    async def stop_network(self) -> None:
        if self.fetch_data_loop_task is not None:
            self.fetch_data_loop_task.cancel()
            self.fetch_data_loop_task = None

    async def _fetch_data_loop(self) -> None:
        while True:
            try:
                await self._fetch_data()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.logger().error(f"Error getting data from {self.name}Check network connection. Error: {e}")
            await self._async_sleep(self._update_interval)

    async def _fetch_data(self) -> None:
        tasks = [asyncio.create_task(self._update_balances_by_wallet(w)) for w in self._wallet_balances.keys()]
        await asyncio.gather(*tasks)

    async def _update_balances_by_wallet(self, wallet: str) -> None:
        data = await self.gateway_client.get_balances(self.chain, self.network, wallet, list(self._tokens))
        self._wallet_balances[wallet] = {token: Decimal(b) for token, b in data["balances"].items()}

    @staticmethod
    async def _async_sleep(delay: float) -> None:
        await asyncio.sleep(delay)

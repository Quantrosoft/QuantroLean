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
"""GatewayHttpClient: hummingbot's client of its gateway, the separate service that talks to DEX chains.
[HB-NO-GATEWAY] A QuantroLean backtest starts no gateway. Every request fails as a request to a gateway that is
not running does in hummingbot: the failure is logged as a network error with an application warning, then
raised (fail_silently=False) or returned as an empty result (fail_silently=True). The status stays OFFLINE."""
import asyncio
import logging
import re
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from hummingbot.client.config.client_config_map import GatewayConfigMap
from hummingbot.core.data_type.common import TradeType

POLL_INTERVAL = 2.0


class GatewayStatus(Enum):
    ONLINE = 1
    OFFLINE = 2


class GatewayError(Enum):
    """the gateway's route error codes"""
    Network = 1001
    RateLimit = 1002
    OutOfGas = 1003
    TransactionGasPriceTooLow = 1004
    LoadWallet = 1005
    TokenNotSupported = 1006
    TradeFailed = 1007
    SwapPriceExceedsLimitPrice = 1008
    SwapPriceLowerThanLimitPrice = 1009
    ServiceUnitialized = 1010
    UnknownChainError = 1011
    InvalidNonceError = 1012
    PriceFailed = 1013
    UnknownError = 1099
    InsufficientBaseBalance = 1022
    InsufficientQuoteBalance = 1023
    SimulationError = 1024
    SwapRouteFetchError = 1025


class GatewayUnreachable(ConnectionError):
    """no gateway listens in a backtest"""


class GatewayHttpClient:
    _ghc_logger = None
    _gateway_status: GatewayStatus = GatewayStatus.OFFLINE
    _gateway_config_keys: List[str] = []
    _instance: Optional["GatewayHttpClient"] = None

    @staticmethod
    def get_instance(gateway_config: Optional[GatewayConfigMap] = None) -> "GatewayHttpClient":
        if GatewayHttpClient._instance is None:
            GatewayHttpClient(gateway_config)
        return GatewayHttpClient._instance

    def __init__(self, gateway_config: Optional[GatewayConfigMap] = None):
        if gateway_config is None:
            gateway_config = GatewayConfigMap()
        if GatewayHttpClient._instance is None:
            protocol = "https" if gateway_config.gateway_use_ssl else "http"
            self._base_url = f"{protocol}://{gateway_config.gateway_api_host}:{gateway_config.gateway_api_port}"
            self._use_ssl = gateway_config.gateway_use_ssl
            self._gateway_ready_event = asyncio.Event()
        self._gateway_config = gateway_config
        GatewayHttpClient._instance = self

    @classmethod
    def logger(cls):
        if cls._ghc_logger is None:
            cls._ghc_logger = logging.getLogger(__name__)
        return cls._ghc_logger

    @property
    def base_url(self) -> str:
        return self._base_url

    @base_url.setter
    def base_url(self, url: str):
        self._base_url = url

    @property
    def ready(self) -> bool:
        return self._gateway_status is GatewayStatus.ONLINE

    @property
    def ready_event(self) -> asyncio.Event:
        return self._gateway_ready_event

    @property
    def gateway_status(self) -> GatewayStatus:
        return self._gateway_status

    @property
    def gateway_config_keys(self) -> List[str]:
        return self._gateway_config_keys

    @gateway_config_keys.setter
    def gateway_config_keys(self, new_config: List[str]):
        self._gateway_config_keys = new_config

    def start_monitor(self):
        pass

    def stop_monitor(self):
        pass

    async def wait_for_online_status(self, max_tries: int = 30) -> bool:
        while True:
            if self.ready or max_tries <= 0:
                return self.ready
            await asyncio.sleep(POLL_INTERVAL)
            max_tries = max_tries - 1

    @staticmethod
    def is_timeout_error(e) -> bool:
        return bool(re.search("timeout", str(e), re.IGNORECASE))

    async def api_request(self, method: str, path_url: str, params: Dict[str, Any] = {}, fail_silently: bool = False,
                          use_body: bool = False) -> Optional[Union[Dict[str, Any], List[Dict[str, Any]]]]:
        url = f"{self.base_url}/{path_url}"
        if method not in ("get", "post", "put", "delete"):
            e = ValueError(f"Unsupported request method {method}")
        else:
            e = GatewayUnreachable(f"Cannot connect to the gateway at {self.base_url} (none runs in a backtest)")
        if not fail_silently:
            self.logger().network(e, exc_info=True, app_warning_msg=f"Call to {url} failed. See logs for more details.")
            raise e
        return {}

    async def ping_gateway(self) -> bool:
        try:
            response = await self.api_request("get", "", fail_silently=True)
            return response.get("status") == "ok"
        except Exception as e:
            self.logger().error(f"✗ Failed to ping gateway: {type(e).__name__}: {e}", exc_info=True)
            return False

    async def get_gateway_status(self, fail_silently: bool = False) -> List[Dict[str, Any]]:
        try:
            return await self.get_network_status(fail_silently=fail_silently)
        except Exception as e:
            self.logger().network("Error fetching gateway status info", exc_info=True, app_warning_msg=str(e))

    async def get_network_status(self, chain: str = None, network: str = None, fail_silently: bool = False):
        return await self.api_request("get", f"chains/{chain}/status", {"network": network} if network else {},
                                      fail_silently=fail_silently)

    async def get_configuration(self, namespace: str = None, fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("get", "config", params={"namespace": namespace} if namespace else {},
                                      fail_silently=fail_silently)

    async def get_connectors(self, fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("get", "config/connectors", fail_silently=fail_silently)

    async def get_chains(self, fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("get", "config/chains", fail_silently=fail_silently)

    async def get_namespaces(self, fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("get", "config/namespaces", fail_silently=fail_silently)

    async def get_default_network_for_chain(self, chain: str) -> Optional[str]:
        try:
            config = await self.get_configuration(chain)
            return config.get("defaultNetwork")
        except Exception as e:
            self.logger().warning(f"Failed to get default network for {chain}: {e}")
            return None

    async def get_wallets(self, show_hardware: bool = True, fail_silently: bool = False) -> List[Dict[str, Any]]:
        return await self.api_request("get", "wallet", params={"showHardware": str(show_hardware).lower()},
                                      fail_silently=fail_silently)

    async def add_wallet(self, chain: str, network: str = None, private_key: str = None, set_default: bool = True,
                         **kwargs) -> Dict[str, Any]:
        return await self.api_request(method="post", path_url="wallet/add", params={"chain": chain})

    async def remove_wallet(self, chain: str, address: str) -> Dict[str, Any]:
        return await self.api_request(method="delete", path_url="wallet/remove",
                                      params={"chain": chain, "address": address})

    async def get_balances(self, chain: str, network: str, address: str, token_symbols: List[str],
                           fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request(method="post", path_url=f"chains/{chain}/balances",
                                      params={"network": network, "address": address, "tokens": token_symbols},
                                      fail_silently=fail_silently)

    async def get_transaction_status(self, chain: str, network: str, transaction_hash: str,
                                     fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("post", f"chains/{chain}/poll",
                                      {"network": network, "signature": transaction_hash},
                                      fail_silently=fail_silently)

    async def quote_swap(self, network: str, connector: str, base_asset: str, quote_asset: str, amount: Decimal,
                         side: TradeType, slippage_pct: Optional[Decimal] = None, pool_address: Optional[str] = None,
                         fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("get", f"connectors/{connector}/quote-swap",
                                      {"network": network, "baseToken": base_asset, "quoteToken": quote_asset,
                                       "amount": float(amount), "side": side.name}, fail_silently=fail_silently)

    async def get_price(self, chain: str, network: str, connector: str, base_asset: str, quote_asset: str,
                        amount: Decimal, side: TradeType, fail_silently: bool = False,
                        pool_address: Optional[str] = None) -> Dict[str, Any]:
        try:
            return await self.quote_swap(network=network, connector=connector, base_asset=base_asset,
                                         quote_asset=quote_asset, amount=amount, side=side,
                                         pool_address=pool_address)
        except Exception as e:
            if not fail_silently:
                raise
            return {"price": None, "error": str(e)}

    async def pool_info(self, connector: str, network: str, pool_address: str,
                        fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("get", f"connectors/{connector}/pool-info",
                                      params={"network": network, "poolAddress": pool_address},
                                      fail_silently=fail_silently)

    async def clmm_position_info(self, connector: str, network: str, position_address: str, wallet_address: str,
                                 fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("get", f"connectors/{connector}/position-info",
                                      params={"network": network, "positionAddress": position_address,
                                              "walletAddress": wallet_address}, fail_silently=fail_silently)

    async def amm_position_info(self, connector: str, network: str, wallet_address: str, pool_address: str,
                                fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("get", f"connectors/{connector}/position-info",
                                      params={"network": network, "walletAddress": wallet_address,
                                              "poolAddress": pool_address}, fail_silently=fail_silently)

    async def clmm_open_position(self, connector: str, network: str, wallet_address: str, pool_address: str,
                                 lower_price: float, upper_price: float, base_token_amount: Optional[float] = None,
                                 quote_token_amount: Optional[float] = None, slippage_pct: Optional[float] = None,
                                 fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("post", f"connectors/{connector}/open-position",
                                      {"network": network, "walletAddress": wallet_address,
                                       "poolAddress": pool_address}, fail_silently=fail_silently)

    async def clmm_close_position(self, connector: str, network: str, wallet_address: str, position_address: str,
                                  fail_silently: bool = False) -> Dict[str, Any]:
        return await self.api_request("post", f"connectors/{connector}/close-position",
                                      {"network": network, "walletAddress": wallet_address,
                                       "positionAddress": position_address}, fail_silently=fail_silently)

    async def get_tokens(self, chain: str, network: str, search: Optional[str] = None) -> Dict[str, Any]:
        return await self.api_request("get", "tokens", params={"chain": chain, "network": network})

    async def get_token(self, symbol_or_address: str, chain: str, network: str,
                        fail_silently: bool = False) -> Dict[str, Any]:
        try:
            return await self.api_request("get", f"tokens/{symbol_or_address}",
                                          params={"chain": chain, "network": network}, fail_silently=fail_silently)
        except Exception as e:
            return {"error": f"Token '{symbol_or_address}' not found on {chain}/{network}: {str(e)}"}

    async def get_connector_chain_network(self, connector: str):
        """(chain, network, error) of a gateway connector 'name/type'"""
        parts = connector.split("/")
        if len(parts) < 2:
            return None, None, "Invalid connector format. Use format like 'uniswap/amm' or 'jupiter/router'"
        name = parts[0]
        try:
            connectors = await self.get_connectors()
            if "error" in connectors:
                return None, None, f"Error getting connectors: {connectors['error']}"
            info = next((c for c in connectors.get("connectors", []) if c.get("name") == name), None)
            if not info:
                return None, None, f"Connector '{name}' not found"
            chain = info.get("chain")
            if not chain:
                return None, None, f"Could not determine chain for connector '{name}'"
            network = await self.get_default_network_for_chain(chain)
            if not network:
                return None, None, f"Could not get default network for chain '{chain}'"
            return chain, network, None
        except Exception as e:
            return None, None, f"Error getting connector info: {str(e)}"

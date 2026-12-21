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
"""ConnectorManager: the live client's registry of exchange connectors (create, remove, balances, order books).
[HB-NO-CLIENT] QuantroLean runs one strategy on the paper exchanges its runner builds; it has no live client, so
the registry only holds connectors handed to it and creating a live connector is not modeled."""
from typing import Any, Dict, List, Optional


class ConnectorManager:
    def __init__(self, client_config):
        self.client_config_map = client_config
        self.connectors: Dict[str, Any] = {}

    def create_connector(self, connector_name: str, trading_pairs: List[str], trading_required: bool = True,
                         api_keys: Optional[Dict[str, str]] = None):
        raise NotImplementedError("[HB-NO-CLIENT] live exchange connectors are not modeled in a backtest")

    def remove_connector(self, connector_name: str) -> bool:
        return self.connectors.pop(connector_name, None) is not None

    async def add_trading_pairs(self, connector_name: str, trading_pairs: List[str]) -> bool:
        return False

    @staticmethod
    def is_gateway_market(connector_name: str) -> bool:
        return "/" in connector_name

    def get_connector(self, connector_name: str):
        return self.connectors.get(connector_name)

    def get_all_connectors(self) -> Dict[str, Any]:
        return self.connectors.copy()

    def get_order_book(self, connector_name: str, trading_pair: str) -> Any:
        connector = self.get_connector(connector_name)
        return connector.get_order_book(trading_pair) if connector else None

    def get_balance(self, connector_name: str, asset: str) -> float:
        connector = self.get_connector(connector_name)
        return connector.get_balance(asset) if connector else 0.0

    def get_all_balances(self, connector_name: str) -> Dict[str, float]:
        connector = self.get_connector(connector_name)
        return connector.get_all_balances() if connector else {}

    async def update_connector_balances(self, connector_name: str):
        connector = self.get_connector(connector_name)
        if connector is None:
            raise ValueError(f"Connector {connector_name} not found")
        await connector._update_balances()

    def get_status(self) -> Dict[str, Any]:
        return {name: {"ready": c.ready, "trading_pairs": c.trading_pairs, "orders_count": len(c.limit_orders),
                       "balances": c.get_all_balances() if c.ready else {}}
                for name, c in self.connectors.items()}

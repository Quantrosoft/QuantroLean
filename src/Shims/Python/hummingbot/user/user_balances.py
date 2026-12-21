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
"""UserBalances: the client's balance command, which connects to each exchange with the user's API keys.
[HB-NO-SECRETS] A backtest holds no API keys, so every exchange answers as in a client without keys:
"API keys have not been added." and no balances. Strategies read their balances from their connectors."""
import logging
from decimal import Decimal
from typing import Dict, List, Optional

from hummingbot.client.settings import AllConnectorSettings
from hummingbot.core.utils.async_utils import safe_gather


class UserBalances:
    __instance = None

    @staticmethod
    def connect_market(exchange, client_config_map, **api_details):
        """a connector needs the user's API keys; without them (always in a backtest) there is none"""
        if api_details:
            raise NotImplementedError("[HB-NO-SECRETS] connecting to an exchange with API keys is not modeled")
        return None

    @staticmethod
    async def _update_balances(market) -> Optional[str]:
        try:
            await market._update_balances()
        except Exception as e:
            logging.getLogger().debug(f"Failed to update balances for {market}", exc_info=True)
            return str(e)
        return None

    @staticmethod
    def instance():
        if UserBalances.__instance is None:
            UserBalances()
        return UserBalances.__instance

    @staticmethod
    def is_gateway_market(exchange_name: str) -> bool:
        return exchange_name in sorted(AllConnectorSettings.get_gateway_amm_connector_names())

    def __init__(self):
        if UserBalances.__instance is not None:
            raise Exception("This class is a singleton!")
        UserBalances.__instance = self
        self._markets = {}

    async def add_exchange(self, exchange, client_config_map, **api_details) -> Optional[str]:
        self._markets.pop(exchange, None)
        if not self.is_gateway_market(exchange):
            market = UserBalances.connect_market(exchange, client_config_map, **api_details)
            if not market:
                return "API keys have not been added."
            err_msg = await UserBalances._update_balances(market)
            if err_msg is None:
                self._markets[exchange] = market
            return err_msg

    def all_balances(self, exchange) -> Dict[str, Decimal]:
        if exchange not in self._markets:
            return {}
        return self._markets[exchange].get_all_balances()

    async def update_exchange_balance(self, exchange_name: str, client_config_map) -> Optional[str]:
        is_gateway = self.is_gateway_market(exchange_name)
        if is_gateway and exchange_name in self._markets:
            del self._markets[exchange_name]
        if exchange_name in self._markets:
            return await self._update_balances(self._markets[exchange_name])
        return await self.add_exchange(exchange_name, client_config_map)

    async def update_exchanges(self, client_config_map, reconnect: bool = False,
                               exchanges: Optional[List[str]] = None) -> Dict[str, Optional[str]]:
        exchanges = exchanges or []
        settings = AllConnectorSettings.get_connector_settings().values()
        if len(exchanges) == 0:
            exchanges = [cs.name for cs in settings]
        exchanges = [cs.name for cs in settings
                     if not cs.use_ethereum_wallet and cs.name in exchanges and not cs.name.endswith("paper_trade")]
        if reconnect:
            self._markets.clear()
        results = await safe_gather(*[self.update_exchange_balance(ex, client_config_map) for ex in exchanges])
        return {ex: err for ex, err in zip(exchanges, results)}

    async def all_balances_all_exchanges(self, client_config_map) -> Dict[str, Dict[str, Decimal]]:
        await self.update_exchanges(client_config_map)
        return {k: v.get_all_balances() for k, v in sorted(self._markets.items(), key=lambda x: x[0])
                if not self.is_gateway_market(k)}

    def all_available_balances_all_exchanges(self) -> Dict[str, Dict[str, Decimal]]:
        return {k: v.available_balances for k, v in sorted(self._markets.items(), key=lambda x: x[0])
                if not self.is_gateway_market(k)}

    async def balances(self, exchange, client_config_map, *symbols) -> Dict[str, Decimal]:
        if await self.update_exchange_balance(exchange, client_config_map) is None:
            results = {}
            for token, bal in self.all_balances(exchange).items():
                matches = [s for s in symbols if s.lower() == token.lower()]
                if matches:
                    results[matches[0]] = bal
            return results

    @staticmethod
    def validate_ethereum_wallet() -> Optional[str]:
        return "Connector deprecated."

    @staticmethod
    async def base_amount_ratio(exchange, trading_pair, balances) -> Optional[Decimal]:
        """share of the base asset in the pair's total value; needs a live last price, so None in a backtest"""
        return None

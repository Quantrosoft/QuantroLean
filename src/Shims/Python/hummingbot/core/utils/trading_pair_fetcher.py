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
"""TradingPairFetcher: the client's list of tradable pairs per exchange, used for autocompletion.
[HB-NO-NETWORK] hummingbot asks every connected exchange for its pairs over the network; a backtest reaches no
exchange, so the fetch ends at once with no pairs and the fetcher is ready. Like hummingbot, get_instance() without
a config map reads the running client's client_config_map."""
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional

from hummingbot.core.utils.async_utils import safe_ensure_future


class TradingPairFetcher:
    _sf_shared_instance: "TradingPairFetcher" = None
    _tpf_logger = None

    @classmethod
    def logger(cls):
        if cls._tpf_logger is None:
            cls._tpf_logger = logging.getLogger(__name__)
        return cls._tpf_logger

    @classmethod
    def get_instance(cls, client_config_map=None) -> "TradingPairFetcher":
        if cls._sf_shared_instance is None:
            client_config_map = client_config_map or cls._get_client_config_map()
            cls._sf_shared_instance = TradingPairFetcher(client_config_map)
        return cls._sf_shared_instance

    def __init__(self, client_config_map):
        self.ready = False
        self.trading_pairs: Dict[str, Any] = {}
        config = getattr(client_config_map, "hb_config", client_config_map)
        self.fetch_pairs_from_all_exchanges = config.fetch_pairs_from_all_exchanges
        self._fetch_task = safe_ensure_future(self.fetch_all(client_config_map))

    async def fetch_all(self, client_config_map):
        self.ready = True

    async def call_fetch_pairs(self, fetch_fn: Callable[[], Awaitable[List[str]]], exchange_name: str):
        try:
            self.trading_pairs[exchange_name] = await fetch_fn
        except Exception:
            self.logger().error(f"Connector {exchange_name} failed to retrieve its trading pairs. "
                                f"Trading pairs autocompletion won't work.", exc_info=True)
            self.trading_pairs[exchange_name] = []

    def _all_connector_settings(self):
        from hummingbot.client.settings import AllConnectorSettings
        return AllConnectorSettings.get_connector_settings()

    @staticmethod
    def _get_client_config_map():
        from hummingbot.client.hummingbot_application import HummingbotApplication
        return HummingbotApplication.main_application().client_config_map

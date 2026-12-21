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
"""GatewayChainApiManager: the client's dialog that tests and changes the node URL a gateway chain uses.
[HB-NO-CLIENT] [HB-NO-GATEWAY] No interactive client and no gateway exist in a backtest; the node check asks the
offline gateway client (core/gateway/gateway_http_client.py), the prompting dialogs are not modeled."""
from contextlib import contextmanager
from typing import Optional

from hummingbot.core.gateway.gateway_http_client import GatewayHttpClient


@contextmanager
def begin_placeholder_mode(hb):
    """hide the client's input line while a command prompts"""
    hb.app.clear_input()
    hb.placeholder_mode = True
    hb.app.hide_input = True
    try:
        yield hb
    finally:
        hb.app.to_stop_config = False
        hb.placeholder_mode = False
        hb.app.hide_input = False
        hb.app.change_prompt(prompt=">>> ")


class GatewayChainApiManager:
    async def _check_node_status(self, chain: str, network: str, node_url: str) -> bool:
        resp = await GatewayHttpClient.get_instance().get_network_status(chain, network)
        if resp.get("currentBlockNumber", -1) > 0:
            self.notify(f"Successfully pinged the node url for {chain}-{network}: {node_url}.")
            return True
        return False

    async def _test_node_url(self, chain: str, network: str) -> Optional[str]:
        raise NotImplementedError("[HB-NO-CLIENT] the interactive node-url dialog is not modeled")

    async def _test_node_url_from_gateway_config(self, chain: str, network: str,
                                                 attempt_connection: bool = True) -> bool:
        raise NotImplementedError("[HB-NO-CLIENT] the interactive node-url dialog is not modeled")

    @staticmethod
    async def _update_gateway_chain_network_node_url(chain: str, network: str, node_url: str):
        await GatewayHttpClient.get_instance().api_request("post", "config/update",
                                                           {"namespace": f"{chain}-{network}", "path": "nodeURL",
                                                            "value": node_url})

    async def _get_native_currency_symbol(self, chain: str, network: str) -> Optional[str]:
        raise NotImplementedError("[HB-NO-GATEWAY] chain information needs a running gateway")

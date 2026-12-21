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
"""RateCommand: the client's "rate" command, a conversion rate from the rate oracle."""
import threading
from decimal import Decimal

from hummingbot.connector.utils import split_hb_trading_pair, validate_trading_pair
from hummingbot.core.rate_oracle.rate_oracle import RateOracle
from hummingbot.core.utils.async_utils import safe_ensure_future
from hummingbot.exceptions import OracleRateUnavailable

s_float_0 = float(0)
s_decimal_0 = Decimal("0")


class RateCommand:
    def rate(self, pair: str, token: str):
        if threading.current_thread() != threading.main_thread():
            self.ev_loop.call_soon_threadsafe(self.trades)
            return
        if pair:
            safe_ensure_future(self.show_rate(pair))
        elif token:
            safe_ensure_future(self.show_token_value(token))

    async def show_rate(self, pair: str):
        if not validate_trading_pair(pair):
            self.notify(f"Invalid trading pair {pair}")
            return
        try:
            msg = await self.oracle_rate_msg(pair)
        except OracleRateUnavailable:
            msg = "Rate is not available."
        self.notify(msg)

    async def oracle_rate_msg(self, pair: str):
        if not validate_trading_pair(pair):
            self.notify(f"Invalid trading pair {pair}")
            return None
        pair = pair.upper().strip('"').strip("'")
        rate = await RateOracle.get_instance().rate_async(pair)
        if rate is None:
            raise OracleRateUnavailable
        base, quote = split_hb_trading_pair(pair)
        return f"Source: {RateOracle.get_instance().source.name}\n1 {base} = {rate} {quote}"

    async def show_token_value(self, token: str):
        if "-" in token:
            self.notify(f"Expected a single token but got a pair {token}")
            return
        self.notify(f"Source: {RateOracle.get_instance().source.name}")
        rate = await RateOracle.get_instance().get_rate(base_token=token)
        if rate is None:
            self.notify("Rate is not available.")
            return
        global_token = self.client_config_map.global_token.global_token_name
        token_symbol = self.client_config_map.global_token.global_token_symbol
        self.notify(f"1 {token} = {token_symbol} {rate} {global_token}")

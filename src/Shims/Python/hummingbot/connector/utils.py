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
"""Trading pair helpers ("BASE-QUOTE") and client order ids."""
import gzip
import json
import os
import platform
from collections import namedtuple
from hashlib import md5
from typing import Any, Dict, Optional, Tuple

from hummingbot.core.utils.tracking_nonce import NonceCreator, get_tracking_nonce

TradeFillOrderDetails = namedtuple("TradeFillOrderDetails", "market exchange_trade_id symbol")


def split_hb_trading_pair(trading_pair: str) -> Tuple[str, str]:
    """"BTC-USDT" -> ("BTC", "USDT"); anything but exactly one "-" raises ValueError"""
    base, quote = trading_pair.split("-")
    return base, quote


def combine_to_hb_trading_pair(base: str, quote: str) -> str:
    return f"{base}-{quote}"


def validate_trading_pair(trading_pair: str) -> bool:
    return "-" in trading_pair and len(trading_pair.split("-")) == 2


def _bot_instance_id() -> str:
    """a hash of this machine and process"""
    return md5(f"{platform.uname()}_pid:{os.getpid()}_ppid:{os.getppid()}".encode("utf-8")).hexdigest()


def get_new_client_order_id(is_buy: bool, trading_pair: str, hbot_order_id_prefix: str = "",
                            max_id_len: Optional[int] = None) -> str:
    """<prefix><B|S><first+last letter of base><first+last letter of quote><nonce hex><instance id>, cut to
    max_id_len (the nonce part hashed when it would not fit)"""
    side = "B" if is_buy else "S"
    base, quote = (s.upper() for s in split_hb_trading_pair(trading_pair))
    head = f"{hbot_order_id_prefix}{side}{base[0]}{base[-1]}{quote[0]}{quote[-1]}"
    instance = _bot_instance_id()
    nonce_hex = hex(get_tracking_nonce())[2:]
    order_id = f"{head}{nonce_hex}{instance}".replace("$", "")
    if max_id_len is not None:
        room = max_id_len - len(head)
        if room < len(nonce_hex):
            order_id = f"{head}{md5(f'{nonce_hex}{instance}'.encode()).hexdigest()[:room]}"
        else:
            order_id = order_id[:max_id_len]
    return order_id


def get_new_numeric_client_order_id(nonce_creator: NonceCreator, max_id_bit_count: Optional[int] = None) -> int:
    order_id = int(f"{int(_bot_instance_id(), 16)}{nonce_creator.get_tracking_nonce()}")
    if max_id_bit_count:
        order_id &= 2 ** max_id_bit_count - 1
    return order_id


def build_api_factory(throttler=None):
    """exchange REST/WS access is not part of the shim"""
    raise NotImplementedError("exchange web access is not part of the QuantroLean hummingbot shim")


class TimeSynchronizerRESTPreProcessor:
    """exchange REST access is not part of the shim; the class exists for imports"""

    def __init__(self, synchronizer, time_provider):
        self._synchronizer = synchronizer
        self._time_provider = time_provider


class GZipCompressionWSPostProcessor:
    """unzips a gzip websocket message into its JSON"""

    async def post_process(self, response):
        if not isinstance(response.data, bytes):
            return response
        msg: Dict[str, Any] = json.loads(gzip.decompress(response.data).decode("utf-8"))
        response.data = msg
        return response


def to_0x_hex(signature) -> str:
    if hasattr(signature, "to_0x_hex"):
        return signature.to_0x_hex()
    text = signature.hex()
    return text if text.startswith("0x") else f"0x{text}"

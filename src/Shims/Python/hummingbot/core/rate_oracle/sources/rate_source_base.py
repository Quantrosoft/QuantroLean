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
"""RateSourceBase: a source of asset prices. The shim's sources have no network: get_prices raises, as a fetch
without a connection fails."""
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Dict, Optional


class RateSourceBase(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @classmethod
    def logger(cls):
        import logging
        return logging.getLogger(__name__)

    @abstractmethod
    async def get_prices(self, quote_token: Optional[str] = None) -> Dict[str, Decimal]:
        ...


class OfflineRateSource(RateSourceBase):
    source_name = ""

    @property
    def name(self) -> str:
        return self.source_name

    async def get_prices(self, quote_token: Optional[str] = None) -> Dict[str, Decimal]:
        raise ConnectionError(f"no connection to the {self.source_name} rate source in a backtest")

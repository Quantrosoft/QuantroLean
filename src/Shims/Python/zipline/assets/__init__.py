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
"""zipline.assets: assets and the finder that looks them up."""
from ._assets import Asset, Equity, Future, make_asset_array  # noqa: F401
from .assets import AssetConvertible, AssetFinder, PricingDataAssociable  # noqa: F401
from .exchange_info import ExchangeInfo  # noqa: F401
from .continuous_futures import ContinuousFuture  # noqa: F401

__all__ = ["ASSET_DB_VERSION", "Asset", "AssetDBWriter", "ContinuousFuture", "Equity", "Future", "AssetFinder",
           "AssetConvertible", "ExchangeInfo", "PricingDataAssociable", "make_asset_array"]

ASSET_DB_VERSION = 8


class AssetDBWriter:
    """writes the asset metadata of a bundle"""

    def __init__(self, engine=None):
        self.engine = engine
        self.frames = {}

    def write(self, equities=None, futures=None, exchanges=None, root_symbols=None, equity_supplementary_mappings=None,
              chunk_size=None):
        self.frames = {"equities": equities, "futures": futures, "exchanges": exchanges, "root_symbols": root_symbols}

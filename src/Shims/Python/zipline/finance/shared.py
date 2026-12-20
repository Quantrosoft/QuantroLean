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
"""zipline.finance.shared: the metaclass that records which asset types a commission or slippage model allows."""
from abc import ABCMeta

from ..assets._assets import Equity, Future


class AllowedAssetMarker(ABCMeta):
    pass


class FinancialModelMeta(ABCMeta):
    """a model class without its own allowed_asset_types inherits the union of its bases'"""

    def __new__(mcls, name, bases, dict_):
        if "allowed_asset_types" not in dict_:
            allowed_asset_types = tuple(t for base in bases if isinstance(base, FinancialModelMeta)
                                        for t in getattr(base, "allowed_asset_types", ()))
            if allowed_asset_types:
                seen = []
                for t in allowed_asset_types:
                    if t not in seen:
                        seen.append(t)
                dict_["allowed_asset_types"] = tuple(seen)
        return super().__new__(mcls, name, bases, dict_)


class DoesNotSupportFutures:
    pass


class FutureSlippageModel:
    allowed_asset_types = (Future,)


class EquitySlippageModel:
    allowed_asset_types = (Equity,)

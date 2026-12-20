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
"""nautilus_trader.model.tick_scheme: price grids for instruments ([TICK-SCHEME], spec54)"""

from nautilus_trader.model.tick_scheme import base, implementations
from nautilus_trader.model.tick_scheme.base import get_tick_scheme, register_tick_scheme
from nautilus_trader.model.tick_scheme.implementations.fixed import (FOREX_3DECIMAL_TICK_SCHEME,
                                                                     FOREX_5DECIMAL_TICK_SCHEME, FixedTickScheme)
from nautilus_trader.model.tick_scheme.implementations.tiered import TOPIX100_TICK_SCHEME, TieredTickScheme

__all__ = ["FOREX_3DECIMAL_TICK_SCHEME", "FOREX_5DECIMAL_TICK_SCHEME", "TOPIX100_TICK_SCHEME", "FixedTickScheme",
           "TieredTickScheme", "base", "get_tick_scheme", "implementations", "register_tick_scheme"]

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
"""jesse.indicators: the indicators jesse strategies call (import jesse.indicators as ta).

The shim offers the indicators the collected jesse strategies use; the others of jesse's 174 raise
AttributeError here. See _impl.py for the shared rules, _more.py for the rarer ones and _kernels.py for the recurrences."""
from ._more import (bollinger_bands_width, ift_rsi, linearreg_angle, stoch, stochf, vwap, vwmacd, wt)
from .adx import adx
from .alligator import alligator
from .atr import atr
from .bollinger_bands import bollinger_bands
from .chande import chande
from .cmo import cmo
from .correlation_cycle import correlation_cycle
from .di import di
from .donchian import donchian
from .ema import ema
from .ichimoku_cloud import ichimoku_cloud
from .kdj import kdj
from .keltner import keltner
from .linearreg import linearreg
from .linearreg_slope import linearreg_slope
from .ma import ma
from .macd import macd
from .rma import rma
from .rsi import rsi
from .sma import sma
from .srsi import srsi
from .stddev import stddev
from .supertrend import supertrend
from .t3 import t3
from .trange import trange
from .willr import willr
from .wma import wma

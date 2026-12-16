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
"""`from freqtrade.exchange.exchange_utils import *` - the timeframe and precision helpers. No `__all__`: a star
import also brings the standard names imported here, because strategies use `Dict`, `List`, `Optional` and
`datetime` without importing them when they star-import this module."""
from datetime import datetime, timedelta, timezone  # noqa: F401
from math import ceil, floor  # noqa: F401
from typing import Any, Dict, List, Optional, Tuple  # noqa: F401

from freqtrade.exchange import (amount_to_precision, date_minus_candles, market_is_active, price_to_precision,  # noqa: F401
                                timeframe_to_minutes, timeframe_to_msecs, timeframe_to_next_date, timeframe_to_prev_date,
                                timeframe_to_resample_freq, timeframe_to_seconds)

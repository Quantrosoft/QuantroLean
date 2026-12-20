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
"""jesse.constants: candle sources, timeframe order and lengths."""
from jesse.enums import timeframes

CANDLE_SOURCE_MAPPING = {
    "open": lambda c: c[:, 1],
    "close": lambda c: c[:, 2],
    "high": lambda c: c[:, 3],
    "low": lambda c: c[:, 4],
    "volume": lambda c: c[:, 5],
    "hl2": lambda c: (c[:, 3] + c[:, 4]) / 2,
    "hlc3": lambda c: (c[:, 3] + c[:, 4] + c[:, 2]) / 3,
    "ohlc4": lambda c: (c[:, 1] + c[:, 3] + c[:, 4] + c[:, 2]) / 4,
}

TIMEFRAME_PRIORITY = [
    timeframes.DAY_1, timeframes.HOUR_12, timeframes.HOUR_8, timeframes.HOUR_6, timeframes.HOUR_4,
    timeframes.HOUR_3, timeframes.HOUR_2, timeframes.HOUR_1, timeframes.MINUTE_45, timeframes.MINUTE_30,
    timeframes.MINUTE_15, timeframes.MINUTE_5, timeframes.MINUTE_3, timeframes.MINUTE_1,
]

TIMEFRAME_TO_ONE_MINUTES = {
    timeframes.MINUTE_1: 1, timeframes.MINUTE_3: 3, timeframes.MINUTE_5: 5, timeframes.MINUTE_15: 15,
    timeframes.MINUTE_30: 30, timeframes.MINUTE_45: 45, timeframes.HOUR_1: 60, timeframes.HOUR_2: 120,
    timeframes.HOUR_3: 180, timeframes.HOUR_4: 240, timeframes.HOUR_6: 360, timeframes.HOUR_8: 480,
    timeframes.HOUR_12: 720, timeframes.DAY_1: 1440, timeframes.DAY_3: 4320, timeframes.WEEK_1: 10080,
    timeframes.MONTH_1: 43200,
}

SUPPORTED_COLORS = {'black', 'red', 'green', 'yellow', 'blue', 'magenta', 'cyan', 'white'}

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
"""zipline.finance.constants"""
TRADING_DAYS_IN_YEAR = 250
TRADING_HOURS_IN_DAY = 6.5
MINUTES_IN_HOUR = 60

ANNUALIZER = {"A": 1.0, "Q": 4.0, "M": 12.0, "W": 52.0, "D": 252.0, "B": 252.0, "H": 252.0 * 6.5,
              "T": 252.0 * 6.5 * 60, "S": 252.0 * 6.5 * 60 * 60}

DEFAULT_ETA = 0.049018143225019836
ROOT_SYMBOL_TO_ETA = {"AD": DEFAULT_ETA, "BP": DEFAULT_ETA, "CD": DEFAULT_ETA, "CL": DEFAULT_ETA,
                      "ES": DEFAULT_ETA, "GC": DEFAULT_ETA, "NQ": DEFAULT_ETA, "YM": DEFAULT_ETA}
FUTURE_EXCHANGE_FEES_BY_SYMBOL = {"AD": 1.6, "BP": 1.6, "CD": 1.6, "CL": 1.5, "ES": 1.18, "GC": 1.5, "NQ": 1.18,
                                  "YM": 1.18}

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
"""pandas_ta.utils.data: the library's web downloaders (AlphaVantage, Yahoo Finance). A QuantroLean backtest feeds
its own bars, so both report that no download source is available and return None, as the library does when the
download package is missing."""
from __future__ import annotations


def av(ticker: str, **kwargs):
    print("[X] Please install alphaVantage-api (pip install alphaVantage-api) to use this function.")
    return None


def yf(ticker: str, **kwargs):
    """the bars yfinance has for the ticker, None without yfinance (in the runners its stand-in: corpus bars)"""
    try:
        import yfinance
        ticker_of = yfinance.Ticker
    except (ImportError, AttributeError):
        print("[X] Please install yfinance (pip install yfinance) to use this function.")
        return None
    asked = {k: kwargs[k] for k in ("start", "end") if kwargs.get(k) is not None}
    if not asked or kwargs.get("period"):
        asked["period"] = kwargs.get("period") or "max"
    return ticker_of(str(ticker).upper()).history(interval=kwargs.get("interval") or "1d", **asked)

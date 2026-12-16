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
"""Timeframe helpers and an Exchange placeholder (the shim trades through QuantroLean's engine, not an exchange)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

_UNIT_S = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "M": 2592000, "y": 31536000}


def timeframe_to_seconds(timeframe: str) -> int:
    tf = str(timeframe).strip()
    unit = tf[-1]
    n = int(tf[:-1] or 1)
    if unit not in _UNIT_S:
        raise ValueError(f"unknown timeframe {timeframe!r}")
    return n * _UNIT_S[unit]


def timeframe_to_minutes(timeframe: str) -> int:
    return timeframe_to_seconds(timeframe) // 60


def timeframe_to_msecs(timeframe: str) -> int:
    return timeframe_to_seconds(timeframe) * 1000


def timeframe_to_resample_freq(timeframe: str) -> str:
    s = timeframe_to_seconds(timeframe)
    if timeframe.endswith("M"):
        return "1MS"
    if s % 604800 == 0:
        return f"{s // 604800}W-MON"
    return f"{s // 60}min"


def _utc(date):
    if date is None:
        return datetime.now(timezone.utc)
    if hasattr(date, "to_pydatetime"):
        date = date.to_pydatetime()
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    return date


def timeframe_to_prev_date(timeframe: str, date: datetime | None = None) -> datetime:
    """the open time of the candle that contains `date` (UTC)"""
    d = _utc(date)
    s = timeframe_to_seconds(timeframe)
    if timeframe.endswith("M"):
        return d.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if s % 604800 == 0:   # weeks start on Monday
        base = (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        return base
    ts = int(d.timestamp())
    return datetime.fromtimestamp(ts - ts % s, tz=timezone.utc)


def timeframe_to_next_date(timeframe: str, date: datetime | None = None) -> datetime:
    """the open time of the next candle after `date`"""
    d = _utc(date)
    prev = timeframe_to_prev_date(timeframe, d)
    if timeframe.endswith("M"):
        return (prev.replace(day=28) + timedelta(days=4)).replace(day=1)
    return prev + timedelta(seconds=timeframe_to_seconds(timeframe))


def date_minus_candles(timeframe: str, candle_count: int, date: datetime | None = None) -> datetime:
    return timeframe_to_prev_date(timeframe, date) - timedelta(seconds=timeframe_to_seconds(timeframe) * candle_count)


def amount_to_precision(amount, amount_precision, precision_mode=None):
    return amount


def price_to_precision(price, price_precision, precision_mode=None, rounding_mode=None):
    return price


def market_is_active(market) -> bool:
    return bool(market.get("active", True)) if isinstance(market, dict) else True


class Exchange:
    """placeholder: strategies that type-hint or subclass it import it; the engine never trades through it"""
    _ft_has: dict = {}

    def __init__(self, config=None, *args, **kwargs):
        self._config = config or {}

    @property
    def name(self):
        return self._config.get("exchange", {}).get("name", "binance")

    @property
    def markets(self):
        return {}

    def get_fee(self, *args, **kwargs):
        return 0.001


class Binance(Exchange):
    pass

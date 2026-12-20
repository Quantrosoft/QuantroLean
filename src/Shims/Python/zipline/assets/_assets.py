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
"""zipline.assets._assets: Asset, Equity, Future (the objects an algorithm trades)."""
import numpy as np
import pandas as pd


class Asset:
    """one tradable instrument; equal to and hashed as its sid"""

    _kwargnames = frozenset({"sid", "symbol", "asset_name", "start_date", "end_date", "first_traded",
                             "auto_close_date", "tick_size", "multiplier", "exchange_info"})

    def __init__(self, sid, exchange_info, symbol="", asset_name="", start_date=None, end_date=None,
                 first_traded=None, auto_close_date=None, tick_size=0.01, multiplier=1.0):
        self.sid = int(sid)
        self.exchange_info = exchange_info
        self.symbol = symbol
        self.asset_name = asset_name
        self.start_date = start_date
        self.end_date = end_date
        self.first_traded = first_traded
        self.auto_close_date = auto_close_date
        self.tick_size = tick_size
        self.multiplier = multiplier
        self.price_multiplier = multiplier

    @property
    def exchange(self):
        return self.exchange_info.canonical_name if self.exchange_info is not None else None

    @property
    def exchange_full(self):
        return self.exchange_info.name if self.exchange_info is not None else None

    @property
    def country_code(self):
        return self.exchange_info.country_code if self.exchange_info is not None else None

    def __int__(self):
        return self.sid

    def __index__(self):
        return self.sid

    def __hash__(self):
        return self.sid

    def _key(self, other):
        if isinstance(other, Asset):
            return other.sid
        if isinstance(other, (int, np.integer)):
            return int(other)
        return None

    def __eq__(self, other):
        k = self._key(other)
        return NotImplemented if k is None else self.sid == k

    def __ne__(self, other):
        k = self._key(other)
        return NotImplemented if k is None else self.sid != k

    def __lt__(self, other):
        k = self._key(other)
        return NotImplemented if k is None else self.sid < k

    def __le__(self, other):
        k = self._key(other)
        return NotImplemented if k is None else self.sid <= k

    def __gt__(self, other):
        k = self._key(other)
        return NotImplemented if k is None else self.sid > k

    def __ge__(self, other):
        k = self._key(other)
        return NotImplemented if k is None else self.sid >= k

    def __str__(self):
        if self.symbol:
            return "%s(%d [%s])" % (type(self).__name__, self.sid, self.symbol)
        return "%s(%d)" % (type(self).__name__, self.sid)

    __repr__ = __str__

    def __reduce__(self):
        return (self.__class__, (self.sid, self.exchange_info, self.symbol, self.asset_name, self.start_date,
                                 self.end_date, self.first_traded, self.auto_close_date, self.tick_size,
                                 self.price_multiplier))

    def to_dict(self):
        return {"sid": self.sid, "symbol": self.symbol, "asset_name": self.asset_name, "start_date": self.start_date,
                "end_date": self.end_date, "first_traded": self.first_traded, "auto_close_date": self.auto_close_date,
                "exchange": self.exchange, "exchange_full": self.exchange_full, "tick_size": self.tick_size,
                "multiplier": self.price_multiplier, "exchange_info": self.exchange_info}

    @classmethod
    def from_dict(cls, dict_):
        return cls(**{k: v for k, v in dict_.items() if k in cls._kwargnames})

    def is_alive_for_session(self, session_label):
        ref_start = self.start_date.value
        ref_end = self.end_date.value
        return ref_start <= pd.Timestamp(session_label).value <= ref_end

    def is_exchange_open(self, dt_minute):
        from ..utils.calendar_utils import get_calendar
        calendar = get_calendar(self.exchange)
        return calendar.is_open_on_minute(dt_minute)


class Equity(Asset):
    @property
    def security_start_date(self):
        return self.start_date

    @property
    def security_end_date(self):
        return self.end_date

    @property
    def security_name(self):
        return self.asset_name


class Future(Asset):
    _kwargnames = Asset._kwargnames | {"root_symbol", "notice_date", "expiration_date"}

    def __init__(self, sid, exchange_info, symbol="", root_symbol="", asset_name="", start_date=None,
                 end_date=None, notice_date=None, expiration_date=None, auto_close_date=None, first_traded=None,
                 tick_size=0.001, multiplier=1.0):
        super().__init__(sid, exchange_info, symbol=symbol, asset_name=asset_name, start_date=start_date,
                         end_date=end_date, first_traded=first_traded, auto_close_date=auto_close_date,
                         tick_size=tick_size, multiplier=multiplier)
        self.root_symbol = root_symbol
        self.notice_date = notice_date
        self.expiration_date = expiration_date
        if auto_close_date is None:
            if notice_date is None:
                self.auto_close_date = expiration_date
            elif expiration_date is None:
                self.auto_close_date = notice_date
            else:
                self.auto_close_date = min(notice_date, expiration_date)


def make_asset_array(size, asset):
    out = np.empty([size], dtype=object)
    out.fill(asset)
    return out


for _cls in (Asset, Equity, Future):
    _cls.__module__ = "zipline.assets._assets"

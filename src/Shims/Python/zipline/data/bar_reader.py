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
"""zipline.data.bar_reader: the reader interface and its errors."""
from abc import ABC, abstractmethod

OHLCV = ("open", "high", "low", "close", "volume")
OHLC = ("open", "high", "low", "close")


class NoDataOnDate(Exception):
    """Raised when a spot price cannot be found for the sid and date."""


class NoDataBeforeDate(NoDataOnDate):
    pass


class NoDataAfterDate(NoDataOnDate):
    pass


class NoDataForSid(Exception):
    """Raised when the requested sid is missing from the pricing data."""


class BarReader(ABC):
    @property
    @abstractmethod
    def data_frequency(self):
        pass

    @abstractmethod
    def load_raw_arrays(self, columns, start_date, end_date, assets):
        pass

    @property
    @abstractmethod
    def last_available_dt(self):
        pass

    @property
    @abstractmethod
    def trading_calendar(self):
        pass

    @property
    @abstractmethod
    def first_trading_day(self):
        pass

    @abstractmethod
    def get_value(self, sid, dt, field):
        pass

    @abstractmethod
    def get_last_traded_dt(self, asset, dt):
        pass

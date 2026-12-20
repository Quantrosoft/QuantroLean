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
"""zipline.pipeline.data.equity_pricing: the daily OHLCV dataset."""
import numpy as np

from ..term import BoundColumn, Column


class DataSetMeta(type):
    def __new__(mcls, name, bases, dict_):
        cls = super().__new__(mcls, name, bases, dict_)
        cls._column_names = []
        for base in bases:
            cls._column_names.extend(getattr(base, "_column_names", []))
        for key, value in list(dict_.items()):
            if isinstance(value, Column):
                setattr(cls, key, value.bind(cls, key))
                cls._column_names.append(key)
        return cls

    @property
    def columns(cls):
        return frozenset(getattr(cls, n) for n in cls._column_names)

    def __repr__(cls):
        return "<DataSet: %r, domain=GENERIC>" % cls.__name__


class DataSet(metaclass=DataSetMeta):
    """a collection of columns"""

    @classmethod
    def get_column(cls, name):
        if name not in cls._column_names:
            raise AttributeError("%s has no column %r" % (cls.__name__, name))
        return getattr(cls, name)


class EquityPricing(DataSet):
    open = Column(np.float64)
    high = Column(np.float64)
    low = Column(np.float64)
    close = Column(np.float64)
    volume = Column(np.float64)
    currency = Column(object)


USEquityPricing = EquityPricing

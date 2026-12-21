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
"""[HB-NO-DB] hummingbot keeps orders, fills, executors and positions in an SQL database. A QuantroLean backtest
has no database: the record classes here are plain objects with the same columns, kept in memory by the
MarketsRecorder of the run."""


class HummingbotBase:
    """a record: keyword arguments name its columns, as with an SQL declarative model"""
    __tablename__ = ""
    _columns = ()
    _defaults = {}

    def __init__(self, **kwargs):
        for key in kwargs:
            if key not in self._columns:
                raise TypeError(f"{key!r} is an invalid keyword argument for {type(self).__name__}")
        for column in self._columns:
            setattr(self, column, kwargs.get(column, self._defaults.get(column)))


def get_declarative_base():
    return HummingbotBase

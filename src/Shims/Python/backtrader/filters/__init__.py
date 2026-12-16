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
"""Data filters: QuantroLean feeds are filtered before the run, so these classes take the filter arguments and
leave the bars as they are (Renko, HeikinAshi and the session filters are not applied)."""


class _Filter:
    params = ()

    def __init__(self, data=None, *args, **kwargs):
        self.data = data
        self.kwargs = kwargs

    def __call__(self, data, *args, **kwargs):
        return False

    def last(self, data):
        return False


class SessionFilter(_Filter):
    pass


class SessionFilterSimple(_Filter):
    pass


class SessionFiller(_Filter):
    pass


class CalendarDays(_Filter):
    pass


class BarReplayer_Open(_Filter):
    pass


class DayStepsFilter(_Filter):
    pass


class DaySplitterClose(_Filter):
    pass


class HeikinAshi(_Filter):
    pass


class Renko(_Filter):
    pass


class DataFilter(_Filter):
    pass


class DataFiller(_Filter):
    pass


class DaySplitter_Close(_Filter):
    pass


from ..dataseries import TimeFrame  # noqa: E402,F401
from ..feed import AbstractDataBase  # noqa: E402,F401
from ..flt import Filter  # noqa: E402,F401

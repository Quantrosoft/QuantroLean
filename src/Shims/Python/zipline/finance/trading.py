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
"""zipline.finance.trading: the parameters of one simulation."""
import pandas as pd

DEFAULT_CAPITAL_BASE = 1e5


class SimulationParameters:
    """start / end session, calendar, capital, data frequency and emission rate of a simulation"""

    def __init__(self, start_session, end_session, trading_calendar, capital_base=DEFAULT_CAPITAL_BASE,
                 emission_rate="daily", data_frequency="daily", arena="backtest"):
        assert type(start_session) is pd.Timestamp
        assert type(end_session) is pd.Timestamp
        assert trading_calendar is not None, "Must pass in trading calendar!"
        assert start_session <= end_session, "Period start falls after period end."
        assert start_session.tz_localize(None) <= trading_calendar.last_session, (
            "Period start falls after the last known trading day.")
        assert end_session.tz_localize(None) >= trading_calendar.first_session, (
            "Period end falls before the first known trading day.")
        self._start_session = start_session.normalize()
        self._end_session = end_session.normalize()
        self._capital_base = capital_base
        self._emission_rate = emission_rate
        self._data_frequency = data_frequency
        self._arena = arena
        self._trading_calendar = trading_calendar
        if not trading_calendar.is_session(self._start_session):
            self._start_session = trading_calendar.date_to_session(self._start_session, "next")
        if not trading_calendar.is_session(self._end_session):
            self._end_session = trading_calendar.date_to_session(self._end_session, "previous")
        self._first_open = trading_calendar.session_minutes(self._start_session)[0]
        self._last_close = trading_calendar.session_close(self._end_session)

    @property
    def capital_base(self):
        return self._capital_base

    @property
    def emission_rate(self):
        return self._emission_rate

    @property
    def data_frequency(self):
        return self._data_frequency

    @data_frequency.setter
    def data_frequency(self, val):
        self._data_frequency = val

    @property
    def arena(self):
        return self._arena

    @arena.setter
    def arena(self, val):
        self._arena = val

    @property
    def start_session(self):
        return self._start_session

    @property
    def end_session(self):
        return self._end_session

    @property
    def first_open(self):
        return self._first_open

    @property
    def last_close(self):
        return self._last_close

    @property
    def trading_calendar(self):
        return self._trading_calendar

    @property
    def sessions(self):
        return self._trading_calendar.sessions_in_range(self.start_session, self.end_session)

    def create_new(self, start_session, end_session, data_frequency=None):
        if data_frequency is None:
            data_frequency = self.data_frequency
        return SimulationParameters(start_session, end_session, self._trading_calendar,
                                    capital_base=self.capital_base, emission_rate=self.emission_rate,
                                    data_frequency=data_frequency, arena=self.arena)

    def __repr__(self):
        nl = chr(10)
        parts = ["start_session=%s" % self.start_session, "end_session=%s" % self.end_session,
                 "capital_base=%s" % self.capital_base, "data_frequency=%s" % self.data_frequency,
                 "emission_rate=%s" % self.emission_rate, "first_open=%s" % self.first_open,
                 "last_close=%s" % self.last_close, "trading_calendar=%s" % self._trading_calendar]
        return "%s(%s    %s%s)" % (self.__class__.__name__, nl, ("," + nl + "    ").join(parts), nl)

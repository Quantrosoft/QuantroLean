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
"""zipline.utils.factory: helpers that build simulation parameters."""
import pandas as pd

from ..finance.trading import SimulationParameters
from .calendar_utils import get_calendar


def create_simulation_parameters(year=2006, start=None, end=None, capital_base=float("1.0e5"), num_days=None,
                                 data_frequency="daily", emission_rate="daily", trading_calendar=None):
    if not trading_calendar:
        trading_calendar = get_calendar("NYSE")
    if start is None:
        start = pd.Timestamp("{0}-01-01".format(year))
    elif type(start) is not pd.Timestamp:
        start = pd.Timestamp(start)
    if end is None:
        if num_days is None:
            end = pd.Timestamp("{0}-12-31".format(year))
        else:
            sessions = trading_calendar.sessions_in_range(start, trading_calendar.last_session)
            end = sessions[num_days - 1]
    elif type(end) is not pd.Timestamp:
        end = pd.Timestamp(end)
    return SimulationParameters(start_session=start, end_session=end, capital_base=capital_base,
                                data_frequency=data_frequency, emission_rate=emission_rate,
                                trading_calendar=trading_calendar)

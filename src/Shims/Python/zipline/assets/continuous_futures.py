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
"""zipline.assets.continuous_futures: a future rolled from contract to contract."""
from functools import total_ordering

ADJUSTMENT_STYLES = {"add", "mul", None}
CHAIN_PREDICATES = {}


@total_ordering
class ContinuousFuture:
    """a continuous future: a root symbol, an offset into the chain, a roll style and an adjustment"""

    def __init__(self, sid, root_symbol, offset, roll_style, start_date, end_date, exchange_info, adjustment=None):
        self.sid = sid
        self.sid_hash = hash(sid)
        self.root_symbol = root_symbol
        self.offset = offset
        self.roll_style = roll_style
        self.start_date = start_date
        self.end_date = end_date
        self.exchange_info = exchange_info
        self.adjustment = adjustment

    @property
    def exchange(self):
        return self.exchange_info.canonical_name

    @property
    def exchange_full(self):
        return self.exchange_info.name

    def __int__(self):
        return self.sid

    def __hash__(self):
        return self.sid_hash

    def __eq__(self, other):
        return int(self) == int(other) if isinstance(other, (int, ContinuousFuture)) else NotImplemented

    def __lt__(self, other):
        return int(self) < int(other)

    def __str__(self):
        return "%s(%d [%s, %s, %s, %s])" % (type(self).__name__, self.sid, self.root_symbol, self.offset,
                                            self.roll_style, self.adjustment)

    __repr__ = __str__

    def to_dict(self):
        return {"sid": self.sid, "root_symbol": self.root_symbol, "start_date": self.start_date,
                "end_date": self.end_date, "offset": self.offset, "roll_style": self.roll_style,
                "exchange": self.exchange}

    def is_alive_for_session(self, session_label):
        return self.start_date <= session_label <= self.end_date

    def is_exchange_open(self, dt_minute):
        return self.exchange_info.calendar.is_open_on_minute(dt_minute)

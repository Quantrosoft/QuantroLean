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
"""zipline.assets.exchange_info: the exchange an asset trades on."""
from ..utils.calendar_utils import get_calendar


class ExchangeInfo:
    """an exchange: its name, its canonical name and the country it is in"""

    def __init__(self, name, canonical_name, country_code):
        self.name = name
        if canonical_name is None:
            canonical_name = name
        self.canonical_name = canonical_name
        self.country_code = country_code.upper()

    def __repr__(self):
        return "%s(%r, %r, %r)" % (type(self).__name__, self.name, self.canonical_name, self.country_code)

    @property
    def calendar(self):
        return get_calendar(self.canonical_name)

    def __eq__(self, other):
        if not isinstance(other, ExchangeInfo):
            return NotImplemented
        return all(getattr(self, attr) == getattr(other, attr) for attr in ("name", "canonical_name",
                                                                            "country_code"))

    def __ne__(self, other):
        eq = self == other
        if eq is NotImplemented:
            return NotImplemented
        return not eq

    def __hash__(self):
        return hash((self.name, self.canonical_name, self.country_code))

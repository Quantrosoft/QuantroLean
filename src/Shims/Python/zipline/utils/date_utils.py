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
"""zipline.utils.date_utils"""
import pandas as pd


def compute_date_range_chunks(sessions, start_date, end_date, chunksize):
    if start_date not in sessions:
        raise KeyError("Start date %s is not found in calendar." % (start_date.strftime("%Y-%m-%d"),))
    if end_date not in sessions:
        raise KeyError("End date %s is not found in calendar." % (end_date.strftime("%Y-%m-%d"),))
    if end_date < start_date:
        raise ValueError("End date %s cannot precede start date %s." % (end_date.strftime("%Y-%m-%d"),
                                                                          start_date.strftime("%Y-%m-%d")))
    if chunksize is None:
        return [(start_date, end_date)]
    start_ix, end_ix = sessions.slice_locs(start_date, end_date)
    out = []
    for i in range(start_ix, end_ix, chunksize):
        out.append((sessions[i], sessions[min(i + chunksize, end_ix) - 1]))
    return out


def make_utc_aware(dti):
    try:
        return dti.tz_localize(tz="UTC")
    except TypeError:
        return dti.tz_convert(tz="UTC")


def normalize_date(dt):
    return pd.Timestamp(dt).normalize()

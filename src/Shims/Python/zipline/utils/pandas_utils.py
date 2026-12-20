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
"""zipline.utils.pandas_utils"""
import numpy as np
import pandas as pd
from pandas.errors import PerformanceWarning  # noqa: F401


def july_5th_holiday_observance(datetime_index):
    return datetime_index[datetime_index.year != 2013]


def explode(df):
    return df.columns, df.index, df.values


def find_in_sorted_index(dts, dt):
    ix = dts.searchsorted(dt)
    if ix == len(dts) or dts[ix] != dt:
        raise LookupError("{dt} is not in {dts}".format(dt=dt, dts=dts))
    return ix


def nearest_unequal_elements(dts, dt):
    if not dts.is_unique:
        raise ValueError("dts must be unique")
    if not dts.is_monotonic_increasing:
        raise ValueError("dts must be sorted in increasing order")
    if not len(dts):
        return None, None
    sortpos = dts.searchsorted(dt, side="left")
    try:
        sortval = dts[sortpos]
    except IndexError:
        return dts[-1], None
    if dt < sortval:
        lower_ix, upper_ix = sortpos - 1, sortpos
    elif dt == sortval:
        lower_ix, upper_ix = sortpos - 1, sortpos + 1
    else:
        lower_ix, upper_ix = sortpos, sortpos + 1
    return (dts[lower_ix] if lower_ix >= 0 else None), (dts[upper_ix] if upper_ix < len(dts) else None)


def categorical_df_concat(df_list, inplace=False):
    return pd.concat(df_list)


def empty_dataframe(*columns):
    return pd.DataFrame(np.array([], dtype=list(columns)))


def check_indexes_all_same(indexes, message="Indexes are not equal."):
    iterator = iter(indexes)
    first = next(iterator)
    for other in iterator:
        if not first.equals(other):
            raise ValueError(message)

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
"""Comparison and crossing signals of pandas_ta.utils (column names `<a>_A_<b>`, `<a>_XA_<b>`, ...)."""
from __future__ import annotations

from pandas import DataFrame, Series

from ._core import get_offset, verify_series


def _value_series(series_a: Series, value) -> Series:
    return Series(value, index=series_a.index, name=f"{value}".replace(".", "_"))


def _finish(flags: Series, asint, offset, name) -> Series:
    if asint:
        flags = flags.astype(int)
    if offset != 0:
        flags = flags.shift(offset)
    flags.name = name
    flags.category = "utility"
    return flags


def _above_below(series_a: Series, series_b: Series, above: bool = True, asint: bool = True, offset: int = None,
                 **kwargs):
    series_a, series_b = verify_series(series_a), verify_series(series_b)
    offset = get_offset(offset)
    flags = series_a >= series_b if above else series_a <= series_b
    return _finish(flags, asint, offset, f"{series_a.name}_{'A' if above else 'B'}_{series_b.name}")


def above(series_a: Series, series_b: Series, asint: bool = True, offset: int = None, **kwargs):
    return _above_below(series_a, series_b, above=True, asint=asint, offset=offset, **kwargs)


def above_value(series_a: Series, value: float, asint: bool = True, offset: int = None, **kwargs):
    if not isinstance(value, (int, float, complex)):
        print("[X] value is not a number")
        return None
    return _above_below(series_a, _value_series(series_a, value), above=True, asint=asint, offset=offset, **kwargs)


def below(series_a: Series, series_b: Series, asint: bool = True, offset: int = None, **kwargs):
    return _above_below(series_a, series_b, above=False, asint=asint, offset=offset, **kwargs)


def below_value(series_a: Series, value: float, asint: bool = True, offset: int = None, **kwargs):
    if not isinstance(value, (int, float, complex)):
        print("[X] value is not a number")
        return None
    return _above_below(series_a, _value_series(series_a, value), above=False, asint=asint, offset=offset, **kwargs)


def cross_value(series_a: Series, value: float, above: bool = True, asint: bool = True, offset: int = None,
                **kwargs):
    return cross(series_a, _value_series(series_a, value), above, asint, offset, **kwargs)


def cross(series_a: Series, series_b: Series, above: bool = True, asint: bool = True, offset: int = None, **kwargs):
    """above: a > b now and a < b on the bar before; below: a <= b now and a >= b before (the library's `~now &
    ~before`, which also flags bars where either side is NaN)"""
    series_a, series_b = verify_series(series_a), verify_series(series_b)
    offset = get_offset(offset)
    now = series_a > series_b
    before = series_a.shift(1) < series_b.shift(1)
    flags = now & before if above else ~now & ~before
    return _finish(flags, asint, offset, f"{series_a.name}_{'XA' if above else 'XB'}_{series_b.name}")


def signals(indicator, xa, xb, cross_values, xserie, xserie_a, xserie_b, cross_series, offset) -> DataFrame:
    df = DataFrame()
    for level, upper in ((xa, True), (xb, False)):
        if level is not None and isinstance(level, (int, float)):
            if cross_values:
                start = cross_value(indicator, level, above=True, offset=offset)
                end = cross_value(indicator, level, above=False, offset=offset)
                df[start.name] = start
                df[end.name] = end
            else:
                s = above_value(indicator, level, offset=offset) if upper else below_value(indicator, level,
                                                                                            offset=offset)
                df[s.name] = s
    xserie_a = xserie if xserie_a is None else xserie_a
    xserie_b = xserie if xserie_b is None else xserie_b
    if xserie_a is not None and verify_series(xserie_a):
        s = cross(indicator, xserie_a, above=True, offset=offset) if cross_series else above(indicator, xserie_a,
                                                                                              offset=offset)
        df[s.name] = s
    if xserie_b is not None and verify_series(xserie_b):
        s = cross(indicator, xserie_b, above=False, offset=offset) if cross_series else below(indicator, xserie_b,
                                                                                               offset=offset)
        df[s.name] = s
    return df

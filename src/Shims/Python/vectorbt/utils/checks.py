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
"""what kind of object is it (vbt.utils.checks)"""
import numpy as np
import pandas as pd


def is_np_array(arg) -> bool:
    return isinstance(arg, np.ndarray)


def is_series(arg) -> bool:
    return isinstance(arg, pd.Series)


def is_index(arg) -> bool:
    return isinstance(arg, pd.Index)


def is_frame(arg) -> bool:
    return isinstance(arg, pd.DataFrame)


def is_pandas(arg) -> bool:
    return is_series(arg) or is_frame(arg)


def is_any_array(arg) -> bool:
    return is_pandas(arg) or is_np_array(arg)


def is_iterable(arg) -> bool:
    try:
        iter(arg)
        return True
    except TypeError:
        return False


def is_sequence(arg) -> bool:
    try:
        len(arg)
        arg[0:0]
        return True
    except TypeError:
        return False

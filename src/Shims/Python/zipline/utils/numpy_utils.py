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
"""zipline.utils.numpy_utils: dtype constants and array helpers."""
import numpy as np

uint8_dtype = np.dtype("uint8")
uint32_dtype = np.dtype("uint32")
uint64_dtype = np.dtype("uint64")
bool_dtype = np.dtype("bool")
int64_dtype = np.dtype("int64")
float32_dtype = np.dtype("float32")
float64_dtype = np.dtype("float64")
complex128_dtype = np.dtype("complex128")
datetime64D_dtype = np.dtype("datetime64[D]")
datetime64ns_dtype = np.dtype("datetime64[ns]")
object_dtype = np.dtype("O")
categorical_dtype = object_dtype
NaTns = np.datetime64("NaT", "ns")
NaTD = np.datetime64("NaT", "D")


def make_datetime64ns(value):
    return np.datetime64(value, "ns")


def is_missing(data, missing_value):
    if isinstance(missing_value, float) and missing_value != missing_value:
        return np.isnan(data)
    return data == missing_value


def isnat(obj):
    return np.isnat(obj)


def repeat_first_axis(array, count):
    return np.broadcast_to(array, (count,) + np.shape(array))


def repeat_last_axis(array, count):
    return np.broadcast_to(np.asarray(array)[..., None], np.shape(array) + (count,))


def changed_locations(a, include_first):
    indices = np.flatnonzero(np.diff(a)) + 1
    if not include_first:
        return indices
    return np.hstack([[0], indices])

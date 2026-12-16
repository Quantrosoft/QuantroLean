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
"""vbt.utils.config: Config, atomic_dict and merge_dicts as vectorbt merges keyword dicts"""
import copy as _copy

from .._settings import Config  # noqa: F401


class atomic_dict(dict):  # noqa: N801 - vectorbt's name
    """a dict merged as one value (merge_dicts does not go into it)"""


def _to_dict(d, nested=True):
    if d is None:
        d = {}
    d = atomic_dict(d) if isinstance(d, atomic_dict) else dict(d)
    if nested:
        for k, v in d.items():
            if isinstance(v, dict):
                d[k] = _to_dict(v, nested)
    return d


def _update(x, y, nested=True, same_keys=False):
    if x is None or y is None:
        return
    for k, v in y.items():
        if nested and k in x and isinstance(x[k], dict) and isinstance(v, dict) and not isinstance(v, atomic_dict):
            _update(x[k], v)
        elif not (same_keys and k not in x):
            x[k] = v


def merge_dicts(*dicts, to_dict=True, copy_mode="shallow", nested=True, same_keys=False):
    """vectorbt's merge_dicts: later dicts win, child dicts merged key by key (nested), None counts as {}, an
    atomic_dict replaces as a whole; copy_mode 'deep' / 'hybrid' copies the values first"""
    if to_dict:
        dicts = tuple(_to_dict(d, nested) for d in dicts)
    if copy_mode is not None and (not to_dict or copy_mode != "shallow"):
        if copy_mode.lower() not in ("shallow", "hybrid", "deep"):
            raise ValueError(f"Copy mode '{copy_mode}' not supported")
        if copy_mode.lower() == "deep":
            dicts = tuple(_copy.deepcopy({} if d is None else d) for d in dicts)
        else:
            dicts = tuple(_copy.copy({} if d is None else d) for d in dicts)
    x, y = dicts[0], dicts[1]
    if (x.__class__ is dict and y.__class__ is dict and len(x) == 0) or isinstance(x, atomic_dict) or \
            isinstance(y, atomic_dict):
        x = y
    else:
        _update(x, y, nested=nested, same_keys=same_keys)
    if len(dicts) > 2:
        return merge_dicts(x, *dicts[2:], to_dict=False, copy_mode=None, nested=nested, same_keys=same_keys)
    return x

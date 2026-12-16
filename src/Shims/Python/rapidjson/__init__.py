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
"""The part of python-rapidjson that freqtrade strategies use, on the standard library's json module:
dumps / loads / dump / load with number_mode (NM_NATIVE, NM_NAN, NM_DECIMAL), mapping_mode
(MM_COERCE_KEYS_TO_STRINGS, MM_SKIP_NON_STRING_KEYS, MM_SORT_KEYS), parse_mode (PM_COMMENTS, PM_TRAILING_COMMAS),
write_mode (WM_PRETTY), default and object_hook. NaN and infinities pass when number_mode is omitted or contains
NM_NAN and are refused otherwise; JSONDecodeError is a ValueError."""
from __future__ import annotations

import decimal
import json
import re

__version__ = "1.20-quantrolean"

NM_NONE, NM_DECIMAL, NM_NAN, NM_NATIVE = 0, 1, 2, 4
MM_NONE, MM_COERCE_KEYS_TO_STRINGS, MM_SKIP_NON_STRING_KEYS, MM_SORT_KEYS = 0, 1, 2, 4
PM_NONE, PM_COMMENTS, PM_TRAILING_COMMAS = 0, 1, 2
WM_COMPACT, WM_PRETTY, WM_SINGLE_LINE_ARRAY = 0, 1, 2
DM_NONE, DM_ISO8601, DM_UNIX_TIME, DM_ONLY_SECONDS, DM_IGNORE_TZ, DM_NAIVE_IS_UTC, DM_SHIFT_TO_UTC = 0, 1, 2, 16, 32, 64, 128
UM_NONE, UM_CANONICAL, UM_HEX = 0, 1, 2
BM_NONE, BM_UTF8 = 0, 1
IM_ANY_ITERABLE, IM_ONLY_LISTS = 0, 1


class JSONDecodeError(ValueError):
    pass


_COMMENTS = re.compile(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', re.S)
_TRAILING = re.compile(r'("(?:\\.|[^"\\])*")|,(\s*[\]}])', re.S)


def _keys(obj, mapping_mode):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if not isinstance(k, str):
                if mapping_mode & MM_COERCE_KEYS_TO_STRINGS:
                    k = str(k)
                elif mapping_mode & MM_SKIP_NON_STRING_KEYS:
                    continue
                else:
                    raise TypeError("keys must be strings")
            out[k] = _keys(v, mapping_mode)
        return out
    if isinstance(obj, (list, tuple)):
        return [_keys(v, mapping_mode) for v in obj]
    return obj


def dumps(obj, *, skipkeys=False, ensure_ascii=True, write_mode=WM_COMPACT, indent=4, default=None,
          sort_keys=False, number_mode=None, datetime_mode=None, uuid_mode=None, bytes_mode=BM_UTF8,
          iterable_mode=IM_ANY_ITERABLE, mapping_mode=None, allow_nan=None):
    number_mode = NM_NAN if number_mode is None else number_mode
    mapping_mode = (MM_SKIP_NON_STRING_KEYS if skipkeys else MM_NONE) if mapping_mode is None else mapping_mode
    nan_ok = bool(number_mode & NM_NAN) if allow_nan is None else bool(allow_nan)
    pretty = bool(write_mode & WM_PRETTY) or (indent is not None and write_mode not in (WM_COMPACT, None))
    try:
        return json.dumps(_keys(obj, mapping_mode), ensure_ascii=ensure_ascii, allow_nan=nan_ok, default=default,
                          sort_keys=sort_keys or bool(mapping_mode & MM_SORT_KEYS),
                          indent=indent if pretty else None, separators=None if pretty else (",", ":"))
    except ValueError as e:
        raise ValueError(f"Out of range float values are not JSON compliant: {e}") from e


def loads(string, *, object_hook=None, number_mode=None, datetime_mode=None, uuid_mode=None, parse_mode=None,
          allow_nan=None):
    if isinstance(string, (bytes, bytearray)):
        string = string.decode("utf-8")
    if not isinstance(string, str):
        raise TypeError("Expected string or UTF-8 encoded bytes")
    number_mode = NM_NAN if number_mode is None else number_mode
    parse_mode = PM_NONE if parse_mode is None else parse_mode
    if parse_mode & PM_COMMENTS:
        string = _COMMENTS.sub(lambda m: m.group(1) or "", string)
    if parse_mode & PM_TRAILING_COMMAS:
        string = _TRAILING.sub(lambda m: m.group(1) or m.group(2), string)
    nan_ok = bool(number_mode & NM_NAN) if allow_nan is None else bool(allow_nan)

    def _const(name):
        if not nan_ok:
            raise JSONDecodeError(f"Invalid value: {name}")
        return float(name)

    kw = {"object_hook": object_hook, "parse_constant": _const}
    if number_mode & NM_DECIMAL:
        kw["parse_float"] = decimal.Decimal
    try:
        return json.loads(string, **kw)
    except json.JSONDecodeError as e:
        raise JSONDecodeError(str(e)) from e


def dump(obj, stream, *, chunk_size=65536, **kwargs):
    stream.write(dumps(obj, **kwargs))


def load(stream, *, chunk_size=65536, **kwargs):
    return loads(stream.read(), **kwargs)


class Encoder:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def __call__(self, obj, stream=None, **kwargs):
        s = dumps(obj, **{**self.kwargs, **kwargs})
        if stream is None:
            return s
        stream.write(s)
        return None


class Decoder:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def __call__(self, json_data, **kwargs):
        if hasattr(json_data, "read"):
            json_data = json_data.read()
        return loads(json_data, **{**self.kwargs, **kwargs})

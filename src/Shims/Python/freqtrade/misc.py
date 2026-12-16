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
"""freqtrade.misc helpers strategies use."""
from __future__ import annotations

import json
from pathlib import Path


def json_load(datafile):
    return json.load(datafile)


def file_load_json(file):
    with open(file, encoding="utf-8") as f:
        return json.load(f)


def file_dump_json(filename, data, is_zip=False, log=True):
    """writes only inside the run folder (the sandbox refuses other paths)"""
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, default=str)


def pair_to_filename(pair: str) -> str:
    for ch in ["/", " ", ".", "@", "$", "+", ":"]:
        pair = pair.replace(ch, "_")
    return pair


def round_coin_value(value, coin, show_coin_name=True):
    return f"{value:.8f} {coin}" if show_coin_name else f"{value:.8f}"


def deep_merge_dicts(source, destination, allow_null_overrides=True):
    for k, v in source.items():
        if isinstance(v, dict):
            deep_merge_dicts(v, destination.setdefault(k, {}), allow_null_overrides)
        elif v is not None or allow_null_overrides:
            destination[k] = v
    return destination


def safe_value_fallback(obj, key1, key2=None, default_value=None):
    if key1 in obj and obj[key1] is not None:
        return obj[key1]
    if key2 and key2 in obj and obj[key2] is not None:
        return obj[key2]
    return default_value


def plural(num, singular, plural_=None):
    return singular if num in (1, -1) else (plural_ or singular + "s")


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


def shorten_date(_date):
    return _date


def dataframe_to_json(dataframe):
    return dataframe.to_json(orient="split")


def json_to_dataframe(data):
    import pandas as pd
    return pd.read_json(data, orient="split")


def is_file_in_dir(file: Path, directory: Path) -> bool:
    return Path(file).resolve().parent == Path(directory).resolve()

# MIT License
#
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
"""[FORK-NAMES] The price and configuration helpers that scripts written for a widely copied fork of backtrader import;
backtrader itself has no such module. Written from how those scripts use them: load_mt5_csv gives a frame indexed by
time with open, high, low, close, volume and openinterest, augment_mt5_csv_columns adds further columns of the same
file, load_config fills {repo} into the paths of a configuration."""
from __future__ import annotations

import os

import pandas as pd

BARS = ("open", "high", "low", "close", "volume", "openinterest")
OTHER_NAMES = {"tickvol": "tick_volume", "vol": "real_volume", "tickvolume": "tick_volume", "realvolume": "real_volume"}


def _read(filepath, bar_shift_minutes) -> pd.DataFrame:
    """the file's columns in lower case, without MetaTrader's < >, indexed by time (<DATE> <TIME>, or one column)"""
    df = pd.read_csv(filepath, sep="\t")
    if df.shape[1] == 1:            # not tab separated
        df = pd.read_csv(filepath)
    standin = df.attrs.get("ql_standin")
    names = [str(c).strip().strip("<>").lower() for c in df.columns]
    df.columns = [OTHER_NAMES.get(n, n) for n in names]
    stamp = next((n for n in ("datetime", "date", "timestamp", "time") if n in df.columns), df.columns[0])
    text = df[stamp].astype(str)
    if stamp == "date" and "time" in df.columns:
        text = text + " " + df["time"].astype(str)
    df.index = pd.DatetimeIndex(pd.to_datetime(text.str.replace(".", "-", regex=False) if text.str.match(r"\d{4}\.").all()
                                               else text), name="datetime")
    df = df.drop(columns=[c for c in (stamp, "time") if c in df.columns])
    if bar_shift_minutes:
        df.index = df.index + pd.Timedelta(minutes=bar_shift_minutes)
    if "volume" not in df.columns:
        df["volume"] = df["tick_volume"] if "tick_volume" in df.columns else 0
    if "openinterest" not in df.columns:
        df["openinterest"] = 0
    df.attrs["ql_standin"] = standin
    return df


def load_mt5_csv(filepath, fromdate=None, todate=None, bar_shift_minutes=0) -> pd.DataFrame:
    """the bars of a MetaTrader 5 export, or of a CSV with a time column; bar_shift_minutes moves the stamps (the
    length of a bar turns opening into closing times). A file that a runner answers with other bars keeps them all:
    the dates are those of the author's file."""
    df = _read(filepath, bar_shift_minutes)
    if not df.attrs.get("ql_standin"):
        if fromdate is not None:
            df = df[df.index >= pd.Timestamp(fromdate)]
        if todate is not None:
            df = df[df.index <= pd.Timestamp(todate)]
    return df[[c for c in BARS if c in df.columns]].copy()


def augment_mt5_csv_columns(frame, filepath, columns, bar_shift_minutes=0) -> pd.DataFrame:
    """the frame with these further columns of the file (spread, tick_volume, real_volume), 0 where it has none"""
    raw = _read(filepath, bar_shift_minutes)
    out = frame.copy()
    for name in columns:
        out[name] = raw[name].reindex(out.index).fillna(0) if name in raw.columns else 0
    return out


def load_config(config, repo=None):
    """a configuration (a dict, or the path of a YAML file) with {repo} in its texts replaced by the folder repo"""
    if isinstance(config, (str, os.PathLike)):
        import yaml
        with open(config, encoding="utf-8") as f:
            config = yaml.safe_load(f)

    def fill(x):
        if isinstance(x, dict):
            return {k: fill(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return type(x)(fill(v) for v in x)
        return x.replace("{repo}", str(repo)) if isinstance(x, str) and repo is not None else x

    return fill(config)

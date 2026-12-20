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
"""zipline.data.bundles.csvdir: a bundle from a folder of <tframe>/<SYMBOL>.csv files
(columns date, open, high, low, close, volume[, dividend, split])."""
import os

import numpy as np
import pandas as pd

from ...utils.calendar_utils import register_calendar_alias


class CSVDIRBundle:
    def __init__(self, tframes=None, csvdir=None):
        self.tframes = tframes
        self.csvdir = csvdir

    def ingest(self, environ, asset_db_writer, minute_bar_writer, daily_bar_writer, adjustment_writer, calendar,
               start_session, end_session, cache, show_progress, output_dir):
        csvdir_bundle(environ, asset_db_writer, minute_bar_writer, daily_bar_writer, adjustment_writer, calendar,
                      start_session, end_session, cache, show_progress, output_dir, self.tframes, self.csvdir)


def csvdir_equities(tframes=None, csvdir=None):
    return CSVDIRBundle(tframes, csvdir).ingest


def csvdir_bundle(environ, asset_db_writer, minute_bar_writer, daily_bar_writer, adjustment_writer, calendar,
                  start_session, end_session, cache, show_progress, output_dir, tframes=None, csvdir=None):
    if not csvdir:
        csvdir = environ.get("CSVDIR")
        if not csvdir:
            raise ValueError("CSVDIR environment variable is not set")
    if not os.path.isdir(csvdir):
        raise ValueError("%s is not a directory" % csvdir)
    if not tframes:
        tframes = set(["daily", "minute"]).intersection(os.listdir(csvdir))
        if not tframes:
            raise ValueError("'daily' and 'minute' directories not found in '%s'" % csvdir)
    divs_splits = {"divs": pd.DataFrame(columns=["sid", "amount", "ex_date", "record_date", "declared_date",
                                                 "pay_date"]),
                   "splits": pd.DataFrame(columns=["sid", "ratio", "effective_date"])}
    for tframe in tframes:
        ddir = os.path.join(csvdir, tframe)
        symbols = sorted(item.split(".csv")[0] for item in os.listdir(ddir) if ".csv" in item)
        if not symbols:
            raise ValueError("no <symbol>.csv* files found in %s" % ddir)
        dtype = [("start_date", "datetime64[ns]"), ("end_date", "datetime64[ns]"),
                 ("auto_close_date", "datetime64[ns]"), ("symbol", "object")]
        metadata = pd.DataFrame(np.empty(len(symbols), dtype=dtype))
        writer = minute_bar_writer if tframe == "minute" else daily_bar_writer
        writer.write(_pricing_iter(ddir, symbols, metadata, divs_splits, show_progress), show_progress=show_progress)
        metadata["exchange"] = "CSVDIR"
        asset_db_writer.write(equities=metadata)
        divs_splits["divs"]["sid"] = divs_splits["divs"]["sid"].astype(int)
        divs_splits["splits"]["sid"] = divs_splits["splits"]["sid"].astype(int)
        adjustment_writer.write(splits=divs_splits["splits"], dividends=divs_splits["divs"])


def _pricing_iter(csvdir, symbols, metadata, divs_splits, show_progress):
    files = os.listdir(csvdir)
    for sid, symbol in enumerate(symbols):
        try:
            fname = [fname for fname in files if "%s.csv" % symbol in fname][0]
        except IndexError as exc:
            raise ValueError("%s.csv file is not in %s" % (symbol, csvdir)) from exc
        dfr = pd.read_csv(os.path.join(csvdir, fname), parse_dates=[0], index_col=0).sort_index()
        start_date = dfr.index[0]
        end_date = dfr.index[-1]
        ac_date = end_date + pd.Timedelta(days=1)
        metadata.iloc[sid] = start_date, end_date, ac_date, symbol
        if "split" in dfr.columns:
            tmp = 1.0 / dfr[dfr["split"] != 1.0]["split"]
            split = pd.DataFrame(data=tmp.index.tolist(), columns=["effective_date"])
            split["ratio"] = tmp.tolist()
            split["sid"] = sid
            divs_splits["splits"] = pd.concat([divs_splits["splits"], split], ignore_index=True)
        if "dividend" in dfr.columns:
            tmp = dfr[dfr["dividend"] != 0.0]["dividend"]
            div = pd.DataFrame(data=tmp.index.tolist(), columns=["ex_date"])
            div["record_date"] = pd.NaT
            div["declared_date"] = pd.NaT
            div["pay_date"] = pd.NaT
            div["amount"] = tmp.tolist()
            div["sid"] = sid
            divs_splits["divs"] = pd.concat([divs_splits["divs"], div], ignore_index=True)
        yield sid, dfr


from .core import register  # noqa: E402

register("csvdir", csvdir_equities())
register_calendar_alias("CSVDIR", "NYSE")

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
"""zipline.pipeline.engine: computes a pipeline for one session (TradingAlgorithm.pipeline_output) or a range of
sessions (SimplePipelineEngine.run_pipeline). See zipline.pipeline.term [ZIP-PIPE]."""
import numpy as np
import pandas as pd

from .term import BoundColumn, NotSpecified, Term

_FIELDS = ("open", "high", "low", "close", "volume")


class _DayEngine:
    """the values of terms per (session index, asset) from a data portal's daily bars"""

    def __init__(self, data_portal, asset_finder):
        self.portal = data_portal
        self.asset_finder = asset_finder
        self.sessions = data_portal._sessions
        self._memo = {}
        self._raw = {}

    def day_index(self, session):
        day = pd.Timestamp(session)
        if day.tzinfo is not None:
            day = day.tz_convert(None)
        day = day.normalize()
        k = int(self.sessions.searchsorted(day))
        if k >= len(self.sessions) or self.sessions[k] != day:
            k = int(self.sessions.searchsorted(day, side="right"))
        return k

    def alive_assets(self, day):
        """assets with start_date < session <= end_date"""
        if 0 <= day < len(self.sessions):
            session = self.sessions[day]
        else:
            session = self.sessions[-1] + pd.Timedelta(days=day - len(self.sessions) + 1)
        out = []
        finder = self.asset_finder
        for sid in sorted(finder.sids):
            a = finder.retrieve_asset(sid)
            start = pd.Timestamp(a.start_date) if a.start_date is not None else None
            end = pd.Timestamp(a.end_date) if a.end_date is not None else None
            if start is not None and not (start < session):
                continue
            if end is not None and not (session <= end):
                continue
            out.append(a)
        return out

    def alive_mask(self, day, assets):
        return np.ones(len(assets), dtype=bool)

    def _series(self, field, asset):
        key = (field, int(asset))
        got = self._raw.get(key)
        if got is None:
            d = self.portal._d(asset)
            got = d.f["volume"] if field == "volume" else d.f[field]
            self._raw[key] = got
        return got

    def raw_window(self, field, day, assets, length):
        """rows day-length .. day-1 of the daily bars; rows outside the data are nan"""
        out = np.full((length, len(assets)), np.nan)
        lo = day - length
        for j, a in enumerate(assets):
            s = self._series(field, a)
            a0, a1 = max(lo, 0), min(day, len(s))
            if a1 > a0:
                out[a0 - lo:a1 - lo, j] = s[a0:a1]
        return out

    def term_values(self, term, day, assets):
        key = (id(term), day, tuple(int(a) for a in assets))
        got = self._memo.get(key)
        if got is None:
            got = term.values(self, day, assets)
            mask = getattr(term, "mask", NotSpecified)
            if isinstance(mask, Term) and not isinstance(term, BoundColumn):
                m = self.term_values(mask, day, assets).astype(bool)
                if got.dtype.names is None:
                    got = np.where(m, got, np.nan if got.dtype.kind == "f" else (False if got.dtype == bool else -1))
            self._memo[key] = got
        return got

    def frame(self, pipeline, day):
        assets = self.alive_assets(day)
        names = list(pipeline.columns)
        if not assets:
            return pd.DataFrame(columns=names, index=pd.Index([], dtype=object))
        keep = np.ones(len(assets), dtype=bool)
        if pipeline.screen is not None:
            keep = np.asarray(self.term_values(pipeline.screen, day, assets), dtype=bool)
        data = {}
        for name in names:
            v = self.term_values(pipeline.columns[name], day, assets)
            if v.dtype.names is not None:
                v = v[v.dtype.names[0]]
            data[name] = np.asarray(v)[keep]
        index = pd.Index([a for a, k in zip(assets, keep) if k], dtype=object)
        if not len(index):
            return pd.DataFrame(columns=names, index=pd.Index([], dtype=object))
        return pd.DataFrame(data, index=index, columns=names)


def run_pipeline_for_day(algo, pipeline, today):
    engine = getattr(algo, "_pipeline_day_engine", None)
    if engine is None or engine.portal is not algo.data_portal:
        engine = _DayEngine(algo.data_portal, algo.asset_finder)
        algo._pipeline_day_engine = engine
    return engine.frame(pipeline, engine.day_index(today))


class PipelineEngine:
    def run_pipeline(self, pipeline, start_date, end_date, hooks=None):
        raise NotImplementedError("run_pipeline")

    def run_chunked_pipeline(self, pipeline, start_date, end_date, chunksize, hooks=None):
        return self.run_pipeline(pipeline, start_date, end_date, hooks)


class SimplePipelineEngine(PipelineEngine):
    """computes a pipeline over a range of sessions from a loader's daily bar reader"""

    def __init__(self, get_loader, asset_finder, default_domain=None, populate_initial_workspace=None,
                 default_hooks=None):
        self._get_loader = get_loader
        self._finder = asset_finder
        self._domain = default_domain

    def run_pipeline(self, pipeline, start_date, end_date, hooks=None):
        from ..data.data_portal import DataPortal
        from ..utils.calendar_utils import get_calendar
        from .data.equity_pricing import EquityPricing
        loader = self._get_loader(EquityPricing.close)
        reader = getattr(loader, "raw_price_reader", None)
        portal = DataPortal(self._finder, get_calendar("XNYS"), None, equity_daily_reader=reader)
        engine = _DayEngine(portal, self._finder)
        start, end = pd.Timestamp(start_date), pd.Timestamp(end_date)
        if start > end:
            raise ValueError("start_date must be before or equal to end_date \nstart_date=%s, end_date=%s" %
                             (start, end))
        frames = []
        for k, session in enumerate(engine.sessions):
            if start <= session <= end:
                f = engine.frame(pipeline, k)
                f.index = pd.MultiIndex.from_arrays([[session] * len(f), list(f.index)])
                frames.append(f)
        if not frames:
            return pd.DataFrame(columns=list(pipeline.columns))
        return pd.concat(frames)


class NoEngineRegistered(Exception):
    pass


class ExplodingPipelineEngine(PipelineEngine):
    def run_pipeline(self, pipeline, start_date, end_date, hooks=None):
        raise NoEngineRegistered("Attempted to run a pipeline but no pipeline resources were registered.")


__all__ = ["ExplodingPipelineEngine", "PipelineEngine", "SimplePipelineEngine", "run_pipeline_for_day"]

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
"""zipline.assets.assets: the asset finder of a bundle (an in-memory table of the written equities and futures)."""
from abc import ABC
from collections import namedtuple
from numbers import Integral

import numpy as np
import pandas as pd

from ..errors import (MultipleSymbolsFound, SidsNotFound, SymbolNotFound, EquitiesNotFound,
                      FutureContractsNotFound, RootSymbolNotFound, MultipleValuesFoundForSid)  # noqa: F401
from ._assets import Asset, Equity, Future
from .exchange_info import ExchangeInfo

SymbolOwnership = namedtuple("SymbolOwnership", "start end sid symbol")
CONTINUOUS_FUTURE_ROLL_STYLE_IDS = {"calendar": 0, "volume": 1}
CONTINUOUS_FUTURE_ADJUSTMENT_STYLE_IDS = {"add": 0, "mul": 1, None: 2}


def _naive(ts):
    if ts is None or (isinstance(ts, float) and ts != ts):
        return None
    t = pd.Timestamp(ts)
    if t is pd.NaT:
        return None
    return t.tz_convert(None) if t.tzinfo is not None else t


class AssetFinder:
    """lookups of the assets a bundle holds"""

    def __init__(self, engine=None, future_chain_predicates=None):
        self.engine = engine
        self._assets = {}
        self._symbols = {}
        self._exchanges = {}
        self._asset_type_cache = {}

    # ---------------------------------------------------------------- filled by the bundle writer
    def _add_exchanges(self, frame):
        if frame is None:
            return
        for _, row in frame.reset_index(drop=True).iterrows():
            name = row.get("exchange")
            self._exchanges[name] = ExchangeInfo(name, row.get("canonical_name", name), row.get("country_code", "??"))

    def _exchange(self, name):
        if name not in self._exchanges:
            self._exchanges[name] = ExchangeInfo(name, name, "??")
        return self._exchanges[name]

    def _add_equities(self, frame):
        if frame is None or not len(frame):
            return
        frame = frame.copy()
        if "sid" in frame.columns:
            frame = frame.set_index("sid")
        for sid, row in frame.iterrows():
            symbol = row.get("symbol", "")
            symbol = "" if symbol is None or (isinstance(symbol, float) and symbol != symbol) else str(symbol)
            exch = row.get("exchange", None)
            start = _naive(row.get("start_date")) or pd.Timestamp(0)
            end = _naive(row.get("end_date")) or pd.Timestamp.max.floor("D")
            asset = Equity(int(sid), self._exchange(exch), symbol=symbol.upper(),
                           asset_name=row.get("asset_name", "") or "", start_date=start, end_date=end,
                           first_traded=_naive(row.get("first_traded")),
                           auto_close_date=_naive(row.get("auto_close_date")),
                           tick_size=row.get("tick_size", 0.01) if "tick_size" in row else 0.01,
                           multiplier=row.get("multiplier", 1.0) if "multiplier" in row else 1.0)
            self._assets[int(sid)] = asset
            if symbol:
                self._symbols.setdefault(symbol.upper(), []).append(
                    SymbolOwnership(start.value, end.value, int(sid), symbol.upper()))

    def _add_futures(self, frame):
        if frame is None or not len(frame):
            return
        frame = frame.copy()
        if "sid" in frame.columns:
            frame = frame.set_index("sid")
        for sid, row in frame.iterrows():
            self._assets[int(sid)] = Future(
                int(sid), self._exchange(row.get("exchange")), symbol=str(row.get("symbol", "")),
                root_symbol=str(row.get("root_symbol", "")), asset_name=row.get("asset_name", "") or "",
                start_date=_naive(row.get("start_date")), end_date=_naive(row.get("end_date")),
                notice_date=_naive(row.get("notice_date")), expiration_date=_naive(row.get("expiration_date")),
                auto_close_date=_naive(row.get("auto_close_date")), first_traded=_naive(row.get("first_traded")),
                tick_size=row.get("tick_size", 0.001), multiplier=row.get("multiplier", 1.0))

    # ---------------------------------------------------------------- public lookups
    @property
    def sids(self):
        return tuple(sorted(self._assets))

    @property
    def equities_sids(self):
        return tuple(s for s in sorted(self._assets) if isinstance(self._assets[s], Equity))

    @property
    def futures_sids(self):
        return tuple(s for s in sorted(self._assets) if isinstance(self._assets[s], Future))

    def lookup_asset_types(self, sids):
        out = {}
        for sid in sids:
            a = self._assets.get(int(sid))
            out[sid] = None if a is None else ("equity" if isinstance(a, Equity) else "future")
        return out

    def retrieve_asset(self, sid, default_none=False):
        try:
            asset = self._assets[int(sid)]
        except KeyError:
            if default_none:
                return None
            raise SidsNotFound(sids=[sid])
        return asset

    def retrieve_all(self, sids, default_none=False):
        sids = list(sids)
        missing = [s for s in sids if int(s) not in self._assets]
        if missing and not default_none:
            raise SidsNotFound(sids=missing)
        return [self._assets.get(int(s)) for s in sids]

    def retrieve_equities(self, sids):
        sids = list(sids)
        out = {}
        missing = []
        for s in sids:
            a = self._assets.get(int(s))
            if isinstance(a, Equity):
                out[s] = a
            else:
                missing.append(s)
        if missing:
            raise EquitiesNotFound(sids=missing)
        return out

    def retrieve_futures_contracts(self, sids):
        sids = list(sids)
        out = {}
        missing = []
        for s in sids:
            a = self._assets.get(int(s))
            if isinstance(a, Future):
                out[s] = a
            else:
                missing.append(s)
        if missing:
            raise FutureContractsNotFound(sids=missing)
        return out

    def lookup_symbol(self, symbol, as_of_date, fuzzy=False, country_code=None):
        if symbol is None:
            raise TypeError("Cannot lookup asset for symbol of None for as of date %s." % as_of_date)
        key = str(symbol).upper()
        owners = self._symbols.get(key)
        if not owners and fuzzy:
            stripped = key.replace(".", "").replace("_", "").replace("-", "")
            for k, v in self._symbols.items():
                if k.replace(".", "").replace("_", "").replace("-", "") == stripped:
                    owners = v
                    break
        if not owners:
            raise SymbolNotFound(symbol=symbol)
        if as_of_date is None:
            sids = {o.sid for o in owners}
            if len(sids) > 1:
                raise MultipleSymbolsFound(symbol=symbol, options=[self._assets[s] for s in sorted(sids)])
            return self._assets[owners[0].sid]
        when = pd.Timestamp(as_of_date)
        when = (when.tz_convert(None) if when.tzinfo is not None else when).value
        for o in owners:
            if o.start <= when <= o.end:
                return self._assets[o.sid]
        if when > max(o.end for o in owners):
            return self._assets[max(owners, key=lambda o: o.end).sid]
        raise SymbolNotFound(symbol=symbol)

    def lookup_symbols(self, symbols, as_of_date, fuzzy=False, country_code=None):
        return [self.lookup_symbol(s, as_of_date, fuzzy, country_code) for s in symbols]

    def lookup_future_symbol(self, symbol):
        for a in self._assets.values():
            if isinstance(a, Future) and a.symbol == symbol:
                return a
        raise SymbolNotFound(symbol=symbol)

    def create_continuous_future(self, root_symbol, offset, roll_style, adjustment):
        """[ZIP-CONT-FUTURE] a root without future contracts is SymbolNotFound (probe 17: 'ZZ' and the equity
        symbol 'AAA' alike); a continuous future over written contracts is not built by the shim"""
        if not any(isinstance(a, Future) and a.root_symbol == root_symbol for a in self._assets.values()):
            raise SymbolNotFound(symbol=root_symbol)
        raise NotImplementedError("QuantroLean zipline shim: continuous futures over written contracts are not "
                                  "implemented (root %r)" % (root_symbol,))

    def lookup_by_supplementary_field(self, field_name, value, as_of_date):
        raise ValueError("No asset found with %s=%r" % (field_name, value))

    def lookup_generic(self, obj, as_of_date, country_code):
        matches, missing = [], []
        if isinstance(obj, (Asset, Integral, str)):
            try:
                if isinstance(obj, Asset):
                    matches.append(obj)
                elif isinstance(obj, Integral):
                    matches.append(self.retrieve_asset(obj))
                else:
                    matches.append(self.lookup_symbol(obj, as_of_date, country_code=country_code))
            except (SymbolNotFound, SidsNotFound):
                missing.append(obj)
            return matches[0] if matches else None, missing
        for o in obj:
            r, m = self.lookup_generic(o, as_of_date, country_code)
            if r is not None:
                matches.append(r)
            missing.extend(m)
        return matches, missing

    def lifetimes(self, dates, include_start_date, country_codes):
        sids = list(self.sids)
        out = np.zeros((len(dates), len(sids)), dtype=bool)
        for j, sid in enumerate(sids):
            a = self._assets[sid]
            start, end = a.start_date, a.end_date
            for i, d in enumerate(dates):
                d0 = pd.Timestamp(d)
                d0 = d0.tz_convert(None) if d0.tzinfo is not None else d0
                ok_start = start <= d0 if include_start_date else start < d0
                out[i, j] = ok_start and d0 <= end
        return pd.DataFrame(out, index=dates, columns=sids)

    def equities_sids_for_country_code(self, country_code):
        return tuple(s for s in self.equities_sids if self._assets[s].country_code == country_code)

    def get_supplementary_field(self, sid, field_name, as_of_date):
        raise ValueError("No supplementary field %r for sid %r" % (field_name, sid))

    def can_trade(self, *a, **k):
        return True


class AssetConvertible(ABC):
    """the types an asset lookup accepts: Asset, an integer sid, a symbol string"""


for _t in (Asset, Integral, str):
    AssetConvertible.register(_t)


class PricingDataAssociable(ABC):
    """types that pricing data can be looked up for"""


PricingDataAssociable.register(Asset)


class NotAssetConvertible(ValueError):
    pass


def was_active(reference_date_value, asset):
    return asset.start_date.value <= reference_date_value <= asset.end_date.value


def only_active_assets(reference_date_value, assets):
    return [a for a in assets if was_active(reference_date_value, a)]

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
"""zipline.finance.asset_restrictions: assets an algorithm may not trade."""
import abc
from collections import namedtuple
from enum import Enum
from functools import reduce
from operator import and_, or_

import numpy as np
import pandas as pd

Restriction = namedtuple("Restriction", ["asset", "effective_date", "state"])

RESTRICTION_STATES = Enum("RESTRICTION_STATES", ["ALLOWED", "FROZEN"])


class Restrictions(metaclass=abc.ABCMeta):
    @abc.abstractmethod
    def is_restricted(self, assets, dt):
        raise NotImplementedError("is_restricted")

    def __or__(self, other_restriction):
        if isinstance(other_restriction, _UnionRestrictions):
            return other_restriction | self
        return _UnionRestrictions([self, other_restriction])


class _UnionRestrictions(Restrictions):
    def __new__(cls, sub_restrictions):
        sub_restrictions = [r for r in sub_restrictions if not isinstance(r, NoRestrictions)]
        if len(sub_restrictions) == 0:
            return NoRestrictions()
        elif len(sub_restrictions) == 1:
            return sub_restrictions[0]
        new_instance = super().__new__(cls)
        new_instance.sub_restrictions = sub_restrictions
        return new_instance

    def __or__(self, other_restriction):
        if isinstance(other_restriction, _UnionRestrictions):
            new_sub_restrictions = self.sub_restrictions + other_restriction.sub_restrictions
        else:
            new_sub_restrictions = self.sub_restrictions + [other_restriction]
        return _UnionRestrictions(new_sub_restrictions)

    def is_restricted(self, assets, dt):
        if isinstance(assets, (list, tuple, pd.Index, np.ndarray)):
            return reduce(or_, (r.is_restricted(assets, dt) for r in self.sub_restrictions))
        return any(r.is_restricted(assets, dt) for r in self.sub_restrictions)


class NoRestrictions(Restrictions):
    def is_restricted(self, assets, dt):
        if isinstance(assets, (list, tuple, pd.Index, np.ndarray)):
            return pd.Series(index=pd.Index(assets), data=False)
        return False


class StaticRestrictions(Restrictions):
    def __init__(self, restricted_list):
        self._restricted_set = frozenset(restricted_list)

    def is_restricted(self, assets, dt):
        if isinstance(assets, (list, tuple, pd.Index, np.ndarray)):
            return pd.Series(index=pd.Index(assets), data=[a in self._restricted_set for a in assets])
        return assets in self._restricted_set


class HistoricalRestrictions(Restrictions):
    def __init__(self, restrictions):
        self._restrictions_by_asset = {}
        for r in sorted(restrictions, key=lambda r: r.effective_date):
            self._restrictions_by_asset.setdefault(r.asset, []).append(r)

    def is_restricted(self, assets, dt):
        if isinstance(assets, (list, tuple, pd.Index, np.ndarray)):
            return pd.Series(index=pd.Index(assets), data=[self._is_restricted_for_asset(a, dt) for a in assets])
        return self._is_restricted_for_asset(assets, dt)

    def _is_restricted_for_asset(self, asset, dt):
        state = RESTRICTION_STATES.ALLOWED
        for r in self._restrictions_by_asset.get(asset, ()):
            if r.effective_date > dt:
                break
            state = r.state
        return state == RESTRICTION_STATES.FROZEN


class SecurityListRestrictions(Restrictions):
    def __init__(self, security_list_by_dt):
        self.current_securities = security_list_by_dt.current_securities

    def is_restricted(self, assets, dt):
        securities_in_list = self.current_securities(dt)
        if isinstance(assets, (list, tuple, pd.Index, np.ndarray)):
            return pd.Series(index=pd.Index(assets), data=[a in securities_in_list for a in assets])
        return assets in securities_in_list


__all__ = ["Restriction", "RESTRICTION_STATES", "Restrictions", "NoRestrictions", "StaticRestrictions",
           "HistoricalRestrictions", "SecurityListRestrictions", "and_"]

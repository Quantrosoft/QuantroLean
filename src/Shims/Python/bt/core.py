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
"""The tree of a bt strategy: a strategy holds securities and further strategies; every date its algos run once, one after the other, until
one of them returns False. Orders fill at the date's own price. Written from bt's public documentation; checked against sums made by
hand (tests/PythonShims/test_bt.py)."""
from __future__ import annotations

import copy
import math

import numpy as np
import pandas as pd

PAR = 100.0
TOL = 1e-16


def is_zero(x):
    return abs(x) < TOL


class Algo:
    """one step of a strategy: called with the strategy, answers whether the next one may run"""

    def __init__(self, name=None):
        self._name = name

    @property
    def name(self):
        if getattr(self, "_name", None) is None:
            self._name = type(self).__name__
        return self._name

    def __call__(self, target):
        raise NotImplementedError(f"{self.name} not implemented!")


class AlgoStack(Algo):
    """algos in a row until the first that says False; those marked run_always run in any case"""

    def __init__(self, *algos):
        super().__init__()
        self.algos = algos
        self.check_run_always = any(getattr(a, "run_always", False) for a in algos)

    def __call__(self, target):
        go = True
        for a in self.algos:
            if go:
                go = bool(a(target))
            elif getattr(a, "run_always", False):
                a(target)
        return go


class Node:
    def __init__(self, name, parent=None, children=None):
        self.name, self.parent, self.root = name, self, self
        self.children, self._original_children_are_present = {}, bool(children)
        self.now, self._i, self._weight, self._value, self._price = 0, -1, 0.0, 0.0, 0.0
        self.integer_positions = True
        self.fixed_income = False
        if parent is not None:
            self.parent, self.root = parent, parent.root

    def __getitem__(self, name):
        return self.children[name]

    @property
    def full_name(self):
        return self.name if self.parent is self else f"{self.parent.full_name}>{self.name}"

    @property
    def members(self):
        out = [self]
        for c in self.children.values():
            out += c.members
        return out

    @property
    def weight(self):
        return self._weight if self.parent is self else (self.value / self.parent.value if self.parent.value else 0.0)

    notional_weight = weight
    value = property(lambda self: self._value)
    notional_value = value
    price = property(lambda self: self._price)
    stale = False

    def _index(self):
        return self.root._dates[:self.root._i + 1]


class SecurityBase(Node):
    """a holding of one column of the prices"""

    def __init__(self, name, multiplier=1, lazy_add=False):
        super().__init__(name)
        self.multiplier, self.lazy_add = multiplier, lazy_add
        self._position, self._fills, self._coupons = 0.0, [], None

    def _setup(self, parent):
        self.parent, self.root, self.integer_positions = parent, parent.root, parent.integer_positions
        self._column = parent._table.column(self.name)
        n = len(self.root._dates)
        self._positions, self._outlays = np.zeros(n), np.zeros(n)
        self._price = self._column[self.root._i] if self.root._i >= 0 else math.nan
        c = parent.root._extra.get("coupons")
        if c is not None and self.name in c:
            self._coupons = c[self.name].reindex(self.root._dates).fillna(0.0).to_numpy(float)

    def _update(self, i):
        """the value at date number i"""
        p = self._column[i]
        if p == p:
            self._price = p
        elif self._position == 0:
            self._price = p
        else:
            raise Exception(f"Position is open (non-zero: {self._position}) and latest price is NaN for security {self.name} on {self.root._dates[i]}. Cannot update node value.")
        self._positions[i] = self._position
        self._value = self._position * self._price * self.multiplier if self._position else 0.0

    position = property(lambda self: self._position)
    outlay = property(lambda self: self._outlays[self.root._i])
    prices = property(lambda self: pd.Series(self._column[:self.root._i + 1], self._index(), name=self.name))
    positions = property(lambda self: pd.Series(self._positions[:self.root._i + 1], self._index(), name=self.name))
    outlays = property(lambda self: pd.Series(self._outlays[:self.root._i + 1], self._index(), name=self.name))

    @property
    def values(self):
        return pd.Series(np.nan_to_num(self._column[:self.root._i + 1]) * self._positions[:self.root._i + 1] * self.multiplier, self._index(), name=self.name)

    def commission(self, q, p):
        return self.parent.commission_fn(q, p * self.multiplier) if self.parent.commission_fn else 0.0

    def outlay_of(self, q, p=None):
        """what buying q costs with its commission"""
        p = self._price if p is None else p
        return q * p * self.multiplier + self.commission(q, p)

    def allocate(self, amount, update=True):
        """buy for this amount of money (sell, if negative), whole units if the strategy trades those"""
        if is_zero(amount):
            return
        if is_zero(self._price) or self._price != self._price:
            raise Exception(f"Cannot allocate capital to {self.name} because price is {self._price} as of {self.root.now}")
        if amount == -self._value:
            q = -self._position
        else:
            q = amount / (self._price * self.multiplier)
            if self.integer_positions:
                q = math.floor(q) if self._position > 0 or is_zero(self._position) and amount > 0 else math.ceil(q)
        if is_zero(q):
            return
        if q != -self._position and self.parent.commission_fn is not None:
            # less, until the money covers the commission too
            for _ in range(10000):
                over = self.outlay_of(q) - amount
                if over <= 1e-9 * max(abs(amount), 1):
                    break
                step = over / (self._price * self.multiplier)
                q -= math.ceil(step) if self.integer_positions else step
            if is_zero(q):
                return
        self.transact(q, update)

    def transact(self, q, update=True, update_self=True, price=None):
        if is_zero(q) or q != q:
            return
        p = self._price if price is None else price
        fee = self.commission(q, p)
        i = self.root._i
        cost = q * p * self.multiplier
        self._position += q
        if abs(self._position) < 1e-12:
            self._position = 0.0
        self._outlays[i] += cost
        self._positions[i] = self._position
        self._value = self._position * self._price * self.multiplier
        self._fills.append((i, q * self.multiplier, p, fee))
        self.parent._pay(cost + fee, fee)

    def run(self):
        pass


class Security(SecurityBase):
    pass


class CouponPayingSecurity(Security):
    """a holding that pays the column of additional_data["coupons"] on each unit (dividends)"""

    def __init__(self, name, multiplier=1, fixed_income=False, lazy_add=False):
        super().__init__(name, multiplier, lazy_add)
        if fixed_income:
            raise NotImplementedError("fixed income accounts have no data here")


class Table:
    """the prices a strategy sees, by date number"""

    def __init__(self, frame):
        self.frame = frame
        self.columns = {c: frame[c].to_numpy(float) for c in frame.columns}

    def column(self, name):
        if name not in self.columns:
            raise KeyError(name)
        return self.columns[name]


class StrategyBase(Node):
    def __init__(self, name, children=None, parent=None):
        super().__init__(name, parent, children)
        self._given = children
        self._capital = self._flow = self._last_value = self._last_fee = 0.0
        self.commission_fn, self.bankrupt, self._paper, self._extra = None, False, None, {}
        self._price = self._last_price = PAR
        self._names = None
        self._own = {}                  # what a child is made of: name -> a given security
        for c in (children.values() if isinstance(children, dict) else children or []):
            if isinstance(c, str):
                self._own[c] = Security(c, lazy_add=True)
            elif isinstance(c, StrategyBase):
                c = copy.deepcopy(c)
                self.children[c.name] = c
            else:
                self._own[c.name] = copy.deepcopy(c)

    # ---------------------------------------------------------------- before the first date
    def setup(self, universe, **extra):
        self._extra = extra
        self._dates = universe.index
        self._setup(universe)

    def _setup(self, universe):
        n = len(self.root._dates)
        for k in ("_prices", "_values", "_cash", "_fees_paid", "_flows_in"):
            setattr(self, k, np.zeros(n))
        strategies = [c for c in self.children.values() if isinstance(c, StrategyBase)]
        frame = universe
        if self._own or strategies:
            frame = universe[[c for c in universe.columns if c in self._own]]
            missing = [c for c in self._own if c not in universe.columns]
            if missing:
                raise KeyError(f"{missing} not in universe")
        if strategies:
            frame = frame.copy()
            for c in strategies:
                frame[c.name] = np.nan
        self._table = Table(frame)
        self._frame = frame
        self._names = list(frame.columns)
        for c in strategies:
            paper = copy.deepcopy(c)
            paper.parent = paper.root = paper
            paper.commission_fn = c.commission_fn = self.commission_fn
            paper.integer_positions = c.integer_positions = self.integer_positions
            paper.setup(universe, **self.root._extra)
            paper.adjust(1000000)
            c._paper = paper
            c.parent, c.root = self, self.root
            c._setup(universe)
        for name, s in self._own.items():
            if not s.lazy_add:
                self._add(name)

    def _add(self, name):
        s = self._own.get(name)
        s = copy.deepcopy(s) if s is not None else Security(name)
        s._setup(self)
        self.children[name] = s
        return s

    # ---------------------------------------------------------------- money
    capital = property(lambda self: self._capital)
    cash = property(lambda self: pd.Series(self._cash[:self.root._i + 1], self._index()))
    fees = property(lambda self: pd.Series(self._fees_paid[:self.root._i + 1], self._index()))
    flows = property(lambda self: pd.Series(self._flows_in[:self.root._i + 1], self._index()))
    prices = property(lambda self: pd.Series(self._prices[:self.root._i + 1], self._index(), name=self.name))
    values = property(lambda self: pd.Series(self._values[:self.root._i + 1], self._index(), name=self.name))
    securities = property(lambda self: [m for m in self.members if isinstance(m, SecurityBase)])
    data = property(lambda self: self._frame_of_values())

    def _frame_of_values(self):
        return pd.DataFrame({"price": self.prices, "value": self.values, "notional_value": self.values, "cash": self.cash, "fees": self.fees, "flows": self.flows})

    @property
    def value(self):
        return self._capital + sum(c.value for c in self.children.values())

    notional_value = value

    @property
    def price(self):
        self._mark()
        return self._price

    @property
    def universe(self):
        return self._frame.iloc[:self.root._i + 1]

    @property
    def positions(self):
        s = self.securities
        return pd.DataFrame({m.name: m.positions for m in s}, index=self._index())

    @property
    def outlays(self):
        return pd.DataFrame({m.name: m.outlays for m in self.securities}, index=self._index())

    def get_data(self, name):
        return self.root._extra[name]

    def set_commissions(self, fn):
        self.commission_fn = fn
        for c in self.children.values():
            if isinstance(c, StrategyBase):
                c.set_commissions(fn)

    def use_integer_positions(self, integer_positions):
        self.integer_positions = integer_positions
        for c in self.children.values():
            if isinstance(c, StrategyBase):
                c.use_integer_positions(integer_positions)
            else:
                c.integer_positions = integer_positions

    def adjust(self, amount, update=True, flow=True, fee=0.0):
        """money from outside; a flow is no gain: the price goes on from the value after it"""
        self._last_fee += fee
        if not flow:
            self._capital += amount
            return
        if self.root._i < 0:
            self._after_value += amount
        else:
            self._mark()
            self._last_price, self._last_value = self._price, self._value + amount
        self._capital += amount
        self._flow += amount

    def _pay(self, cost, fee=0.0):
        self._capital -= cost
        self._last_fee += fee

    def allocate(self, amount, child=None, update=True):
        if child is not None:
            (self.children.get(child) or self._add(child)).allocate(amount)
            return
        if self.parent is self:                 # the account's own money, spread over what is held
            total = self.value
            for c in list(self.children.values()):
                if total:
                    c.allocate(amount * c.value / total)
            return
        self.parent._pay(amount)
        total = self.value
        shares = [(c, c.value / total) for c in self.children.values()] if total else []
        self.adjust(amount)
        for c, w in shares:
            c.allocate(amount * w)

    def transact(self, q, child=None, update=True):
        if child is not None:
            (self.children.get(child) or self._add(child)).transact(q)
            return
        for c in list(self.children.values()):
            c.transact(q * c.weight)

    def rebalance(self, weight, child, base=float("nan"), update=True):
        """bring a child to a share of base (of the strategy's value, if none is given)"""
        if is_zero(weight):
            if child in self.children:
                self.close(child)
            return
        if base != base:
            base = self.value
        c = self.children.get(child)
        if c is None:
            c = self._add(child)
        c.allocate(weight * base - c.value)

    def close(self, child, update=True):
        c = self.children[child]
        if isinstance(c, StrategyBase):
            c.flatten()
            if c._capital:
                back = c._capital
                c.adjust(-back)
                self._capital += back
        elif c.value and c.value == c.value:
            c.allocate(-c.value)

    def flatten(self):
        for c in list(self.children.values()):
            if isinstance(c, StrategyBase):
                self.close(c.name)
            elif c.position:
                c.transact(-c.position)

    # ---------------------------------------------------------------- one date
    def _begin(self, i, now):
        """the prices of date number i arrive"""
        self._i, self.now = i, now
        self._last_value, self._last_price = self._after_value, self._after_price
        self._flow = self._last_fee = 0.0
        for c in self.children.values():
            if isinstance(c, StrategyBase):
                p = c._paper
                p._step(i, now)
                self._table.columns[c.name][i] = p._price
                self._frame.iat[i, self._names.index(c.name)] = p._price
                c._begin(i, now)
            else:
                c._update(i)
                if c._coupons is not None and c._position:
                    self._capital += c._position * c._coupons[i]
        self._mark()

    _after_value, _after_price = 0.0, PAR

    def _mark(self):
        """value, and the price: an index of the gains, 100 at the start"""
        v = self.value
        base = self._last_value
        if not is_zero(base):
            r = v / base - 1
        elif is_zero(v):
            r = 0.0
        else:
            raise ZeroDivisionError(f"Could not update {self.name} on {self.now}. The last value was {self._last_value}, the current one is {v}.")
        self._value, self._price = v, self._last_price * (1 + r)
        i = self.root._i
        self._prices[i], self._values[i], self._cash[i], self._fees_paid[i], self._flows_in[i] = self._price, v, self._capital, self._last_fee, self._flow

    def _finish(self):
        for c in self.children.values():
            if isinstance(c, StrategyBase):
                c._finish()
            else:
                c._positions[self.root._i] = c._position
        self._mark()
        self._after_value, self._after_price = self._value, self._price

    def _step(self, i, now):
        """a whole date of a root"""
        self._begin(i, now)
        if i and not self.bankrupt:
            self.run()
            if self.value < 0 and not self.bankrupt:
                self.bankrupt = True
                self.flatten()
        self._finish()

    def update(self, date=None, data=None, inow=None):
        self._mark()

    def run(self):
        raise NotImplementedError

    # ---------------------------------------------------------------- afterwards
    def get_transactions(self):
        rows = {}
        for s in self.securities:
            for i, q, p, _ in s._fills:
                rows.setdefault((i, s.name), []).append((q, p))
        keys = sorted(rows)
        d = self.root._dates
        return pd.DataFrame({"price": [sum(q * p for q, p in rows[k]) / (sum(q for q, _ in rows[k]) or 1) for k in keys], "quantity": [sum(q for q, _ in rows[k]) for k in keys]},
                            index=pd.MultiIndex.from_tuples([(d[i], n) for i, n in keys], names=["Date", "Security"]))


class Strategy(StrategyBase):
    """a strategy made of algos"""

    def __init__(self, name, algos=None, children=None, parent=None):
        super().__init__(name, children=children, parent=parent)
        self.stack = AlgoStack(*(algos or []))
        self.temp, self.perm = {}, {}

    def run(self):
        self.temp = {}
        self.stack(self)
        for c in list(self.children.values()):
            c.run()


def _no_data(name):
    def __init__(self, *a, **k):
        raise NotImplementedError(f"bt.{name}: fixed income has no data here")
    return type(name, (Strategy if "Strategy" in name else Security,), {"__init__": __init__})


FixedIncomeStrategy, FixedIncomeSecurity, HedgeSecurity, CouponPayingHedgeSecurity = map(_no_data, ("FixedIncomeStrategy", "FixedIncomeSecurity", "HedgeSecurity", "CouponPayingHedgeSecurity"))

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
"""vbt.Portfolio: build a portfolio from signals, orders or a holding, and read its values, records and ratios.

Columns of the inputs are columns of the portfolio; with group_by the columns of a group are reported together
(value, returns and ratios per group), and with cash_sharing they also trade from one cash balance."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from .. import _metrics as M
from .._plotting import empty_figure
from .._settings import settings
from .._wrap import FREQ_ERROR, Wrapper, broadcast, to_timedelta
from . import _sim
from .records import Drawdowns, Orders, Positions, Trades, drawdown_records, exit_trades

ORDER_COLS = ["id", "col", "idx", "size", "price", "fees", "side"]


def _cfg(name, value):
    return settings["portfolio"][name] if value is None else value


def _seed(seed):
    """vectorbt's from_signals / from_orders: a seed (or settings['portfolio']['seed']) seeds Python's random, numpy's
    global generator and the random-signal generator before the simulation"""
    seed = _cfg("seed", seed)
    if seed is not None:
        from ..utils.random_ import set_seed
        set_seed(seed)


_STOP_EXIT = {"stoplimit": 0, "stopmarket": 1, "price": 2, "close": 3}


def _stop_exit_codes(v):
    """stop_exit_price (StopExitPrice names or numbers, one or per element) as the numbers of vectorbt's enum"""
    def one(x):
        if isinstance(x, str):
            key = x.lower().replace("_", "")
            if key not in _STOP_EXIT:
                raise ValueError(f"StopExitPrice '{x}' not supported")
            return _STOP_EXIT[key]
        return int(x)
    if isinstance(v, (str, int, np.integer)):
        return one(v)
    return np.vectorize(one, otypes=[int])(np.asarray(v, dtype=object))


def _size_type(v):
    if isinstance(v, str):
        key = v.lower().replace("_", "")
        if key not in _sim.SIZE_TYPES:
            raise ValueError(f"Size type '{v}' not supported")
        return _sim.SIZE_TYPES[key]
    return int(v)


_CALL_SEQ = {"default": 0, "reversed": 1, "random": 2, "auto": 3}


def _call_seq(v):
    """call_seq as vectorbt's CallSeqType number: 'default', 'reversed' and 'auto' are simulated; 'random' and an
    explicit order per element are not (never silently replaced by another order)"""
    if v is None:
        return 0
    if isinstance(v, str):
        key = v.lower()
        if key not in _CALL_SEQ:
            raise ValueError(f"CallSeqType '{v}' not supported")
        k = _CALL_SEQ[key]
    elif np.ndim(v) == 0:
        k = int(v)
    else:
        raise NotImplementedError("call_seq as an array is not supported by the shim")
    if k == 2:
        raise NotImplementedError("call_seq='random' is not supported by the shim")
    return k


def _per_element(v, conv):
    """an enum input (one value, or one per element: list, array, Series, DataFrame) as its numbers, the container
    kept so that broadcast aligns it like the other inputs"""
    if isinstance(v, (pd.Series, pd.DataFrame)):
        return v.map(conv)
    if isinstance(v, (list, tuple, np.ndarray)):
        return np.vectorize(conv, otypes=[int])(np.asarray(v, dtype=object))
    return conv(v)


def _direction(v):
    if isinstance(v, str):
        return {"longonly": "longonly", "shortonly": "shortonly", "both": "both", "all": "both"}[
            v.lower().replace("_", "")]
    return {0: "longonly", 1: "shortonly", 2: "both"}.get(int(v), "both")


def _groups(columns, group_by):
    """(list of column-position lists, group labels or None)"""
    m = len(columns)
    if group_by is None or group_by is False:
        return [[c] for c in range(m)], None
    if group_by is True:
        return [list(range(m))], pd.Index(["group"], name="group")
    if isinstance(group_by, (int, str)) and isinstance(columns, pd.MultiIndex):
        keys = columns.get_level_values(group_by)
    elif isinstance(group_by, (list, tuple)) and isinstance(columns, pd.MultiIndex) and all(
            isinstance(g, (int, str)) and (g in columns.names or isinstance(g, int)) for g in group_by) and \
            len(group_by) < m:
        keys = pd.MultiIndex.from_arrays([columns.get_level_values(g) for g in group_by])
    else:
        keys = pd.Index(list(group_by))
    labels = pd.Index(pd.unique(np.asarray(keys, dtype=object) if not isinstance(keys, pd.MultiIndex) else keys))
    groups = [[c for c in range(m) if keys[c] == lab] for lab in labels]
    return groups, labels


def select_columns(wrapper: Wrapper, key):
    """the wrapper of the selected columns and their positions"""
    cols = wrapper.columns
    if isinstance(key, (int, np.integer)) and key not in cols:
        pos = [int(key)]
    elif isinstance(key, slice):
        pos = list(range(len(cols)))[key]
    elif isinstance(key, (list, np.ndarray, pd.Index)) and not isinstance(key, tuple):
        pos = [cols.get_loc(k) for k in key]
    else:
        loc = cols.get_loc(key)
        if isinstance(loc, slice):
            pos = list(range(len(cols)))[loc]
        elif isinstance(loc, np.ndarray):
            pos = list(np.flatnonzero(loc))
        else:
            pos = [int(loc)]
    single = len(pos) == 1 and not isinstance(key, (list, np.ndarray, pd.Index, slice))
    new_cols = cols[pos]
    if single:
        return Wrapper(wrapper.index, new_cols, 1, name=new_cols[0], freq=wrapper._freq), pos
    if isinstance(new_cols, pd.MultiIndex) and isinstance(key, (str, int, np.integer)) and key in cols.levels[0]:
        new_cols = new_cols.droplevel(0)
    return Wrapper(wrapper.index, new_cols, 2, freq=wrapper._freq), pos


class _Indexer:
    def __init__(self, pf, by_label):
        self.pf, self.by_label = pf, by_label

    def __getitem__(self, key):
        if isinstance(key, tuple) and len(key) == 2 and isinstance(key[0], slice) and key[0] == slice(None):
            key = key[1]
        if not self.by_label:
            cols = self.pf.wrapper.columns
            key = cols[key] if not isinstance(key, (list, np.ndarray)) else [cols[k] for k in key]
        return self.pf[key]


def _reject_all(reject_prob, raise_reject) -> bool:
    """as vectorbt's execute_order_nb: reject_prob lies in [0, 1]; 1 rejects every order, which leaves cash and
    positions as if no order was given; between 0 and 1 the original draws per order with numba's generator"""
    if reject_prob is None:
        return False
    rp = np.asarray(reject_prob, dtype=float)
    if not np.all(np.isfinite(rp)) or np.any(rp < 0) or np.any(rp > 1):
        raise ValueError("order.reject_prob must be between 0 and 1")
    if np.all(rp == 0):
        return False
    if np.all(rp == 1) and not raise_reject:
        return True
    raise NotImplementedError("reject_prob between 0 and 1 (random order rejections) or with raise_reject is not "
                              "simulated by the shim")


class Portfolio:
    """a simulated portfolio: orders per column, cash per column (or group with cash sharing)"""

    def __init__(self, wrapper: Wrapper, close: np.ndarray, orders: pd.DataFrame, init_cash, groups, group_labels,
                 cash_sharing: bool, freq=None, call_seq=None):
        self.wrapper = wrapper
        self._close = close
        self._orders = orders
        self._groups = groups
        self._group_labels = group_labels
        self.cash_sharing = cash_sharing
        self._init_group = np.asarray(init_cash, dtype=float)
        self._freq = freq if freq is not None else settings["portfolio"].get("freq")
        self.wrapper._freq = self._freq
        self.call_seq = call_seq
        self._cache = {}

    # ------------------------------------------------------------------------------------------ construction
    @classmethod
    def from_signals(cls, close, entries=None, exits=None, short_entries=None, short_exits=None, size=None,
                     size_type=None, price=None, fees=None, fixed_fees=None, slippage=None, min_size=None,
                     max_size=None, size_granularity=None, reject_prob=None, lock_cash=None, allow_partial=None,
                     raise_reject=None, log=None, accumulate=None, upon_long_conflict=None, upon_short_conflict=None,
                     upon_dir_conflict=None, upon_opposite_entry=None, direction=None, val_price=None, open=None,
                     high=None, low=None, sl_stop=None, sl_trail=None, tp_stop=None, stop_entry_price=None,
                     stop_exit_price=None, upon_stop_exit=None, upon_stop_update=None, init_cash=None,
                     cash_sharing=None, call_seq=None, group_by=None, freq=None, seed=None, **kwargs):
        _seed(seed)
        for name in ("signal_func_nb", "adjust_sl_func_nb", "adjust_tp_func_nb"):
            if kwargs.get(name) is not None:  # a numba callback decides per bar: not simulated here, never ignored
                raise NotImplementedError(f"from_signals({name}=...): callbacks per bar are not supported by the shim")
        if isinstance(close, Portfolio):
            close = close.close
        if hasattr(close, "get") and not isinstance(close, (pd.Series, pd.DataFrame, dict)):
            close = close.get("Close")
        more = kwargs.pop("_more_stops", None)      # [MORE-STOPS] of vectorbtpro
        ls_mode = short_entries is not None or short_exits is not None
        if entries is None:  # vectorbt: buy and hold only when no signal at all is given
            entries = exits is None and not ls_mode
        if exits is None:
            exits = False
        if direction is not None and ls_mode:
            warnings.warn("direction has no effect if short_entries and short_exits are set", stacklevel=2)
        direction = _direction(_cfg("signal_direction", direction))
        if ls_mode:
            le, lx = entries, exits
            se = False if short_entries is None else short_entries
            sx = False if short_exits is None else short_exits
        elif direction == "longonly":
            le, lx, se, sx = entries, exits, False, False
        elif direction == "shortonly":
            le, lx, se, sx = False, False, entries, exits
        else:
            le, lx, se, sx = entries, False, exits, False
        nan = np.nan
        arrs, wrapper = broadcast(close, le, lx, se, sx, _cfg("size", size), _cfg("fees", fees),
                                  _cfg("fixed_fees", fixed_fees), _cfg("slippage", slippage),
                                  _cfg("min_size", min_size), _cfg("max_size", max_size),
                                  _cfg("size_granularity", size_granularity), _cfg("sl_stop", sl_stop),
                                  _cfg("tp_stop", tp_stop), _cfg("sl_trail", sl_trail),
                                  nan if open is None else open, nan if high is None else high,
                                  nan if low is None else low, np.inf if price is None else price,
                                  _stop_exit_codes(_cfg("stop_exit_price", stop_exit_price)),
                                  _cfg("val_price", val_price))
        (c, le, lx, se, sx, sz, fe, ff, sl, mn, mx, gr, sls, tps, trl, o, h, lo, pr, sep, vp) = arrs
        if _reject_all(reject_prob, raise_reject):  # every order rejected: no signal reaches the book
            le, lx, se, sx = (np.zeros(np.shape(x), dtype=bool) for x in (le, lx, se, sx))
        c_raw = np.asarray(c, dtype=float)
        if more is not None:
            more = [np.asarray(x, dtype=float) for x in broadcast(close, *more)[0][1:]]
            more = [np.broadcast_to(x, c_raw.shape) for x in more]
        c = _fill_close(c_raw)
        pr = _order_price(pr, c_raw, o)
        if _cfg("cash_sharing", cash_sharing) and group_by is None:  # vectorbt: cash sharing groups all columns
            group_by = True
        groups, labels = _groups(wrapper.columns, group_by)
        cs = bool(_cfg("cash_sharing", cash_sharing)) and labels is not None
        init = _init_cash(_cfg("init_cash", init_cash), groups, cs)
        conflicts = (_cfg("upon_long_conflict", upon_long_conflict), _cfg("upon_short_conflict", upon_short_conflict),
                     _cfg("upon_dir_conflict", upon_dir_conflict))
        conflicts = tuple(str(x).lower() if isinstance(x, str) else {0: "ignore", 1: "entry", 2: "exit"}.get(x, "ignore")
                          for x in conflicts)
        opp = _cfg("upon_opposite_entry", upon_opposite_entry)
        opp = opp.lower() if isinstance(opp, str) else {0: "ignore", 1: "close", 2: "closereduce", 3: "reverse",
                                                         4: "reversereduce"}.get(opp, "reversereduce")
        sim_groups = groups if cs else [[k] for k in range(len(wrapper.columns))]
        sim_init = init if cs else _per_col_init(init, groups, len(wrapper.columns))
        orders = _sim.simulate_signals(sim_groups, sim_init, cs, c, pr, o.astype(float), h.astype(float),
                                       lo.astype(float), le.astype(bool), lx.astype(bool), se.astype(bool),
                                       sx.astype(bool), sz.astype(float), _size_type(_cfg("size_type", size_type)),
                                       fe.astype(float), ff.astype(float), sl.astype(float), mn.astype(float),
                                       mx.astype(float), gr.astype(float), sls.astype(float), tps.astype(float),
                                       trl.astype(bool), _cfg("accumulate", accumulate), conflicts, opp,
                                       bool(_cfg("allow_partial", allow_partial)), stop_exit=sep.astype(int),
                                       close_raw=c_raw, val_price=vp.astype(float),
                                       lock_cash=bool(_cfg("lock_cash", lock_cash)),
                                       call_seq=_call_seq(_cfg("call_seq", call_seq)), more_stops=more)
        return cls(wrapper, c_raw, _orders_frame(orders), init, groups, labels, cs, freq)

    @classmethod
    def from_orders(cls, close, size=None, size_type=None, direction=None, price=None, fees=None, fixed_fees=None,
                    slippage=None, min_size=None, max_size=None, size_granularity=None, reject_prob=None,
                    lock_cash=None, allow_partial=None, raise_reject=None, log=None, val_price=None, init_cash=None,
                    cash_sharing=None, call_seq=None, group_by=None, freq=None, seed=None, **kwargs):
        _seed(seed)
        if hasattr(close, "get") and not isinstance(close, (pd.Series, pd.DataFrame, dict)):
            close = close.get("Close")
        # size_type and direction may be given per element (a list per column, a Series, a DataFrame), as in vectorbt:
        # as their enum numbers they are broadcast with the other inputs
        st = _per_element(_cfg("size_type", size_type), _size_type)
        d = _per_element(_cfg("order_direction", direction), lambda v: _sim.direction_code(_direction(v)))
        arrs, wrapper = broadcast(close, _cfg("size", size), _cfg("fees", fees), _cfg("fixed_fees", fixed_fees),
                                  _cfg("slippage", slippage), _cfg("min_size", min_size), _cfg("max_size", max_size),
                                  _cfg("size_granularity", size_granularity), np.inf if price is None else price,
                                  _cfg("val_price", val_price), st, d)
        c, sz, fe, ff, sl, mn, mx, gr, pr, vp, st, d = arrs
        if _reject_all(reject_prob, raise_reject):  # every order rejected: no order reaches the book
            sz = np.full(np.shape(sz), np.nan)
        c_raw = np.asarray(c, dtype=float)
        c = _fill_close(c_raw)
        pr = _order_price(pr, c_raw, None)
        if _cfg("cash_sharing", cash_sharing) and group_by is None:  # vectorbt: cash sharing groups all columns
            group_by = True
        groups, labels = _groups(wrapper.columns, group_by)
        cs = bool(_cfg("cash_sharing", cash_sharing)) and labels is not None
        init = _init_cash(_cfg("init_cash", init_cash), groups, cs)
        sim_groups = groups if cs else [[k] for k in range(len(wrapper.columns))]
        sim_init = init if cs else _per_col_init(init, groups, len(wrapper.columns))
        orders = _sim.simulate_orders(sim_groups, sim_init, c, pr, sz.astype(float), st.astype(int), d.astype(int),
                                      fe.astype(float),
                                      ff.astype(float), sl.astype(float), mn.astype(float), mx.astype(float),
                                      gr.astype(float), bool(_cfg("allow_partial", allow_partial)), cash_sharing=cs,
                                      val_price=vp.astype(float), close_raw=c_raw,
                                      lock_cash=bool(_cfg("lock_cash", lock_cash)),
                                      call_seq=_call_seq(_cfg("call_seq", call_seq)))
        return cls(wrapper, c_raw, _orders_frame(orders), init, groups, labels, cs, freq)

    @classmethod
    def from_holding(cls, close, **kwargs):
        kwargs.setdefault("accumulate", False)
        return cls.from_signals(close, entries=True, exits=False, **kwargs)

    @classmethod
    def from_random_signals(cls, close, n=None, prob=None, entry_prob=None, exit_prob=None, param_product=False,
                            seed=None, run_kwargs=None, **kwargs):
        """random entries and exits as vectorbt draws them (vbt.RANDNX with n, vbt.RPROBNX with the probabilities),
        one column per parameter value stacked on close's columns, then from_signals"""
        from ..signals import RANDNX, RPROBNX
        if not isinstance(close, (pd.Series, pd.DataFrame)):
            a = np.asarray(close)
            close = pd.Series(a) if a.ndim == 1 else pd.DataFrame(a)
        entry_prob = prob if entry_prob is None else entry_prob
        exit_prob = prob if exit_prob is None else exit_prob
        seed = _cfg("seed", seed)
        cols = close.columns if isinstance(close, pd.DataFrame) else pd.Index([close.name])
        run = dict(input_shape=close.shape, input_index=close.index, input_columns=cols, seed=seed,
                   **(run_kwargs or {}))
        if n is not None and (entry_prob is not None or exit_prob is not None):
            raise ValueError("Either n or entry_prob and exit_prob should be set")
        if n is not None:
            r = RANDNX.run(n=n, **run)
        elif entry_prob is not None and exit_prob is not None:
            r = RPROBNX.run(entry_prob=entry_prob, exit_prob=exit_prob, param_product=param_product, **run)
        else:
            raise ValueError("At least n or entry_prob and exit_prob should be set")
        return cls.from_signals(close, r.entries, r.exits, seed=seed, **kwargs)

    @classmethod
    def from_order_func(cls, *args, **kwargs):
        raise NotImplementedError("Portfolio.from_order_func (numba callbacks) is not part of QuantroLean's vectorbt")

    @classmethod
    def from_def_order_func(cls, *args, **kwargs):
        raise NotImplementedError("Portfolio.from_def_order_func is not part of QuantroLean's vectorbt")

    @classmethod
    def from_weights(cls, close, weights, **kwargs):
        kwargs.setdefault("size_type", "targetpercent")
        return cls.from_orders(close, weights, **kwargs)

    # ------------------------------------------------------------------------------------------ selection
    def __getitem__(self, key):
        if self._group_labels is not None:
            gi = list(self._group_labels).index(key) if key in list(self._group_labels) else int(key)
            pos = self._groups[gi]
            w2 = Wrapper(self.wrapper.index, self.wrapper.columns[pos], 2 if len(pos) > 1 else 1,
                         name=self.wrapper.columns[pos[0]] if len(pos) == 1 else None, freq=self._freq)
            groups = [list(range(len(pos)))]
            labels = pd.Index([self._group_labels[gi]])
            init = self._init_group[[gi]]
        else:
            w2, pos = select_columns(self.wrapper, key)
            groups, labels = [[k] for k in range(len(pos))], None
            init = self._init_group[pos]
        o = self._orders[self._orders["col"].isin(pos)].copy()
        remap = {p: i for i, p in enumerate(pos)}
        o["col"] = o["col"].map(remap)
        o["id"] = np.arange(len(o))
        return Portfolio(w2, self._close[:, pos], o.reset_index(drop=True), init, groups, labels,
                         self.cash_sharing, self._freq)

    @property
    def iloc(self):
        return _Indexer(self, False)

    @property
    def loc(self):
        return _Indexer(self, True)

    def select_one(self, column=None, **kwargs):
        return self[column] if column is not None else self

    # ------------------------------------------------------------------------------------------ helpers
    @property
    def _grouped(self):
        return self._group_labels is not None

    @property
    def _out_wrapper(self):
        if self._grouped:
            return Wrapper(self.wrapper.index, self._group_labels, 1 if len(self._group_labels) == 1 else 2,
                           name=self._group_labels[0], freq=self._freq)
        return self.wrapper

    @property
    def _group_map(self):
        if not self._grouped:
            return None
        gm = np.zeros(len(self.wrapper.columns), dtype=int)
        for g, cols in enumerate(self._groups):
            gm[cols] = g
        return gm

    def _w(self, group_by=None):
        if group_by is False and self._grouped:
            return self.wrapper
        return self._out_wrapper

    @property
    def freq(self):
        return self.wrapper.freq

    @property
    def close(self):
        return self.wrapper.wrap(self._close)

    @property
    def orders(self):
        return Orders(self.wrapper, self._orders, self._close, self._group_map, self._out_wrapper)

    def get_orders(self, *a, **k):
        return self.orders

    @property
    def trades(self):
        tt = settings["portfolio"].get("trades_type", "exittrades")
        if str(tt).lower().replace("_", "") == "entrytrades":
            return self.entry_trades
        return self.exit_trades

    def get_trades(self, *a, **k):
        return self.trades

    @property
    def exit_trades(self):
        if "trades" not in self._cache:
            self._cache["trades"] = exit_trades(self._orders, self._close, len(self.wrapper.columns))
        return Trades(self.wrapper, self._cache["trades"], self._close, self._group_map, self._out_wrapper)

    def get_exit_trades(self, *a, **k):
        return self.exit_trades

    @property
    def entry_trades(self):
        return self.positions

    def get_entry_trades(self, *a, **k):
        return self.entry_trades

    @property
    def positions(self):
        if "positions" not in self._cache:
            self._cache["positions"] = exit_trades(self._orders, self._close, len(self.wrapper.columns), True)
        return Positions(self.wrapper, self._cache["positions"], self._close, self._group_map, self._out_wrapper)

    def get_positions(self, *a, **k):
        return self.positions

    @property
    def drawdowns(self):
        return Drawdowns(self._out_wrapper, drawdown_records(self._value2d()), self._close)

    def get_drawdowns(self, *a, **k):
        return self.drawdowns

    @property
    def logs(self):
        return Orders(self.wrapper, self._orders.iloc[0:0], self._close)

    # ------------------------------------------------------------------------------------------ series
    def _flows(self):
        if "flows" in self._cache:
            return self._cache["flows"]
        n, m = self._close.shape
        size = np.zeros((n, m))
        cash = np.zeros((n, m))
        fees = np.zeros((n, m))
        o = self._orders
        if len(o):
            sgn = np.where(o["side"].to_numpy() == 0, 1.0, -1.0)
            idx, col = o["idx"].to_numpy(), o["col"].to_numpy()
            s = o["size"].to_numpy() * sgn
            np.add.at(size, (idx, col), s)
            np.add.at(cash, (idx, col), -s * o["price"].to_numpy() - o["fees"].to_numpy())
            np.add.at(fees, (idx, col), o["fees"].to_numpy())
        self._cache["flows"] = (size, cash, fees)
        return self._cache["flows"]

    def _assets2d(self):
        return np.cumsum(self._flows()[0], axis=0)

    def _col_init(self):
        return _per_col_init(self._init_group, self._groups, len(self.wrapper.columns)) if not self.cash_sharing \
            else None

    def _cash2d(self, grouped=True):
        flow = np.cumsum(self._flows()[1], axis=0)
        if self.cash_sharing and grouped:
            return np.stack([self._init_group[g] + flow[:, cols].sum(axis=1)
                             for g, cols in enumerate(self._groups)], axis=1)
        if self.cash_sharing:
            return flow
        init = self._col_init()
        c = init[None, :] + flow
        if self._grouped and grouped:
            return np.stack([c[:, cols].sum(axis=1) for cols in self._groups], axis=1)
        return c

    def _filled_close(self):
        """close forward- then backward-filled, as vectorbt's get_filled_close (fillna_close)"""
        if "filled_close" not in self._cache:
            c = np.asarray(self._close, dtype=float)
            if np.isnan(c).any():
                c = pd.DataFrame(c).ffill().bfill().to_numpy()
            self._cache["filled_close"] = c
        return self._cache["filled_close"]

    def _asset_value2d(self, grouped=True):
        assets = self._assets2d()
        av = np.where(assets == 0, 0.0, assets * self._filled_close())  # no position: 0 even where close is NaN
        if self._grouped and grouped:
            return np.stack([av[:, cols].sum(axis=1) for cols in self._groups], axis=1)
        return av

    def _value2d(self):
        if "value" not in self._cache:
            self._cache["value"] = self._cash2d() + self._asset_value2d()
        return self._cache["value"]

    def _init2d(self):
        if self._grouped:
            return self._init_group
        return self._col_init()

    def value(self, *a, group_by=None, **k):
        return self._w(group_by).wrap(self._value2d())

    def cash(self, *a, group_by=None, free=True, **k):
        return self._w(group_by).wrap(self._cash2d(grouped=group_by is not False))

    def assets(self, *a, **k):
        return self.wrapper.wrap(self._assets2d())

    def asset_value(self, *a, group_by=None, **k):
        return self._w(group_by).wrap(self._asset_value2d(grouped=group_by is not False))

    def asset_flow(self, *a, **k):
        return self.wrapper.wrap(self._flows()[0])

    def cash_flow(self, *a, group_by=None, **k):
        f = self._flows()[1]
        if self._grouped and group_by is not False:
            f = np.stack([f[:, cols].sum(axis=1) for cols in self._groups], axis=1)
        return self._w(group_by).wrap(f)

    def position_mask(self, *a, **k):
        return self.wrapper.wrap(self._assets2d() != 0)

    def position_coverage(self, *a, **k):
        return self.wrapper.wrap_reduced((self._assets2d() != 0).mean(axis=0))

    def gross_exposure(self, *a, **k):
        v = self._value2d()
        with np.errstate(divide="ignore", invalid="ignore"):
            return self._out_wrapper.wrap(np.abs(self._asset_value2d()) / v)

    def net_exposure(self, *a, **k):
        return self.gross_exposure()

    @property
    def init_cash(self):
        return self._out_wrapper.wrap_reduced(self._init2d(), name="init_cash")

    def get_init_cash(self, *a, **k):
        return self.init_cash

    def final_value(self, *a, **k):
        return self._out_wrapper.wrap_reduced(self._value2d()[-1], name="final_value")

    def total_profit(self, *a, **k):
        return self._out_wrapper.wrap_reduced(self._value2d()[-1] - self._init2d(), name="total_profit")

    def returns(self, *a, **k):
        return self._out_wrapper.wrap(M.returns_from_value(self._value2d(), self._init2d()))

    def asset_returns(self, *a, **k):
        return self.returns()

    def cumulative_returns(self, *a, **k):
        return self._out_wrapper.wrap(self._value2d() / self._init2d()[None, :] - 1.0)

    def total_return(self, *a, **k):
        return self._out_wrapper.wrap_reduced(self._value2d()[-1] / self._init2d() - 1.0, name="total_return")

    def drawdown(self, *a, **k):
        v = self._value2d()
        with np.errstate(divide="ignore", invalid="ignore"):
            return self._out_wrapper.wrap(v / np.fmax.accumulate(v, axis=0) - 1.0)

    def max_drawdown(self, *a, **k):
        return self._out_wrapper.wrap_reduced(M.max_drawdown_from_value(self._value2d()), name="max_drawdown")

    def benchmark_value(self, *a, **k):
        c = self._filled_close()
        first = np.array([c[np.flatnonzero(~np.isnan(c[:, j]))[0], j] if np.any(~np.isnan(c[:, j])) else np.nan
                          for j in range(c.shape[1])])
        bv = c / first[None, :] * _per_col_init(self._init_group, self._groups, c.shape[1])[None, :] \
            if not self.cash_sharing else c / first[None, :]
        if self._grouped:
            bv = np.stack([bv[:, cols].mean(axis=1) for cols in self._groups], axis=1)
        return self._out_wrapper.wrap(bv)

    def benchmark_returns(self, *a, **k):
        bv = self.benchmark_value().to_numpy()
        bv = bv[:, None] if bv.ndim == 1 else bv
        return self._out_wrapper.wrap(M.returns_from_value(bv, bv[0]))

    def total_benchmark_return(self, *a, **k):
        bv = self.benchmark_value().to_numpy()
        bv = bv[:, None] if bv.ndim == 1 else bv
        return self._out_wrapper.wrap_reduced(bv[-1] / bv[0] - 1.0, name="total_benchmark_return")

    # ------------------------------------------------------------------------------------------ ratios
    def _af(self, year_freq=None):
        return M.ann_factor(self.wrapper.freq, year_freq)

    def _r(self):
        return M.returns_from_value(self._value2d(), self._init2d())

    def sharpe_ratio(self, *a, risk_free=0.0, year_freq=None, ddof=1, **k):
        return self._out_wrapper.wrap_reduced(M.sharpe(self._r(), self._af(year_freq), risk_free, ddof),
                                              name="sharpe_ratio")

    def sortino_ratio(self, *a, required_return=0.0, year_freq=None, **k):
        return self._out_wrapper.wrap_reduced(M.sortino(self._r(), self._af(year_freq), required_return),
                                              name="sortino_ratio")

    def calmar_ratio(self, *a, year_freq=None, **k):
        return self._out_wrapper.wrap_reduced(M.calmar(self._r(), self._af(year_freq)), name="calmar_ratio")

    def omega_ratio(self, *a, risk_free=0.0, required_return=0.0, year_freq=None, **k):
        return self._out_wrapper.wrap_reduced(M.omega(self._r(), self._af(year_freq), risk_free, required_return),
                                              name="omega_ratio")

    def annualized_return(self, *a, year_freq=None, **k):
        return self._out_wrapper.wrap_reduced(M.annualized_return(self._r(), self._af(year_freq)),
                                              name="annualized_return")

    def annualized_volatility(self, *a, year_freq=None, ddof=1, **k):
        return self._out_wrapper.wrap_reduced(M.annualized_volatility(self._r(), self._af(year_freq), ddof),
                                              name="annualized_volatility")

    def deflated_sharpe_ratio(self, *a, **k):
        return self.sharpe_ratio()

    def information_ratio(self, *a, **k):
        r = self._r()
        b = self.benchmark_returns().to_numpy()
        b = b[:, None] if b.ndim == 1 else b
        x = r - b
        with np.errstate(divide="ignore", invalid="ignore"):
            v = M._nanmean(x) / M._nanstd(x, 1)
        return self._out_wrapper.wrap_reduced(v, name="information_ratio")

    def returns_stats(self, *a, **k):
        from ..returns_acc import returns_stats
        return returns_stats(self.returns(), self.wrapper.freq)

    @property
    def returns_acc(self):
        from ..returns_acc import ReturnsAccessor
        return ReturnsAccessor(self.returns(), freq=self._freq)

    def qs(self, *a, **k):
        raise NotImplementedError("quantstats reports are not part of QuantroLean's vectorbt")

    # ------------------------------------------------------------------------------------------ stats
    def stats(self, metrics=None, column=None, group_by=None, agg_func=np.mean, silence_warnings=False, **kwargs):
        ow = self._out_wrapper
        if column is not None and ow.ndim > 1:  # one output column/group: nothing to select
            return self[column].stats(metrics=metrics, silence_warnings=silence_warnings)
        if len(ow.columns) > 1:
            if not silence_warnings:
                warnings.warn(f"Object has multiple columns. Aggregating using {agg_func}. Pass column to select "
                              "a single column/group.", stacklevel=2)
            parts = [self._stats_one(k) for k in range(len(ow.columns))]
            out = {}
            for key in parts[0]:
                vals = [p[key] for p in parts]
                if key in ("Start", "End", "Period"):  # vectorbt: agg_func=None, the same for every column
                    out[key] = vals[0]
                elif all(isinstance(v, (int, float, np.integer, np.floating)) for v in vals):
                    out[key] = agg_func(np.asarray(vals, dtype=float))
                elif all(isinstance(v, pd.Timedelta) for v in vals):
                    out[key] = pd.Series(vals).mean()
                else:
                    out[key] = vals[0]
            s = pd.Series(out, name="agg_func_" + getattr(agg_func, "__name__", "mean"), dtype=object)
        else:
            # as vectorbt: a Series result is named after the Series (None when unnamed), a frame after the aggregation
            name = ow.name if ow.ndim == 1 else "agg_func_" + getattr(agg_func, "__name__", "mean")
            s = pd.Series(self._stats_one(0), name=name, dtype=object)
        if metrics is not None and metrics != "all":
            want = [metrics] if isinstance(metrics, str) else list(metrics)
            names = {k.lower().split(" [")[0].replace(" ", "_"): k for k in s.index}
            keep = [names.get(m, m) for m in want if names.get(m, m) in s.index]
            s = s[keep] if keep else s
        return s

    def _stats_one(self, k):
        """the stats of output column/group k"""
        idx = self.wrapper.index
        freq = self.wrapper.freq
        v = self._value2d()[:, k]
        init = float(self._init2d()[k])
        cols = self._groups[k] if self._grouped else [k]
        tr = self.exit_trades.records
        tr = tr[tr["col"].isin(cols)] if len(tr) else tr
        closed = tr[tr["status"] == 1] if len(tr) else tr
        n = len(idx)

        def dur(x):
            return x * freq if freq is not None else float(x)

        out = {"Start": idx[0], "End": idx[-1], "Period": dur(n) if freq is not None else n,
               "Start Value": init, "End Value": float(v[-1]),
               "Total Return [%]": (v[-1] / init - 1) * 100}
        bv = self.benchmark_value().to_numpy()
        bv = bv[:, None] if bv.ndim == 1 else bv
        out["Benchmark Return [%]"] = (bv[-1, k] / bv[0, k] - 1) * 100
        av = np.abs(self._asset_value2d()[:, k])
        with np.errstate(divide="ignore", invalid="ignore"):
            ge = av / v
        out["Max Gross Exposure [%]"] = float(np.nanmax(ge)) * 100 if len(ge) else np.nan
        out["Total Fees Paid"] = float(self._flows()[2][:, cols].sum())
        mdd = M.max_drawdown_from_value(v[:, None])[0]
        out["Max Drawdown [%]"] = -mdd * 100
        dd = drawdown_records(v[:, None])
        ddur = dd["end_idx"] - dd["start_idx"] + (dd["status"] == 0).astype(int)
        out["Max Drawdown Duration"] = dur(ddur.max()) if len(dd) else (
            pd.NaT if freq is not None else np.nan)
        out["Total Trades"] = int(len(tr))
        out["Total Closed Trades"] = int(len(closed))
        out["Total Open Trades"] = int(len(tr) - len(closed))
        op = tr[tr["status"] == 0]["pnl"].sum() if len(tr) else 0.0
        out["Open Trade PnL"] = float(op) if len(tr) - len(closed) else (0.0 if len(tr) else np.nan)
        p = closed["pnl"].to_numpy() if len(closed) else np.zeros(0)
        rr = closed["return"].to_numpy() if len(closed) else np.zeros(0)
        d = (closed["exit_idx"] - closed["entry_idx"]).to_numpy() if len(closed) else np.zeros(0)
        out["Win Rate [%]"] = float(np.mean(p > 0) * 100) if len(p) else np.nan
        out["Best Trade [%]"] = float(rr.max() * 100) if len(rr) else np.nan
        out["Worst Trade [%]"] = float(rr.min() * 100) if len(rr) else np.nan
        out["Avg Winning Trade [%]"] = float(rr[p > 0].mean() * 100) if np.any(p > 0) else np.nan
        out["Avg Losing Trade [%]"] = float(rr[p < 0].mean() * 100) if np.any(p < 0) else np.nan
        out["Avg Winning Trade Duration"] = dur(d[p > 0].mean()) if np.any(p > 0) else (
            pd.NaT if freq is not None else np.nan)
        out["Avg Losing Trade Duration"] = dur(d[p < 0].mean()) if np.any(p < 0) else (
            pd.NaT if freq is not None else np.nan)
        win, loss = p[p > 0].sum(), -p[p < 0].sum()
        out["Profit Factor"] = (win / loss if loss else (np.inf if win else np.nan)) if len(p) else np.nan
        out["Expectancy"] = float(p.mean()) if len(p) else np.nan
        if freq is not None:
            r = M.returns_from_value(v[:, None], np.array([init]))
            af = M.ann_factor(freq)
            out["Sharpe Ratio"] = float(M.sharpe(r, af)[0])
            out["Calmar Ratio"] = float(M.calmar(r, af)[0])
            out["Omega Ratio"] = float(M.omega(r, af)[0])
            out["Sortino Ratio"] = float(M.sortino(r, af)[0])
        else:
            warnings.warn("Metric 'sharpe_ratio' requires frequency to be set", stacklevel=3)
        return out

    def plot(self, *a, **k):
        return empty_figure(self.value() if self.wrapper.ndim == 1 else self.value().iloc[:, 0])

    def plots(self, *a, **k):
        return self.plot()

    def plot_value(self, *a, **k):
        return self.plot()

    def plot_cum_returns(self, *a, **k):
        return self.plot()

    def plot_drawdowns(self, *a, **k):
        return self.plot()

    def plot_underwater(self, *a, **k):
        return self.plot()

    def plot_orders(self, *a, **k):
        return self.plot()

    def plot_trades(self, *a, **k):
        return self.plot()

    def plot_trade_pnl(self, *a, **k):
        return self.plot()

    def plot_positions(self, *a, **k):
        return self.plot()

    def deep_getattr(self, attr_chain):
        obj = self
        for part in ([attr_chain] if isinstance(attr_chain, str) else attr_chain):
            if isinstance(part, tuple):
                name = part[0]
                args = part[1] if len(part) > 1 else ()
                kw = part[2] if len(part) > 2 else {}
                obj = getattr(obj, name)(*args, **kw)
            else:
                obj = getattr(obj, part)
        return obj

    def save(self, *a, **k):
        return None

    @classmethod
    def load(cls, *a, **k):
        raise FileNotFoundError("Portfolio.load: no saved portfolio in this run")

    def copy(self, **kwargs):
        return self

    def replace(self, **kwargs):
        return self

    def regroup(self, group_by=None, **kwargs):
        return self

    def __repr__(self):
        return f"<QuantroLean vectorbt Portfolio {self.wrapper.shape[0]} bars x {len(self.wrapper.columns)} columns>"

    StatsEntry = dict


def _order_price(pr, close, opn):
    """vectorbt's order price: price as given, np.inf = the bar's close, -np.inf = the bar's open, without an
    open the previous close (none on the first bar); a NaN price (also a NaN close) leaves the order unfilled"""
    pr = np.array(pr, dtype=float)
    up = np.isposinf(pr)
    pr[up] = close[up]
    down = np.isneginf(pr)
    if down.any():
        prev = np.vstack([np.full((1, close.shape[1]), np.nan), close[:-1]])
        o = np.full(close.shape, np.nan) if opn is None else np.asarray(opn, dtype=float)
        pr[down] = np.where(np.isnan(o), prev, o)[down]
    return pr


def _fill_close(c):
    c = np.asarray(c, dtype=float)
    if np.isnan(c).any():
        c = pd.DataFrame(c).ffill().to_numpy()
    return c


def _init_cash(v, groups, cash_sharing):
    if isinstance(v, str) or (not np.isscalar(v) and v is not None and not hasattr(v, "__len__")):
        raise NotImplementedError(f"init_cash={v!r} (automatic initial cash) is not part of QuantroLean's vectorbt")
    if isinstance(v, (pd.Series, list, tuple, np.ndarray)):
        a = np.asarray(v, dtype=float).reshape(-1)
        return a if len(a) == len(groups) else np.full(len(groups), a[0])
    if not cash_sharing and groups is not None and len(groups) and len(groups[0]) > 1:
        return np.array([float(v) * len(g) for g in groups])
    return np.full(len(groups), float(v))


def _per_col_init(init_groups, groups, m):
    out = np.zeros(m)
    for g, cols in enumerate(groups):
        for c in cols:
            out[c] = init_groups[g] / len(cols)
    return out


def _orders_frame(orders):
    df = pd.DataFrame(orders, columns=["col", "idx", "size", "price", "fees", "side"])  # in fill order
    if len(df):
        df = df.astype({"col": int, "idx": int, "side": int})
    df.insert(0, "id", np.arange(len(df)))
    return df


__all__ = ["Portfolio", "FREQ_ERROR", "to_timedelta"]

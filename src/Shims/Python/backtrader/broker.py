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
"""The simulated broker, with the documented behaviour of backtrader's default broker.

Every step, before the strategy sees the new bars:
  1. bracket children whose parent filled on the previous step become active;
  2. orders transmitted on the previous step pass the cash check: each is filled on paper, in turn, at the price it
     was created with, against one running cash figure; an order that drives that figure below zero is refused
     (status Margin), the others are accepted;
  3. every live order is tried once against its data's current bar (fill rules in _price_*); a fill that would
     need more cash than there is opens nothing (Margin);
  4. futures-like positions book the move from the last booking price to the close into cash;
  5. the account value is recomputed.
Fill prices are worked out for a buy and mirrored for a sell with the side sign s (+1 buy, -1 sell): a price that
is worse for the order is larger after multiplying by s."""
from __future__ import annotations

import collections

from ._core import MetaBase, engine_close
from .comminfo import CommInfoBase
from .order import BuyOrder, Order, SellOrder
from .position import Position
from . import fillers  # noqa: E402,F401 - bt.broker.fillers
filler = fillers


class BrokerBase(MetaBase):
    params = (("commission", CommInfoBase(percabs=True)),)

    def __init__(self, *args, **kwargs):
        self.comminfo = {None: self.p.commission}

    def init(self):
        if None not in self.comminfo:
            self.comminfo = {None: self.p.commission}

    def start(self):
        self.init()

    def stop(self):
        pass

    def add_order_history(self, orders, notify=False):
        pass

    def set_fund_history(self, fund):
        pass

    def getcommissioninfo(self, data):
        return self.comminfo.get(getattr(data, "_name", None), self.comminfo[None])

    def setcommission(self, commission=0.0, margin=None, mult=1.0, commtype=None, percabs=True, stocklike=False,
                      interest=0.0, interest_long=False, leverage=1.0, automargin=False, name=None):
        self.comminfo[name] = CommInfoBase(commission=commission, margin=margin, mult=mult, commtype=commtype,
                                           stocklike=stocklike, percabs=percabs, interest=interest,
                                           interest_long=interest_long, leverage=leverage, automargin=automargin)

    def addcommissioninfo(self, comminfo, name=None):
        self.comminfo[name] = comminfo

    def get_fundshares(self):
        return 1.0

    fundshares = property(get_fundshares)

    def get_fundvalue(self):
        return self.getvalue()

    fundvalue = property(get_fundvalue)

    def set_fundmode(self, fundmode, fundstartval=None):
        pass

    def get_fundmode(self):
        return False

    fundmode = property(get_fundmode, set_fundmode)

    def next(self):
        pass


def _side(order):
    return 1.0 if order.isbuy() else -1.0


def _root(order):
    return order.ref if order.parent is None else order.parent.ref


class BackBroker(BrokerBase):
    params = (("cash", 10000.0), ("checksubmit", True), ("eosbar", False), ("filler", None), ("slip_perc", 0.0),
              ("slip_fixed", 0.0), ("slip_open", False), ("slip_match", True), ("slip_limit", True),
              ("slip_out", False), ("coc", False), ("coo", False), ("int2pnl", True), ("shortcash", True),
              ("fundstartval", 100.0), ("fundmode", False))

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.init()

    def init(self):
        """the state of a fresh account; start() calls it before every run (each combination of an optimisation)"""
        super().init()
        self.startingcash = self.cash = self.p.cash
        self._value = self._valuelever = self.cash
        self._valuemkt = 0.0
        self._leverage = 1.0
        self._unrealized = 0.0
        self.positions = collections.defaultdict(Position)
        self.orders = []                          # every order that was transmitted
        self.pending = collections.deque()       # live orders, tried every step
        self.notifs = collections.deque()        # order snapshots for the owners
        self.d_credit = collections.defaultdict(float)
        self._unchecked = collections.deque()    # transmitted, cash check on the next step
        self._brackets = {}                       # parent ref -> orders of the bracket still in play
        self._untransmitted = {}                  # parent ref -> orders waiting for a transmit flag
        self._arm = []                            # bracket children to activate on the next step
        self._oco_key = {}                        # order ref -> key of its one-cancels-other group
        self._oco_groups = collections.defaultdict(list)
        self._deposits = collections.deque()
        self._fundval = self.p.fundstartval
        self._fundshares = self.p.cash / self._fundval

    # ------------------------------------------------------------------ settings
    def set_cash(self, cash):
        self.startingcash = self.cash = self.p.cash = cash
        self._value = self._valuelever = cash
        self._fundshares = cash / self._fundval

    setcash = set_cash

    def get_cash(self):
        return self.cash

    getcash = get_cash

    def add_cash(self, cash):
        self._deposits.append(cash)

    def set_checksubmit(self, checksubmit):
        self.p.checksubmit = checksubmit

    def set_eosbar(self, eosbar):
        self.p.eosbar = eosbar

    def set_filler(self, filler):
        self.p.filler = filler

    def set_coc(self, coc):
        self.p.coc = coc

    def set_coo(self, coo):
        self.p.coo = coo

    def set_shortcash(self, shortcash):
        self.p.shortcash = shortcash

    def set_int2pnl(self, int2pnl):
        self.p.int2pnl = int2pnl

    def _set_slippage(self, perc, fixed, slip_open, slip_limit, slip_match, slip_out):
        p = self.p
        p.slip_perc, p.slip_fixed = perc, fixed
        p.slip_open, p.slip_limit, p.slip_match, p.slip_out = slip_open, slip_limit, slip_match, slip_out

    def set_slippage_perc(self, perc, slip_open=True, slip_limit=True, slip_match=True, slip_out=False):
        self._set_slippage(perc, 0.0, slip_open, slip_limit, slip_match, slip_out)

    def set_slippage_fixed(self, fixed, slip_open=True, slip_limit=True, slip_match=True, slip_out=False):
        self._set_slippage(0.0, fixed, slip_open, slip_limit, slip_match, slip_out)

    def set_fundmode(self, fundmode, fundstartval=None):
        self.p.fundmode = fundmode
        if fundstartval is not None:
            self.p.fundstartval = fundstartval

    def get_fundmode(self):
        return self.p.fundmode

    fundmode = property(get_fundmode, set_fundmode)

    def set_fundstartval(self, fundstartval):
        self.p.fundstartval = fundstartval

    def get_fundshares(self):
        return self._fundshares

    fundshares = property(get_fundshares)

    def get_fundvalue(self):
        return self._fundval

    fundvalue = property(get_fundvalue)

    def get_leverage(self):
        return self._leverage

    def get_orders_open(self, safe=False):
        return [o.clone() if safe else o for o in self.pending if o is not None]

    def get_notification(self):
        return self.notifs.popleft() if self.notifs else None

    def orderstatus(self, order):
        return order.status

    def getposition(self, data):
        return self.positions[data]

    # ------------------------------------------------------------------ value
    def getvalue(self, datas=None, mkt=False, lever=False):
        if datas:
            return self._value_of(datas, lever)
        if mkt:
            return self._valuemkt
        return self._valuelever if lever else self._value

    get_value = getvalue

    def get_value_lever(self, datas=None, mkt=False):
        return self.getvalue(datas=datas, mkt=mkt)

    def _position_value(self, data):
        """(value with leverage, value without leverage, unrealized profit) of the position in data"""
        ci = self.getcommissioninfo(data)
        pos = self.positions[data]
        close = engine_close(data)
        if self.p.shortcash:
            levered = ci.getvaluesize(pos.size, close)
        else:
            levered = ci.getvalue(pos, close)
        unreal = ci.profitandloss(pos.size, pos.price, close)
        plain = (levered - unreal) / ci.get_leverage() + unreal if levered > 0 else levered
        return levered, plain, unreal

    def _value_of(self, datas, lever):
        if len(datas) == 1:
            levered, plain, _ = self._position_value(datas[0])
            return plain if lever and levered > 0 else levered
        return sum(self._position_value(d)[0] for d in datas)

    def _revalue(self):
        while self._deposits:
            amount = self._deposits.popleft()
            self._fundshares += amount / self._fundval
            self.cash += amount
        levered_sum = plain_sum = unreal_sum = 0.0
        for data in list(self.positions):
            if not len(data):
                continue
            levered, plain, unreal = self._position_value(data)
            levered_sum += levered
            plain_sum += plain
            unreal_sum += unreal
        self._value = self.cash + plain_sum
        if self._fundshares:
            self._fundval = self._value / self._fundshares
        self._valuelever = self.cash + levered_sum
        self._valuemkt = plain_sum
        self._unrealized = unreal_sum
        self._leverage = levered_sum / plain_sum if plain_sum else 1.0
        return self._fundval if self.p.fundmode else self._value

    _get_value = _revalue

    # ------------------------------------------------------------------ placing orders
    def buy(self, owner, data, size, price=None, plimit=None, exectype=None, valid=None, tradeid=0, oco=None,
            trailamount=None, trailpercent=None, parent=None, transmit=True, histnotify=False, _checksubmit=True,
            **kwargs):
        order = BuyOrder(owner=owner, data=data, size=size, price=price, pricelimit=plimit, exectype=exectype,
                         valid=valid, tradeid=tradeid, trailamount=trailamount, trailpercent=trailpercent,
                         parent=parent, transmit=transmit, histnotify=histnotify)
        return self._place(order, oco, kwargs, _checksubmit)

    def sell(self, owner, data, size, price=None, plimit=None, exectype=None, valid=None, tradeid=0, oco=None,
             trailamount=None, trailpercent=None, parent=None, transmit=True, histnotify=False, _checksubmit=True,
             **kwargs):
        order = SellOrder(owner=owner, data=data, size=size, price=price, pricelimit=plimit, exectype=exectype,
                          valid=valid, tradeid=tradeid, trailamount=trailamount, trailpercent=trailpercent,
                          parent=parent, transmit=transmit, histnotify=histnotify)
        return self._place(order, oco, kwargs, _checksubmit)

    def submit(self, order, check=True):
        return self._place(order, None, {}, check)

    def _place(self, order, oco, info, check):
        order.addinfo(**info)
        key = self._oco_key.get(oco.ref, oco.ref) if oco is not None else order.ref
        self._oco_key[order.ref] = key
        self._oco_groups[key].append(order.ref)
        root = _root(order)
        if root != order.ref and root not in self._brackets:
            order.reject()                      # the parent is gone
            self._note(order)
            return order
        self._brackets.setdefault(root, []).append(order)
        waiting = self._untransmitted.setdefault(root, [])
        waiting.append(order)
        if order.transmit:
            self._untransmitted[root] = []
            for o in waiting:
                self._transmit(o, check)
        return order

    def _transmit(self, order, check):
        self.orders.append(order)
        if check and self.p.checksubmit:
            order.submit()
            self._unchecked.append(order)
            self._note(order)
        else:
            self._accept(order)

    def _accept(self, order):
        order.submit()
        order.accept()
        self.pending.append(order)
        self._note(order)

    def _note(self, order):
        self.notifs.append(order.clone())

    def cancel(self, order, bracket=False):
        if order not in self.pending:
            return False
        self.pending.remove(order)
        order.cancel()
        self._note(order)
        self._cancel_oco_group(order)
        if not bracket:
            self._end_bracket(order)
        return True

    # ------------------------------------------------------------------ groups
    def _cancel_oco_group(self, order):
        """an order of a one-cancels-other group was filled, cancelled, expired or refused: cancel the rest (once)"""
        key = self._oco_key.get(order.ref)
        refs = self._oco_groups.pop(key, None) if key is not None else None
        if not refs:
            return
        for other in [o for o in self.pending if o is not None and o.ref in refs]:
            self.pending.remove(other)
            other.cancel()
            self._note(other)

    def _end_bracket(self, order):
        """the order ended without a fill (or a child filled): cancel every other order of its bracket"""
        for o in self._brackets.pop(_root(order), []):
            if o is not order:
                self.cancel(o, bracket=True)

    def _bracket_filled(self, order):
        root = _root(order)
        if root != order.ref:
            self._end_bracket(order)
            return
        children = [o for o in self._brackets.get(root, []) if o is not order]
        self._brackets[root] = children
        self._arm.extend(children)                # the children start working on the next step

    # ------------------------------------------------------------------ cash bookkeeping
    def _closing_cash(self, ci, closed, entry, price, pnl):
        """(value, cash back, commission) of closing `closed` (signed as position.update reports it) of a position
        entered at `entry`"""
        if self.p.shortcash:
            value = ci.getvaluesize(-closed, entry)
        else:
            value = ci.getoperationcost(closed, entry)
        back = value / ci.get_leverage() if value > 0 else value
        return value, back + pnl * ci.stocklike, ci.getcommission(closed, price)

    def _opening_cost(self, ci, ci_comm, opened, price):
        """(value, cash needed, commission) of opening `opened` at price"""
        if self.p.shortcash:
            value = ci.getvaluesize(opened, price)
        else:
            value = ci.getoperationcost(opened, price)
        cost = value / ci.get_leverage() if value > 0 else value
        return value, cost, ci_comm.getcommission(opened, price)

    def _paper_fill(self, order, cash, position):
        """cash left after filling the whole order on paper at its creation price (the cash check)"""
        data = order.data
        ci = self.getcommissioninfo(data)
        ci_comm = self.getcommissioninfo(data._compensate) if data._compensate is not None else ci
        if self.p.coo and order.exectype == Order.Market:
            price = data.open[0]
        else:
            price = order.created.price if order.created.price is not None else order.created.pclose
        _, _, opened, closed = position.update(order.executed.remsize, price)
        if closed:
            _, back, comm = self._closing_cash(ci, closed, price, price, 0.0)
            cash += back
            cash -= comm
        if opened:
            _, cost, comm = self._opening_cost(ci, ci_comm, opened, price)
            cash -= cost
            cash -= comm
        return cash

    def _fill(self, order, price, ago=0, dtcoc=None):
        """fill what is left of the order at price; None = no price on this bar"""
        if price is None:
            return
        data = order.data
        size = order.executed.remsize
        if self.p.filler is not None:
            size = self.p.filler(order, price, ago) * (1 if order.isbuy() else -1)
        ci = self.getcommissioninfo(data)
        tdata = data._compensate if data._compensate is not None else data
        ci_comm = self.getcommissioninfo(tdata) if tdata is not data else ci
        pos = self.positions[tdata]
        entry = pos.price
        new_size, new_price, opened, closed = pos.pseudoupdate(size, price)
        pnl = ci.profitandloss(-closed, entry, price)
        cash = self.cash
        closed_value = closed_comm = 0.0
        if closed:
            closed_value, back, closed_comm = self._closing_cash(ci, closed, entry, price, pnl)
            cash += back
            cash -= closed_comm
            cash += ci.cashadjust(-closed, pos.adjbase, price)
            self.cash = cash
        wanted = opened
        opened_value = opened_comm = 0.0
        if opened:
            opened_value, cost, opened_comm = self._opening_cost(ci, ci_comm, opened, price)
            cash -= cost
            cash -= opened_comm
            if cash < 0.0:
                opened, opened_value, opened_comm = 0, 0.0, 0.0
            else:
                if abs(new_size) > abs(opened):        # contracts held before: book them to the fill price
                    cash += ci.cashadjust(new_size - opened, pos.adjbase, price)
                pos.adjbase = price
                self.cash = cash
        done = closed + opened
        if done:
            ci.confirmexec(done, price)
            pos.update(done, price, data.datetime.datetime(0))
            if closed and self.p.int2pnl:
                closed_comm += self.d_credit.pop(tdata, 0.0)
            when = dtcoc if dtcoc else data.datetime[ago]
            order.execute(when, done, price, closed, closed_value, closed_comm, opened, opened_value, opened_comm,
                          ci.margin, pnl, new_size, new_price)
            order.addcomminfo(ci)
            self._note(order)
            self._cancel_oco_group(order)
        if wanted and not opened:
            order.margin()
            self._note(order)
            self._cancel_oco_group(order)
            self._end_bracket(order)

    # ------------------------------------------------------------------ fill prices
    def _slip(self, s, price, cap, allowed=True, limit=False):
        """price moved against the order by the configured slippage, at most to cap; None = no fill"""
        p = self.p
        if not allowed or not (p.slip_perc or p.slip_fixed):
            return price
        moved = price * (1 + s * p.slip_perc) if p.slip_perc else price + s * p.slip_fixed
        if s * moved <= s * cap:
            return moved
        if p.slip_match or (limit and p.slip_limit):
            return moved if p.slip_out else cap
        return None

    def _price_limit(self, order, bar, limit):
        s = _side(order)
        o, adverse, favour = bar["open"], bar["adverse"], bar["favour"]
        if s * limit >= s * o:                      # the bar opens at or better than the limit
            # slippage stops at the limit - for a buy also at the bar's high; a sell may slip below the bar's low,
            # as in backtrader (its sell passes the limit alone as the floor)
            cap = (limit if limit <= adverse else adverse) if s > 0 else limit
            return self._slip(s, o, cap, self.p.slip_open, limit=True)
        if s * limit >= s * favour:                 # the bar trades through the limit
            return limit
        return None

    def _price_stop(self, order, bar, stop):
        s = _side(order)
        if s * bar["open"] >= s * stop:             # gap through the stop
            return self._slip(s, bar["open"], bar["adverse"], self.p.slip_open)
        if s * bar["adverse"] >= s * stop:
            return self._slip(s, stop, bar["adverse"])
        return None

    def _price_stoplimit(self, order, bar, stop, limit):
        s = _side(order)
        o, c = bar["open"], bar["close"]
        if s * o >= s * stop:
            order.triggered = True
            return self._price_limit(order, bar, limit)
        if s * bar["adverse"] >= s * stop:
            order.triggered = True
            if s * limit >= s * stop:
                return self._slip(s, stop, bar["adverse"], limit=True)
            came_back = o > c if s > 0 else o <= c     # the bar closed back on the order's good side
            if came_back and s * limit >= s * c:
                return limit
        return None

    def _try(self, order):
        data = order.data
        s = _side(order)
        bar = {"open": data.open[0], "high": data.high[0], "low": data.low[0], "close": data.close[0]}
        bar["adverse"] = bar["high"] if s > 0 else bar["low"]
        bar["favour"] = bar["low"] if s > 0 else bar["high"]
        created = order.created
        kind = order.exectype
        if kind == Order.Market:
            if self.p.coc and order.info.get("coc", True):
                self._fill(order, created.pclose, 0, dtcoc=created.dt)
            elif self.p.coo or data.datetime[0] > created.dt:
                self._fill(order, self._slip(s, bar["open"], bar["adverse"], self.p.slip_open))
            return
        if kind == Order.Close:
            self._try_close(order, bar["close"])
            return
        trail = kind == Order.StopTrail
        if kind == Order.Limit:
            self._fill(order, self._price_limit(order, bar, created.price))
        elif kind in (Order.StopLimit, Order.StopTrailLimit):
            if order.triggered:
                self._fill(order, self._price_limit(order, bar, created.pricelimit))
            else:
                self._fill(order, self._price_stoplimit(order, bar, created.price, created.pricelimit))
                trail = kind == Order.StopTrailLimit
        elif kind in (Order.Stop, Order.StopTrail):
            self._fill(order, self._price_stop(order, bar, created.price))
        if trail and order.alive():
            order.trailadjust(bar["close"])

    def _try_close(self, order, close):
        """a Close order fills with the close of the session's last bar, seen on the first bar after the session"""
        now = order.data.datetime[0]
        if now > order.created.dt and now >= order.dteos:
            remembered = getattr(order, "pannotated", None)
            if remembered and now > order.dteos:
                self._fill(order, remembered, ago=-1)
            else:
                self._fill(order, close, ago=0)
            return
        order.pannotated = close

    # ------------------------------------------------------------------ the step
    def _check_cash(self):
        cash = self.cash
        paper = {}
        while self._unchecked:
            order = self._unchecked.popleft()
            root = _root(order)
            if root != order.ref and root not in self._brackets:
                order.reject()
                self._note(order)
                continue
            pos = paper.get(order.data)
            if pos is None:
                pos = paper[order.data] = self.positions[order.data].clone()
            cash = self._paper_fill(order, cash, pos)
            if cash >= 0.0:
                self._accept(order)
            else:
                order.margin()
                self._note(order)
                self._cancel_oco_group(order)
                self._end_bracket(order)

    def _charge_interest(self):
        total = 0.0
        for data, pos in list(self.positions.items()):
            if not pos or not len(data):
                continue
            ci = self.getcommissioninfo(data)
            now = data.datetime.datetime(0)
            due = ci.get_credit_interest(data, pos, now)
            self.d_credit[data] += due
            total += due
            pos.datetime = now
        self.cash -= total

    def next(self):
        armed, self._arm = self._arm, []
        for o in armed:
            o.activate()
        if self.p.checksubmit:
            self._check_cash()
        self._charge_interest()
        # one pass over the live orders: each leaves the queue while it is worked and goes back to its end while it
        # stays alive, so a group cancellation during the pass also reaches orders already worked
        end_of_pass = None
        self.pending.append(end_of_pass)
        while True:
            order = self.pending.popleft()
            if order is end_of_pass:
                break
            if not len(order.data) or (not order.expire() and not order.active()):
                self.pending.append(order)         # data not started / bracket child not yet active
                continue
            if order.status == Order.Expired:
                self._note(order)
                self._cancel_oco_group(order)
                self._end_bracket(order)
                continue
            self._try(order)
            if order.alive():
                self.pending.append(order)
            elif order.status == Order.Completed:
                self._bracket_filled(order)
        for data, pos in list(self.positions.items()):
            if pos and len(data):
                ci = self.getcommissioninfo(data)
                close = data.close[0]
                self.cash += ci.cashadjust(pos.size, pos.adjbase, close)
                pos.adjbase = close
        self._revalue()


BrokerBack = BackBroker

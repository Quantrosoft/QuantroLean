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
"""Observers: lines on the strategy's clock written while the run goes (cash, value, fills, trades, drawdown).
They are not computed ahead; the run calls next() on them after the strategy's next() of every step."""
from __future__ import annotations

from ._core import Clock, _Ctx
from .lineiterator import LineIterator


class Observer(LineIterator):
    _ql_kind = "obs"
    csv = True
    _stclock = False
    _OwnerCls = None

    def _ql_pre_init(self, args, kwargs):
        args, kwargs = super()._ql_pre_init(args, kwargs)
        strat = _Ctx.strategy
        self._owner = strat
        self.datas = list(strat.datas) if strat is not None and not self.datas else self.datas
        if _Ctx.run_clock is not None:
            # the strategy's observer clock: it moves to the step only when the observers run (after next), so
            # inside next() an observer still shows the previous step as its last value
            if strat is not None and getattr(strat, "_ql_obs_clock", None) is None:
                strat._ql_obs_clock = Clock(_Ctx.run_clock.dt)
            self._ql_make_lines(strat._ql_obs_clock if strat is not None else _Ctx.run_clock)
            for ln in self.lines:
                ln._minperiod = 1
        return args, kwargs

    def _ql_post_init(self):
        if _Ctx.owners and _Ctx.owners[-1] is self:
            _Ctx.owners.pop()
        self._ql_mp = 1

    def _ql_compute(self):
        pass

    def prenext(self):
        self.next()

    def start(self):
        pass

    def stop(self):
        pass

    def _start(self):
        self.start()

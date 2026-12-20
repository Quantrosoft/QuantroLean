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
"""zipline probe 12: the edges - unknown symbols and sids, API calls in initialize, trading controls, the
benchmark, setters after initialize, context.portfolio / context.account, get_environment, signatures."""
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

import zipline  # noqa: E402
from zipline import api  # noqa: E402
from zipline.finance import commission  # noqa: E402

_zh.setup({1: "AAA", 2: "BBB"}, start="2024-01-02", end="2024-01-19", minute_sessions=1)


def params(f):
    """parameter names, kinds and defaults - a default only when it is a plain scalar (never a mapping: the
    environ default of run_algorithm would print the environment)"""
    out = []
    for n, p in inspect.signature(f).parameters.items():
        d = p.default
        if d is inspect.Parameter.empty:
            out.append(f"{n}:{p.kind.name}")
        elif d is None or isinstance(d, (bool, int, float, str)):
            out.append(f"{n}:{p.kind.name}={d!r}")
        else:
            out.append(f"{n}:{p.kind.name}=<{type(d).__name__}>")
    return " ".join(out)


print("version", zipline.__version__)
print("run_algorithm", params(zipline.run_algorithm))
print("TradingAlgorithm", params(zipline.TradingAlgorithm.__init__))
for name in ("order", "order_target_percent", "symbol", "symbols", "sid", "record", "schedule_function",
             "set_commission", "set_slippage", "set_benchmark", "history", "get_open_orders", "attach_pipeline",
             "set_long_only", "set_max_leverage", "set_max_position_size", "set_max_order_size",
             "set_max_order_count", "get_environment", "set_symbol_lookup_date", "cancel_order", "get_order"):
    _zh.show("sig " + name, lambda: params(getattr(api, name)))
_zh.show("algo no sim_params", lambda: zipline.TradingAlgorithm(initialize=lambda c: None))
_zh.show("api outside a run", lambda: api.symbol("AAA"))


def case(label, init_steps=(), steps=None, rows=None):
    steps = steps or {}

    def initialize(context):
        context.a = api.symbol("AAA")
        context.b = api.symbol("BBB")
        context.n = 0
        for f in init_steps:
            _zh.show(f"{label} init {f.__name__}", lambda: f(context))

    def handle_data(context, data):
        context.n += 1
        for f in steps.get(context.n, ()):
            _zh.show(f"{label} {context.n} {f.__name__}", lambda: f(context, data))

    perf = _zh.guarded(lambda: _zh.run(initialize, handle_data))
    if perf is not None and rows:
        _zh.show_ledger(perf.iloc[:rows], label)
    return perf


def unknown_symbol(c):
    return api.symbol("NOPE")


def unknown_sid(c):
    return api.sid(999)


def known_sid(c):
    return api.sid(2)


def many(c):
    return api.symbols("AAA", "BBB")


def init_order(c):
    return api.order(c.a, 1)


def init_record(c):
    return api.record(x=1)


def init_open(c):
    return api.get_open_orders()


def init_time(c):
    return api.get_datetime("US/Eastern")


def init_portfolio(c):
    p = c.portfolio
    return (p.cash, p.portfolio_value, p.positions_value, p.starting_cash, p.capital_used, p.pnl, p.returns,
            p.start_date, dict(p.positions), p.positions_exposure)


def init_account(c):
    a = c.account
    return (a.settled_cash, a.buying_power, a.leverage, a.net_leverage, a.net_liquidation, a.total_positions_value,
            a.available_funds, a.excess_liquidity, a.cushion)


def init_env(c):
    return (api.get_environment(), api.get_environment("platform"), api.get_environment("data_frequency"),
            api.get_environment("start"), api.get_environment("end"), api.get_environment("capital_base"))


def init_lookup(c):
    return api.set_symbol_lookup_date("2024-01-02")


def init_long_only(c):
    return api.set_long_only()


def init_lev(c):
    return api.set_max_leverage(0.5)


def init_maxpos(c):
    return api.set_max_position_size(c.a, max_shares=5)


def init_maxord(c):
    return api.set_max_order_size(max_shares=4)


def init_count(c):
    return api.set_max_order_count(1)


def init_bench(c):
    return api.set_benchmark(c.b)


def short(c, d):
    return api.order(c.a, -10)


def buy10(c, d):
    return api.order(c.a, 10)


def buy_big(c, d):
    return api.order(c.a, 700)


def buy2(c, d):
    return [api.order(c.a, 1), api.order(c.b, 1)]


def late_comm(c, d):
    return api.set_commission(commission.PerTrade(1.0))


def late_attach(c, d):
    from zipline.pipeline import Pipeline
    return api.attach_pipeline(Pipeline(), "x")


def late_bench(c, d):
    return api.set_benchmark(c.a)


def state(c, d):
    p, a = c.portfolio, c.account
    return ([_zh.fmt(x) for x in (p.cash, p.portfolio_value, p.positions_value, p.starting_cash, p.capital_used,
                                  p.pnl, p.returns, p.positions_exposure)], p.start_date,
            [_zh.fmt(x) for x in (a.settled_cash, a.buying_power, a.leverage, a.net_leverage, a.net_liquidation,
                                  a.total_positions_value, a.available_funds, a.excess_liquidity, a.cushion,
                                  a.gross_leverage, a.total_positions_exposure)],
            {str(k): (v.amount, _zh.fmt(v.cost_basis), _zh.fmt(v.last_sale_price), str(v.last_sale_date))
             for k, v in p.positions.items()})


def dt(c, d):
    return (api.get_datetime(), api.get_datetime("US/Eastern"), d.current_dt, d.current_session)


case("symbols", [unknown_symbol, unknown_sid, known_sid, many, init_order, init_record, init_open, init_time,
                 init_portfolio, init_account, init_env, init_lookup], {1: [dt, late_comm, late_attach, late_bench]})
case("long_only", [init_long_only], {1: [short]}, rows=3)
case("leverage", [init_lev], {1: [buy_big], 3: [buy_big]}, rows=5)
case("maxpos", [init_maxpos], {1: [buy10]}, rows=3)
case("maxord", [init_maxord], {1: [buy10]}, rows=3)
case("count", [init_count], {1: [buy2], 2: [buy2]}, rows=3)
perf = case("bench", [init_bench], {1: [buy10], 2: [state], 3: [state]})
if perf is not None:
    _zh.show_perf(perf, ["benchmark_period_return", "benchmark_volatility", "alpha", "beta", "excess_return",
                         "sharpe", "sortino"])

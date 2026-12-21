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
"""nautilus_trader.backtest.results: the result of a backtest run and the reports of its orders, fills, positions
and account (one row per object, as pandas frames)."""
import dataclasses

import pandas as pd


@dataclasses.dataclass
class BacktestResult:
    """[RESULT-FIELDS] measured (spec26): the fields in this order, none with a default, not frozen; the annotations
    as the original keeps them (classes, some as text)"""
    trader_id: str
    machine_id: str
    run_config_id: "str | None"
    instance_id: str
    run_id: str
    run_started: "int | None"
    run_finished: "int | None"
    backtest_start: "int | None"
    backtest_end: "int | None"
    elapsed_time: float
    iterations: int
    total_events: int
    total_orders: int
    total_positions: int
    summary: "dict[str, str]"
    stats_pnls: "dict[str, dict[str, float]]"
    stats_returns: "dict[str, float]"


def _frame(rows: list, index: str) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).set_index(index)


def orders_report(orders) -> pd.DataFrame:
    return _frame([o.to_dict() for o in orders], "client_order_id")


def order_fills_report(orders) -> pd.DataFrame:
    return _frame([o.to_dict() for o in orders if o.filled_qty.as_double() > 0], "client_order_id")


def fills_report(orders) -> pd.DataFrame:
    rows = []
    for o in orders:
        for ev in o.events:
            if type(ev).__name__ == "OrderFilled":
                rows.append(type(ev).to_dict(ev))
    return _frame(rows, "client_order_id")


def positions_report(positions) -> pd.DataFrame:
    return _frame([p.to_dict() for p in positions], "position_id")


def account_report(account) -> pd.DataFrame:
    if account is None:
        return pd.DataFrame()
    rows = []
    for ev in account.events:
        for b in ev.balances:
            rows.append({"ts_event": pd.Timestamp(ev.ts_event, tz="UTC"), "total": b.total.as_double(),
                         "locked": b.locked.as_double(), "free": b.free.as_double(),
                         "currency": b.currency.code, "account_id": str(ev.account_id)})
    return _frame(rows, "ts_event")

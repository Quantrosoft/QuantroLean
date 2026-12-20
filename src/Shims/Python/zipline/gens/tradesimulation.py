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
"""zipline.gens.tradesimulation: runs an algorithm over the clock.

[ZIP-BAR] per bar: fills of the open orders (transactions, then their orders, then commissions), handle_data and
the scheduled functions, then the orders placed in the bar; at the session end the minute runs cancel open orders
by the cancel policy, the account controls are checked and the daily packet is written (probe 05, 09, 12)."""
from contextlib import ExitStack

import pandas as pd

from ..finance.order import ORDER_STATUS
from ..protocol import BarData
from ..utils.api_support import ZiplineAPI
from .sim_engine import BAR, BEFORE_TRADING_START_BAR, MINUTE_END, SESSION_END, SESSION_START


class AlgorithmSimulator:
    EMISSION_TO_PERF_KEY_MAP = {"minute": "minute_perf", "daily": "daily_perf"}

    def __init__(self, algo, sim_params, data_portal, clock, benchmark_source, restrictions, universe_func=None):
        self.sim_params = sim_params
        self.data_portal = data_portal
        self.restrictions = restrictions
        self.algo = algo
        self.current_data = self._create_bar_data(universe_func)
        self.simulation_dt = None
        self.clock = clock
        self.benchmark_source = benchmark_source

    def get_simulation_dt(self):
        return self.simulation_dt

    def _create_bar_data(self, universe_func):
        return BarData(data_portal=self.data_portal, simulation_dt_func=self.get_simulation_dt,
                       data_frequency=self.sim_params.data_frequency,
                       trading_calendar=self.algo.trading_calendar, restrictions=self.restrictions,
                       universe_func=universe_func)

    def transform(self):
        algo = self.algo
        metrics_tracker = algo.metrics_tracker
        emission_rate = metrics_tracker.emission_rate

        def every_bar(dt_to_use, current_data=self.current_data, handle_data=algo.event_manager.handle_data):
            self.simulation_dt = dt_to_use
            algo.on_dt_changed(dt_to_use)
            blotter = algo.blotter
            new_transactions, new_commissions, closed_orders = blotter.get_transactions(current_data)
            blotter.prune_orders(closed_orders)
            for transaction in new_transactions:
                metrics_tracker.process_transaction(transaction)
                order = blotter.orders[transaction.order_id]
                metrics_tracker.process_order(order)
            for commission in new_commissions:
                metrics_tracker.process_commission(commission)
            handle_data(algo, current_data, dt_to_use)
            new_orders = blotter.new_orders
            blotter.new_orders = []
            for new_order in new_orders:
                metrics_tracker.process_order(new_order)

        def once_a_day(midnight_dt, current_data=self.current_data, data_portal=self.data_portal):
            self.simulation_dt = midnight_dt
            algo.on_dt_changed(midnight_dt)
            session = pd.Timestamp(midnight_dt).tz_convert(None).normalize()
            metrics_tracker.handle_market_open(session, data_portal)

        def on_exit():
            self.algo = None
            self.benchmark_source = self.current_data = self.data_portal = None

        with ExitStack() as stack:
            stack.callback(on_exit)
            stack.enter_context(ZiplineAPI(self.algo))
            if algo.data_frequency == "minute":
                def execute_order_cancellation_policy():
                    algo.blotter.execute_cancel_policy(SESSION_END)

                def calculate_minute_capital_changes(dt):
                    return []
            else:
                def execute_order_cancellation_policy():
                    pass

            for dt, action in self.clock:
                if action == BAR:
                    every_bar(dt)
                elif action == SESSION_START:
                    once_a_day(dt)
                elif action == SESSION_END:
                    execute_order_cancellation_policy()
                    algo.validate_account_controls()
                    yield self._get_daily_message(dt, algo, metrics_tracker)
                elif action == BEFORE_TRADING_START_BAR:
                    self.simulation_dt = dt
                    algo.on_dt_changed(dt)
                    algo.before_trading_start(self.current_data)
                elif action == MINUTE_END:
                    metrics_tracker.handle_minute_close(dt, self.data_portal)
            yield metrics_tracker.handle_simulation_end(self.data_portal)

    def _get_daily_message(self, dt, algo, metrics_tracker):
        perf_message = metrics_tracker.handle_market_close(dt, self.data_portal)
        perf_message["daily_perf"]["recorded_vars"] = dict(algo.recorded_vars)
        return perf_message


__all__ = ["AlgorithmSimulator", "ORDER_STATUS"]

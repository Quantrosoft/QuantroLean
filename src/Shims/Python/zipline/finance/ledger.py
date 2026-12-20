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
"""zipline.finance.ledger: positions, cash and the orders and fills of the current session."""
from collections import OrderedDict, defaultdict
from functools import partial
from math import copysign

import numpy as np
import pandas as pd

from ..assets._assets import Future
from ..finance._finance_ext import calculate_position_tracker_stats, update_position_last_sale_prices
from ..finance.transaction import Transaction  # noqa: F401
from ..finance.position import Position
from ..protocol import Account, MutableView, Portfolio, Positions


class PositionTracker:
    """the open positions of an algorithm"""

    def __init__(self, data_frequency):
        self.positions = OrderedDict()
        self._unpaid_dividends = {}
        self._unpaid_stock_dividends = {}
        self._positions_store = Positions()
        self.data_frequency = data_frequency
        self._dirty_stats = True
        self._stats = None

    def update_position(self, asset, amount=None, last_sale_price=None, last_sale_date=None, cost_basis=None):
        self._dirty_stats = True
        if asset not in self.positions:
            position = Position(asset)
            self.positions[asset] = position
        else:
            position = self.positions[asset]
        if amount is not None:
            position.amount = amount
        if last_sale_price is not None:
            position.last_sale_price = last_sale_price
        if last_sale_date is not None:
            position.last_sale_date = last_sale_date
        if cost_basis is not None:
            position.cost_basis = cost_basis

    def execute_transaction(self, txn):
        self._dirty_stats = True
        asset = txn.asset
        if asset not in self.positions:
            position = Position(asset)
            self.positions[asset] = position
        else:
            position = self.positions[asset]
        position.update(txn)
        if position.amount == 0:
            del self.positions[asset]
            try:
                del self._positions_store[asset]
            except KeyError:
                pass

    def handle_commission(self, asset, cost):
        if asset in self.positions:
            self._dirty_stats = True
            self.positions[asset].adjust_commission_cost_basis(asset, cost)

    def handle_splits(self, splits):
        return 0.0

    def earn_dividends(self, cash_dividends, stock_dividends):
        return None

    def pay_dividends(self, next_trading_day):
        return 0.0

    def maybe_create_close_position_transaction(self, asset, dt, data_portal):
        if not self.positions.get(asset):
            return None
        amount = self.positions.get(asset).amount
        price = data_portal.get_spot_value(asset, "price", dt, self.data_frequency)
        if np.isnan(price):
            price = self.positions.get(asset).last_sale_price
        return Transaction(asset=asset, amount=-amount, dt=dt, price=price, order_id=None)

    def get_positions(self):
        positions = self._positions_store
        for asset, pos in self.positions.items():
            positions[asset] = pos.protocol_position
        return positions

    def get_position_list(self):
        return [pos.to_dict() for asset, pos in self.positions.items() if pos.amount != 0]

    def sync_last_sale_prices(self, dt, data_portal, handle_non_market_minutes=False):
        self._dirty_stats = True
        if handle_non_market_minutes:
            previous_minute = data_portal.trading_calendar.previous_minute(dt)
            get_price = partial(data_portal.get_adjusted_value, field="price", dt=previous_minute,
                                perspective_dt=dt, data_frequency=self.data_frequency)
        else:
            def get_price(asset):
                return data_portal.get_spot_value(asset, "price", dt, self.data_frequency)
        update_position_last_sale_prices(self.positions, get_price, dt)

    @property
    def stats(self):
        if self._dirty_stats:
            self._stats = calculate_position_tracker_stats(self.positions)
            self._dirty_stats = False
        return self._stats


move_to_end = OrderedDict.move_to_end


class Ledger:
    """the algorithm's book: portfolio, positions, the session's orders and transactions, daily returns"""

    def __init__(self, trading_sessions, capital_base, data_frequency):
        if len(trading_sessions):
            start = trading_sessions[0]
        else:
            start = None
        self._immutable_portfolio = Portfolio(start, capital_base)
        self._portfolio = MutableView(self._immutable_portfolio)
        self._immutable_account = Account()
        self._account = MutableView(self._immutable_account)
        self._dirty_account = True
        self.position_tracker = PositionTracker(data_frequency)
        self._processed_transactions = {}
        self._orders_by_modified = {}
        self._orders_by_id = OrderedDict()
        self._payout_last_sale_prices = {}
        self.daily_returns_series = pd.Series(np.nan, index=trading_sessions)
        self.daily_returns_array = self.daily_returns_series.values
        self._previous_total_returns = 0
        self._position_stats = None
        self._dirty_portfolio = True

    @property
    def todays_returns(self):
        return (self.portfolio.returns + 1) / (self._previous_total_returns + 1) - 1

    @property
    def _dirty_stats(self):
        return self.position_tracker._dirty_stats

    def start_of_session(self, session_label):
        self._processed_transactions.clear()
        self._orders_by_modified.clear()
        self._orders_by_id.clear()
        self._previous_total_returns = self.portfolio.returns

    def end_of_bar(self, session_ix):
        self.daily_returns_array[session_ix] = self.todays_returns

    def end_of_session(self, session_ix):
        self.daily_returns_series.iloc[session_ix] = self.todays_returns

    def sync_last_sale_prices(self, dt, data_portal, handle_non_market_minutes=False):
        self.position_tracker.sync_last_sale_prices(dt, data_portal, handle_non_market_minutes)
        self._dirty_portfolio = True

    def _cash_flow(self, amount):
        self._dirty_portfolio = True
        p = self._portfolio
        p.cash_flow += amount
        p.cash += amount

    def process_transaction(self, transaction):
        asset = transaction.asset
        if isinstance(asset, Future):
            try:
                old_price = self._payout_last_sale_prices[asset]
            except KeyError:
                self._payout_last_sale_prices[asset] = transaction.price
            else:
                position = self.position_tracker.positions[asset]
                amount = position.amount
                price = transaction.price
                self._cash_flow(self._calculate_payout(asset.price_multiplier, amount, old_price, price))
                if amount + transaction.amount == 0:
                    del self._payout_last_sale_prices[asset]
                else:
                    self._payout_last_sale_prices[asset] = price
        else:
            self._cash_flow(-(transaction.price * transaction.amount))
        self.position_tracker.execute_transaction(transaction)
        transaction_dict = transaction.to_dict()
        try:
            self._processed_transactions[transaction.dt].append(transaction_dict)
        except KeyError:
            self._processed_transactions[transaction.dt] = [transaction_dict]

    def process_splits(self, splits):
        return None

    def process_order(self, order):
        try:
            dt_orders = self._orders_by_modified[order.dt]
        except KeyError:
            self._orders_by_modified[order.dt] = OrderedDict([(order.id, order)])
            self._orders_by_id[order.id] = order
        else:
            self._orders_by_id[order.id] = dt_orders[order.id] = order
            move_to_end(dt_orders, order.id, last=True)
        move_to_end(self._orders_by_id, order.id, last=True)

    def process_commission(self, commission):
        asset = commission["asset"]
        cost = commission["cost"]
        self.position_tracker.handle_commission(asset, cost)
        self._cash_flow(-cost)

    def close_position(self, asset, dt, data_portal):
        txn = self.position_tracker.maybe_create_close_position_transaction(asset, dt, data_portal)
        if txn is not None:
            self.process_transaction(txn)

    def process_dividends(self, next_session, asset_finder, adjustment_reader):
        return None

    def capital_change(self, change_amount):
        self.update_portfolio()
        portfolio = self._portfolio
        portfolio.portfolio_value += change_amount
        portfolio.cash += change_amount

    def transactions(self, dt=None):
        if dt is None:
            return [txn for by_day in self._processed_transactions.values() for txn in by_day]
        return self._processed_transactions.get(dt, [])

    def orders(self, dt=None):
        if dt is None:
            return [o.to_dict() for o in self._orders_by_id.values()]
        try:
            dt_orders = self._orders_by_modified[dt]
        except KeyError:
            return []
        return [o.to_dict() for o in dt_orders.values()]

    @property
    def positions(self):
        return self.position_tracker.get_position_list()

    def _get_payout_total(self, positions):
        calculate_payout = self._calculate_payout
        payout_last_sale_prices = self._payout_last_sale_prices
        total = 0
        for asset, old_price in payout_last_sale_prices.items():
            position = positions[asset]
            payout_last_sale_prices[asset] = price = position.last_sale_price
            amount = position.amount
            total += calculate_payout(asset.price_multiplier, amount, old_price, price)
        return total

    @staticmethod
    def _calculate_payout(multiplier, amount, old_price, price):
        return (price - old_price) * multiplier * amount

    def update_portfolio(self):
        if not self._dirty_portfolio:
            return
        portfolio = self._portfolio
        pt = self.position_tracker
        portfolio.positions = pt.get_positions()
        position_stats = pt.stats
        portfolio.positions_value = position_value = position_stats.net_value
        portfolio.positions_exposure = position_stats.net_exposure
        self._cash_flow(self._get_payout_total(pt.positions))
        start_value = portfolio.portfolio_value
        portfolio.portfolio_value = end_value = portfolio.cash + position_value
        pnl = end_value - start_value
        if start_value != 0:
            returns = pnl / start_value
        else:
            returns = 0.0
        portfolio.pnl += pnl
        portfolio.returns = (1 + portfolio.returns) * (1 + returns) - 1
        self._dirty_portfolio = False

    @property
    def portfolio(self):
        self.update_portfolio()
        return self._immutable_portfolio

    def calculate_period_stats(self):
        position_stats = self.position_tracker.stats
        portfolio_value = self.portfolio.portfolio_value
        if portfolio_value == 0:
            gross_leverage = net_leverage = np.inf
        else:
            gross_leverage = position_stats.gross_exposure / portfolio_value
            net_leverage = position_stats.net_exposure / portfolio_value
        return portfolio_value, gross_leverage, net_leverage

    def override_account_fields(self, **kwargs):
        self._dirty_account = True
        self._account_overrides = kwargs

    @property
    def account(self):
        if self._dirty_account:
            portfolio = self.portfolio
            account = self._account
            account.settled_cash = portfolio.cash
            account.accrued_interest = 0.0
            account.buying_power = np.inf
            account.equity_with_loan = portfolio.portfolio_value
            account.total_positions_value = portfolio.portfolio_value - portfolio.cash
            account.total_positions_exposure = portfolio.positions_exposure
            account.regt_equity = portfolio.cash
            account.regt_margin = np.inf
            account.initial_margin_requirement = 0.0
            account.maintenance_margin_requirement = 0.0
            account.available_funds = portfolio.cash
            account.excess_liquidity = portfolio.cash
            account.cushion = (portfolio.cash / portfolio.portfolio_value) if portfolio.portfolio_value else np.nan
            account.day_trades_remaining = np.inf
            (account.net_liquidation, account.gross_leverage, account.net_leverage) = self.calculate_period_stats()
            account.leverage = account.gross_leverage
            for k, v in getattr(self, "_account_overrides", {}).items():
                setattr(account, k, v)
        return self._immutable_account


__all__ = ["Ledger", "PositionTracker", "defaultdict", "copysign"]

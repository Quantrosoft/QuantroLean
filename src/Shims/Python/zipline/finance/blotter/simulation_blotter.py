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
"""zipline.finance.blotter.simulation_blotter: the order book that fills orders from the bars.

[ZIP-BLOTTER] each bar the open orders of every asset go through the asset type's slippage model; each fill is
charged by the commission model (a commission only when it is above zero), the order's filled amount, commission
and time are updated, and a filled order leaves the book. Default models: FixedBasisPointsSlippage(5 bp, volume
limit 0.1) and PerShare(0.001, minimum 0) for equities (probe 05, 07)."""
import logging
from collections import defaultdict
from copy import copy

from ...assets._assets import Equity, Future
from ..commission import DEFAULT_PER_CONTRACT_COST, PerContract, PerShare
from ..constants import FUTURE_EXCHANGE_FEES_BY_SYMBOL
from ..order import Order
from ..slippage import DEFAULT_FUTURE_VOLUME_SLIPPAGE_BAR_LIMIT, FixedBasisPointsSlippage, VolatilityVolumeShare
from .blotter import Blotter

log = logging.getLogger("Blotter")
warning_logger = logging.getLogger("AlgoWarning")


class SimulationBlotter(Blotter):
    def __init__(self, equity_slippage=None, future_slippage=None, equity_commission=None, future_commission=None,
                 cancel_policy=None):
        super().__init__(cancel_policy=cancel_policy)
        self.open_orders = defaultdict(list)
        self.orders = {}
        self.new_orders = []
        self.max_shares = int(1e11)
        self.slippage_models = {
            Equity: equity_slippage or FixedBasisPointsSlippage(),
            Future: future_slippage or VolatilityVolumeShare(volume_limit=DEFAULT_FUTURE_VOLUME_SLIPPAGE_BAR_LIMIT),
        }
        self.commission_models = {
            Equity: equity_commission or PerShare(),
            Future: future_commission or PerContract(cost=DEFAULT_PER_CONTRACT_COST,
                                                     exchange_fee=FUTURE_EXCHANGE_FEES_BY_SYMBOL),
        }

    def __repr__(self):
        return ("{class_name}(\n    slippage_models={slippage_models},\n    commission_models={commission_models},\n"
                "    open_orders={open_orders},\n    orders={orders},\n    new_orders={new_orders},\n"
                "    current_dt={current_dt})").format(
            class_name=self.__class__.__name__, slippage_models=self.slippage_models,
            commission_models=self.commission_models, open_orders=self.open_orders, orders=self.orders,
            new_orders=self.new_orders, current_dt=self.current_dt)

    def order(self, asset, amount, style, order_id=None):
        if amount == 0:
            return None
        elif amount > self.max_shares:
            raise OverflowError("Can't order more than %d shares" % self.max_shares)
        is_buy = amount > 0
        order = Order(dt=self.current_dt, asset=asset, amount=amount, stop=style.get_stop_price(is_buy),
                      limit=style.get_limit_price(is_buy), id=order_id)
        self.open_orders[order.asset].append(order)
        self.orders[order.id] = order
        self.new_orders.append(order)
        return order.id

    def cancel(self, order_id, relay_status=True):
        if order_id not in self.orders:
            return
        cur_order = self.orders[order_id]
        if cur_order.open:
            order_list = self.open_orders[cur_order.asset]
            if cur_order in order_list:
                order_list.remove(cur_order)
            if cur_order in self.new_orders:
                self.new_orders.remove(cur_order)
            cur_order.cancel()
            cur_order.dt = self.current_dt
            if relay_status:
                self.new_orders.append(cur_order)

    def cancel_all_orders_for_asset(self, asset, warn=False, relay_status=True):
        orders = self.open_orders[asset]
        for order in orders[:]:
            self.cancel(order.id, relay_status)
            if warn:
                if order.filled > 0:
                    warning_logger.warning("Your order for {order_amt} shares of {order_sym} has been partially filled."
                                           " {order_filled} shares were successfully purchased. {order_failed} shares "
                                           "were not filled by the end of day and were canceled.".format(
                                               order_amt=order.amount, order_sym=order.asset.symbol,
                                               order_filled=order.filled,
                                               order_failed=order.amount - order.filled))
                elif order.filled < 0:
                    warning_logger.warning("Your order for {order_amt} shares of {order_sym} has been partially filled."
                                           " {order_filled} shares were successfully sold. {order_failed} shares were "
                                           "not filled by the end of day and were canceled.".format(
                                               order_amt=order.amount, order_sym=order.asset.symbol,
                                               order_filled=-1 * order.filled,
                                               order_failed=-1 * (order.amount - order.filled)))
                else:
                    warning_logger.warning("Your order for {order_amt} shares of {order_sym} failed to fill by the end "
                                           "of day and was canceled.".format(order_amt=order.amount,
                                                                             order_sym=order.asset.symbol))
        assert not orders
        del self.open_orders[asset]

    def execute_cancel_policy(self, event):
        if self.cancel_policy.should_cancel(event):
            warn = self.cancel_policy.warn_on_cancel
            for asset in copy(self.open_orders):
                self.cancel_all_orders_for_asset(asset, warn, relay_status=False)

    def reject(self, order_id, reason=""):
        if order_id not in self.orders:
            return
        cur_order = self.orders[order_id]
        order_list = self.open_orders[cur_order.asset]
        if cur_order in order_list:
            order_list.remove(cur_order)
        if cur_order in self.new_orders:
            self.new_orders.remove(cur_order)
        cur_order.reject(reason=reason)
        cur_order.dt = self.current_dt
        self.new_orders.append(cur_order)

    def hold(self, order_id, reason=""):
        if order_id not in self.orders:
            return
        cur_order = self.orders[order_id]
        if cur_order.open:
            if cur_order in self.new_orders:
                self.new_orders.remove(cur_order)
            cur_order.hold(reason=reason)
            cur_order.dt = self.current_dt
            self.new_orders.append(cur_order)

    def process_splits(self, splits):
        for asset, ratio in splits:
            if asset not in self.open_orders:
                continue
            orders_to_modify = self.open_orders[asset]
            for order in orders_to_modify:
                order.handle_split(ratio)

    def get_transactions(self, bar_data):
        closed_orders = []
        transactions = []
        commissions = []
        if self.open_orders:
            for asset, asset_orders in self.open_orders.items():
                slippage = self.slippage_models[type(asset)]
                for order, txn in slippage.simulate(bar_data, asset, asset_orders):
                    commission = self.commission_models[type(asset)]
                    additional_commission = commission.calculate(order, txn)
                    if additional_commission > 0:
                        commissions.append({"asset": order.asset, "order": order, "cost": additional_commission})
                    order.filled += txn.amount
                    order.commission += additional_commission
                    order.dt = txn.dt
                    transactions.append(txn)
                    if not order.open:
                        closed_orders.append(order)
        return transactions, commissions, closed_orders

    def prune_orders(self, closed_orders):
        for order in closed_orders:
            asset = order.asset
            asset_orders = self.open_orders[asset]
            try:
                asset_orders.remove(order)
            except ValueError:
                continue
        for asset in list(self.open_orders.keys()):
            if len(self.open_orders[asset]) == 0:
                del self.open_orders[asset]

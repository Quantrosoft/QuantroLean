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
"""zipline.finance.slippage: slippage models - the fill price and amount of an order on a bar."""
import math
from abc import abstractmethod

import numpy as np
from pandas import isnull

from ..assets._assets import Equity, Future
from ..errors import HistoryWindowStartsBeforeData
from ..finance.constants import ROOT_SYMBOL_TO_ETA, DEFAULT_ETA
from ..finance.shared import FinancialModelMeta
from ..finance.transaction import create_transaction
from ..utils.dummy import DummyMapping

SELL = 1 << 0
BUY = 1 << 1
STOP = 1 << 2
LIMIT = 1 << 3

SQRT_252 = math.sqrt(252)

DEFAULT_EQUITY_VOLUME_SLIPPAGE_BAR_LIMIT = 0.025
DEFAULT_FUTURE_VOLUME_SLIPPAGE_BAR_LIMIT = 0.05


class LiquidityExceeded(Exception):
    pass


def fill_price_worse_than_limit_price(fill_price, order):
    if order.limit:
        if (order.direction > 0 and fill_price > order.limit) or (order.direction < 0 and fill_price < order.limit):
            return True
    return False


class SlippageModel(metaclass=FinancialModelMeta):
    allowed_asset_types = (Equity, Future)

    def __init__(self):
        self._volume_for_bar = 0

    @property
    def volume_for_bar(self):
        return self._volume_for_bar

    @abstractmethod
    def process_order(self, data, order):
        raise NotImplementedError("process_order")

    def simulate(self, data, asset, orders_for_asset):
        self._volume_for_bar = 0
        volume = data.current(asset, "volume")
        if volume == 0:
            return
        price = data.current(asset, "close")
        if isnull(price):
            return
        dt = data.current_dt
        for order in orders_for_asset:
            if order.open_amount == 0:
                continue
            order.check_triggers(price, dt)
            if not order.triggered:
                continue
            txn = None
            try:
                execution_price, execution_volume = self.process_order(data, order)
                if execution_price is not None:
                    txn = create_transaction(order, data.current_dt, execution_price, execution_volume)
            except LiquidityExceeded:
                break
            if txn:
                self._volume_for_bar += abs(txn.amount)
                yield order, txn

    def asdict(self):
        return self.__dict__


class NoSlippage(SlippageModel):
    @staticmethod
    def process_order(data, order):
        return (data.current(order.asset, "close"), order.open_amount)


class EquitySlippageModel(SlippageModel, metaclass=FinancialModelMeta):
    allowed_asset_types = (Equity,)


class FutureSlippageModel(SlippageModel, metaclass=FinancialModelMeta):
    allowed_asset_types = (Future,)


class VolumeShareSlippage(SlippageModel):
    def __init__(self, volume_limit=DEFAULT_EQUITY_VOLUME_SLIPPAGE_BAR_LIMIT, price_impact=0.1):
        super().__init__()
        self.volume_limit = volume_limit
        self.price_impact = price_impact

    def __repr__(self):
        return "{class_name}(volume_limit={volume_limit}, price_impact={price_impact})".format(
            class_name=self.__class__.__name__, volume_limit=self.volume_limit, price_impact=self.price_impact)

    def process_order(self, data, order):
        volume = data.current(order.asset, "volume")
        max_volume = self.volume_limit * volume
        remaining_volume = max_volume - self.volume_for_bar
        if remaining_volume < 1:
            raise LiquidityExceeded()
        cur_volume = int(min(remaining_volume, abs(order.open_amount)))
        if cur_volume < 1:
            return None, None
        price = data.current(order.asset, "close")
        if isnull(price):
            return None, None
        simulated_impact = (volume_share_of(self.volume_for_bar + cur_volume, volume, self.volume_limit) ** 2
                            * math.copysign(self.price_impact, order.direction) * price)
        impacted_price = price + simulated_impact
        if fill_price_worse_than_limit_price(impacted_price, order):
            return None, None
        return (impacted_price, math.copysign(cur_volume, order.direction))


def volume_share_of(total_volume, volume, limit):
    return min(total_volume / volume, limit)


class FixedSlippage(SlippageModel):
    def __init__(self, spread=0.0):
        super().__init__()
        self.spread = spread

    def __repr__(self):
        return "{class_name}(spread={spread})".format(class_name=self.__class__.__name__, spread=self.spread)

    def process_order(self, data, order):
        price = data.current(order.asset, "close")
        return (price + (self.spread / 2.0 * order.direction), order.amount)


class MarketImpactBase(SlippageModel):
    NO_DATA_VOLATILITY_SLIPPAGE_IMPACT = 10.0 / 10000

    def __init__(self):
        super().__init__()
        self._window_data_cache = {}

    @abstractmethod
    def get_txn_volume(self, data, order):
        raise NotImplementedError("get_txn_volume")

    @abstractmethod
    def get_simulated_impact(self, order, current_price, current_volume, txn_volume, mean_volume, volatility):
        raise NotImplementedError("get_simulated_impact")

    def process_order(self, data, order):
        if order.open_amount == 0:
            return None, None
        minute_data = data.current(order.asset, ["volume", "high", "low"])
        mean_volume, volatility = self._get_window_data(data, order.asset, 20)
        price = np.mean([minute_data["high"], minute_data["low"]])
        volume = minute_data["volume"]
        if not volume:
            return None, None
        txn_volume = int(min(self.get_txn_volume(data, order), abs(order.open_amount)))
        if txn_volume == 0:
            return None, None
        if mean_volume == 0 or np.isnan(volatility):
            simulated_impact = price * self.NO_DATA_VOLATILITY_SLIPPAGE_IMPACT
        else:
            simulated_impact = self.get_simulated_impact(order=order, current_price=price, current_volume=volume,
                                                         txn_volume=txn_volume, mean_volume=mean_volume,
                                                         volatility=volatility)
        impacted_price = price + math.copysign(simulated_impact, order.direction)
        if fill_price_worse_than_limit_price(impacted_price, order):
            return None, None
        return impacted_price, math.copysign(txn_volume, order.direction)

    def _get_window_data(self, data, asset, window_length):
        try:
            values = self._window_data_cache[asset]
        except KeyError:
            values = None
        if values is None:
            try:
                volume_history = data.history(asset, "volume", window_length + 1, "1d")
                close_history = data.history(asset, "close", window_length + 1, "1d")
            except HistoryWindowStartsBeforeData:
                return 0, np.nan
            close_volatility = close_history[:-1].pct_change()[1:].std(skipna=False)
            values = {"volume": volume_history[:-1].mean(), "close": close_volatility * SQRT_252}
            self._window_data_cache[asset] = values
        return values["volume"], values["close"]


class VolatilityVolumeShare(MarketImpactBase):
    allowed_asset_types = (Future,)

    def __init__(self, volume_limit, eta=ROOT_SYMBOL_TO_ETA):
        super().__init__()
        self.volume_limit = volume_limit
        if isinstance(eta, (int, float)):
            self._eta = DummyMapping(float(eta))
        else:
            self._eta = eta

    def __repr__(self):
        if isinstance(self._eta, DummyMapping):
            eta = self._eta["dummy key"]
        else:
            eta = "<varies>"
        return "{class_name}(volume_limit={volume_limit}, eta={eta})".format(
            class_name=self.__class__.__name__, volume_limit=self.volume_limit, eta=eta)

    def get_simulated_impact(self, order, current_price, current_volume, txn_volume, mean_volume, volatility):
        try:
            eta = self._eta[order.asset.root_symbol]
        except Exception:
            eta = DEFAULT_ETA
        psi = txn_volume / mean_volume
        market_impact = eta * volatility * math.sqrt(psi)
        return (current_price * market_impact) / 10000

    def get_txn_volume(self, data, order):
        volume = data.current(order.asset, "volume")
        return volume * self.volume_limit


class FixedBasisPointsSlippage(SlippageModel):
    def __init__(self, basis_points=5.0, volume_limit=0.1):
        super().__init__()
        self.basis_points = basis_points
        self.percentage = self.basis_points / 10000.0
        self.volume_limit = volume_limit

    def __repr__(self):
        return "{class_name}(basis_points={basis_points}, volume_limit={volume_limit})".format(
            class_name=self.__class__.__name__, basis_points=self.basis_points, volume_limit=self.volume_limit)

    def process_order(self, data, order):
        volume = data.current(order.asset, "volume")
        max_volume = int(self.volume_limit * volume)
        price = data.current(order.asset, "close")
        shares_to_fill = min(abs(order.open_amount), max_volume - self.volume_for_bar)
        if shares_to_fill == 0:
            raise LiquidityExceeded()
        return (price + price * (self.percentage * order.direction), shares_to_fill * order.direction)


if False:  # noqa - names the reference module also offers
    DummyMapping

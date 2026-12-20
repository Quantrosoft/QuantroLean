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
"""nautilus_trader.backtest.models: fill, fee, latency and margin models of the simulated venue.

[MODELS] The simulated exchange asks the fill model whether a resting limit fills (prob_fill_on_limit) and whether a
taker fill slips one tick (prob_slippage), from a random generator seeded with random_seed; the fee model gives each
fill's commission: MakerTakerFeeModel notional x the instrument's maker or taker fee (the default), FixedFeeModel a
fixed amount per fill (once per order when charge_commission_once), PerContractFeeModel an amount per unit. The
latency models are kept but do not delay commands."""
import math
import random
from decimal import Decimal

from nautilus_trader.model.enums import LiquiditySide
from nautilus_trader.model.objects import FIXED_PRECISION, Money


class FillModel:
    def __init__(self, prob_fill_on_limit: float = 1.0, prob_slippage: float = 0.0, random_seed=None,
                 config=None):
        if config is not None:
            prob_fill_on_limit = getattr(config, "prob_fill_on_limit", prob_fill_on_limit)
            prob_slippage = getattr(config, "prob_slippage", prob_slippage)
            random_seed = getattr(config, "random_seed", random_seed)
        for name, value in (("prob_fill_on_limit", prob_fill_on_limit), ("prob_slippage", prob_slippage)):
            if not 0.0 <= float(value) <= 1.0:
                raise ValueError(f"'{name}' not in range [0, 1], was {value}")
        self.prob_fill_on_limit = float(prob_fill_on_limit)
        self.prob_slippage = float(prob_slippage)
        self._rng = random.Random(random_seed)

    def _event(self, prob: float) -> bool:
        if prob >= 1.0:
            return True
        if prob <= 0.0:
            return False
        return self._rng.random() < prob

    def is_limit_filled(self) -> bool:
        return self._event(self.prob_fill_on_limit)

    def is_slipped(self) -> bool:
        return self._event(self.prob_slippage)

    def get_orderbook_for_fill_simulation(self, instrument, order, best_bid, best_ask):
        return None


class _NamedFillModel(FillModel):
    pass


class BestPriceFillModel(_NamedFillModel):
    pass


class OneTickSlippageFillModel(_NamedFillModel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.prob_slippage = 1.0


class ProbabilisticFillModel(_NamedFillModel):
    pass


class TwoTierFillModel(_NamedFillModel):
    pass


class ThreeTierFillModel(_NamedFillModel):
    pass


class LimitOrderPartialFillModel(_NamedFillModel):
    pass


class SizeAwareFillModel(_NamedFillModel):
    pass


class LiquidityAwareFillModel(_NamedFillModel):
    pass


class VolumeSensitiveFillModel(_NamedFillModel):
    pass


class CompetitionAwareFillModel(_NamedFillModel):
    pass


class MarketHoursFillModel(_NamedFillModel):
    pass


class LatencyModel:
    def __init__(self, base_latency_nanos: int = 1_000_000_000, insert_latency_nanos: int = 0,
                 update_latency_nanos: int = 0, cancel_latency_nanos: int = 0, config=None):
        self.base_latency_nanos = int(base_latency_nanos)
        self.insert_latency_nanos = self.base_latency_nanos + int(insert_latency_nanos)
        self.update_latency_nanos = self.base_latency_nanos + int(update_latency_nanos)
        self.cancel_latency_nanos = self.base_latency_nanos + int(cancel_latency_nanos)


class FeeModel:
    def get_commission(self, order, fill_qty, fill_px, instrument) -> Money:
        raise NotImplementedError("method `get_commission` must be implemented in the subclass")


class MakerTakerFeeModel(FeeModel):
    def __init__(self, config=None):
        pass

    def get_commission(self, order, fill_qty, fill_px, instrument) -> Money:
        """[FEE-FLOAT] measured (12000 FX taker fills, BTCUSDT fills, corpus MACD fills): ((quantity x multiplier) x
        price) x fee multiplied in doubles, scaled by 10^precision of the currency and rounded half away from zero in
        one step - 100000 x 1.0975 x 0.00002 is 2.19 (the double is just below 2.195), 1000000 x 1.04225 x 0.00002
        is 20.85 (the scaled double is 2084.5; Python's round() gives 20.84)"""
        side = order.liquidity_side
        if side == LiquiditySide.MAKER:
            fee = instrument.maker_fee
        elif side == LiquiditySide.TAKER:
            fee = instrument.taker_fee
        else:
            raise ValueError(f"invalid `LiquiditySide`, was {side.name}")
        inverse = getattr(instrument, "is_inverse", False)
        cur = instrument.base_currency if inverse else instrument.quote_currency
        mult = float(instrument.multiplier.as_decimal())
        notional = fill_qty.as_double() * mult / fill_px.as_double() if inverse else \
            fill_qty.as_double() * mult * fill_px.as_double()
        v = notional * float(fee) * 10 ** cur.precision
        units = int(math.floor(v + 0.5)) if v >= 0 else -int(math.floor(-v + 0.5))
        return Money.from_raw(units * 10 ** (FIXED_PRECISION - cur.precision), cur)


class FixedFeeModel(FeeModel):
    def __init__(self, commission=None, charge_commission_once: bool = True, config=None):
        if config is not None:
            commission = Money.from_str(config.commission) if isinstance(getattr(config, "commission", None),
                                                                         str) else config.commission
            charge_commission_once = getattr(config, "charge_commission_once", charge_commission_once)
        if commission is None or not isinstance(commission, Money):
            raise TypeError("'commission' was not a Money")
        if commission.as_double() < 0:
            raise ValueError("'commission' was negative")
        self._commission = commission
        self._zero = Money(0, commission.currency)
        self._once = bool(charge_commission_once)

    def get_commission(self, order, fill_qty, fill_px, instrument) -> Money:
        if self._once and order.filled_qty.as_double() > 0:
            return self._zero
        return self._commission


class PerContractFeeModel(FeeModel):
    def __init__(self, commission=None, config=None):
        if config is not None:
            commission = Money.from_str(config.commission) if isinstance(getattr(config, "commission", None),
                                                                         str) else config.commission
        if commission is None or not isinstance(commission, Money):
            raise TypeError("'commission' was not a Money")
        self._commission = commission

    def get_commission(self, order, fill_qty, fill_px, instrument) -> Money:
        return Money(self._commission.as_decimal() * fill_qty.as_decimal(), self._commission.currency)


class MarginModel:
    def __init__(self, config=None):
        self.config = config

    def calculate_margin_init(self, instrument, quantity, price, leverage, use_quote_for_inverse=False):
        notional = instrument.notional_value(quantity, price, use_quote_for_inverse).as_decimal()
        return Money(notional * Decimal(instrument.margin_init) / Decimal(leverage),
                     instrument.get_settlement_currency())

    def calculate_margin_maint(self, instrument, side, quantity, price, leverage, use_quote_for_inverse=False):
        notional = instrument.notional_value(quantity, price, use_quote_for_inverse).as_decimal()
        return Money(notional * Decimal(instrument.margin_maint) / Decimal(leverage),
                     instrument.get_settlement_currency())


class LeveragedMarginModel(MarginModel):
    pass


class StandardMarginModel(MarginModel):
    def calculate_margin_init(self, instrument, quantity, price, leverage, use_quote_for_inverse=False):
        return super().calculate_margin_init(instrument, quantity, price, 1, use_quote_for_inverse)

    def calculate_margin_maint(self, instrument, side, quantity, price, leverage, use_quote_for_inverse=False):
        return super().calculate_margin_maint(instrument, side, quantity, price, 1, use_quote_for_inverse)

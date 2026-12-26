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
"""hummingbot.smart_components: the names hummingbot 1.14 to 1.25 used for its executors and controllers, on top of strategy_v2.

[OLD-COMPONENTS] A bot of those years describes a position with PositionConfig (exchange, stop loss, take profit, ... in one
record), and a controller with a list of order levels (side, amount, spread factor, refresh and cooldown time, barriers).
An executor handler asks the controller about every level once a second: a level without an executor gets one when the
controller answers with a position; an order that waits longer than the refresh time is taken back, a position the
controller wants closed is closed, and a level whose executor ended waits for its cooldown. All old module names lead here;
controllers the platform shipped (smart_components.controllers.*) are looked for next to the bot.

[MOVED-COMPONENTS] The last versions before 2.0 kept today's controllers and executors in this package: those module names lead to
strategy_v2."""
import importlib
import os
import sys
import types
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional, Union

import pandas as pd
from pydantic import BaseModel, ConfigDict, field_validator

from hummingbot.client.config.config_data_types import ClientModelMeta
from hummingbot.core.data_type.common import OrderType, PositionMode, PositionSide, TradeType
from hummingbot.data_feed.candles_feed.candles_factory import CandlesFactory
from hummingbot.data_feed.candles_feed.data_types import CandlesConfig
from hummingbot.strategy_v2.executors.position_executor.data_types import PositionExecutorConfig, TripleBarrierConfig
from hummingbot.strategy_v2.executors.position_executor.data_types import TrailingStop as NewTrailingStop
from hummingbot.strategy_v2.executors.position_executor.position_executor import PositionExecutor as NewPositionExecutor
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executors import CloseType, TrackedOrder
from hummingbot.strategy_v2.runnable_base import RunnableBase
from hummingbot.strategy_v2.utils.distributions import Distributions


class PositionExecutorStatus(Enum):
    NOT_STARTED = 1
    ACTIVE_POSITION = 2
    COMPLETED = 3


class ExecutorHandlerStatus(Enum):
    NOT_STARTED = 1
    ACTIVE = 2
    TERMINATED = 3


class _Record(BaseModel, metaclass=ClientModelMeta):
    model_config = ConfigDict(arbitrary_types_allowed=True)


class TrailingStop(_Record, NewTrailingStop):         # a TripleBarrierConfig of the later versions takes it too
    activation_price_delta: Optional[Decimal] = None
    activation_price: Optional[Decimal] = None                   # its later name
    trailing_delta: Decimal


class PositionConfig(_Record):
    timestamp: float
    trading_pair: str
    exchange: str
    side: Union[TradeType, PositionSide]
    amount: Decimal
    take_profit: Optional[Decimal] = None
    stop_loss: Optional[Decimal] = None
    time_limit: Optional[float] = None
    trailing_stop: Optional[TrailingStop] = None
    entry_price: Optional[Decimal] = None
    order_type: Optional[OrderType] = None                       # until 1.15 there was one type, that of the opening order
    open_order_type: OrderType = OrderType.MARKET
    take_profit_order_type: OrderType = OrderType.MARKET
    stop_loss_order_type: OrderType = OrderType.MARKET
    time_limit_order_type: OrderType = OrderType.MARKET
    leverage: int = 1

    def executor_config(self) -> PositionExecutorConfig:
        trail = self.trailing_stop
        single = self.order_type is not None                     # with one type the take profit was a resting limit order
        return PositionExecutorConfig(
            timestamp=self.timestamp, trading_pair=self.trading_pair, connector_name=self.exchange,
            side=TradeType.BUY if self.side in (TradeType.BUY, PositionSide.LONG) else TradeType.SELL,
            entry_price=self.entry_price, amount=self.amount, leverage=self.leverage,
            triple_barrier_config=TripleBarrierConfig(
                stop_loss=self.stop_loss, take_profit=self.take_profit,
                time_limit=None if self.time_limit is None else int(self.time_limit),
                trailing_stop=trail and NewTrailingStop(activation_price=trail.activation_price_delta or trail.activation_price or 0,
                                                        trailing_delta=trail.trailing_delta),
                open_order_type=self.order_type if single else self.open_order_type,
                take_profit_order_type=OrderType.LIMIT if single else self.take_profit_order_type))


class PositionExecutor(NewPositionExecutor):
    """the position executor with its old constructor and property names"""

    def __init__(self, strategy, position_config=None, update_interval: float = 1.0, config=None, **fields):
        if isinstance(strategy, (PositionConfig, PositionExecutorConfig)):   # its first form: the position, then the strategy
            strategy, position_config = position_config, strategy
        old = position_config if position_config is not None else config
        if old is None:
            old = PositionConfig(**fields)
        self.position_config = old
        super().__init__(strategy=strategy, config=old.executor_config() if isinstance(old, PositionConfig) else old,
                         update_interval=update_interval)

    @property
    def executor_status(self):
        if self.is_closed:
            return PositionExecutorStatus.COMPLETED
        return PositionExecutorStatus.ACTIVE_POSITION if self.open_filled_amount > 0 else PositionExecutorStatus.NOT_STARTED

    exchange = property(lambda self: self.config.connector_name)
    trading_pair = property(lambda self: self.config.trading_pair)
    side = property(lambda self: self.config.side)
    amount = property(lambda self: self.config.amount)
    timestamp = property(lambda self: self.config.timestamp)
    trade_pnl = property(lambda self: self.trade_pnl_pct)
    net_pnl = property(lambda self: self.net_pnl_pct)
    pnl = property(lambda self: self.net_pnl_pct)
    cum_fee_quote = property(lambda self: self.cum_fees_quote)
    open_order = property(lambda self: self._open_order)
    close_order = property(lambda self: self._close_order)
    open_order_type = property(lambda self: self.config.triple_barrier_config.open_order_type)
    take_profit_order_type = property(lambda self: self.config.triple_barrier_config.take_profit_order_type)
    stop_loss_order_type = property(lambda self: self.config.triple_barrier_config.stop_loss_order_type)
    time_limit_order_type = property(lambda self: self.config.triple_barrier_config.time_limit_order_type)


class TripleBarrierConf(_Record):
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    time_limit: Optional[int] = None
    trailing_stop_activation_price_delta: Optional[Decimal] = None
    trailing_stop_trailing_delta: Optional[Decimal] = None
    open_order_type: OrderType = OrderType.LIMIT
    take_profit_order_type: OrderType = OrderType.MARKET
    stop_loss_order_type: OrderType = OrderType.MARKET
    time_limit_order_type: OrderType = OrderType.MARKET


class OrderLevel(_Record):
    level: int
    side: TradeType
    order_amount_usd: Decimal
    spread_factor: Decimal = Decimal("0.0")
    order_refresh_time: int = 60
    cooldown_time: int = 0
    triple_barrier_conf: TripleBarrierConf

    @field_validator("side", mode="before")
    @classmethod
    def _side(cls, v):
        return TradeType[v.upper()] if isinstance(v, str) else v

    @property
    def level_id(self) -> str:
        return f"{self.side.name}_{self.level}"


class OrderLevelBuilder:
    """the same series of amounts, spread factors and barriers for the buying and the selling side"""

    def __init__(self, n_levels: int):
        self.n_levels = n_levels

    def resolve_input(self, value) -> list:
        """one value for every level, a list with one for each, or {"method": name of a Distributions series, "params": its arguments}"""
        if isinstance(value, dict):
            return list(getattr(Distributions, value["method"])(n_levels=self.n_levels, **value["params"]))
        if isinstance(value, (list, tuple)):
            if len(value) != self.n_levels:
                raise ValueError(f"{len(value)} values for {self.n_levels} levels")
            return list(value)
        return [value] * self.n_levels

    def build_order_levels(self, amounts, spreads, triple_barrier_confs=None, order_refresh_time=60 * 5, cooldown_time=0,
                           sides: Optional[List[TradeType]] = None) -> List[OrderLevel]:
        columns = [self.resolve_input(v) for v in (amounts, spreads, triple_barrier_confs or TripleBarrierConf(),
                                                   order_refresh_time, cooldown_time)]
        return [OrderLevel(level=i, side=side, order_amount_usd=a, spread_factor=s, triple_barrier_conf=b, order_refresh_time=r,
                           cooldown_time=c)
                for i, (a, s, b, r, c) in enumerate(zip(*columns)) for side in sides or [TradeType.BUY, TradeType.SELL]]


class ControllerConfigBase(_Record):
    strategy_name: str = ""
    exchange: str
    trading_pair: str
    candles_config: List[CandlesConfig] = []
    order_levels: List[OrderLevel] = []
    close_price_trading_pair: Optional[str] = None


class ControllerBase:
    """candles and settings of a strategy; get_processed_data gives its table, get_position_config the position of a level"""

    def __init__(self, config: ControllerConfigBase, excluded_parameters: Optional[List[str]] = None):
        self.config = config
        self.candles = self.initialize_candles(config.candles_config)
        self.close_price_trading_pair = config.close_price_trading_pair or config.trading_pair
        self._excluded_parameters = excluded_parameters or ["order_levels", "candles_config"]

    def initialize_candles(self, candles_config: List[CandlesConfig]):
        return [CandlesFactory.get_candle(c) for c in candles_config]

    def start(self) -> None:
        for candle in self.candles:
            candle.start()

    def stop(self) -> None:
        for candle in self.candles:
            candle.stop()

    @property
    def all_candles_ready(self) -> bool:
        return all(c.ready for c in self.candles)

    @property
    def is_perpetual(self) -> bool:
        return "perpetual" in self.config.exchange

    def get_processed_data(self) -> pd.DataFrame:
        raise NotImplementedError

    def update_strategy_markets_dict(self, markets_dict: Optional[dict] = None) -> dict:
        markets = {} if markets_dict is None else markets_dict
        markets.setdefault(self.config.exchange, set()).add(self.config.trading_pair)
        return markets

    def get_close_price(self, *names: str) -> Decimal:
        """the last close of a trading pair; until 1.21 its connector was named first"""
        pair = self.config.close_price_trading_pair or names[-1]
        mine = [c for c in self.candles if getattr(c, "_trading_pair", None) == pair] or self.candles
        return Decimal(str(mine[0].candles_df["close"].iloc[-1]))

    def get_balance_required_by_order_levels(self) -> Dict[TradeType, Decimal]:
        return {side: sum((x.order_amount_usd for x in self.config.order_levels if x.side == side), Decimal("0"))
                for side in (TradeType.BUY, TradeType.SELL)}

    def filter_executors_df(self, df):
        return df

    def get_csv_prefix(self) -> str:
        return f"{self.config.strategy_name}"

    def extra_columns_to_show(self) -> list:
        return []

    def to_format_status(self) -> list:
        return [f"{k}: {v}" for k, v in self.config.model_dump().items() if k not in self._excluded_parameters]

    def refresh_order_condition(self, executor, order_level) -> bool:
        return False

    def early_stop_condition(self, executor, order_level) -> bool:
        return False

    def cooldown_condition(self, executor, order_level) -> bool:
        return False


class _SidedConfig(ControllerConfigBase):
    exchange: str = "binance_perpetual"
    trading_pair: str = "BTC-USDT"
    leverage: int = 10
    position_mode: PositionMode = PositionMode.HEDGE


class MarketMakingControllerConfigBase(_SidedConfig):
    pass


class DirectionalTradingControllerConfigBase(_SidedConfig):
    pass


class MarketMakingControllerBase(ControllerBase):
    def get_price_and_spread_multiplier(self):
        """the last price multiplier and spread multiplier of the controller's table"""
        last = self.get_processed_data().iloc[-1]
        return Decimal(str(last["price_multiplier"])), Decimal(str(last["spread_multiplier"]))

    def get_position_config(self, order_level: OrderLevel) -> Optional[PositionConfig]:
        raise NotImplementedError


class DirectionalTradingControllerBase(ControllerBase):
    def get_signal(self) -> int:
        return self.get_processed_data()["signal"].iloc[-1]

    def get_spread_multiplier(self, order_level: Optional[OrderLevel] = None) -> Decimal:
        df = self.get_processed_data()
        return Decimal(str(df["target"].iloc[-1])) if "target" in df.columns else Decimal("1.0")

    def get_position_config(self, order_level: OrderLevel, signal: int) -> Optional[PositionConfig]:
        """a position on the side of the signal, the level's spread factor below (above) the last price"""
        if signal != (1 if order_level.side == TradeType.BUY else -1):
            return None
        price = self.get_close_price(self.config.trading_pair)
        if order_level.spread_factor:
            price *= 1 - signal * order_level.spread_factor * self.get_spread_multiplier(order_level)
        b = order_level.triple_barrier_conf
        trail = TrailingStop(activation_price_delta=b.trailing_stop_activation_price_delta,
                             trailing_delta=b.trailing_stop_trailing_delta) \
            if b.trailing_stop_activation_price_delta and b.trailing_stop_trailing_delta else None
        return PositionConfig(timestamp=0, trading_pair=self.config.trading_pair, exchange=self.config.exchange,
                              side=order_level.side, amount=order_level.order_amount_usd / price, entry_price=price,
                              take_profit=b.take_profit, stop_loss=b.stop_loss, time_limit=b.time_limit, trailing_stop=trail,
                              open_order_type=b.open_order_type, take_profit_order_type=b.take_profit_order_type,
                              stop_loss_order_type=b.stop_loss_order_type, time_limit_order_type=b.time_limit_order_type,
                              leverage=self.config.leverage)


class ExecutorHandlerBase(RunnableBase):
    def __init__(self, strategy, controller, update_interval: float = 1.0, executors_update_interval: float = 1.0):
        super().__init__(update_interval)
        self.strategy, self.controller = strategy, controller
        self.executors_update_interval = executors_update_interval
        self.position_executors = {x.level_id: None for x in controller.config.order_levels}
        self.stored_executors: list = []

    @property
    def status(self) -> ExecutorHandlerStatus:
        return {RunnableStatus.NOT_STARTED: ExecutorHandlerStatus.NOT_STARTED,
                RunnableStatus.TERMINATED: ExecutorHandlerStatus.TERMINATED}.get(self._status, ExecutorHandlerStatus.ACTIVE)

    def start(self):
        self.controller.start()
        config = self.controller.config
        if self.controller.is_perpetual:
            connector = self.strategy.connectors[config.exchange]
            connector.set_position_mode(getattr(config, "position_mode", PositionMode.HEDGE))
            connector.set_leverage(trading_pair=config.trading_pair, leverage=getattr(config, "leverage", 1))
        super().start()

    def on_stop(self):
        self.controller.stop()

    def create_executor(self, position_config, order_level: OrderLevel):
        if not position_config.timestamp:
            position_config.timestamp = self.strategy.current_timestamp
        self.position_executors[order_level.level_id] = PositionExecutor(self.strategy, position_config,
                                                                         self.executors_update_interval)

    def store_executor(self, executor, order_level: OrderLevel):
        self.stored_executors.append(executor)
        self.position_executors[order_level.level_id] = None

    def positions(self, order_level: OrderLevel):
        """the position to open at a free level, None for none"""
        raise NotImplementedError

    async def control_task(self):
        if not self.controller.all_candles_ready:
            return
        for level in self.controller.config.order_levels:
            executor = self.position_executors[level.level_id]
            if executor is None:
                config = self.positions(level)
                if config:
                    self.create_executor(config, level)
            elif executor.is_closed:
                if not self.controller.cooldown_condition(executor, level):
                    self.store_executor(executor, level)
            elif executor.status == RunnableStatus.RUNNING:      # not while it is closing
                if executor.executor_status == PositionExecutorStatus.ACTIVE_POSITION:
                    if self.controller.early_stop_condition(executor, level):
                        executor.early_stop()
                elif self.controller.refresh_order_condition(executor, level):
                    executor.early_stop()

    def close_open_positions(self, connector_name: Optional[str] = None, trading_pair: Optional[str] = None):
        for executor in self.position_executors.values():
            if executor is not None and not executor.is_closed:
                executor.early_stop()

    def to_format_status(self) -> str:
        lines = [str(x) for x in self.controller.to_format_status()]
        for level_id, executor in self.position_executors.items():
            lines += [f"level {level_id}"] + (executor.to_format_status() if executor else ["no executor"])
        return "\n".join(lines)


class MarketMakingExecutorHandler(ExecutorHandlerBase):
    def positions(self, order_level: OrderLevel):
        return self.controller.get_position_config(order_level)


class DirectionalTradingExecutorHandler(ExecutorHandlerBase):
    async def control_task(self):
        self._signal = None                                      # one signal for all levels of a pass
        await super().control_task()

    def positions(self, order_level: OrderLevel):
        if self._signal is None:
            self._signal = self.controller.get_signal()
        return self.controller.get_position_config(order_level, self._signal) if self._signal != 0 else None


_POSITION = {c.__name__: c for c in (PositionConfig, PositionExecutorStatus, TrailingStop, CloseType, TrackedOrder,
                                     PositionExecutorConfig, TripleBarrierConfig, PositionExecutor)}
_MODULES = {
    "position_executor": _POSITION, "position_executor.data_types": _POSITION, "position_executor.position_executor": _POSITION,
    "executors": {}, "executors.position_executor": _POSITION, "executors.position_executor.data_types": _POSITION,
    "executors.position_executor.position_executor": _POSITION,
    "models": {}, "models.base": {"SmartComponentStatus": RunnableStatus},
    "smart_component_base": {"SmartComponentBase": RunnableBase}, "utils": {},
    "utils.distributions": {"Distributions": Distributions}, "utils.order_level_builder": {"OrderLevelBuilder": OrderLevelBuilder},
    "order_level_distributions": {}, "order_level_distributions.distributions": {"Distributions": Distributions},
    "order_level_distributions.order_level_builder": {"OrderLevelBuilder": OrderLevelBuilder},
    "strategy_frameworks": {},
    "strategy_frameworks.data_types": {"ExecutorHandlerStatus": ExecutorHandlerStatus, "OrderLevel": OrderLevel,
                                       "TripleBarrierConf": TripleBarrierConf},
    "strategy_frameworks.controller_base": {"ControllerBase": ControllerBase, "ControllerConfigBase": ControllerConfigBase},
    "strategy_frameworks.executor_handler_base": {"ExecutorHandlerBase": ExecutorHandlerBase},
}
for _kind, _classes in (("market_making", (MarketMakingControllerBase, MarketMakingControllerConfigBase, MarketMakingExecutorHandler)),
                        ("directional_trading", (DirectionalTradingControllerBase, DirectionalTradingControllerConfigBase,
                                                 DirectionalTradingExecutorHandler))):
    _names = {c.__name__: c for c in _classes}
    for _part in ("", f".{_kind}_controller_base", f".{_kind}_executor_handler"):
        _MODULES[f"strategy_frameworks.{_kind}{_part}"] = _names
for _name, _content in _MODULES.items():
    _full = f"{__name__}.{_name}"
    _module = types.ModuleType(_full, "an old module name of hummingbot, see hummingbot.smart_components")
    _module.__dict__.update(_content, __path__=[])
    sys.modules[_full] = _module
    _parent, _, _last = _full.rpartition(".")
    if not hasattr(sys.modules[_parent], _last) or _name.count(".") == 0:
        setattr(sys.modules[_parent], _last, _module)
_controllers = types.ModuleType(__name__ + ".controllers", "controllers shipped with hummingbot, found next to the bot")
_controllers.__path__ = [p for p in (os.path.join(x or ".", "hummingbot", "smart_components", "controllers") for x in sys.path)
                         if os.path.isdir(p)]
sys.modules[_controllers.__name__] = controllers = _controllers


def _moved(name: str) -> None:
    """[MOVED-COMPONENTS]; strategy_v2's module is imported when a name of it is asked for"""
    full, new = f"{__name__}.{name}", f"hummingbot.strategy_v2.{name}"
    module = sys.modules.get(full) or types.ModuleType(full, f"an old module name of hummingbot, see {new}")
    module.__dict__.setdefault("__path__", [])

    def ask(attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        return getattr(importlib.import_module(new), attr)
    module.__getattr__ = ask
    sys.modules[full] = module
    parent, _, last = full.rpartition(".")
    setattr(sys.modules[parent], last, module)


for _name in ("controllers.controller_base", "controllers.directional_trading_controller_base", "controllers.market_making_controller_base",
              "models.base", "models.executor_actions", "models.executors", "models.executors_info", "utils.common",
              "executors.data_types", "executors.executor_base", "executors.executor_orchestrator",
              *(f"executors.{x}_executor{y}" for x in ("dca", "arbitrage", "twap", "xemm") for y in ("", ".data_types", f".{x}_executor")),
              "executors.position_executor.data_types", "executors.position_executor.position_executor"):
    _moved(_name)

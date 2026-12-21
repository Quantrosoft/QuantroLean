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
"""DirectionalStrategyBase: a script that opens one PositionExecutor per signal (get_signal: +1 / -1 / 0) with a
triple barrier from its class attributes, at most max_executors at a time and one per cooldown_after_execution;
closed executors are appended to a CSV file in the data folder. hummingbot imports pandas_ta here, so a script on
this base needs that library installed."""
import datetime
import os
from decimal import Decimal
from typing import Dict, List, Set

import pandas as pd
import pandas_ta as ta  # noqa: F401

from hummingbot import data_path
from hummingbot.connector.connector_base import ConnectorBase
from hummingbot.core.data_type.common import OrderType, PositionAction, PositionMode, PositionSide, TradeType
from hummingbot.data_feed.candles_feed.candles_base import CandlesBase
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.position_executor.data_types import (
    PositionExecutorConfig,
    TrailingStop,
    TripleBarrierConfig,
)
from hummingbot.strategy_v2.executors.position_executor.position_executor import PositionExecutor

CSV_COLUMNS = ("timestamp", "exchange", "trading_pair", "side", "amount", "trade_pnl", "trade_pnl_quote",
               "cum_fee_quote", "net_pnl_quote", "net_pnl", "close_timestamp", "close_type", "entry_price",
               "close_price", "sl", "tp", "tl", "open_order_type", "take_profit_order_type", "stop_loss_order_type",
               "time_limit_order_type", "leverage")


class DirectionalStrategyBase(ScriptStrategyBase):
    directional_strategy_name: str
    trading_pair: str
    exchange: str
    max_executors: int = 1
    position_mode: PositionMode = PositionMode.HEDGE
    active_executors: List[PositionExecutor] = []
    stored_executors: List[PositionExecutor] = []
    stop_loss: float = 0.01
    take_profit: float = 0.01
    time_limit: int = 120
    open_order_type = OrderType.MARKET
    open_order_slippage_buffer: float = 0.001
    take_profit_order_type: OrderType = OrderType.MARKET
    stop_loss_order_type: OrderType = OrderType.MARKET
    time_limit_order_type: OrderType = OrderType.MARKET
    trailing_stop_activation_delta = 0.003
    trailing_stop_trailing_delta = 0.001
    cooldown_after_execution = 30
    candles: List[CandlesBase]
    set_leverage_flag = None
    leverage = 1
    order_amount_usd = Decimal("10")
    markets: Dict[str, Set[str]] = {}

    @property
    def all_candles_ready(self):
        return all([candle.ready for candle in self.candles])

    @property
    def is_perpetual(self):
        return "perpetual" in self.exchange

    @property
    def max_active_executors_condition(self):
        return len(self.get_active_executors()) < self.max_executors

    @property
    def time_between_signals_condition(self):
        return self.current_timestamp - self.get_timestamp_of_last_executor() > self.cooldown_after_execution

    def get_csv_path(self) -> str:
        today = datetime.datetime.today()
        return (data_path() + f"/{self.directional_strategy_name}_position_executors_{self.exchange}_"
                f"{self.trading_pair}_{today.day:02d}-{today.month:02d}-{today.year}.csv")

    def __init__(self, connectors: Dict[str, ConnectorBase]):
        super().__init__(connectors)
        self.triple_barrier_conf = TripleBarrierConfig(
            stop_loss=Decimal(self.stop_loss), take_profit=Decimal(self.take_profit), time_limit=self.time_limit,
            trailing_stop=TrailingStop(activation_price=Decimal(self.trailing_stop_activation_delta),
                                       trailing_delta=Decimal(self.trailing_stop_trailing_delta)),
            open_order_type=self.open_order_type, take_profit_order_type=self.take_profit_order_type,
            stop_loss_order_type=self.stop_loss_order_type, time_limit_order_type=self.time_limit_order_type)
        for candle in self.candles:
            candle.start()

    def candles_formatted_list(self, candles_df: pd.DataFrame, columns_to_show: List):
        lines = []
        candles_df = candles_df.copy()
        candles_df["timestamp"] = pd.to_datetime(candles_df["timestamp"], unit="s")
        lines.extend(["    " + line for line in candles_df[columns_to_show].tail().to_string(index=False).split("\n")])
        lines.extend(["\n" + "-" * 107 + "\n"])
        return lines

    def on_stop(self):
        if self.is_perpetual:
            self.close_open_positions()
        for candle in self.candles:
            candle.stop()

    def get_active_executors(self) -> List[PositionExecutor]:
        return [e for e in self.active_executors if not e.is_closed]

    def get_closed_executors(self) -> List[PositionExecutor]:
        return [e for e in self.active_executors if e.is_closed]

    def get_timestamp_of_last_executor(self):
        if len(self.stored_executors) > 0:
            return self.stored_executors[-1].close_timestamp
        return 0

    def on_tick(self):
        self.clean_and_store_executors()
        if self.is_perpetual:
            self.check_and_set_leverage()
        if self.max_active_executors_condition and self.all_candles_ready and self.time_between_signals_condition:
            position_config = self.get_position_config()
            if position_config:
                self.active_executors.append(PositionExecutor(strategy=self, config=position_config))

    def get_position_config(self):
        signal = self.get_signal()
        if signal == 0:
            return None
        price = self.connectors[self.exchange].get_mid_price(self.trading_pair)
        side = TradeType.BUY if signal == 1 else TradeType.SELL
        if self.open_order_type.is_limit_type():
            price = price * (1 - signal * self.open_order_slippage_buffer)
        return PositionExecutorConfig(timestamp=self.current_timestamp, trading_pair=self.trading_pair,
                                      connector_name=self.exchange, side=side, amount=self.order_amount_usd / price,
                                      entry_price=price, triple_barrier_config=self.triple_barrier_conf,
                                      leverage=self.leverage)

    def get_signal(self):
        raise NotImplementedError

    def format_status(self) -> str:
        if not self.ready_to_trade:
            return "Market connectors are not ready."
        lines = []
        if len(self.stored_executors) > 0:
            lines.extend(["\n" + "#" * 34 + " Closed Executors " + "#" * 34])
        for executor in self.stored_executors:
            lines.extend([f"|Signal id: {executor.config.timestamp}"])
            lines.extend(executor.to_format_status())
            lines.extend(["-" * 107])
        if len(self.active_executors) > 0:
            lines.extend(["\n" + "#" * 34 + " Active Executors " + "#" * 34])
        for executor in self.active_executors:
            lines.extend([f"|Signal id: {executor.config.timestamp}"])
            lines.extend(executor.to_format_status())
        if self.all_candles_ready:
            lines.extend(["\n" + "#" * 34 + " Market Data " + "#" * 34 + "\n"])
            lines.extend([f"Value: {self.get_signal()}"])
            lines.extend(self.market_data_extra_info())
        else:
            lines.extend(["", "  No data collected."])
        return "\n".join(lines)

    def check_and_set_leverage(self):
        if not self.set_leverage_flag:
            for connector in self.connectors.values():
                for trading_pair in connector.trading_pairs:
                    connector.set_position_mode(self.position_mode)
                    connector.set_leverage(trading_pair=trading_pair, leverage=self.leverage)
            self.set_leverage_flag = True

    def clean_and_store_executors(self):
        to_store = [e for e in self.active_executors if e.is_closed]
        csv_path = self.get_csv_path()
        if not os.path.exists(csv_path):
            pd.DataFrame([CSV_COLUMNS]).to_csv(csv_path, mode="a", header=False, index=False)
        for e in to_store:
            self.stored_executors.append(e)
            barrier = e.config.triple_barrier_config
            row = (e.config.timestamp, e.config.connector_name, e.config.trading_pair, e.config.side,
                   e.config.amount, e.trade_pnl_pct, e.trade_pnl_quote, e.cum_fees_quote, e.net_pnl_quote,
                   e.net_pnl_pct, e.close_timestamp, e.close_type, e.entry_price, e.close_price, barrier.stop_loss,
                   barrier.take_profit, barrier.time_limit, barrier.open_order_type, barrier.take_profit_order_type,
                   barrier.stop_loss_order_type, barrier.time_limit_order_type, self.leverage)
            pd.DataFrame([row]).to_csv(self.get_csv_path(), mode="a", header=False, index=False)
        self.active_executors = [e for e in self.active_executors if not e.is_closed]

    def close_open_positions(self):
        for connector_name, connector in self.connectors.items():
            for trading_pair, position in connector.account_positions.items():
                if position.position_side == PositionSide.LONG:
                    self.sell(connector_name=connector_name, trading_pair=position.trading_pair,
                              amount=abs(position.amount), order_type=OrderType.MARKET,
                              price=connector.get_mid_price(position.trading_pair),
                              position_action=PositionAction.CLOSE)
                elif position.position_side == PositionSide.SHORT:
                    self.buy(connector_name=connector_name, trading_pair=position.trading_pair,
                             amount=abs(position.amount), order_type=OrderType.MARKET,
                             price=connector.get_mid_price(position.trading_pair),
                             position_action=PositionAction.CLOSE)

    def market_data_extra_info(self):
        return ["\n"]

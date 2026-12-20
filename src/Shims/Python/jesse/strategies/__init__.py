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
"""jesse.strategies: the Strategy base class every jesse strategy extends, and `cached`.

One execution (_execute, once per candle of the route's timeframe): before(); cancel unfilled entries when flat and
should_cancel_entry(); with an open position update_position() and resubmit what the strategy changed in
self.buy / self.sell / self.stop_loss / self.take_profit; run queued market orders; when flat and without entry
orders ask should_long() / should_short() and submit go_long() / go_short()'s orders (a price within 0.015 % of the
current one is a market order, above it a stop (buy) or limit (sell), below it a limit (buy) or stop (sell));
after(); update_chart(). Fills call back into _on_updated_position, which tells open / close / increase / reduce
apart by the position's qty before and after the fill. At the end of the backtest an open position is closed at
the current price (_terminate)."""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Union

import numpy as np

import jesse.helpers as jh
import jesse.services.logger as logger
from jesse import exceptions
from jesse.enums import order_submitted_via, order_types, sides
from jesse.models.ClosedTrade import ClosedTrade
from jesse.models.FuturesExchange import FuturesExchange
from jesse.models.Order import Order
from jesse.models.Position import Position
from jesse.models.Route import Route
from jesse.models.SpotExchange import SpotExchange
from jesse.services import candle_service, metrics, order_service
from jesse.services.broker import Broker
from jesse.services.cache import cached
from jesse.services.color import generate_unique_hex_color
from jesse.store import store

__all__ = ["Strategy", "cached"]


def _same(a1, a2) -> bool:
    """np.array_equal, element by element for small arrays (NaN never equals itself)"""
    if type(a1) is np.ndarray and type(a2) is np.ndarray:
        if a1.shape != a2.shape:
            return False
        if a1.size <= 8:
            f1, f2 = a1.flat, a2.flat
            return all(not (f1[i] != f2[i]) for i in range(a1.size))
        return bool((a1 == a2).all())
    return np.array_equal(a1, a2)


_FILTER_FORMAT = ("Invalid filter format. You need to pass filter methods WITHOUT calling them "
                  "(no parentheses must be present at the end)\n\n\u274C Incorrect Example:\nreturn [\n"
                  "    self.filter_1()\n]\n\n\u2705 Correct Example:\nreturn [\n    self.filter_1\n]\n")


class Strategy(ABC):
    def __init__(self) -> None:
        self.id = jh.generate_unique_id()
        self.name = None
        self.symbol = None
        self.exchange = None
        self.timeframe = None
        self.hp = {}
        self.index = 0
        self.last_trade_index = 0
        self.vars = {}
        self.increased_count = 0
        self.reduced_count = 0
        self.buy = None
        self._buy = None
        self.sell = None
        self._sell = None
        self.stop_loss = None
        self._stop_loss = None
        self.take_profit = None
        self._take_profit = None
        self.trade = None
        self.trades_count = 0
        self._executed_orders = []
        self._add_line_to_candle_chart_values = {}
        self._add_extra_line_chart_values = {}
        self._add_horizontal_line_to_candle_chart_values = {}
        self._add_horizontal_line_to_extra_chart_values = {}
        self._invalid_chart_values_logged = set()
        self.ml_mode = getattr(type(self), 'ml_mode', 'gather')
        self._ml_data_points = []
        self._current_ml_point = None
        self._ml_model = None
        self._ml_scaler = None
        self._ml_feature_importance = None
        self._is_executing = False
        self._is_updating_chart = False
        self._is_initiated = False
        self._is_handling_updated_order = False
        self._position_qty_at_last_event = None
        self.position = None
        self.broker = None
        self._cached_methods = {}
        self._cached_metrics = {}
        self._current_route_index = None
        self._cached_price = None

    def candles_pipeline(self):
        return None

    # ---- machine-learning data (recorded only; no model is loaded in the shim) ----
    def record_features(self, features_dict: dict) -> None:
        if self._current_ml_point is None:
            self._current_ml_point = {'time': int(self.current_candle[0] / 1000), 'features': {}, 'label': None}
        self._current_ml_point['features'].update(features_dict)

    def record_label(self, name: str, value) -> None:
        if self._current_ml_point is not None:
            self._current_ml_point['label'] = {'name': name, 'value': value}
            self._ml_data_points.append(self._current_ml_point)
            self._current_ml_point = None

    def export_ml_data(self, directory: str = None) -> bool:
        return True

    def ml_features(self) -> dict:
        raise NotImplementedError("Override ml_features() in your strategy to define ML features. "
                                  "Return a dict of {feature_name: value} pairs.")

    def ml_predict(self) -> float:
        raise FileNotFoundError('no ML model is available in this backtest')

    def ml_predict_proba(self) -> dict:
        raise FileNotFoundError('no ML model is available in this backtest')

    # ---- chart lines (kept, as jesse keeps them for its dashboard) ----
    def _validate_chart_value(self, label: str, value: float) -> None:
        if not isinstance(value, (int, float)):
            raise ValueError(f"Invalid value type: {type(value)}. The value must be either int or float; you're "
                             f"passing {value}")
        if np.isfinite(value):
            self._invalid_chart_values_logged.discard(label)
            return
        if label in self._invalid_chart_values_logged:
            return
        logger.error(f'Invalid chart value in strategy "{self.name or type(self).__name__}" for {label}: {value}. '
                     'Chart values must be finite numbers. The dashboard will skip this value.',
                     send_notification=False)
        self._invalid_chart_values_logged.add(label)

    def _line_point(self, store_dict: dict, title: str, value, color) -> None:
        if title not in store_dict:
            store_dict[title] = {'data': [], 'color': color if color is not None else generate_unique_hex_color()}
        store_dict[title]['data'].append({'time': int(self.current_candle[0] / 1000), 'value': value,
                                          'color': color if color is not None else store_dict[title]['color']})

    def add_line_to_candle_chart(self, title: str, value: float, color=None) -> None:
        self._validate_chart_value(f'candle chart line "{title}"', value)
        self._line_point(self._add_line_to_candle_chart_values, title, value, color)

    def add_extra_line_chart(self, chart_name: str, title: str, value: float, color=None) -> None:
        self._validate_chart_value(f'extra chart "{chart_name}" line "{title}"', value)
        self._line_point(self._add_extra_line_chart_values.setdefault(chart_name, {}), title, value, color)

    @staticmethod
    def _line_style(line_style) -> int:
        if line_style == 'solid':
            return 0
        if line_style == 'dotted':
            return 1
        raise ValueError(f"Invalid line_style: {line_style}")

    def add_horizontal_line_to_candle_chart(self, title: str, value: float, color=None, line_width=1.5,
                                            line_style='solid') -> None:
        self._validate_chart_value(f'candle chart horizontal line "{title}"', value)
        style = self._line_style(line_style)
        lines = self._add_horizontal_line_to_candle_chart_values
        if title in lines:
            lines[title].update({'price': value, 'color': color if color is not None else lines[title]['color'],
                                 'lineWidth': line_width, 'lineStyle': style})
        else:
            lines[title] = {'title': title, 'price': value,
                            'color': color if color is not None else generate_unique_hex_color(),
                            'lineWidth': line_width, 'lineStyle': style}

    def add_horizontal_line_to_extra_chart(self, chart_name: str, title: str, value: float, color=None,
                                           line_width=1.5, line_style='solid') -> None:
        self._validate_chart_value(f'extra chart "{chart_name}" horizontal line "{title}"', value)
        style = self._line_style(line_style)
        self._add_horizontal_line_to_extra_chart_values.setdefault(chart_name, {})[title] = {
            'price': value, 'color': color if color is not None else generate_unique_hex_color(),
            'lineWidth': line_width, 'lineStyle': style, 'title': title}

    # ---- set-up ----
    def _init_objects(self) -> None:
        self.position = store.positions.get_position(self.exchange, self.symbol)
        self.broker = Broker(self.position, self.exchange, self.symbol, self.timeframe)
        if not self.hp and len(self.hyperparameters()) > 0:
            self.hp = {}
            for dna in self.hyperparameters():
                self.hp[dna['name']] = dna['default']

    @property
    def _price_precision(self) -> int:
        return store.exchanges.get_exchange(self.exchange).vars['precisions'][self.symbol]['price_precision']

    @property
    def _qty_precision(self) -> int:
        return store.exchanges.get_exchange(self.exchange).vars['precisions'][self.symbol]['qty_precision']

    def _broadcast(self, msg: str) -> None:
        from jesse.routes import router
        handler = {'route-open-position': 'on_route_open_position',
                   'route-close-position': 'on_route_close_position',
                   'route-increased-position': 'on_route_increased_position',
                   'route-reduced-position': 'on_route_reduced_position',
                   'route-canceled': 'on_route_canceled'}.get(msg)
        for r in router.routes:
            if r.strategy.id == self.id:
                continue
            if handler:
                getattr(r.strategy, handler)(self)
            r.strategy._detect_and_handle_entry_and_exit_modifications()

    def _handle_executed_order_for_chart(self, order) -> None:
        p = self.position
        kind = ''
        if p.is_long:
            kind = 'LONG'
        elif p.is_short:
            kind = 'SHORT'
        elif p.is_close and p.previous_qty > 0:
            kind = 'LONG'
        elif p.is_close and p.previous_qty < 0:
            kind = 'SHORT'
        sell = order.side == sides.SELL
        self._executed_orders.append({'time': int(self.current_candle[0] / 1000),
                                      'position': 'aboveBar' if sell else 'belowBar',
                                      'color': '#e91e63' if sell else '#2196F3',
                                      'shape': 'arrowDown' if sell else 'arrowUp',
                                      'text': f'{order.side.upper()} • {kind}', 'order_id': order.id})

    def _on_updated_position(self, order) -> None:
        self._is_handling_updated_order = True
        self._handle_executed_order_for_chart(order)
        before, after = self.position.previous_qty, self.position.qty
        floor = abs(self.position._min_qty)
        label = store.app.exchange_label(self.exchange)
        if abs(before) <= floor < abs(after):
            if jh.is_debuggable('position_opened'):
                logger.info(f"📈 Position opened | {self.symbol} | {self.position.type.upper()} | {label} | Qty: "
                            f"{after} | Entry: {jh.format_price(self.position.entry_price)}")
            self._on_open_position(order)
        elif abs(before) > floor >= abs(after):
            if jh.is_debuggable('position_closed'):
                logger.info(f"🏁 Position closed | {self.symbol} | {label}")
            self._on_close_position(order)
        elif abs(after) > abs(before):
            if jh.is_debuggable('position_increased'):
                logger.info(f"➕ Position increased | {self.symbol} | {label} | Qty: {after}")
            self._on_increased_position(order)
        else:
            if jh.is_debuggable('position_reduced'):
                logger.info(f"➖ Position reduced | {self.symbol} | {label} | Qty: {after}")
            self._on_reduced_position(order)
        self._is_handling_updated_order = False

    def filters(self) -> list:
        return []

    def hyperparameters(self) -> list:
        return []

    def trading_hours(self) -> Optional[dict]:
        return None

    def dna(self) -> str:
        return ''

    # ---- entries ----
    def _execute_long(self) -> None:
        self.go_long()
        if self.buy is None:
            raise exceptions.InvalidStrategy('You forgot to set self.buy. example (qty, price)')
        if type(self.buy) not in [tuple, list]:
            raise exceptions.InvalidStrategy(
                f'self.buy must be either a list or a tuple. example: (qty, price). You set: {type(self.buy)}')
        self._prepare_buy()
        spot = ("is not supported for spot trading (it's only supported in futures trading). "
                "Try setting it in self.on_open_position() instead.")
        if self.take_profit is not None:
            if self.exchange_type == 'spot':
                raise exceptions.InvalidStrategy(f"Setting self.take_profit in the go_long() method {spot}")
            self._validate_take_profit()
            self._prepare_take_profit()
        if self.stop_loss is not None:
            if self.exchange_type == 'spot':
                raise exceptions.InvalidStrategy(f"Setting self.stop_loss in the go_long() method {spot}")
            self._validate_stop_loss()
            self._prepare_stop_loss()
        if not self._execute_filters():
            return
        self._submit_buy_orders()

    def _execute_short(self) -> None:
        self.go_short()
        if self.sell is None:
            raise exceptions.InvalidStrategy('You forgot to set self.sell. example (qty, price)')
        if type(self.sell) not in [tuple, list]:
            raise exceptions.InvalidStrategy(
                f'self.sell must be either a list or a tuple. example: (qty, price). You set {type(self.sell)}')
        self._prepare_sell()
        if self.take_profit is not None:
            self._validate_take_profit()
            self._prepare_take_profit()
        if self.stop_loss is not None:
            self._validate_stop_loss()
            self._prepare_stop_loss()
        if not self._execute_filters():
            return
        self._submit_sell_orders()

    def _submit_buy_orders(self) -> None:
        ref = self.price
        for o in self._buy:
            if jh.is_price_near(o[1], ref):
                self.broker.buy_at_market(o[0])
            elif o[1] > ref:
                self.broker.start_profit_at(sides.BUY, o[0], o[1])
            elif o[1] < ref:
                self.broker.buy_at(o[0], o[1])
            else:
                raise ValueError(f'Invalid order price: o[1]:{o[1]}, self.price:{self.price}')

    def _submit_sell_orders(self) -> None:
        ref = self.price
        for o in self._sell:
            if jh.is_price_near(o[1], ref):
                self.broker.sell_at_market(o[0])
            elif o[1] < ref:
                self.broker.start_profit_at(sides.SELL, o[0], o[1])
            elif o[1] > ref:
                self.broker.sell_at(o[0], o[1])
            else:
                raise ValueError(f'Invalid order price: o[1]:{o[1]}, self.price:{self.price}')

    def _formatted(self, attr: str, make_copies: bool) -> None:
        value = getattr(self, attr)
        try:
            value = self._get_formatted_order(value)
        except ValueError:
            raise exceptions.InvalidShape(
                f'The format of self.{attr} is invalid. \n'
                f'It must be either (qty, price) or [(qty, price), (qty, price)] for multiple points; but '
                f'{value} was given')
        setattr(self, attr, value)
        if make_copies:
            setattr(self, '_' + attr, value.copy())

    def _prepare_buy(self, make_copies: bool = True) -> None:
        self._formatted('buy', make_copies)

    def _prepare_sell(self, make_copies: bool = True) -> None:
        self._formatted('sell', make_copies)

    def _prepare_stop_loss(self, make_copies: bool = True) -> None:
        self._formatted('stop_loss', make_copies)

    def _prepare_take_profit(self, make_copies: bool = True) -> None:
        self._formatted('take_profit', make_copies)

    def _validate_stop_loss(self) -> None:
        if self.stop_loss is None:
            raise exceptions.InvalidStrategy('You forgot to set self.stop_loss. example (qty, price)')
        if type(self.stop_loss) not in [tuple, list, np.ndarray]:
            raise exceptions.InvalidStrategy(f'self.stop_loss must be either a list or a tuple. example: (qty, '
                                             f'price). You set {type(self.stop_loss)}')

    def _validate_take_profit(self) -> None:
        if self.take_profit is None:
            raise exceptions.InvalidStrategy('You forgot to set self.take_profit. example (qty, price)')
        if type(self.take_profit) not in [tuple, list, np.ndarray]:
            raise exceptions.InvalidStrategy(f'self.take_profit must be either a list or a tuple. example: (qty, '
                                             f'price). You set {type(self.take_profit)}')

    @staticmethod
    def _validate_exit_order_values(orders, name: str) -> None:
        for qty, price in orders:
            if not np.isfinite(qty) or not np.isfinite(price):
                raise exceptions.InvalidStrategy(
                    f'self.{name} must contain valid numbers, but ({qty}, {price}) was given. The existing {name} '
                    f'order was kept. Make sure the values used to calculate it are available.')

    def _execute_filters(self) -> bool:
        for f in self.filters():
            try:
                passed = f()
            except TypeError:
                raise exceptions.InvalidStrategy(_FILTER_FORMAT)
            if not passed:
                logger.info(f.__name__)
                self._reset()
                return False
        return True

    @abstractmethod
    def go_long(self) -> None:
        pass

    def go_short(self) -> None:
        pass

    def _execute_cancel(self) -> None:
        if self.position.is_open:
            raise Exception('cannot cancel orders when position is still open. there must be a bug somewhere.')
        logger.info(f'cancel all remaining orders of {self.symbol} to prepare for a fresh start...')
        self.broker.cancel_all_orders()
        self._reset()
        self._broadcast('route-canceled')
        self.on_cancel()
        if not jh.is_unit_testing():
            store.orders.storage[f'{self.exchange}-{self.symbol}'].clear()

    def _has_entries_awaiting_fill(self) -> bool:
        return any(o.is_cancellable and (o.vars or {}).get('awaiting_fill') for o in self.entry_orders)

    def _reset(self) -> None:
        self.buy = self._buy = None
        self.sell = self._sell = None
        self.stop_loss = self._stop_loss = None
        self.take_profit = self._take_profit = None
        store.orders.reset_trade_orders(self.exchange, self.symbol)
        self.increased_count = 0
        self.reduced_count = 0

    def on_cancel(self) -> None:
        pass

    @abstractmethod
    def should_long(self) -> bool:
        pass

    def should_short(self) -> bool:
        return False

    def should_cancel_entry(self) -> bool:
        return True

    def before(self) -> None:
        pass

    def after(self) -> None:
        pass

    def update_chart(self) -> None:
        pass

    def _update_chart(self) -> None:
        if self._is_executing or self._is_updating_chart:
            return
        self._is_updating_chart = True
        try:
            self.update_chart()
        finally:
            self._clear_cached_methods()
            self._is_updating_chart = False

    def _update_position(self) -> None:
        self._wait_until_executing_orders_are_fully_handled()
        if self.position.is_close:
            return
        self.update_position()
        self._detect_and_handle_entry_and_exit_modifications()

    def _resubmit_exits(self, attr: str, kind: str, via: str, flag: str) -> None:
        validate = self._validate_stop_loss if attr == 'stop_loss' else self._validate_take_profit
        validate()
        self._formatted(attr, False)
        new, old = getattr(self, attr), getattr(self, '_' + attr)
        if _same(new, old):
            return
        self._validate_exit_order_values(new, attr)
        setattr(self, '_' + attr, new.copy())
        kept = getattr(self, '_' + attr)
        single = self.price if len(kept) == 1 else None
        for o in self.active_exit_orders:
            if getattr(o, flag) and (o.is_active or o.is_queued):
                self.broker.cancel_order(o.id)
        for o in kept:
            if self.position.is_close:
                logger.info(f"Position got closed while submitting {kind} orders. Hence, skipping further "
                            "submissions")
                break
            price = self.price if single == o[1] else o[1]
            sent = self.broker.reduce_position_at(o[0], price, self.price)
            if sent:
                self._tag_exit_order(sent, via)

    def _detect_and_handle_entry_and_exit_modifications(self) -> None:
        if self.position.is_close:
            return
        try:
            for side, attr in ((self.is_long, 'buy'), (self.is_short, 'sell')):
                if not side:
                    continue
                self._formatted(attr, False)
                if not _same(getattr(self, attr), getattr(self, '_' + attr)):
                    setattr(self, '_' + attr, getattr(self, attr).copy())
                    for o in self.entry_orders:
                        if o.is_active or o.is_queued:
                            self.broker.cancel_order(o.id)
                    (self._submit_buy_orders if attr == 'buy' else self._submit_sell_orders)()
                break
            if self.position.is_open and self.stop_loss is not None:
                self._resubmit_exits('stop_loss', 'stop-loss', order_submitted_via.STOP_LOSS, 'is_stop_loss')
            if self.position.is_open and self.take_profit is not None:
                self._resubmit_exits('take_profit', 'take-profit', order_submitted_via.TAKE_PROFIT,
                                     'is_take_profit')
        except TypeError:
            raise exceptions.InvalidStrategy(
                'Something odd is going on within your strategy causing a TypeError exception. Try running it with '
                'the debug mode enabled in a backtest to see what was going on near the end, and fix it.')
        if (self.position.is_open and self.stop_loss is not None and self.take_profit is not None
                and _same(self.stop_loss, self.take_profit) and len(self.stop_loss) > 0):
            raise exceptions.InvalidStrategy('stop-loss and take-profit should not be exactly the same. Just use '
                                             'either one of them and it will do.')

    def update_position(self) -> None:
        pass

    def _wait_until_executing_orders_are_fully_handled(self):
        # jesse logs this and sleeps 3 s; the wait changes nothing in a backtest, so only the log line is kept
        if self._is_handling_updated_order:
            logger.info("Stopped strategy execution at this time because we're still handling the result of an "
                        "executed order. Trying again in 3 seconds...")

    def _check(self) -> None:
        if not self._is_initiated:
            self._is_initiated = True
        self._wait_until_executing_orders_are_fully_handled()
        if (len(self.entry_orders) and self.is_close and not self._has_entries_awaiting_fill()
                and self.should_cancel_entry()):
            self._execute_cancel()
        if self.position.is_open:
            self._update_position()
        self._simulate_market_order_execution()
        if self.position.is_close and self.entry_orders == []:
            self._reset()
            should_short = self.should_short()
            if self.exchange_type == 'spot' and should_short:
                raise exceptions.InvalidStrategy('should_short cannot be True if the exchange type is "spot".')
            should_long = self.should_long()
            if should_short and should_long:
                raise exceptions.ConflictingRules('should_short and should_long should not be true at the same time.')
            if should_long:
                self._execute_long()
            elif should_short:
                self._execute_short()

    @staticmethod
    def _tag_exit_order(order, submitted_via: str) -> None:
        order.submitted_via = submitted_via

    def _pending_market_exit_orders(self) -> list:
        return [o for o in self.exit_orders
                if o.is_active and o.type == order_types.MARKET and not (o.vars or {}).get('held_by_venue')]

    def _have_any_pending_market_exit_orders(self) -> bool:
        return bool(self._pending_market_exit_orders())

    @staticmethod
    def _simulate_market_order_execution() -> None:
        if not store.orders.to_execute:
            return
        for o in store.orders.to_execute:
            order_service.execute_order(o)
        store.orders.to_execute = []

    # ---- position events ----
    def _exits_on_open(self, attr: str, via: str) -> None:
        stop = attr == '_stop_loss'
        entry = self.position.entry_price
        for o in getattr(self, attr):
            if self.is_long and (o[1] >= entry if stop else o[1] <= entry):
                sent = self.broker.sell_at_market(o[0])
                logger.info('The stop-loss is above entry-price for long position, so it will be replaced with a '
                            'market order instead' if stop else
                            'The take-profit is below entry-price for long position, so it will be replaced with a '
                            'market order instead')
            elif self.is_short and (o[1] <= entry if stop else o[1] >= entry):
                sent = self.broker.buy_at_market(o[0])
                logger.info('The stop-loss is below entry-price for a short position, so it will be replaced with a '
                            'market order instead' if stop else
                            'The take-profit is above entry-price for a short position, so it will be replaced with '
                            'a market order instead')
            else:
                sent = self.broker.reduce_position_at(o[0], o[1], self.price)
            if sent:
                self._tag_exit_order(sent, via)

    def _on_open_position(self, order) -> None:
        self.increased_count = 1
        self._broadcast('route-open-position')
        if self.stop_loss is not None:
            self._exits_on_open('_stop_loss', order_submitted_via.STOP_LOSS)
        if self.take_profit is not None:
            self._exits_on_open('_take_profit', order_submitted_via.TAKE_PROFIT)
        self.on_open_position(order)
        self._detect_and_handle_entry_and_exit_modifications()

    def on_open_position(self, order) -> None:
        pass

    def on_close_position(self, order, closed_trade) -> None:
        pass

    def _on_close_position(self, order) -> None:
        self.last_trade_index = self.index
        closed = store.closed_trades.pop_closure(self.exchange, self.symbol)
        if closed is None:
            logger.info(f'No closed trade was recorded for {self.exchange}-{self.symbol}; on_close_position() '
                        'receives None for closed_trade.')
        self._broadcast('route-close-position')
        self._execute_cancel()
        self.on_close_position(order, closed)
        self._detect_and_handle_entry_and_exit_modifications()

    def _on_increased_position(self, order) -> None:
        self.increased_count += 1
        self._broadcast('route-increased-position')
        self.on_increased_position(order)
        self._detect_and_handle_entry_and_exit_modifications()

    def on_increased_position(self, order) -> None:
        pass

    def _on_reduced_position(self, order) -> None:
        self.reduced_count += 1
        self._broadcast('route-reduced-position')
        self.on_reduced_position(order)
        self._detect_and_handle_entry_and_exit_modifications()

    def on_reduced_position(self, order) -> None:
        pass

    def on_route_open_position(self, strategy) -> None:
        pass

    def on_route_close_position(self, strategy) -> None:
        pass

    def on_route_increased_position(self, strategy) -> None:
        pass

    def on_route_reduced_position(self, strategy) -> None:
        pass

    def on_route_canceled(self, strategy) -> None:
        pass

    # ---- execution ----
    def _execute(self) -> None:
        if self._is_executing:
            return
        self._is_executing = True
        self._clear_cached_methods()
        self._cached_price = self.close
        self.before()
        self._check()
        self.after()
        self.update_chart()
        self._clear_cached_methods()
        self._cached_price = None
        self._is_executing = False
        self.index += 1

    def _terminate(self) -> None:
        if not jh.should_execute_silently() or jh.is_debugging():
            logger.info(f"Terminating {self.symbol}...")
        self.before_terminate()
        self._detect_and_handle_entry_and_exit_modifications()
        if store.orders.to_execute:
            for o in store.orders.to_execute:
                order_service.execute_order(o)
            store.orders.to_execute = []
        if self.position.is_open:
            store.app.total_open_trades += 1
            store.app.total_open_pl += self.position.pnl
            logger.info(f"Closed open {self.exchange}-{self.symbol} position at {self.position.current_price} with "
                        f"PNL: {round(self.position.pnl, 4)}({round(self.position.pnl_percentage, 2)}%) because we "
                        "reached the end of the backtest session.")
            if self.exchange_type == 'spot':
                self.broker.cancel_all_orders()
            self.broker.reduce_position_at(self.position.qty, self.position.current_price, self.price)
            self.terminate()
            return
        if len(self.entry_orders):
            self._execute_cancel()
            logger.info('Canceled open-position orders because we reached the end of the backtest session.')
        self.terminate()

    def before_terminate(self):
        pass

    def terminate(self):
        pass

    def watch_list(self) -> list:
        return []

    def _clear_cached_methods(self) -> None:
        for m in self._cached_methods.values():
            m.cache_clear()

    # ---- candles and prices ----
    @property
    def current_candle(self) -> np.ndarray:
        return candle_service.get_current_candle(self.exchange, self.symbol, self.timeframe).copy()

    @property
    def open(self) -> float:
        return self.current_candle[1]

    @property
    def close(self) -> float:
        return self.current_candle[2]

    @property
    def price(self) -> float:
        if self._is_executing and self._cached_price is not None:
            return self._cached_price
        return self.close

    @property
    def high(self) -> float:
        return self.current_candle[3]

    @property
    def low(self) -> float:
        return self.current_candle[4]

    @property
    def volume(self) -> float:
        return self.current_candle[5]

    @property
    def candles(self) -> np.ndarray:
        return candle_service.get_candles(self.exchange, self.symbol, self.timeframe)

    def get_candles(self, exchange: str, symbol: str, timeframe: str) -> np.ndarray:
        return candle_service.get_candles(exchange, symbol, timeframe)

    # ---- account ----
    @property
    def metrics(self) -> dict:
        if self.trades_count not in self._cached_metrics:
            self._cached_metrics[self.trades_count] = metrics.trades(store.closed_trades.trades,
                                                                     store.app.daily_balance, final=False)
        return self._cached_metrics[self.trades_count]

    @property
    def time(self) -> int:
        return store.app.time

    @property
    def balance(self) -> float:
        return self.position.exchange.wallet_balance

    @property
    def capital(self) -> float:
        raise NotImplementedError('The alias "self.capital" has been removed. Please use "self.balance" instead.')

    @property
    def available_margin(self) -> float:
        return self.position.exchange.available_margin

    @property
    def leveraged_available_margin(self) -> float:
        return self.leverage * self.available_margin

    @property
    def fee_rate(self) -> float:
        return store.exchanges.get_exchange(self.exchange).fee_rate

    @property
    def is_long(self) -> bool:
        return self.position.type == 'long'

    @property
    def is_short(self) -> bool:
        return self.position.type == 'short'

    @property
    def is_open(self) -> bool:
        return self.position.is_open

    @property
    def is_close(self) -> bool:
        return self.position.is_close

    @staticmethod
    def _weighted(arr) -> float:
        return (np.abs(arr[:, 0] * arr[:, 1])).sum() / np.abs(arr[:, 0]).sum()

    @property
    def average_stop_loss(self) -> float:
        if self._stop_loss is None:
            raise exceptions.InvalidStrategy('You cannot access self.average_stop_loss before setting self.stop_loss')
        return self._weighted(self._stop_loss)

    @property
    def average_take_profit(self) -> float:
        if self._take_profit is None:
            raise exceptions.InvalidStrategy('You cannot access self.average_take_profit before setting '
                                             'self.take_profit')
        return self._weighted(self._take_profit)

    def _get_formatted_order(self, var, round_for_live_mode=True) -> Union[list, np.ndarray]:
        if type(var) is np.ndarray:
            return var
        if var is None or var == []:
            return []
        if type(var[0]) not in [list, tuple]:
            var = [var]
        arr = np.array(var, dtype=float)
        if arr[:, 1].min() <= 0:
            raise exceptions.InvalidStrategy(f'Order price must be greater than zero: \nSubmitted order: {var}\n'
                                             f'Current price: {self.price}\nCurrent time: '
                                             f'{jh.timestamp_to_time(self.time)}')
        return arr

    @property
    def average_entry_price(self) -> float:
        if self.is_long:
            arr = self._buy
        elif self.is_short:
            arr = self._sell
        elif self.has_long_entry_orders:
            arr = self._get_formatted_order(self.buy)
        elif self.has_short_entry_orders:
            arr = self._get_formatted_order(self.sell)
        else:
            return None
        if type(arr) is not np.ndarray:
            arr = None
        if arr is None:
            return self.position.entry_price if self.position.is_open else None
        return self._weighted(arr)

    @property
    def has_long_entry_orders(self) -> bool:
        if self.entry_orders == [] and self.buy is not None:
            return True
        return self.entry_orders != [] and self.entry_orders[0].side == 'buy'

    @property
    def has_short_entry_orders(self) -> bool:
        if self.entry_orders == [] and self.sell is not None:
            return True
        return self.entry_orders != [] and self.entry_orders[0].side == 'sell'

    def liquidate(self) -> None:
        if self.position.is_close:
            return
        if self.position.pnl > 0:
            self.take_profit = self.position.qty, self.price
            other = [o for o in self.active_exit_orders if o.is_stop_loss]
        else:
            self.stop_loss = self.position.qty, self.price
            other = [o for o in self.active_exit_orders if o.is_take_profit]
        if self.is_spot_trading:
            for o in other:
                if o.is_active or o.is_queued:
                    self.broker.cancel_order(o.id)

    @property
    def shared_vars(self) -> dict:
        return store.vars

    @property
    def routes(self) -> List[Route]:
        from jesse.routes import router
        return router.routes

    @property
    def data_routes(self) -> List[Route]:
        from jesse.routes import router
        return router.data_routes

    @property
    def current_route_index(self) -> int:
        if self._current_route_index is None:
            self._current_route_index = next(
                (i for i, r in enumerate(self.routes)
                 if r.exchange == self.exchange and r.symbol == self.symbol and r.timeframe == self.timeframe), -1)
        return self._current_route_index

    @property
    def leverage(self) -> int:
        ex = self.position.exchange
        if isinstance(ex, SpotExchange):
            return 1
        if isinstance(ex, FuturesExchange):
            return ex.futures_leverage
        raise ValueError(f'exchange type not supported: "{ex}"')

    @property
    def mark_price(self) -> float:
        return self.position.mark_price

    @property
    def funding_rate(self) -> float:
        return self.position.funding_rate

    @property
    def next_funding_timestamp(self) -> int:
        return self.position.next_funding_timestamp

    @property
    def liquidation_price(self) -> float:
        return self.position.liquidation_price

    @staticmethod
    def log(msg: str, log_type: str = 'info', send_notification: bool = False, webhook: Optional[str] = None) -> None:
        msg = str(msg)
        if log_type == 'info':
            logger.info(msg, send_notification=False, webhook=webhook)
        elif log_type == 'error':
            logger.error(msg, send_notification=False)
        else:
            raise ValueError(f'log_type should be either "info" or "error". You passed {log_type}')

    @property
    def all_positions(self) -> Dict[str, Position]:
        return {r.symbol: r.strategy.position for r in self.routes}

    @property
    def portfolio_value(self) -> float:
        total = 0
        if self.is_spot_trading:
            entries = sum(o.value for o in self.entry_orders if o.is_active)
            held = 0
            for p in self.all_positions.values():
                held += p.value
            total = entries + held
        elif self.position.exchange.uses_margin_accounting:
            for p in self.all_positions.values():
                total += p.pnl
        return total + self.balance

    @property
    def trades(self) -> List[ClosedTrade]:
        return store.closed_trades.trades

    @property
    def orders(self) -> List[Order]:
        return store.orders.get_orders(self.exchange, self.symbol)

    @property
    def entry_orders(self) -> List[Order]:
        return order_service.get_entry_orders(self.exchange, self.symbol)

    @property
    def exit_orders(self) -> List[Order]:
        return order_service.get_exit_orders(self.exchange, self.symbol)

    @property
    def active_exit_orders(self) -> List[Order]:
        return order_service.get_active_exit_orders(self.exchange, self.symbol)

    @property
    def exchange_type(self) -> str:
        return store.exchanges.get_exchange(self.exchange).type

    @property
    def is_spot_trading(self) -> bool:
        return self.exchange_type == 'spot'

    @property
    def is_futures_trading(self) -> bool:
        return self.exchange_type == 'futures'

    @property
    def is_margin_trading(self) -> bool:
        return self.exchange_type == 'margin'

    @property
    def daily_balances(self) -> list:
        return store.app.daily_balance

    @property
    def is_backtesting(self) -> bool:
        return jh.is_backtesting()

    @property
    def is_livetrading(self) -> bool:
        return False

    @property
    def is_papertrading(self) -> bool:
        return False

    @property
    def is_live(self) -> bool:
        return False

    @property
    def closed_candle_open_time(self) -> int:
        candles = self.candles
        span = jh.timeframe_to_one_minutes(self.timeframe) * 60_000
        now = int(self.time)
        if len(candles) == 0:
            return now - now % span - span
        last_open = int(candles[-1, 0])
        if last_open + span <= now:
            return last_open
        if len(candles) > 1:
            return int(candles[-2, 0])
        return last_open - span

    @property
    def is_trading_hours(self) -> bool:
        hours = self.trading_hours()
        if hours is None:
            return True
        from jesse.services import trading_hours as trading_hours_service
        return trading_hours_service.is_in_trading_hours(self.closed_candle_open_time, hours)

    @property
    def min_qty(self) -> float:
        raise ValueError('self.min_qty is only available in live modes')

    @property
    def base_asset(self) -> str:
        return jh.base_asset(self.symbol)

    @property
    def quote_asset(self) -> str:
        return jh.quote_asset(self.symbol)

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
"""nautilus_trader.common.factories: OrderFactory, which a strategy uses as self.order_factory.

[BRACKET] measured on the original: the order list id and the three client order ids (entry, stop loss, take
profit) are taken first, so a bracket that then fails still uses them up; the entry is OTO and linked to both
children; the children are reduce-only, opposite side, contingency OUO (or the given type), linked to each other,
with the entry as parent; tags default to ENTRY / STOP_LOSS / TAKE_PROFIT; the emulation trigger goes to every
order of the bracket; a limit take profit is post-only unless tp_post_only=False. create_list takes a new order list
id and leaves the orders' order_list_id as it was."""
from nautilus_trader.common.generators import ClientOrderIdGenerator, OrderListIdGenerator
from nautilus_trader.core.datetime import dt_to_unix_nanos
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import (ContingencyType, OrderSide, OrderType, TimeInForce, TrailingOffsetType,
                                         TriggerType)
from nautilus_trader.model.orders.base import (LimitIfTouchedOrder, LimitOrder, MarketIfTouchedOrder, MarketOrder,
                                               MarketToLimitOrder, OrderList, StopLimitOrder, StopMarketOrder,
                                               TrailingStopLimitOrder, TrailingStopMarketOrder)


def _ns(expire_time) -> int:
    return dt_to_unix_nanos(expire_time) if expire_time is not None else 0


def _opposite(side):
    return OrderSide.SELL if side == OrderSide.BUY else OrderSide.BUY


class OrderFactory:
    def __init__(self, trader_id, strategy_id, clock, cache=None, use_uuid_client_order_ids: bool = False,
                 use_hyphens_in_client_order_ids: bool = True):
        self.trader_id = trader_id
        self.strategy_id = strategy_id
        self._clock = clock
        self._cache = cache
        self.use_uuid_client_order_ids = bool(use_uuid_client_order_ids)
        self.use_hyphens_in_client_order_ids = bool(use_hyphens_in_client_order_ids)
        self._order_id_generator = ClientOrderIdGenerator(trader_id, strategy_id, clock,
                                                          use_uuids=use_uuid_client_order_ids,
                                                          use_hyphens=use_hyphens_in_client_order_ids)
        self._order_list_id_generator = OrderListIdGenerator(trader_id, strategy_id, clock)

    # ------------------------------------------------------------------ ids

    def get_client_order_id_count(self) -> int:
        return self._order_id_generator.count

    def get_order_list_id_count(self) -> int:
        return self._order_list_id_generator.count

    def set_client_order_id_count(self, count: int):
        self._order_id_generator.set_count(count)

    def set_order_list_id_count(self, count: int):
        self._order_list_id_generator.set_count(count)

    def generate_client_order_id(self):
        return self._order_id_generator.generate()

    def generate_order_list_id(self):
        return self._order_list_id_generator.generate()

    def reset(self):
        self._order_id_generator.reset()
        self._order_list_id_generator.reset()

    def _id(self, client_order_id):
        return client_order_id if client_order_id is not None else self._order_id_generator.generate()

    def _head(self, client_order_id, instrument_id, order_side, quantity):
        return (self.trader_id, self.strategy_id, instrument_id, self._id(client_order_id), order_side, quantity)

    # ------------------------------------------------------------------ single orders

    def market(self, instrument_id, order_side, quantity, time_in_force=TimeInForce.GTC, reduce_only=False,
               quote_quantity=False, exec_algorithm_id=None, exec_algorithm_params=None, tags=None,
               client_order_id=None):
        head = self._head(client_order_id, instrument_id, order_side, quantity)
        return MarketOrder(*head, UUID4(), self._clock.timestamp_ns(), time_in_force=time_in_force,
                           reduce_only=reduce_only, quote_quantity=quote_quantity,
                           exec_algorithm_id=exec_algorithm_id, exec_algorithm_params=exec_algorithm_params,
                           exec_spawn_id=head[3] if exec_algorithm_id is not None else None, tags=tags)

    def limit(self, instrument_id, order_side, quantity, price, time_in_force=TimeInForce.GTC, expire_time=None,
              post_only=False, reduce_only=False, quote_quantity=False, display_qty=None,
              emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None, exec_algorithm_id=None,
              exec_algorithm_params=None, tags=None, client_order_id=None):
        head = self._head(client_order_id, instrument_id, order_side, quantity)
        return LimitOrder(*head, price, UUID4(), self._clock.timestamp_ns(), time_in_force=time_in_force,
                          expire_time_ns=_ns(expire_time), post_only=post_only, reduce_only=reduce_only,
                          quote_quantity=quote_quantity, display_qty=display_qty,
                          emulation_trigger=emulation_trigger, trigger_instrument_id=trigger_instrument_id,
                          exec_algorithm_id=exec_algorithm_id, exec_algorithm_params=exec_algorithm_params,
                          exec_spawn_id=head[3] if exec_algorithm_id is not None else None, tags=tags)

    def stop_market(self, instrument_id, order_side, quantity, trigger_price, trigger_type=TriggerType.DEFAULT,
                    time_in_force=TimeInForce.GTC, expire_time=None, reduce_only=False, quote_quantity=False,
                    emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None, exec_algorithm_id=None,
                    exec_algorithm_params=None, tags=None, client_order_id=None, _cls=StopMarketOrder):
        head = self._head(client_order_id, instrument_id, order_side, quantity)
        return _cls(*head, trigger_price, trigger_type, UUID4(), self._clock.timestamp_ns(),
                    time_in_force=time_in_force, expire_time_ns=_ns(expire_time), reduce_only=reduce_only,
                    quote_quantity=quote_quantity, emulation_trigger=emulation_trigger,
                    trigger_instrument_id=trigger_instrument_id, exec_algorithm_id=exec_algorithm_id,
                    exec_algorithm_params=exec_algorithm_params,
                    exec_spawn_id=head[3] if exec_algorithm_id is not None else None, tags=tags)

    def market_if_touched(self, instrument_id, order_side, quantity, trigger_price, trigger_type=TriggerType.DEFAULT,
                          time_in_force=TimeInForce.GTC, expire_time=None, reduce_only=False, quote_quantity=False,
                          emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None,
                          exec_algorithm_id=None, exec_algorithm_params=None, tags=None, client_order_id=None):
        return self.stop_market(instrument_id, order_side, quantity, trigger_price, trigger_type, time_in_force,
                                expire_time, reduce_only, quote_quantity, emulation_trigger, trigger_instrument_id,
                                exec_algorithm_id, exec_algorithm_params, tags, client_order_id,
                                _cls=MarketIfTouchedOrder)

    def stop_limit(self, instrument_id, order_side, quantity, price, trigger_price, trigger_type=TriggerType.DEFAULT,
                   time_in_force=TimeInForce.GTC, expire_time=None, post_only=False, reduce_only=False,
                   quote_quantity=False, display_qty=None, emulation_trigger=TriggerType.NO_TRIGGER,
                   trigger_instrument_id=None, exec_algorithm_id=None, exec_algorithm_params=None, tags=None,
                   client_order_id=None, _cls=StopLimitOrder):
        head = self._head(client_order_id, instrument_id, order_side, quantity)
        return _cls(*head, price, trigger_price, trigger_type, UUID4(), self._clock.timestamp_ns(),
                    time_in_force=time_in_force, expire_time_ns=_ns(expire_time), post_only=post_only,
                    reduce_only=reduce_only, quote_quantity=quote_quantity, display_qty=display_qty,
                    emulation_trigger=emulation_trigger, trigger_instrument_id=trigger_instrument_id,
                    exec_algorithm_id=exec_algorithm_id, exec_algorithm_params=exec_algorithm_params,
                    exec_spawn_id=head[3] if exec_algorithm_id is not None else None, tags=tags)

    def limit_if_touched(self, instrument_id, order_side, quantity, price, trigger_price,
                         trigger_type=TriggerType.DEFAULT, time_in_force=TimeInForce.GTC, expire_time=None,
                         post_only=False, reduce_only=False, quote_quantity=False, display_qty=None,
                         emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None,
                         exec_algorithm_id=None, exec_algorithm_params=None, tags=None, client_order_id=None):
        return self.stop_limit(instrument_id, order_side, quantity, price, trigger_price, trigger_type,
                               time_in_force, expire_time, post_only, reduce_only, quote_quantity, display_qty,
                               emulation_trigger, trigger_instrument_id, exec_algorithm_id, exec_algorithm_params,
                               tags, client_order_id, _cls=LimitIfTouchedOrder)

    def market_to_limit(self, instrument_id, order_side, quantity, time_in_force=TimeInForce.GTC, expire_time=None,
                        reduce_only=False, quote_quantity=False, display_qty=None, exec_algorithm_id=None,
                        exec_algorithm_params=None, tags=None, client_order_id=None):
        head = self._head(client_order_id, instrument_id, order_side, quantity)
        return MarketToLimitOrder(*head, UUID4(), self._clock.timestamp_ns(), time_in_force=time_in_force,
                                  expire_time_ns=_ns(expire_time), reduce_only=reduce_only,
                                  quote_quantity=False, display_qty=display_qty,   # [QUOTE-QTY] measured (spec47)
                                  exec_algorithm_id=exec_algorithm_id, exec_algorithm_params=exec_algorithm_params,
                                  exec_spawn_id=head[3] if exec_algorithm_id is not None else None, tags=tags)

    def trailing_stop_market(self, instrument_id, order_side, quantity, trailing_offset, activation_price=None,
                             trigger_price=None, trigger_type=TriggerType.DEFAULT,
                             trailing_offset_type=TrailingOffsetType.PRICE, time_in_force=TimeInForce.GTC,
                             expire_time=None, reduce_only=False, quote_quantity=False,
                             emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None,
                             exec_algorithm_id=None, exec_algorithm_params=None, tags=None, client_order_id=None):
        head = self._head(client_order_id, instrument_id, order_side, quantity)
        return TrailingStopMarketOrder(*head, trigger_price, trigger_type, trailing_offset, trailing_offset_type,
                                       UUID4(), self._clock.timestamp_ns(), activation_price=activation_price,
                                       time_in_force=time_in_force, expire_time_ns=_ns(expire_time),
                                       reduce_only=reduce_only, quote_quantity=quote_quantity,
                                       emulation_trigger=emulation_trigger,
                                       trigger_instrument_id=trigger_instrument_id,
                                       exec_algorithm_id=exec_algorithm_id,
                                       exec_algorithm_params=exec_algorithm_params,
                                       exec_spawn_id=head[3] if exec_algorithm_id is not None else None, tags=tags)

    def trailing_stop_limit(self, instrument_id, order_side, quantity, limit_offset, trailing_offset, price=None,
                            activation_price=None, trigger_price=None, trigger_type=TriggerType.DEFAULT,
                            trailing_offset_type=TrailingOffsetType.PRICE, time_in_force=TimeInForce.GTC,
                            expire_time=None, post_only=False, reduce_only=False, quote_quantity=False,
                            display_qty=None, emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None,
                            exec_algorithm_id=None, exec_algorithm_params=None, tags=None, client_order_id=None):
        head = self._head(client_order_id, instrument_id, order_side, quantity)
        return TrailingStopLimitOrder(*head, price, trigger_price, trigger_type, limit_offset, trailing_offset,
                                      trailing_offset_type, UUID4(), self._clock.timestamp_ns(),
                                      activation_price=activation_price, time_in_force=time_in_force,
                                      expire_time_ns=_ns(expire_time), post_only=post_only, reduce_only=reduce_only,
                                      quote_quantity=quote_quantity, display_qty=display_qty,
                                      emulation_trigger=emulation_trigger,
                                      trigger_instrument_id=trigger_instrument_id,
                                      exec_algorithm_id=exec_algorithm_id,
                                      exec_algorithm_params=exec_algorithm_params,
                                      exec_spawn_id=head[3] if exec_algorithm_id is not None else None, tags=tags)

    # ------------------------------------------------------------------ lists

    def create_list(self, orders):
        if not orders:
            raise ValueError("'orders' collection was empty")
        return OrderList(self._order_list_id_generator.generate(), orders)

    def bracket(self, instrument_id, order_side, quantity, quote_quantity=False,
                emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None,
                contingency_type=ContingencyType.OUO, entry_order_type=OrderType.MARKET, entry_price=None,
                entry_trigger_price=None, expire_time=None, time_in_force=TimeInForce.GTC, entry_post_only=False,
                entry_exec_algorithm_id=None, entry_exec_algorithm_params=None, entry_tags=None,
                entry_client_order_id=None, tp_order_type=OrderType.LIMIT, tp_price=None, tp_trigger_price=None,
                tp_trigger_type=TriggerType.DEFAULT, tp_activation_price=None, tp_trailing_offset=None,
                tp_trailing_offset_type=TrailingOffsetType.PRICE, tp_limit_offset=None,
                tp_time_in_force=TimeInForce.GTC, tp_post_only=True, tp_exec_algorithm_id=None,
                tp_exec_algorithm_params=None, tp_tags=None, tp_client_order_id=None,
                sl_order_type=OrderType.STOP_MARKET, sl_trigger_price=None, sl_trigger_type=TriggerType.DEFAULT,
                sl_activation_price=None, sl_trailing_offset=None, sl_trailing_offset_type=TrailingOffsetType.PRICE,
                sl_time_in_force=TimeInForce.GTC, sl_exec_algorithm_id=None, sl_exec_algorithm_params=None,
                sl_tags=None, sl_client_order_id=None):
        list_id = self._order_list_id_generator.generate()
        entry_id = self._id(entry_client_order_id)
        sl_id = self._id(sl_client_order_id)
        tp_id = self._id(tp_client_order_id)
        exit_side = _opposite(order_side)
        ts = self._clock.timestamp_ns()
        common = dict(quote_quantity=quote_quantity, emulation_trigger=emulation_trigger,
                      trigger_instrument_id=trigger_instrument_id, order_list_id=list_id)
        entry_kw = dict(common, contingency_type=ContingencyType.OTO, linked_order_ids=[sl_id, tp_id],
                        exec_algorithm_id=entry_exec_algorithm_id, exec_algorithm_params=entry_exec_algorithm_params,
                        exec_spawn_id=entry_id if entry_exec_algorithm_id is not None else None,
                        tags=entry_tags if entry_tags is not None else ["ENTRY"], time_in_force=time_in_force)
        head = (self.trader_id, self.strategy_id, instrument_id)
        entry_type = OrderType(int(entry_order_type))
        if entry_type == OrderType.MARKET:
            entry_kw.pop("emulation_trigger")
            entry_kw.pop("trigger_instrument_id")
            entry = MarketOrder(*head, entry_id, order_side, quantity, UUID4(), ts, **entry_kw)
        elif entry_type == OrderType.LIMIT:
            entry = LimitOrder(*head, entry_id, order_side, quantity, entry_price, UUID4(), ts,
                               expire_time_ns=_ns(expire_time), post_only=entry_post_only, **entry_kw)
        elif entry_type in (OrderType.STOP_MARKET, OrderType.MARKET_IF_TOUCHED):
            cls = StopMarketOrder if entry_type == OrderType.STOP_MARKET else MarketIfTouchedOrder
            entry = cls(*head, entry_id, order_side, quantity, entry_trigger_price, TriggerType.DEFAULT, UUID4(), ts,
                        expire_time_ns=_ns(expire_time), **entry_kw)
        elif entry_type in (OrderType.STOP_LIMIT, OrderType.LIMIT_IF_TOUCHED):
            cls = StopLimitOrder if entry_type == OrderType.STOP_LIMIT else LimitIfTouchedOrder
            entry = cls(*head, entry_id, order_side, quantity, entry_price, entry_trigger_price, TriggerType.DEFAULT,
                        UUID4(), ts, expire_time_ns=_ns(expire_time), post_only=entry_post_only, **entry_kw)
        else:
            raise ValueError(f"invalid `entry_order_type`, was {entry_type.name}")
        child = dict(common, contingency_type=ContingencyType(int(contingency_type)), parent_order_id=entry_id,
                     reduce_only=True)
        sl_kw = dict(child, linked_order_ids=[tp_id], exec_algorithm_id=sl_exec_algorithm_id,
                     exec_algorithm_params=sl_exec_algorithm_params,
                     exec_spawn_id=sl_id if sl_exec_algorithm_id is not None else None,
                     tags=sl_tags if sl_tags is not None else ["STOP_LOSS"], time_in_force=sl_time_in_force)
        sl_type = OrderType(int(sl_order_type))
        if sl_type == OrderType.STOP_MARKET:
            sl = StopMarketOrder(*head, sl_id, exit_side, quantity, sl_trigger_price, sl_trigger_type, UUID4(), ts,
                                 **sl_kw)
        elif sl_type == OrderType.TRAILING_STOP_MARKET:
            sl = TrailingStopMarketOrder(*head, sl_id, exit_side, quantity, sl_trigger_price, sl_trigger_type,
                                         sl_trailing_offset, sl_trailing_offset_type, UUID4(), ts,
                                         activation_price=sl_activation_price, **sl_kw)
        else:
            raise ValueError(f"invalid `sl_order_type`, was {sl_type.name}")
        tp_kw = dict(child, linked_order_ids=[sl_id], exec_algorithm_id=tp_exec_algorithm_id,
                     exec_algorithm_params=tp_exec_algorithm_params,
                     exec_spawn_id=tp_id if tp_exec_algorithm_id is not None else None,
                     tags=tp_tags if tp_tags is not None else ["TAKE_PROFIT"], time_in_force=tp_time_in_force)
        tp_type = OrderType(int(tp_order_type))
        if tp_type == OrderType.LIMIT:
            tp = LimitOrder(*head, tp_id, exit_side, quantity, tp_price, UUID4(), ts, post_only=tp_post_only,
                            **tp_kw)
        elif tp_type == OrderType.LIMIT_IF_TOUCHED:
            tp = LimitIfTouchedOrder(*head, tp_id, exit_side, quantity, tp_price, tp_trigger_price, tp_trigger_type,
                                     UUID4(), ts, post_only=tp_post_only, **tp_kw)
        elif tp_type == OrderType.MARKET_IF_TOUCHED:
            tp = MarketIfTouchedOrder(*head, tp_id, exit_side, quantity, tp_trigger_price, tp_trigger_type, UUID4(),
                                      ts, **tp_kw)
        elif tp_type == OrderType.TRAILING_STOP_MARKET:
            tp = TrailingStopMarketOrder(*head, tp_id, exit_side, quantity, tp_trigger_price, tp_trigger_type,
                                         tp_trailing_offset, tp_trailing_offset_type, UUID4(), ts,
                                         activation_price=tp_activation_price, **tp_kw)
        elif tp_type == OrderType.TRAILING_STOP_LIMIT:
            tp = TrailingStopLimitOrder(*head, tp_id, exit_side, quantity, tp_price, tp_trigger_price,
                                        tp_trigger_type, tp_limit_offset, tp_trailing_offset,
                                        tp_trailing_offset_type, UUID4(), ts, activation_price=tp_activation_price,
                                        post_only=tp_post_only, **tp_kw)
        else:
            raise ValueError(f"invalid `tp_order_type`, was {tp_type.name}")
        return OrderList(list_id, [entry, sl, tp])


__all__ = ["OrderFactory"]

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
"""jesse.modes.backtest_mode: the simulator of a backtest.

[TIMESTAMP-REPLAY] Data with gaps (or instruments with different timelines) replays as one ordered list of events,
one per minute that has a row (event time = the row's open time + 1 minute). Per event: the new 1-minute rows are
stored; aggregates of bigger timeframes whose clock bucket closed before this event's rows (a gap) are published
first; then per instrument the price effect of its row on the resting orders (opening-gap fills at the open, then
fills inside the minute along open -> low -> high -> close for a bullish minute, open -> high -> low -> close for a
bearish one, the minute split at each fill price) and the aggregates that close with this row. Then every strategy
whose route got a new candle executes, the active order lists are pruned and queued market orders execute. The
balance is sampled once at the start, first after 1441 minutes, then every 24 h. At the end every strategy
terminates (an open position closes at the current price).
Dense data (one row every minute, all instruments on the same timeline) replays the same way ([ONE-SIMULATOR]).
"""
from typing import Dict, List, Optional

import numpy as np

import jesse.helpers as jh
from jesse import exceptions
from jesse.config import config
from jesse.constants import TIMEFRAME_TO_ONE_MINUTES
from jesse.enums import order_types, sides, timeframes
from jesse.models import Order, Position
from jesse.modes.utils import save_daily_portfolio_balance
from jesse.routes import router
from jesse.services import candle_service, logger, order_service, report
from jesse.services import metrics as stats
from jesse.store import store


def simulator(*args, fast_mode: bool = False, **kwargs) -> dict:
    """[ONE-SIMULATOR] every backtest replays by timestamp. jesse runs dense data (a row every minute, all
    instruments on one timeline) through its older step simulator, which by its own account has the same event
    boundaries there; quantrolean_shims/probes/jesse/engine_vs_reference.py compares both on dense data too."""
    if fast_mode:
        raise NotImplementedError('jesse shim: fast_mode (the skipping simulator) is not offered')
    store.candles.uses_timestamp_buckets = True
    return _timestamp_simulator(*args, fast_mode=False, **kwargs)


def _timestamp_replay_common_start(candles: dict) -> int:
    """the first source time after which every route has its required warm-up candles"""
    if not candles:
        raise ValueError('At least one observed candle series is required.')
    start = max(int(d['candles'][0, 0]) for d in candles.values())
    need = jh.get_config('env.data.warmup_candles_num', 0) if store.candles.enforce_warmup else 0
    for route in router.routes + router.data_routes:
        missing = need - len(store.candles.get_storage(route.exchange, route.symbol, route.timeframe))
        if missing <= 0:
            continue
        rows = candles[jh.key(route.exchange, route.symbol)]['candles']
        span = TIMEFRAME_TO_ONE_MINUTES[route.timeframe] * 60_000
        buckets = np.unique((rows[:, 0].astype(np.int64) // span) * span)
        if len(buckets) <= missing:
            raise exceptions.CandlesNotFound(
                f'{route.symbol} on {route.exchange} does not contain {need} completed {route.timeframe} warmup '
                f'candles followed by at least one trading candle.')
        start = max(start, int(buckets[missing - 1]) + span)
    for d in candles.values():
        if not (d['candles'][:, 0] >= start).any():
            raise exceptions.CandlesNotFound(
                f"No trading candle remains for {d['symbol']} on {d['exchange']} after the common warmup boundary "
                f"{jh.timestamp_to_time(start)}.")
    return start


def _timestamp_bucket_generation_schedule(rows: np.ndarray, generating: list, stored_until: int = None) -> dict:
    """{index of the row that releases completed buckets: [(timeframe, bucket start), ...]}; a bucket is released by
    the first row at or after its closing time. A bucket of the last stored warm-up row that a gap closed is
    released by the first row."""
    out = {}
    if not len(rows):
        return out
    ts = rows[:, 0].astype(np.int64)
    event_times = ts + 60_000
    for tf, minutes in generating:
        span = minutes * 60_000
        if stored_until is not None:
            pending = stored_until - stored_until % span
            if stored_until + 60_000 < pending + span <= ts[0]:
                out.setdefault(0, []).append((tf, pending))
        buckets = (ts // span) * span
        firsts = np.concatenate(([0], np.flatnonzero(np.diff(buckets)) + 1))
        for f in firsts:
            b = int(buckets[f])
            at = int(np.searchsorted(event_times, b + span, side='left'))
            if at < len(rows):
                out.setdefault(at, []).append((tf, b))
    return out


def _stored_source_end(data: dict):
    arr = store.candles.storage.get(jh.key(data['exchange'], data['symbol'], timeframes.MINUTE_1))
    if arr is None or not len(arr):
        return None
    last = int(arr[-1][0])
    return last if last < data['candles'][0, 0] else None


def _build_timestamp_replay_plan(candles: dict, generating: list):
    start = _timestamp_replay_common_start(candles)
    events = {}
    for key in sorted(candles):
        rows = candles[key]['candles']
        ts = rows[:, 0].astype(np.int64)
        first = int(np.searchsorted(ts, start, side='left'))
        for i in range(first, len(rows)):
            t = int(ts[i]) + 60_000
            events.setdefault(t, {'time': t, 'sources': [], 'aggregates': []})['sources'].append((key, i))
        for at, updates in _timestamp_bucket_generation_schedule(rows, generating,
                                                                 _stored_source_end(candles[key])).items():
            if at < first:
                continue
            t = int(ts[at]) + 60_000
            ev = events.setdefault(t, {'time': t, 'sources': [], 'aggregates': []})
            ev['aggregates'].extend((key, tf, b) for tf, b in updates)
    ordered = [events[t] for t in sorted(events)]
    for ev in ordered:
        ev['sources'].sort()
        ev['aggregates'].sort()
    return start, ordered


def _prepare_timestamp_replay_warmup(candles: dict, start: int) -> None:
    """rows before the common start become warm-up; bigger timeframes get their completed candles"""
    for key in sorted(candles):
        d = candles[key]
        ex, sym, rows = d['exchange'], d['symbol'], d['candles']
        early = rows[rows[:, 0] < start]
        if len(early):
            candle_service.batch_add_candle(early, ex, sym, timeframes.MINUTE_1, with_generation=False)
        seen = candle_service.get_candles(ex, sym, timeframes.MINUTE_1)
        if len(seen) == 0:
            continue
        for tf in config['app']['considering_timeframes']:
            if tf == timeframes.MINUTE_1:
                continue
            candle_service.batch_add_candle(
                candle_service.generate_completed_candles_from_observed_minutes(tf, seen, start), ex, sym, tf,
                with_generation=False)
    need = jh.get_config('env.data.warmup_candles_num', 0) if store.candles.enforce_warmup else 0
    if need <= 0:
        return
    for route in router.routes + router.data_routes:
        have = len(store.candles.get_storage(route.exchange, route.symbol, route.timeframe))
        if have < need:
            raise exceptions.CandlesNotFound(
                f'Only {have} of {need} required completed {route.timeframe} warmup candles are available for '
                f'{route.symbol} on {route.exchange} before {jh.timestamp_to_time(start)}.')


def _publish_timestamp_bucket(exchange: str, symbol: str, timeframe: str, bucket_start: int) -> None:
    span = TIMEFRAME_TO_ONE_MINUTES[timeframe] * 60_000
    seen = candle_service.get_candles(exchange, symbol, timeframes.MINUTE_1)
    a = int(np.searchsorted(seen[:, 0], bucket_start, side='left'))
    b = int(np.searchsorted(seen[:, 0], bucket_start + span, side='left'))
    candle_service.add_candle(candle_service.generate_candle_from_observed_minutes(timeframe, seen[a:b]), exchange,
                              symbol, timeframe, with_execution=False, with_generation=False)


def _apply_timestamp_replay_event(event: dict, candles: dict, pipelines: dict, process_orders: bool):
    store.app.time = float(event['time'])
    updates = []
    for key, i in event['sources']:
        d = candles[key]
        pipe = pipelines[key]
        if pipe is None:
            row = d['candles'][i]
        else:
            row = pipe.get_candles(d['candles'][i:i + pipe._batch_size], i, -1)
            d['candles'][i] = row
        ex, sym = d['exchange'], d['symbol']
        one = store.candles.get_storage(ex, sym, timeframes.MINUTE_1)
        updates.append((key, ex, sym, row, one[-1][2] if len(one) else None))
    routes_hit, pairs = set(), set()
    for _, ex, sym, row, _prev in updates:
        candle_service.add_candle(row, ex, sym, timeframes.MINUTE_1, with_execution=False, with_generation=False)
        routes_hit.add((ex, sym, timeframes.MINUTE_1))
        pairs.add((ex, sym))
    by_key = {}
    for key, tf, b in event['aggregates']:
        by_key.setdefault(key, []).append((tf, b))

    def publish(ex, sym, tf, b):
        _publish_timestamp_bucket(ex, sym, tf, b)
        routes_hit.add((ex, sym, tf))

    on_time = {}
    for key, ex, sym, _row, _prev in updates:
        for tf, b in by_key.pop(key, []):
            if process_orders and b + TIMEFRAME_TO_ONE_MINUTES[tf] * 60_000 < event['time']:
                publish(ex, sym, tf, b)   # closed before this event's rows (a gap): published before any fill
            else:
                on_time.setdefault(key, []).append((tf, b))
    for key, ex, sym, row, prev in updates:
        if process_orders:
            _simulate_price_change_effect(row, ex, sym, previous_close=prev)
        for tf, b in on_time.get(key, []):
            publish(ex, sym, tf, b)
    return routes_hit, pairs


def _timestamp_simulator(candles: dict, run_silently: bool, fast_mode: bool = False, hyperparameters: dict = None,
                         generate_csv: bool = False, generate_json: bool = False,
                         generate_equity_curve: bool = False, benchmark: bool = False,
                         generate_hyperparameters: bool = False, generate_logs: bool = False,
                         with_candles_pipeline: bool = True, candles_pipeline_class=None,
                         candles_pipeline_kwargs: dict = None) -> dict:
    if generate_logs:
        config['app']['debug_mode'] = True
    generating = [(tf, TIMEFRAME_TO_ONE_MINUTES[tf]) for tf in config['app']['considering_timeframes']
                  if tf != timeframes.MINUTE_1]
    start, events = _build_timestamp_replay_plan(candles, generating)
    pipelines = _prepare_routes(hyperparameters=hyperparameters, with_candles_pipeline=with_candles_pipeline,
                                candles_pipeline_class=candles_pipeline_class,
                                candles_pipeline_kwargs=candles_pipeline_kwargs)
    _prepare_timestamp_replay_warmup(candles, start)
    store.app.starting_time = start
    store.app.time = start
    save_daily_portfolio_balance(is_initial=True)
    next_sample = start + 86_460_000
    cadence = 60_000
    ordered_routes = sorted(router.routes, key=lambda r: (r.exchange, r.symbol, r.timeframe, str(r.strategy_name)))
    for event in events:
        hit, pairs = _apply_timestamp_replay_event(event, candles, pipelines, process_orders=True)
        for r in ordered_routes:
            if (r.exchange, r.symbol, r.timeframe) in hit:
                r.strategy._execute()
        for ex, sym in sorted(pairs):
            order_service.update_active_orders(ex, sym)
        order_service.execute_simulated_market_orders()
        now = int(store.app.time)
        if now >= next_sample and (now - start) % cadence == 0:
            save_daily_portfolio_balance()
            while next_sample <= now:
                next_sample += 86_400_000
    for r in ordered_routes:
        r.strategy._terminate()
        order_service.execute_simulated_market_orders()
    save_daily_portfolio_balance()
    store.app.ending_time = store.app.time + 60_000
    out = _generate_outputs(candles, generate_csv=generate_csv, generate_json=generate_json,
                            generate_equity_curve=generate_equity_curve, benchmark=benchmark,
                            generate_hyperparameters=generate_hyperparameters, generate_logs=generate_logs)
    out['execution_duration'] = 0
    return out


def _prepare_routes(hyperparameters: dict = None, with_candles_pipeline: bool = True, candles_pipeline_class=None,
                    candles_pipeline_kwargs: dict = None) -> Dict[str, Optional[object]]:
    pipelines = {}
    for r in router.routes:
        cls = jh.get_strategy_class(r.strategy_name) if isinstance(r.strategy_name, str) else r.strategy_name
        try:
            r.strategy = cls()
        except TypeError:
            raise exceptions.InvalidStrategy(
                "Strategy validation failed. Make sure your strategy has the mandatory methods such as "
                "should_long(), go_long(), etc. For working examples, visit: https://jesse.trade/strategies")
        r.strategy.name = r.strategy_name
        r.strategy.exchange = r.exchange
        r.strategy.symbol = r.symbol
        r.strategy.timeframe = r.timeframe
        hp = hyperparameters
        if hp is None and len(r.strategy.dna()) > 0:
            hp = jh.dna_to_hp(r.strategy.hyperparameters(), r.strategy.dna())
        if hp is not None:
            r.strategy.hp = hp
        r.strategy._init_objects()
        key = jh.key(r.exchange, r.symbol)
        if with_candles_pipeline:
            pipelines[key] = (candles_pipeline_class(**(candles_pipeline_kwargs or {}))
                              if candles_pipeline_class is not None else r.strategy.candles_pipeline())
        else:
            pipelines[key] = None
        store.positions.get_position(r.exchange, r.symbol).strategy = r.strategy
    for dr in router.data_routes or []:
        key = jh.key(dr.exchange, dr.symbol)
        if key in pipelines:
            continue
        pipelines[key] = (candles_pipeline_class(**(candles_pipeline_kwargs or {}))
                          if with_candles_pipeline and candles_pipeline_class is not None else None)
    return pipelines


def _crossed_at_open(order, price: float, prev: float, open_price: float) -> bool:
    if open_price > prev:
        return prev <= price <= open_price and (
                (order.type == order_types.LIMIT and order.side == sides.SELL)
                or (order.type == order_types.STOP and order.side == sides.BUY))
    if open_price < prev:
        return open_price <= price <= prev and (
                (order.type == order_types.LIMIT and order.side == sides.BUY)
                or (order.type == order_types.STOP and order.side == sides.SELL))
    return False


def _get_opening_gap_orders(prev, candle, exchange, symbol, active_orders=None) -> List:
    open_price = candle[1]
    if prev is None or prev == open_price:
        return []
    if active_orders is None:
        active_orders = store.orders.get_active_orders(exchange, symbol)
    out = [o for o in active_orders if o.is_active and o.price is not None
           and _crossed_at_open(o, o.price, prev, open_price)]
    if len(out) > 1:
        out.sort(key=lambda o: o.price, reverse=open_price < prev)
    return out


def _execute_opening_gap_orders(prev, candle, exchange, symbol, active_orders=None, opening_gap_orders=None) -> bool:
    """orders the gap between the previous close and this open jumped over fill at the open"""
    orders = opening_gap_orders
    if orders is None:
        orders = _get_opening_gap_orders(prev, candle, exchange, symbol, active_orders=active_orders)
    if not orders:
        return False
    open_price = candle[1]
    at_open = candle.copy()
    at_open[2:5] = open_price
    at_open[5] = 0
    _update_all_routes_a_partial_candle(exchange, symbol, at_open)
    p = store.positions.get_position(exchange, symbol)
    if p:
        p.current_price = open_price
    store.app.time = candle[0] + 60_000
    done = False
    for o in orders:
        if not o.is_active:
            continue
        o.vars = dict(o.vars or {})
        o.vars['submitted_price'] = o.price
        o.price = open_price
        order_service.execute_order(o)
        done = True
    return done


def _get_opening_gap_and_executing_orders(active_orders, candle, prev):
    if not active_orders:
        return [], []
    open_price, high, low = candle[1], candle[3], candle[4]
    gap, inside = [], []
    for o in active_orders:
        if not o.is_active:
            continue
        price = o.price
        if price is None:
            continue
        if low <= price <= high:
            inside.append(o)
        if prev is not None and _crossed_at_open(o, price, prev, open_price):
            gap.append(o)
    if len(gap) > 1:
        gap.sort(key=lambda o: o.price, reverse=open_price < prev)
    return gap, inside


def _simulate_price_change_effect(real_candle: np.ndarray, exchange: str, symbol: str,
                                  previous_close: Optional[float] = None) -> None:
    active = store.orders.get_active_orders(exchange, symbol)
    gap, inside = _get_opening_gap_and_executing_orders(active, real_candle, previous_close)
    any_fill = False
    if gap:
        any_fill = _execute_opening_gap_orders(previous_close, real_candle, exchange, symbol,
                                               opening_gap_orders=gap)
    if any_fill:
        inside = _get_executing_orders(exchange, symbol, real_candle,
                                       active_orders=store.orders.get_active_orders(exchange, symbol))
    if inside:
        rest = real_candle.copy()
        if len(inside) > 1:
            inside = _sort_execution_orders(inside, rest[None, :])
        while True:
            filled = False
            for o in inside:
                if not o.is_active:
                    continue
                if candle_service.candle_includes_price(rest, o.price):
                    part, rest = candle_service.split_candle(rest, o.price)
                    _update_all_routes_a_partial_candle(exchange, symbol, part)
                    store.positions.get_position(exchange, symbol).current_price = part[2]
                    filled = any_fill = True
                    order_service.execute_order(o)
                    inside = _get_executing_orders(exchange, symbol, rest)
                    if len(inside) > 1:
                        inside = _sort_execution_orders(inside, rest[None, :])
                    break
            if not filled:
                break
    if any_fill:
        candle_service.add_candle(real_candle, exchange, symbol, '1m', with_execution=False, with_generation=False)
    p = store.positions.get_position(exchange, symbol)
    if p:
        p.current_price = real_candle[2]
    _check_for_liquidations(real_candle, exchange, symbol, position=p, previous_close=previous_close)


def _check_for_liquidations(candle, exchange, symbol, position=None, previous_close=None) -> None:
    p = position if position is not None else store.positions.get_position(exchange, symbol)
    if not p or p.mode != 'isolated':
        return
    hit = candle_service.candle_includes_price(candle, p.liquidation_price)
    if previous_close is not None:
        hit = hit or (min(previous_close, candle[1]) <= p.liquidation_price <= max(previous_close, candle[1]))
    if hit:
        side = jh.closing_side(p.type)
        o = Order({'id': jh.generate_unique_id(), 'symbol': symbol, 'exchange': exchange, 'side': side,
                   'type': order_types.MARKET, 'reduce_only': True, 'qty': jh.prepare_qty(p.qty, side),
                   'price': p.bankruptcy_price})
        store.orders.add_order(o)
        store.app.total_liquidations += 1
        logger.info(f'{p.symbol} liquidated at {p.liquidation_price}')
        order_service.execute_order(o)


def _generate_outputs(candles: dict, generate_csv=False, generate_json=False, generate_equity_curve=False,
                      benchmark=False, generate_hyperparameters=False, generate_logs=False) -> dict:
    out = {}
    if generate_hyperparameters:
        out['hyperparameters'] = stats.hyperparameters(router.routes)
    out['metrics'] = report.portfolio_metrics()
    out['trades'] = report.trades()
    return out


def _update_all_routes_a_partial_candle(exchange: str, symbol: str, part: np.ndarray) -> None:
    """store the part of the minute up to a fill, and the bigger timeframes' forming candles built from the last
    (minutes since their bucket start) 1-minute rows"""
    candle_service.add_candle(part, exchange, symbol, '1m', with_execution=False, with_generation=False)
    for route in router.all_formatted_routes:
        tf = route['timeframe']
        if route['exchange'] != exchange or route['symbol'] != symbol or tf == '1m':
            continue
        n = int(part[0] % (TIMEFRAME_TO_ONE_MINUTES[tf] * 60_000) // 60000) + 1
        rows = candle_service.get_candles(exchange, symbol, '1m')[-n:]
        candle_service.add_candle(candle_service.generate_candle_from_one_minutes(tf, rows, accept_forming_candles=True),
                                  exchange, symbol, tf, with_execution=False, with_generation=False)


def _get_executing_orders(exchange, symbol, real_candle, active_orders=None) -> List:
    if active_orders is None:
        active_orders = store.orders.get_active_orders(exchange, symbol)
    if not active_orders:
        return []
    high, low = real_candle[3], real_candle[4]
    return [o for o in active_orders if o.is_active and low <= o.price <= high]


def _sort_execution_orders(orders: List, short_candles: np.ndarray):
    """the fill order inside a minute: an order at the open first; then for a red minute the ones above the open
    (rising) before the ones below (falling), for a green one the other way round. The candidates are taken from a
    set, as in jesse, so equal prices keep jesse's (address) order."""
    left = set(orders)
    out = []
    for c in short_candles:
        o_p, c_p, lo, hi = c[1], c[2], c[4], c[3]
        hit = [o for o in left if lo <= o.price <= hi]
        if len(hit) == 1:
            out.append(hit[0])
            left.remove(hit[0])
        elif len(hit) > 1:
            at, above, below = [], [], []
            for o in hit:
                if o.price == o_p:
                    at.append(o)
                if o.price > o_p:
                    above.append(o)
                else:
                    below.append(o)
            out += at
            left.difference_update(at)
            above.sort(key=lambda o: o.price)
            below.sort(key=lambda o: o.price, reverse=True)
            seq = above + below if o_p > c_p else below + above
            out += seq
            left.difference_update(seq)
        if len(out) == len(orders):
            break
    return out

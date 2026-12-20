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
"""jesse.services.candle_service: build bigger candles from 1-minute rows, store them, read them back.

A candle row is [open time ms, open, close, high, low, volume]. A bigger candle is built from the 1-minute rows of
its clock bucket (open of the first, close of the last, highest high, lowest low, summed volume). With
store.candles.uses_timestamp_buckets (data with gaps) the forming candle of a bigger timeframe is rebuilt from the
observed minutes of its current clock bucket on every read; without, from the last (minutes % timeframe) rows."""
from datetime import datetime, timezone

import numpy as np

import jesse.helpers as jh
from jesse.config import config
from jesse.exceptions import RouteNotFound
from jesse.services import logger
from jesse.store import store


def generate_candle_from_one_minutes(timeframe: str, candles: np.ndarray,
                                     accept_forming_candles: bool = False) -> np.ndarray:
    if len(candles) == 0:
        raise ValueError('No candles were passed')
    need = jh.timeframe_to_one_minutes(timeframe)
    if not accept_forming_candles and len(candles) != need:
        raise ValueError(f'Sent only {len(candles)} candles but {need} is required to create a "{timeframe}" candle.')
    return np.array([candles[0][0], candles[0][1], candles[-1][2], candles[:, 3].max(), candles[:, 4].min(),
                     candles[:, 5].sum()])


def generate_candle_from_observed_minutes(timeframe: str, candles: np.ndarray) -> np.ndarray:
    if len(candles) == 0:
        raise ValueError('No candles were passed')
    span = jh.timeframe_to_one_minutes(timeframe) * 60_000
    start = int(candles[0, 0]) - (int(candles[0, 0]) % span)
    if ((candles[:, 0].astype(np.int64) // span) * span != start).any():
        raise ValueError(f'Observed candles span more than one "{timeframe}" clock bucket.')
    out = generate_candle_from_one_minutes(timeframe, candles, accept_forming_candles=True)
    out[0] = start
    return out


def generate_completed_candles_from_observed_minutes(timeframe: str, candles: np.ndarray,
                                                     available_at: int) -> np.ndarray:
    """one candle per nonempty clock bucket that closed by available_at"""
    if len(candles) == 0:
        return np.zeros((0, 6))
    span = jh.timeframe_to_one_minutes(timeframe) * 60_000
    buckets = (candles[:, 0].astype(np.int64) // span) * span
    cuts = np.flatnonzero(np.diff(buckets)) + 1
    firsts = np.concatenate(([0], cuts))
    ends = np.concatenate((cuts, [len(candles)]))
    rows = [generate_candle_from_observed_minutes(timeframe, candles[a:b]) for a, b in zip(firsts, ends)
            if buckets[a] + span <= available_at]
    return np.array(rows) if rows else np.zeros((0, 6))


def candle_dict_to_np_array(candle: dict) -> np.ndarray:
    return np.array([candle['timestamp'], candle['open'], candle['close'], candle['high'], candle['low'],
                     candle['volume']])


def print_candle(candle: np.ndarray, is_partial: bool, symbol: str) -> None:
    if jh.should_execute_silently():
        return
    when = datetime.fromtimestamp(candle[0] / 1000, tz=timezone.utc).isoformat()[:-9]
    logger.info(('  ==' if is_partial else '====') +
                f' {symbol} | {when} | {candle[1]} | {candle[2]} | {candle[3]} | {candle[4]} | {round(candle[5], 2)}')


def is_bullish(candle: np.ndarray) -> bool:
    return candle[2] >= candle[1]


def is_bearish(candle: np.ndarray) -> bool:
    return candle[2] < candle[1]


def candle_includes_price(candle: np.ndarray, price: float) -> bool:
    return (price >= candle[4]) and (price <= candle[3])


def split_candle(candle: np.ndarray, price: float):
    """the part of a minute up to the price (first) and the part after it (second), along the path the simulator
    assumes: a bullish minute goes open -> low -> high -> close, a bearish one open -> high -> low -> close. A price
    none of the cases covers gives None."""
    t, o, c, h, l, v = candle[0], candle[1], candle[2], candle[3], candle[4], candle[5]
    up, down = is_bullish(candle), is_bearish(candle)
    a = b = None
    if up and l < price < o:
        a, b = [t, o, price, o, price, v], [t, price, c, h, l, v]
    elif price == o:
        return candle, candle
    elif down and o < price < h:
        a, b = [t, o, price, price, o, v], [t, price, c, h, l, v]
    elif down and l < price < c:
        a, b = [t, o, price, h, price, v], [t, price, c, c, l, v]
    elif up and c < price < h:
        a, b = [t, o, price, price, l, v], [t, price, c, h, c, v]
    elif down and price == c:
        a, b = [t, o, c, h, c, v], [t, price, price, price, l, v]
    elif up and price == c:
        a, b = [t, o, c, c, l, v], [t, price, price, h, price, v]
    elif down and price == h:
        a, b = [t, o, h, h, o, v], [t, h, c, h, l, v]
    elif up and price == l:
        a, b = [t, o, l, o, l, v], [t, l, c, h, l, v]
    elif down and price == l:
        a, b = [t, o, l, h, l, v], [t, l, c, c, l, v]
    elif up and price == h:
        a, b = [t, o, h, h, l, v], [t, h, c, h, c, v]
    elif down and c < price < o:
        a, b = [t, o, price, h, price, v], [t, price, c, price, l, v]
    elif up and o < price < c:
        a, b = [t, o, price, price, l, v], [t, price, c, h, price, v]
    if a is None:
        return None
    return np.array(a), np.array(b)


def inject_warmup_candles_to_store(candles: np.ndarray, exchange: str, symbol: str,
                                   available_at: int | None = None) -> None:
    if candles is None or candles.size == 0:
        raise ValueError(f'Could not inject warmup candles because the passed candles are empty. Have you imported '
                         f'enough warmup candles for {exchange}/{symbol}?')
    if available_at is None:
        available_at = int(candles[-1, 0]) + 60_000
    seen = candles[candles[:, 0] + 60_000 <= available_at]
    if len(seen) == 0:
        raise ValueError(f'Warmup candles for {exchange}/{symbol} do not close before the common trading start.')
    batch_add_candle(seen, exchange, symbol, '1m', with_generation=False)
    for tf in config['app']['considering_timeframes']:
        if tf == '1m':
            continue
        batch_add_candle(generate_completed_candles_from_observed_minutes(tf, seen, available_at), exchange, symbol,
                         tf, with_generation=False)


def validate_observed_one_minute_candles(candles: np.ndarray, exchange: str, symbol: str) -> None:
    if not isinstance(candles, np.ndarray) or candles.ndim != 2 or candles.shape[1] != 6 or len(candles) == 0:
        raise ValueError(f'Candles for {symbol} on {exchange} must be a nonempty six-column array.')
    ts = candles[:, 0]
    if not np.isfinite(ts).all() or (ts % 60_000 != 0).any():
        raise ValueError(f'Candles for {symbol} on {exchange} must have minute-aligned timestamps.')
    if len(ts) > 1 and (np.diff(ts) <= 0).any():
        raise ValueError(f'Candles for {symbol} on {exchange} must have strictly increasing unique timestamps.')


def _update_position_current_price(exchange: str, symbol: str, price: float) -> None:
    p = store.positions.get_position(exchange, symbol)
    if p is not None:
        p.current_price = price


def add_candle(candle: np.ndarray, exchange: str, symbol: str, timeframe: str, with_execution: bool = True,
               with_generation: bool = True, with_skip: bool = True, accept_opening_candle: bool = False) -> None:
    """append a newer candle, replace the newest one of the same time, or replace an older one of the same time
    (searched from the newest back); a backtest generates no bigger timeframes here"""
    ts = candle[0]
    if ts == 0:
        return
    arr = store.candles.get_storage(exchange, symbol, timeframe)
    array, last = arr.snapshot()
    if last == -1:
        arr.append(candle)
        return
    last_ts = array[last, 0]
    if ts > last_ts:
        arr.append(candle)
    elif ts == last_ts:
        arr[last] = candle
    elif ts < last_ts:
        for i in range(max(20, len(arr) - 1)):
            if arr[-i][0] == ts:
                arr[-i] = candle
                break
    else:
        logger.info(f"Could not find the candle with timestamp {jh.timestamp_to_time(candle[0])} in the storage. "
                    f"Last candle's timestamp: {arr[-1][0]}. timeframe: {timeframe}, exchange: {exchange}, "
                    f"symbol: {symbol}")


def batch_add_candle(candles: np.ndarray, exchange: str, symbol: str, timeframe: str,
                     with_generation: bool = True) -> None:
    for c in candles:
        add_candle(c, exchange, symbol, timeframe, with_execution=False, with_generation=with_generation,
                   with_skip=False)


def get_candles(exchange: str, symbol: str, timeframe: str) -> np.ndarray:
    storage = store.candles.storage
    if timeframe == '1m':
        arr = storage.get(f'{exchange}-{symbol}-1m')
        if arr is None:
            raise RouteNotFound(symbol, '1m')
        array, idx = arr.snapshot()
        return np.zeros((0, 6)) if idx == -1 else array[:idx + 1]
    if store.candles.uses_timestamp_buckets:
        return _get_timestamp_bucket_candles(exchange, symbol, timeframe)
    need = jh.timeframe_to_one_minutes(timeframe)
    short = storage.get(f'{exchange}-{symbol}-1m')
    if short is None:
        raise RouteNotFound(symbol, '1m')
    s_arr, s_idx = short.snapshot()
    s_n = s_idx + 1
    rest = s_n % need
    long = storage.get(f'{exchange}-{symbol}-{timeframe}')
    if long is None:
        raise RouteNotFound(symbol, timeframe)
    l_arr, l_idx = long.snapshot()
    if rest == 0 and l_idx == -1:
        return np.zeros((0, 6))
    if rest == 0:
        return l_arr[:l_idx + 1]
    forming = generate_candle_from_one_minutes(timeframe, s_arr[s_n - rest:s_n], True)
    add_candle(forming, exchange, symbol, timeframe, with_execution=False, with_generation=False, with_skip=False)
    l_arr, l_idx = long.snapshot()
    return l_arr[:l_idx + 1]


def _get_timestamp_bucket_candles(exchange: str, symbol: str, timeframe: str) -> np.ndarray:
    """the completed candles plus the forming one of the current clock bucket, rebuilt from its observed minutes"""
    storage = store.candles.storage
    short = storage.get(f'{exchange}-{symbol}-1m')
    if short is None:
        raise RouteNotFound(symbol, '1m')
    s_arr, s_idx = short.snapshot()
    if s_idx == -1:
        return np.zeros((0, 6))
    long = storage.get(f'{exchange}-{symbol}-{timeframe}')
    if long is None:
        raise RouteNotFound(symbol, timeframe)
    span = jh.timeframe_to_one_minutes(timeframe) * 60_000
    start = int(s_arr[s_idx, 0])
    start -= start % span
    seen = s_arr[:s_idx + 1]
    first = int(np.searchsorted(seen[:, 0], start, side='left'))
    add_candle(generate_candle_from_observed_minutes(timeframe, seen[first:]), exchange, symbol, timeframe,
               with_execution=False, with_generation=False, with_skip=False)
    l_arr, l_idx = long.snapshot()
    return l_arr[:l_idx + 1]


def get_current_candle(exchange: str, symbol: str, timeframe: str) -> np.ndarray:
    if timeframe == '1m':
        arr = store.candles.get_storage(exchange, symbol, '1m')
        return np.zeros((0, 6)) if len(arr) == 0 else arr[-1]
    if store.candles.uses_timestamp_buckets:
        c = _get_timestamp_bucket_candles(exchange, symbol, timeframe)
        return c[-1] if len(c) else np.zeros((0, 6))
    rest, long_key, short_key = store.candles.forming_estimation(exchange, symbol, timeframe)
    long_n = len(store.candles.get_storage(exchange, symbol, timeframe))
    short_n = len(store.candles.get_storage(exchange, symbol, '1m'))
    if rest != 0:
        return generate_candle_from_one_minutes(timeframe, store.candles.storage[short_key][short_n - rest:short_n],
                                                True)
    return np.zeros((0, 6)) if long_n == 0 else store.candles.storage[long_key][-1]


def add_multiple_1m_candles(candles: np.ndarray, exchange: str, symbol: str) -> None:
    if not (jh.is_backtesting() or jh.is_optimizing()):
        raise Exception('add_multiple_1m_candles() is for backtesting or optimizing only')
    arr = store.candles.get_storage(exchange, symbol, '1m')
    if len(arr) == 0 or candles[0, 0] > arr[-1][0]:
        arr.append_multiple(candles)
    elif candles[0, 0] >= arr[-len(candles)][0] and candles[-1, 0] >= arr[-1][0]:
        n = int(len(candles) - ((candles[-1, 0] - arr[-1][0]) / 60000))
        arr[-n:] = candles
    else:
        raise IndexError(f"Could not find the candle with timestamp {jh.timestamp_to_time(candles[0, 0])} in the "
                         f"storage. Last candle's timestamp: {jh.timestamp_to_time(arr[-1][0])}. exchange: {exchange}, "
                         f"symbol: {symbol}")

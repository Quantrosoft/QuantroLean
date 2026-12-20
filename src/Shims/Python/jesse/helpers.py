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
"""jesse.helpers: the helper functions strategies and the engine call (`import jesse.helpers as jh`).

Times are UTC milliseconds. The few helpers that hand out arrow objects import arrow when called."""
import hashlib
import json
import math
import os
import random
import string
import sys
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_FLOOR, localcontext
from functools import lru_cache, reduce
from typing import Any, List, Optional, Tuple, Union

import numpy as np

from jesse.constants import CANDLE_SOURCE_MAPPING, SUPPORTED_COLORS, TIMEFRAME_PRIORITY, TIMEFRAME_TO_ONE_MINUTES
from jesse.enums import timeframes

CACHED_CONFIG = dict()


def _cfg():
    from jesse.config import config
    return config


def app_currency() -> str:
    from jesse.info import exchange_info
    from jesse.routes import router
    ex = router.routes[0].exchange
    if ex in exchange_info and 'settlement_currency' in exchange_info[ex]:
        return exchange_info[ex]['settlement_currency']
    return quote_asset(router.routes[0].symbol)


@lru_cache
def app_mode() -> str:
    return _cfg()['app']['trading_mode']


def arrow_to_timestamp(arrow_time) -> int:
    return arrow_time.int_timestamp * 1000


def base_asset(symbol: str) -> str:
    return symbol.split('-')[0]


def binary_search(arr: list, item) -> int:
    from bisect import bisect_left
    i = bisect_left(arr, item)
    return i if i != len(arr) and arr[i] == item else -1


def class_iter(Class):
    return (v for k, v in vars(Class).items() if not callable(getattr(Class, k)) and not k.startswith("__"))


def clean_orderbook_list(arr) -> List[List[float]]:
    return [[float(i[0]), float(i[1])] for i in arr]


def color(msg_text: str, msg_color: str) -> str:
    if not msg_text:
        return ''
    import click
    if msg_color in SUPPORTED_COLORS:
        return click.style(msg_text, fg=msg_color)
    if msg_color == 'gray':
        return click.style(msg_text, fg='white')
    raise ValueError('unsupported color')


def convert_number(old_max: float, old_min: float, new_max: float, new_min: float, old_value: float) -> float:
    if old_value > old_max or old_value < old_min:
        raise ValueError(f'old_value:{old_value} must be within the range. {old_min}-{old_max}')
    return (((old_value - old_min) * (new_max - new_min)) / (old_max - old_min)) + new_min


def dashless_symbol(symbol: str) -> str:
    return symbol.replace("-", "")


def dashy_symbol(symbol: str) -> str:
    if '-' in symbol:
        return symbol
    for s in _cfg()['app']['considering_symbols']:
        if dashless_symbol(s) == symbol:
            return s
    for suffix in ('UST', 'FDUSD', 'EUT', 'EUR', 'GBP', 'JPY', 'MIM', 'TRY'):
        if symbol.endswith(suffix):
            return f"{symbol[:-len(suffix)]}-{suffix}"
    if "USD" in symbol[-4:]:
        idx = symbol.rfind("USD")
        return f"{symbol[:idx]}-{symbol[idx:]}"
    return f"{symbol[:3]}-{symbol[3:]}"


def underline_to_dashy_symbol(symbol: str) -> str:
    return symbol.replace('_', '-')


def dashy_to_underline(symbol: str) -> str:
    return symbol.replace('-', '_')


def get_base_asset(symbol: str) -> str:
    return symbol.split('-')[0]


def get_quote_asset(symbol: str) -> str:
    return symbol.split('-')[1]


def date_diff_in_days(date1, date2) -> int:
    import arrow
    if type(date1) is not arrow.arrow.Arrow or type(date2) is not arrow.arrow.Arrow:
        raise TypeError('dates must be Arrow instances')
    return abs((date2 - date1).days)


def date_to_timestamp(date: str) -> int:
    d = datetime.strptime(date, '%Y-%m-%d').replace(tzinfo=timezone.utc)
    return int(d.timestamp()) * 1000


def dna_to_hp(strategy_hp, dna: str):
    import base64
    import binascii
    try:
        return json.loads(base64.b64decode(dna).decode('utf-8'))
    except (ValueError, binascii.Error):
        hp = {}
        for gene, h in zip(dna, strategy_hp):
            if h['type'] is int:
                hp[h['name']] = int(round(convert_number(119, 40, h['max'], h['min'], ord(gene))))
            elif h['type'] is float:
                hp[h['name']] = convert_number(119, 40, h['max'], h['min'], ord(gene))
            else:
                raise TypeError('Only int and float types are implemented')
        return hp


def dump_exception() -> None:
    import traceback
    print(traceback.format_exc())
    terminate_app()


def estimate_average_price(order_qty: float, order_price: float, current_qty: float,
                           current_entry_price: float) -> float:
    return (abs(order_qty) * order_price + abs(current_qty) * current_entry_price) / (abs(order_qty) + abs(current_qty))


def estimate_PNL(qty: float, entry_price: float, exit_price: float, trade_type: str, trading_fee: float = 0) -> float:
    qty = abs(qty)
    profit = qty * (exit_price - entry_price)
    if trade_type == 'short':
        profit *= -1
    return profit - trading_fee * qty * (entry_price + exit_price)


def estimate_PNL_percentage(qty: float, entry_price: float, exit_price: float, trade_type: str) -> float:
    qty = abs(qty)
    profit = qty * (exit_price - entry_price)
    if trade_type == 'short':
        profit *= -1
    return (profit / (qty * entry_price)) * 100


def file_exists(path: str) -> bool:
    return os.path.isfile(path)


def clear_file(path: str) -> None:
    with open(path, 'w') as f:
        f.write('')


def make_directory(path: str) -> None:
    if not os.path.exists(path):
        os.makedirs(path)


def floor_with_precision(num: float, precision: int = 0) -> float:
    temp = 10 ** precision
    return math.floor(num * temp) / temp


def format_currency(num: float) -> str:
    return f'{num:,}'


def format_price(price: float) -> str:
    if price is None:
        return ""
    if not math.isfinite(price):
        return "N/A"
    if price == 0:
        return "0.00"
    d = Decimal(str(price))
    places = 2 if abs(price) >= 1 else 4 - d.adjusted()
    with localcontext() as ctx:
        ctx.rounding = ROUND_DOWN
        return f'{d:.{places}f}'


def generate_unique_id() -> str:
    return str(uuid.uuid4())


def generate_short_unique_id() -> str:
    return str(uuid.uuid4())[:22]


def get_arrow(timestamp: int):
    return timestamp_to_arrow(timestamp)


def get_candle_source(candles: np.ndarray, source_type: str = "close") -> np.ndarray:
    try:
        return CANDLE_SOURCE_MAPPING[source_type](candles)
    except KeyError:
        raise ValueError(f"Source type '{source_type}' not recognised")


def _env_name(keys: str) -> str:
    return keys.upper().replace(".", "_").replace(" ", "_")


def get_config(keys: str, default: Any = None) -> Any:
    if is_unit_testing() or keys not in CACHED_CONFIG:
        env = os.environ.get(_env_name(keys))
        if env is not None:
            CACHED_CONFIG[keys] = env
        else:
            CACHED_CONFIG[keys] = reduce(lambda d, k: d.get(k, default) if isinstance(d, dict) else default,
                                         keys.split("."), _cfg())
    return CACHED_CONFIG[keys]


def get_store():
    from jesse.store import store
    return store


def get_strategy_class(strategy_name: str):
    from pydoc import locate
    if not is_unit_testing():
        return locate(f'strategies.{strategy_name}.{strategy_name}')
    return locate(f'jesse.strategies.{strategy_name}.{strategy_name}')


def insecure_hash(msg: str) -> str:
    return hashlib.md5(msg.encode()).hexdigest()


def insert_list(index: int, item, arr: list) -> list:
    if index == -1:
        return arr + [item]
    return arr[:index] + [item] + arr[index:]


def is_backtesting() -> bool:
    return _cfg()['app']['trading_mode'] == 'backtest'


def is_significance_testing() -> bool:
    return _cfg()['app']['trading_mode'] == 'significance_test'


def is_debuggable(debug_item) -> bool:
    try:
        return is_debugging() and _cfg()['env']['logging'][debug_item]
    except KeyError:
        return True


def is_debugging() -> bool:
    return _cfg()['app']['debug_mode']


def is_importing_candles() -> bool:
    return _cfg()['app']['trading_mode'] == 'candles'


@lru_cache
def is_live() -> bool:
    return is_livetrading() or is_paper_trading()


@lru_cache
def is_livetrading() -> bool:
    return _cfg()['app']['trading_mode'] == 'livetrade'


@lru_cache
def is_optimizing() -> bool:
    return _cfg()['app']['trading_mode'] == 'optimize'


@lru_cache
def is_paper_trading() -> bool:
    return _cfg()['app']['trading_mode'] == 'papertrade'


def is_collecting_data() -> bool:
    return _cfg()['app']['trading_mode'] == 'collect'


def is_test_driving() -> bool:
    return False


def clear_config_caches() -> None:
    CACHED_CONFIG.clear()
    for f in (app_mode, is_live, is_livetrading, is_optimizing, is_paper_trading):
        f.cache_clear()


def is_unit_testing() -> bool:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    return os.path.basename(sys.argv[0] if sys.argv else "") in ("pytest", "py.test")


def is_valid_uuid(uuid_to_test: str, version: int = 4) -> bool:
    try:
        obj = uuid.UUID(uuid_to_test, version=version)
    except ValueError:
        return False
    return str(obj) == uuid_to_test


def key(exchange: str, symbol: str, timeframe: str = None):
    return f'{exchange}-{symbol}' if timeframe is None else f'{exchange}-{symbol}-{timeframe}'


def max_timeframe(timeframes_list: list) -> str:
    times = set(timeframes_list)
    for tf in TIMEFRAME_PRIORITY:
        if tf in times:
            return tf
    return timeframes.MINUTE_1


def normalize(x: float, x_min: float, x_max: float) -> float:
    return (x - x_min) / (x_max - x_min)


def now(force_fresh=False) -> int:
    return int(now_to_timestamp(force_fresh))


def now_to_timestamp(force_fresh=False) -> int:
    if not force_fresh and not (is_live() or is_importing_candles()):
        from jesse.store import store
        return store.app.time
    return int(datetime.now(timezone.utc).timestamp()) * 1000


def now_to_datetime():
    return datetime.now(timezone.utc)


def current_1m_candle_timestamp():
    return (int(datetime.now(timezone.utc).timestamp()) // 60) * 60_000


def np_ffill(arr: np.ndarray, axis: int = 0) -> np.ndarray:
    idx_shape = tuple([slice(None)] + [np.newaxis] * (len(arr.shape) - axis - 1))
    idx = np.where(~np.isnan(arr), np.arange(arr.shape[axis])[idx_shape], 0)
    np.maximum.accumulate(idx, axis=axis, out=idx)
    slc = [np.arange(k)[tuple(slice(None) if dim == i else np.newaxis for dim in range(len(arr.shape)))]
           for i, k in enumerate(arr.shape)]
    slc[axis] = idx
    return arr[tuple(slc)]


def np_shift(arr: np.ndarray, num: int, fill_value=0) -> np.ndarray:
    result = np.empty_like(arr)
    if num > 0:
        result[:num] = fill_value
        result[num:] = arr[:-num]
    elif num < 0:
        result[num:] = fill_value
        result[:num] = arr[-num:]
    else:
        result[:] = arr
    return result


@lru_cache
def opposite_side(s: str) -> str:
    if s == 'buy':
        return 'sell'
    if s == 'sell':
        return 'buy'
    raise ValueError(f'{s} is not a valid input for side')


@lru_cache
def opposite_type(t: str) -> str:
    if t == 'long':
        return 'short'
    if t == 'short':
        return 'long'
    raise ValueError('unsupported type')


def orderbook_insertion_index_search(arr, target, ascending: bool = True) -> Tuple[bool, int]:
    target = target[0]
    lo, hi = 0, len(arr)
    while lo < hi:
        x = lo + (hi - lo) // 2
        val = arr[x][0]
        if target == val:
            return True, x
        go_right = target > val if ascending else target < val
        if go_right:
            if lo == x:
                return False, lo + 1
            lo = x
        else:
            if lo == x:
                return False, lo
            hi = x


def orderbook_trim_price(p: float, ascending: bool, unit: float) -> float:
    trimmed = np.ceil(p / unit) * unit
    if not ascending:
        trimmed = trimmed - unit
    if math.log10(unit) < 0:
        trimmed = round(trimmed, abs(int(math.log10(unit))))
    if ascending:
        return p if trimmed == p + unit else trimmed
    return p if trimmed == p - unit else trimmed


def prepare_qty(qty: float, side: str) -> float:
    s = side.lower()
    if s in ('sell', 'short'):
        return -abs(qty)
    if s in ('buy', 'long'):
        return abs(qty)
    if s == 'close':
        return 0.0
    raise ValueError(f'{side} is not a valid input')


def python_version() -> tuple:
    return sys.version_info[:2]


def quote_asset(symbol: str) -> str:
    try:
        return symbol.split('-')[1]
    except IndexError:
        from jesse.exceptions import InvalidRoutes
        raise InvalidRoutes(f"The symbol format is incorrect. Correct example: 'BTC-USDT'. Yours is '{symbol}'")


def random_str(num_characters: int = 8) -> str:
    return ''.join(random.choice(string.ascii_letters) for _ in range(num_characters))


def readable_duration(seconds: int, granularity: int = 2) -> str:
    out = []
    seconds = int(seconds)
    for name, count in (('weeks', 604800), ('days', 86400), ('hours', 3600), ('minutes', 60), ('seconds', 1)):
        value = seconds // count
        if value:
            seconds -= value * count
            out.append(f"{value} {name.rstrip('s') if value == 1 else name}")
    return ', '.join(out[:granularity])


def relative_to_absolute(path: str) -> str:
    return os.path.abspath(path)


def round_or_none(x: Union[float, None], digits: int = 0) -> Optional[float]:
    return None if x is None else round(x, digits)


def round_price_for_live_mode(price, precision: int):
    return np.round(price, precision)


def round_qty_for_live_mode(roundable_qty, precision: int):
    input_type = type(roundable_qty)
    if not isinstance(roundable_qty, np.ndarray):
        roundable_qty = np.array([roundable_qty])
    rounded = round_decimals_down(roundable_qty, precision)
    quantities = [Decimal(str(q)) for q in roundable_qty]
    with localcontext() as ctx:
        ctx.prec = max([len(q.as_tuple().digits) + 1 for q in quantities if q.is_finite()] or [1])
        factor = Decimal(10) ** precision
        for i, q in enumerate(quantities):
            if q.is_finite():
                rounded[i] = float((q * factor).to_integral_value(rounding=ROUND_FLOOR) / factor)
    for i, q in enumerate(rounded):
        if q == 0.0:
            if precision >= 0:
                rounded[i] = 1 / 10 ** precision
            else:
                raise ValueError('qty is too small')
    if input_type in (float, np.float64):
        return float(rounded[0])
    return rounded


def round_decimals_down(number, decimals: int = 2):
    if not isinstance(decimals, int):
        raise TypeError("decimal places must be an integer")
    if decimals == 0:
        return np.floor(number)
    if decimals > 0:
        factor = 10 ** decimals
        return np.floor(number * factor) / factor
    factor = 10 ** (-decimals)
    return np.floor(number / factor) * factor


def is_almost_equal(a: float, b: float, tolerance: float = 1e-8) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if a == b:
        return True
    if abs(a) < tolerance and abs(b) < tolerance:
        return abs(a - b) <= tolerance
    return abs((a - b) / max(abs(a), abs(b))) <= tolerance


def same_length(bigger: np.ndarray, shorter: np.ndarray) -> np.ndarray:
    return np.concatenate((np.full((bigger.shape[0] - shorter.shape[0]), np.nan), shorter))


def secure_hash(msg: str) -> str:
    return hashlib.sha256(msg.encode()).hexdigest()


def should_execute_silently() -> bool:
    return is_optimizing() or is_unit_testing()


@lru_cache
def side_to_type(s: str) -> str:
    s = s.lower()
    if s == 'buy':
        return 'long'
    if s == 'sell':
        return 'short'
    raise ValueError


def string_after_character(s: str, character: str) -> str:
    try:
        return s.split(character, 1)[1]
    except IndexError:
        return None


def slice_candles(candles: np.ndarray, sequential: bool) -> np.ndarray:
    warmup = get_config('env.data.warmup_candles_num', 240)
    if not sequential and candles.shape[0] > warmup:
        candles = candles[-warmup:]
    return candles


def style(msg_text: str, msg_style: str) -> str:
    if msg_style is None:
        return msg_text
    import click
    if msg_style.lower() in ('bold', 'b'):
        return click.style(msg_text, bold=True)
    if msg_style.lower() in ('underline', 'u'):
        return click.style(msg_text, underline=True)
    raise ValueError('unsupported style')


def terminate_app() -> None:
    os._exit(1)


def error(msg: str, force_print: bool = False) -> None:
    print('\n')
    print('========== critical error =========='.upper())
    print(msg)
    print('====================================')


def _utc(timestamp) -> datetime:
    return datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc)


def timestamp_to_arrow(timestamp: int):
    import arrow
    return arrow.get(timestamp / 1000)


def timestamp_to_date(timestamp: int) -> str:
    return _utc(timestamp).isoformat()[:10]


def timestamp_to_time(timestamp: int) -> str:
    return _utc(timestamp).isoformat()


def timestamp_to_iso8601(timestamp: int) -> str:
    return _utc(timestamp).isoformat()


def iso8601_to_timestamp(iso8601: str) -> int:
    d = datetime.strptime(iso8601, '%Y-%m-%dT%H:%M:%S.%fZ').replace(tzinfo=timezone.utc)
    return int(d.timestamp()) * 1000


def today_to_timestamp() -> int:
    return (int(datetime.now(timezone.utc).timestamp()) // 86400) * 86_400_000


@lru_cache
def type_to_side(t: str) -> str:
    if t == 'long':
        return 'buy'
    if t == 'short':
        return 'sell'
    raise ValueError(f'unsupported type: "{t}". Only "long" and "short" are supported.')


def unique_list(arr) -> list:
    seen = set()
    return [x for x in arr if not (x in seen or seen.add(x))]


def closing_side(position_type: str) -> str:
    t = position_type.lower()
    if t == 'long':
        return 'sell'
    if t == 'short':
        return 'buy'
    raise ValueError(f'Value entered for position_type ({position_type}) is not valid')


def merge_dicts(d1: dict, d2: dict) -> dict:
    out = {}
    for k in set(d1.keys()).union(d2.keys()):
        if k in d1 and k in d2:
            out[k] = merge_dicts(d1[k], d2[k]) if isinstance(d1[k], dict) and isinstance(d2[k], dict) else d2[k]
        else:
            out[k] = d1[k] if k in d1 else d2[k]
    return out


def computer_name():
    import platform
    return platform.node()


def get_session_id():
    from jesse.store import store
    if store.app.session_id == '':
        store.app.session_id = generate_unique_id()
    return store.app.session_id


def get_pid():
    return os.getpid()


def is_jesse_project():
    ls = os.listdir('.')
    return 'strategies' in ls and 'storage' in ls


def dump(*item):
    if len(item) == 1:
        item = item[0]
    from pprint import pprint
    print('\n========= Debugging Value =========='.upper())
    pprint(item)
    print('====================================\n')


def dd(item):
    dump(item)
    terminate_app()


def debug(*item):
    text = f"==> {item[0]}" if len(item) == 1 else f"==> {', '.join(str(x) for x in item)}"
    dump(text)
    from jesse.services import logger
    logger.info(text)


def terminal_debug(*item):
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    dump(f"[{stamp}] ==> {item[0]}" if len(item) == 1 else f"[{stamp}] ==> {', '.join(str(x) for x in item)}")


def float_or_none(item):
    return None if item is None or item == '' else float(item)


def str_or_none(item, encoding='utf-8'):
    if item is None:
        return None
    if isinstance(item, str):
        return item
    if isinstance(item, np.float64):
        return str(item)
    try:
        return str(item, encoding)
    except TypeError:
        return str(item)


def cpu_cores_count():
    from multiprocessing import cpu_count
    return cpu_count()


def convert_to_env_name(name: str) -> str:
    return name.replace(' ', '_').upper()


def is_notebook():
    return False


def get_os() -> str:
    import platform
    name = {'Darwin': 'mac', 'Linux': 'linux', 'Windows': 'windows'}.get(platform.system())
    if name is None:
        raise NotImplementedError(f'Unsupported OS: "{platform.system()}"')
    return name


def is_docker() -> bool:
    return os.path.exists('/.dockerenv')


def clean_nan_values(obj):
    if isinstance(obj, dict):
        return {k: clean_nan_values(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [clean_nan_values(i) for i in obj]
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, (float, np.floating)):
        return None if math.isnan(float(obj)) else float(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    return obj


def clean_infinite_values(obj):
    if isinstance(obj, dict):
        return {k: clean_infinite_values(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [clean_infinite_values(i) for i in obj]
    if isinstance(obj, float):
        return None if math.isinf(obj) else obj
    return obj


def get_class_name(cls):
    return cls if isinstance(cls, str) else cls.__name__


def next_candle_timestamp(candle: np.ndarray, timeframe: str) -> int:
    return candle[0] + timeframe_to_one_minutes(timeframe) * 60_000


def is_price_near(order_price, price_to_compare, percentage_threshold=0.00015):
    return abs(1 - (order_price / price_to_compare)) <= percentage_threshold


def timeframe_to_one_minutes(timeframe: str) -> int:
    try:
        return TIMEFRAME_TO_ONE_MINUTES[timeframe]
    except KeyError:
        from jesse.utils import timeframe_to_one_minutes as tf1
        return tf1(timeframe)


def has_live_trade_plugin() -> bool:
    return False


def normalize_bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return v == 1
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ('1', 'true'):
            return True
        if s in ('0', 'false'):
            return False
    return bool(v)

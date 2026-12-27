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
"""The names an OctoBot evaluator asks its platform for, and what the platform does with its answer, written from the public guides.

A technical evaluator looks at a market's closed bars and gives a note from -1 (buy) to 1 (sell), or none yet. The daily trading mode turns the
note into a state with its published thresholds at a risk of a half: below -0.15 long, from 0.15 on short, in between the state before stays.

[ONE-EVALUATOR] A strategy evaluator averages the notes of the evaluators an owner picks; here each evaluator trades on its own note.
[BOTH-SIDES] Long and short states are held as positions of one size; an order fills at the open of the next bar [NEXT-OPEN].
[DIPS] An evaluator that answers with weights (price_weight, volume_weight) trades as the dip analyser's mode does: a purchase for each dip with a
share of the money left, sold at the price its weight stands for, without a stop - purchases add up in a falling market ("adds").
[CONFIRMATION] An evaluator that answers yes or no confirms another one's note; it says no direction and does not trade.
[BAR-CLOSES] A real-time evaluator, which the platform also asks within a bar, is asked at the closes alone.
[LAST-BARS] An evaluator is shown the last 500 bars."""
from __future__ import annotations

import inspect
import json
import re
import sys
import types
from pathlib import Path

import numpy as np

from .quiet import Quiet

SHOWN = 500
PENDING = "0"
LONG, SHORT = -0.15, 0.15
PRICE_WEIGHTS = {1: 1.04, 2: 1.07, 3: 1.1}
VOLUME_WEIGHTS = {1: 0.5, 2: 0.7, 3: 1.0}
CONFIG = [None]         # a folder with <Evaluator>.json, the settings the platform publishes for it


class Word(str):
    """a member of an enumeration that is its own name"""
    value = property(str)


class Words:
    def __init__(self, given=None):
        self._given = given or {}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self._given.get(name) or Word(name)

    def __getitem__(self, key):
        return self._given[key]

    def __iter__(self):
        return iter(self._given.values())

    def __call__(self, value):
        return Word(value)


class Number(int):
    value = property(int)


INDEXES = Words({k: Number(i) for i, k in enumerate(("IND_PRICE_TIME", "IND_PRICE_OPEN", "IND_PRICE_HIGH", "IND_PRICE_LOW", "IND_PRICE_CLOSE", "IND_PRICE_VOL"))})


def minutes(time_frame) -> int:
    m = re.fullmatch(r"(\d+)([mhdwM])", str(getattr(time_frame, "value", time_frame)))
    return int(m[1]) * {"m": 1, "h": 60, "d": 1440, "w": 10080, "M": 43200}[m[2]]


class Minutes(dict):
    def __missing__(self, key):
        return minutes(key)


class SymbolData:
    """the bars shown: columns time, open, high, low, close, volume"""

    def __init__(self, bars):
        self.bars, self.last = bars, 0

    def column(self, k, limit=-1):
        first = max(0, self.last - (limit if limit and limit > 0 else SHOWN))
        return self.bars[k][first:self.last]


for _name, _k in (("time", "time"), ("open", "o"), ("high", "h"), ("low", "l"), ("close", "c"), ("volume", "v")):
    setattr(SymbolData, f"get_symbol_{_name}_candles", lambda self, limit=-1, include_in_construction=False, _k=_k: self.column(_k, limit))


def candles(k):
    def get(symbol_data, time_frame=None, limit=-1, include_in_construction=False, max_candles=None):
        return symbol_data.column(k, limit)
    return get


class Inputs:
    """an evaluator's settings: the published ones, else the default it names"""

    def user_input(self, name, input_type=None, default=None, inputs=None, *args, parent_input_name=None, array_indexes=None, **more):
        if parent_input_name is None and isinstance(inputs, dict) and name in inputs:
            return inputs[name]
        return default


class Evaluator:
    UI = Inputs()

    def __init__(self, tentacles_setup_config=None, *args, **kwargs):
        self.eval_note, self.told, self.symbol_data, self.pertinence = PENDING, None, None, 1
        self.logger, self.tentacles_setup_config, self.specific_config, self.is_active = Quiet("logger"), tentacles_setup_config, settings_of(type(self)), True
        self.exchange_name, self.matrix_id, self.time_frame, self.symbol = "exchange", "matrix", None, None

    def init_user_inputs(self, inputs):
        pass

    def get_exchange_symbol_data(self, exchange=None, exchange_id=None, symbol=None):
        return self.symbol_data

    def get_symbol_candles(self, *args, **kwargs):
        return self.symbol_data

    def set_eval_note(self, note):
        """adds to the note the evaluator had, within -1 and 1; an evaluator that starts afresh at each bar sets it back itself"""
        self.eval_note = max(-1.0, min(1.0, (0.0 if self.eval_note == PENDING else self.eval_note) + note))

    async def evaluation_completed(self, cryptocurrency=None, symbol=None, time_frame=None, eval_note=None, eval_time=0, **more):
        self.told = self.eval_note if eval_note is None else eval_note

    def __getattr__(self, name):
        if name.startswith("__") or name in ("evaluate", "ohlcv_callback"):
            raise AttributeError(name)
        return Quiet(name)


class TAEvaluator(Evaluator):
    pass


class RealTimeEvaluator(Evaluator):
    pass


ASKED = (TAEvaluator, RealTimeEvaluator)


def settings_of(cls) -> dict:
    for c in cls.__mro__:
        f = Path(CONFIG[0] or "", c.__name__ + ".json")
        if CONFIG[0] and f.is_file():
            return json.loads(f.read_text(encoding="utf-8"))
    return {}


def normalize_data(data):
    return (data - np.mean(data)) / (data.max() - data.min()) if data.size > 1 else data


def mean(numbers):
    return sum(numbers) / float(len(numbers)) if len(numbers) else float("nan")


class _Module(types.ModuleType):
    """a name nobody has written here is an enumeration of its own words, a constant or a quiet function"""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        value = name if name.isupper() else Words() if name[0].isupper() and self.__name__.endswith("enums") else type(name, (Evaluator,), {}) if name.endswith("Evaluator") else type(name, (Exception,), {}) if name.endswith("Error") else Quiet(name)
        setattr(self, name, value)
        return value


def install(libs=None):
    """the platform's packages; its helpers for trends and patterns (tentacles.Evaluator.Util) are files of the platform in a folder of --libs"""
    out = {}
    for path in ("octobot_commons", "octobot_commons.constants", "octobot_commons.enums", "octobot_commons.data_util", "octobot_commons.os_util", "octobot_commons.errors", "octobot_commons.evaluators_util", "octobot_commons.channels_name", "octobot_commons.configuration",
                 "octobot_commons.configuration.user_inputs", "octobot_commons.dsl_interpreter", "octobot_evaluators", "octobot_evaluators.evaluators", "octobot_evaluators.evaluators.evaluator_factory", "octobot_evaluators.evaluator",
                 "octobot_evaluators.util", "octobot_evaluators.enums", "octobot_evaluators.constants", "octobot_evaluators.errors", "octobot_evaluators.api", "octobot_evaluators.matrix", "octobot_trading", "octobot_trading.api",
                 "octobot_trading.enums", "octobot_trading.constants", "octobot_tentacles_manager", "octobot_tentacles_manager.api", "octobot_services", "octobot_services.api", "octobot_services.errors", "tentacles", "tentacles.Evaluator",
                 "tentacles.Evaluator.Util", "tentacles.Services", "tentacles.Services.Services_bases", "tentacles.Services.Services_bases.gpt_service"):
        m = out[path] = _Module(path)
        m.__path__, m.__file__ = [], "quantrolean_shims"
        above, _, last = path.rpartition(".")
        if above:
            setattr(out[above], last, m)
    out["octobot_commons.constants"].START_PENDING_EVAL_NOTE, out["octobot_commons.constants"].INIT_EVAL_NOTE = PENDING, 0
    out["octobot_commons.constants"].CONFIG_TIME_FRAME = "time_frame"
    e = out["octobot_commons.enums"]
    e.PriceIndexes, e.TimeFramesMinutes, e.TimeFrames = INDEXES, Minutes(), Words({k: Word(v) for k, v in (("ONE_MINUTE", "1m"), ("FIVE_MINUTES", "5m"), ("FIFTEEN_MINUTES", "15m"), ("THIRTY_MINUTES", "30m"), ("ONE_HOUR", "1h"), ("FOUR_HOURS", "4h"), ("ONE_DAY", "1d"))})
    d = out["octobot_commons.data_util"]
    d.drop_nan, d.mean, d.normalize_data = lambda data: data[~np.isnan(data)], mean, normalize_data
    out["octobot_commons.os_util"].parse_boolean_environment_var = lambda name, default="False": str(default).lower() == "true"
    for path in ("octobot_evaluators.evaluators", "octobot_evaluators.evaluator"):
        out[path].TAEvaluator, out[path].RealTimeEvaluator, out[path].AbstractEvaluator = TAEvaluator, RealTimeEvaluator, Evaluator
    for path in ("octobot_evaluators.util", "octobot_commons.evaluators_util"):
        out[path].get_eval_time, out[path].check_valid_eval_note = lambda **more: 0, lambda note, *args, **kwargs: note is not None and note != PENDING and note == note
    a = out["octobot_trading.api"]
    for name, k in (("time", "time"), ("open", "o"), ("high", "h"), ("low", "l"), ("close", "c"), ("volume", "v")):
        setattr(a, f"get_symbol_{name}_candles", candles(k))
    out["octobot_tentacles_manager.api"].get_tentacle_config = lambda *args, **kwargs: next((settings_of(x) for x in args if isinstance(x, type)), {})
    sys.modules.update(out)
    util = out["tentacles.Evaluator.Util"]
    for folder in libs or ():
        for f in sorted(Path(folder, "tentacles", "Evaluator", "Util").glob("*.py")):
            code = types.ModuleType("tentacles.Evaluator.Util." + f.stem)
            code.__file__ = str(f)
            sys.modules[code.__name__] = code
            exec(compile(f.read_text(encoding="utf-8"), str(f), "exec"), code.__dict__)
            util.__dict__.update({k: v for k, v in vars(code).items() if isinstance(v, type) and v.__module__ == code.__name__})


def answer(call):
    """what a coroutine returns; one that waits for something outside, a web service for one, fails"""
    try:
        for _ in range(100):
            call.send(None)
    except StopIteration as e:
        return e.value
    call.close()
    raise ConnectionError("waits for an answer from outside")


def notes(cls, bars: dict, time_frame: str, stop=lambda: False):
    """what an evaluator says at the close of each bar: a number, a dict of weights or None"""
    ev = cls(None) if len(inspect.signature(cls).parameters) else cls()     # without an argument: older releases
    ev.symbol_data, ev.time_frame, ev.symbol = SymbolData(bars), Word(time_frame), "BTC/USDT"
    asked = ev.init_user_inputs(ev.specific_config)
    if hasattr(asked, "send"):
        answer(asked)
    more = (False,) if "inc_in_construction_data" in inspect.signature(ev.ohlcv_callback).parameters else ()
    out, n = [None] * len(bars["c"]), len(bars["c"])
    for i in range(n):
        if i % 256 == 0 and stop():
            return out, i
        ev.symbol_data.last, ev.told = i + 1, None
        candle = [float(bars[k][i]) for k in ("time", "o", "h", "l", "c", "v")]
        answer(ev.ohlcv_callback("exchange", "id", "Bitcoin", "BTC/USDT", ev.time_frame, candle, *more))
        t = ev.told
        out[i] = t if isinstance(t, dict) else None if t is None or isinstance(t, (str, bool, np.bool_)) or t != t else float(t)
    return out, n


def trade(bars: dict, said: list, last: int, money: float = 10000.0) -> dict:
    """fills (bar, pieces, price) of the notes, and the account at each bar's close and worst price"""
    o, h, lo, c = (bars[k] for k in ("o", "h", "l", "c"))
    held, cash, fills, values, worst, goals, adds, want = 0.0, money, [], [], [], [], 0, None
    weights = any(isinstance(x, dict) for x in said)

    def fill(i, q, px):
        nonlocal held, cash
        fills.append((i, q, px))
        held, cash = held + q, cash - q * px

    for i in range(last):
        if want is not None:
            if weights:
                q = cash * VOLUME_WEIGHTS.get(want["volume_weight"], 0.5) / o[i]
                if q * o[i] > money * 0.01:
                    adds += held > 0
                    fill(i, q, o[i])
                    goals.append((q, o[i] * PRICE_WEIGHTS.get(want["price_weight"], 1.04)))
            elif held * want <= 0:
                if held:
                    fill(i, -held, o[i])
                fill(i, want * money / o[i], o[i])
            want = None
        for g in [g for g in goals if h[i] >= g[1]]:
            fill(i, -g[0], max(o[i], g[1]))
            goals.remove(g)
        values.append(cash + held * c[i])
        worst.append(cash + held * (lo[i] if held > 0 else h[i]))
        x = said[i]
        if isinstance(x, dict):
            want = x
        elif x is not None and not weights and (x < LONG or x >= SHORT):
            want = 1.0 if x < LONG else -1.0
            want = want if held * want <= 0 else None
    return {"fills": fills, "values": values, "worst": worst, "held": held, "adds": adds}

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
"""[ONE-PROCESS] The sandbox allows no new process, so what a script hands to a pool of processes runs in this one, in the order it
is handed over: concurrent.futures.ProcessPoolExecutor, multiprocessing.Pool and multiprocessing.Process. joblib runs without
worker processes as well (its own switch, read when it is imported). Results and their order are those of a pool; only the
time differs. multiprocessing.Value and Array are plain objects: nobody shares them.

[ASKED-ARGS] A script started without arguments that demands some (argparse) gets those the runner knows by name: the symbol, the
first and the last date, the time frame, 10000 of cash, no costs, a price file named after both (pricefiles.py answers it),
a folder for its results, and of several commands the one that names a run. If one of them stays unknown the script ends
as it does without arguments. [ASKED-INPUT] input() answers a question for the symbol, the time frame, a date or the cash by
the words of its prompt; any other question ends the script as before (there is nobody to answer)."""
from __future__ import annotations

import argparse
import builtins
import concurrent.futures
import concurrent.futures.process
import multiprocessing
import multiprocessing.context
import multiprocessing.pool
import os
import pdb
import re
import sys
import threading

os.environ.setdefault("JOBLIB_MULTIPROCESSING", "0")


class SerialExecutor(concurrent.futures.Executor):
    def __init__(self, max_workers=None, mp_context=None, initializer=None, initargs=(), **kwargs):
        if initializer:
            initializer(*initargs)

    def submit(self, fn, /, *args, **kwargs):
        done = concurrent.futures.Future()
        try:
            done.set_result(fn(*args, **kwargs))
        except Exception as e:      # noqa: BLE001 - handed on to whoever asks for the result
            done.set_exception(e)
        return done


class _Result:
    """what apply_async and map_async give"""

    def __init__(self, future, callback=None, error_callback=None):
        self.future = future
        error = future.exception()
        if error is None and callback:
            callback(future.result())
        elif error is not None and error_callback:
            error_callback(error)

    def get(self, timeout=None):
        return self.future.result()

    def wait(self, timeout=None):
        pass

    def ready(self):
        return True

    def successful(self):
        return self.future.exception() is None


class SerialPool:
    def __init__(self, processes=None, initializer=None, initargs=(), *args, **kwargs):
        self.run = SerialExecutor(initializer=initializer, initargs=initargs or ()).submit

    def map(self, func, iterable, chunksize=None):
        return [func(x) for x in iterable]

    def starmap(self, func, iterable, chunksize=None):
        return [func(*x) for x in iterable]

    def imap(self, func, iterable, chunksize=1):
        return (func(x) for x in iterable)

    imap_unordered = imap

    def apply(self, func, args=(), kwds=None):
        return func(*args, **(kwds or {}))

    def apply_async(self, func, args=(), kwds=None, callback=None, error_callback=None):
        return _Result(self.run(func, *args, **(kwds or {})), callback, error_callback)

    def map_async(self, func, iterable, chunksize=None, callback=None, error_callback=None):
        return _Result(self.run(self.map, func, iterable), callback, error_callback)

    def starmap_async(self, func, iterable, chunksize=None, callback=None, error_callback=None):
        return _Result(self.run(self.starmap, func, iterable), callback, error_callback)

    def close(self):
        pass

    join = terminate = close

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class SerialProcess:
    pid, daemon, exitcode = None, False, None

    def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, daemon=None):
        self._target, self._args, self._kwargs, self.name = target, args, kwargs or {}, name or "Process"

    def run(self):
        if self._target:
            self._target(*self._args, **self._kwargs)

    def start(self):
        try:
            self.run()
            self.exitcode = 0
        except Exception:       # noqa: BLE001 - a process that fails ends with a code, its parent goes on
            self.exitcode = 1

    def join(self, timeout=None):
        pass

    terminate = kill = close = join

    def is_alive(self):
        return False


class PlainValue:
    """multiprocessing.Value of a simple type"""

    def __init__(self, typecode, value=0, lock=True):
        self.kind = _kind(typecode)
        self._value, self._lock = self.kind(value), threading.RLock() if isinstance(lock, bool) or lock is None else lock
        self.acquire, self.release = self._lock.acquire, self._lock.release

    value = property(lambda self: self._value, lambda self, v: setattr(self, "_value", self.kind(v)))

    def get_lock(self):
        return self._lock

    def get_obj(self):
        return self

    def __enter__(self):
        return self._lock.__enter__()

    def __exit__(self, *exc):
        return self._lock.__exit__(*exc)


class PlainArray(list):
    """multiprocessing.Array of a simple type: a length (zeros) or its first values"""

    def __init__(self, typecode, size_or_initializer, *, lock=True):
        kind = _kind(typecode)
        super().__init__([kind(0)] * size_or_initializer if isinstance(size_or_initializer, int) else [kind(v) for v in size_or_initializer])
        self._lock = threading.RLock()
        self.acquire, self.release = self._lock.acquire, self._lock.release

    get_lock, get_obj = PlainValue.get_lock, PlainValue.get_obj
    __enter__, __exit__ = PlainValue.__enter__, PlainValue.__exit__


def _kind(typecode):
    """int, float or bool of a typecode ("i", "d") or a ctypes type (c_double, c_bool)"""
    code = typecode if isinstance(typecode, str) else getattr(typecode, "_type_", None)
    if code == "?":
        return bool
    if code in ("f", "d", "g"):
        return float
    if isinstance(code, str) and code in "bBhHiIlLqQ":
        return int
    raise TypeError(f"multiprocessing value of type {typecode!r}: only numbers are kept")


def plain_values() -> None:
    multiprocessing.Value = multiprocessing.RawValue = PlainValue
    multiprocessing.Array = multiprocessing.RawArray = PlainArray
    context = multiprocessing.context.BaseContext
    context.Value = context.RawValue = lambda self, *args, **kwargs: PlainValue(*args, **kwargs)
    context.Array = context.RawArray = lambda self, *args, **kwargs: PlainArray(*args, **kwargs)


def install() -> None:
    plain_values()
    sys.breakpointhook = pdb.set_trace = lambda *args, **kwargs: None       # nobody sits at the author's breakpoints
    multiprocessing.get_context = lambda method=None, real=multiprocessing.get_context: real("spawn" if method else None)
    multiprocessing.set_start_method = lambda method=None, force=False: None        # "fork" has no context here, and there is one process
    concurrent.futures.ProcessPoolExecutor = concurrent.futures.process.ProcessPoolExecutor = SerialExecutor
    multiprocessing.Pool = multiprocessing.pool.Pool = SerialPool
    multiprocessing.Process = SerialProcess
    multiprocessing.context.BaseContext.Pool = lambda self, *args, **kwargs: SerialPool(*args, **kwargs)
    for name in ("SpawnContext", "DefaultContext", "ForkContext", "ForkServerContext"):
        if hasattr(multiprocessing.context, name):
            getattr(multiprocessing.context, name).Process = SerialProcess


LIVE_COMMAND = re.compile(r"live|trade|^run|^start|bot", re.I)
RUN_COMMAND = re.compile(r"back\s*-?_?test|^run|^test|simul|^start|optimi", re.I)
FILE_ARG = re.compile(r"(?:in_?|input_?)?(?:data|csv|file|price|path|ohlc|hist|market|quote|candle|bar|feed|dataset|filename|infile)", re.I)
OUT_ARG = re.compile(r"(?:out|save|result|report|log|journal|plot)", re.I)


QUESTIONS = (   # words of a prompt -> the name the runner knows the answer by
    (r"time ?frame|interval|zaman aral|\u5468\u671f", "timeframe"),
    (r"start|from date|begin|baslangic|\u5f00\u59cb", "start"),
    (r"end date|to date|until|bitis|\u7ed3\u675f", "end"),
    (r"capital|cash|balance|deposit|sermaye", "initial_cash"),
    (r"symbol|ticker|stock|coin|(?<![a-z])pair|asset|hisse|sembol|\uc885\ubaa9|\uc8fc\uc2dd|\u80a1\u7968|\u4ee3\u7801", "symbol"))


def fill_input(value) -> None:
    """[ASKED-INPUT]"""
    real = builtins.input

    def answer(prompt=""):
        text = str(prompt).lower()
        name = next((n for words, n in QUESTIONS if re.search(words, text)), None)
        known = value(name) if name else None
        if known is None:
            return real(prompt)
        print(f"{prompt}{known}")
        return str(known)

    builtins.input = answer


def fill_argparse(value, symbol: str, tf: str, switches=None) -> None:
    """[ASKED-ARGS] value(name) -> what the runner knows for a parameter of that name, None without one; switches: a pattern of
    the names of options without a value that are given too"""
    fill_input(value)
    real = argparse.ArgumentParser.parse_known_args

    def wanted(action):
        """the words for one required argument, None when it is not known"""
        name = action.dest or ""
        if isinstance(action, argparse._SubParsersAction):
            named = [c for c in action.choices if switches is not None and LIVE_COMMAND.search(str(c))] or [c for c in action.choices if RUN_COMMAND.search(str(c))]
            return [named[0]] if named else None
        if action.choices is not None:
            choices = list(action.choices)
            return [str(symbol if symbol in choices else choices[0])] if choices else None
        known = value(name)
        if known is not None:
            return [str(known)]
        if OUT_ARG.match(name):
            return ["out"]
        if FILE_ARG.match(name) and "dir" not in name and "folder" not in name:
            return [f"{symbol}_{tf}.csv"]
        return None

    def parse_known_args(self, args=None, namespace=None):
        given = list(sys.argv[1:] if args is None else args)
        if not given:
            words, rest = [], []
            for action in self._actions:
                positional = not action.option_strings
                if switches is not None and isinstance(action, argparse._StoreTrueAction) and switches.search(action.dest or ""):
                    words.append(action.option_strings[-1])
                    continue
                if not action.required or (positional and action.nargs in ("?", "*")):
                    continue
                w = wanted(action)
                if w is None:
                    return real(self, args, namespace)
                if positional:
                    rest += w
                else:
                    words += [action.option_strings[-1]] + w
            if words or rest:
                return real(self, words + rest, namespace)
        return real(self, args, namespace)

    argparse.ArgumentParser.parse_known_args = parse_known_args

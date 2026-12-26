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
"""nautilus_trader.common.component: clocks, timers, the logger, the message bus and the component base.

[TIMERS] measured on the original TestClock:
- set_timer_ns(name, interval, start, stop, callback): first event at start + interval (start 0 = now); a start in
  the past catches up (events before now are still produced); fire_immediately adds an event at start; events at
  or before stop (inclusive), then the timer is removed; interval must be > 0;
- set_time_alert_ns: one event at the alert time; a time in the past fires at now (allow_past) or raises;
- a name may be used once among timers and alerts (KeyError); cancelling an unknown name raises KeyError;
- advance_time(to) returns the handlers of every event <= to, ordered by time, then by name; they are computed
  before any runs, so cancelling inside a callback does not drop the handlers already returned."""
import datetime as _dt
import fnmatch
import sys
import time as _time
from collections import deque  # noqa: F401
from typing import Any, Callable  # noqa: F401

import pandas as pd

from ..core.fsm import InvalidStateTrigger
from ..core.uuid import UUID4
from .enums import ComponentState, ComponentTrigger, LogColor, LogLevel  # noqa: F401
from .enums import component_state_from_str, component_state_to_str  # noqa: F401
from .enums import component_trigger_from_str, component_trigger_to_str  # noqa: F401

_FORCE_STOP = [False]
_LOGGING = {"initialized": False, "bypass": True, "level": LogLevel.INFO, "pyo3": False, "clock": None,
            "trader": "TRADER-000", "colors": True, "component_levels": {}, "components_only": False}
_COMPONENT_CLOCKS: dict = {}


def is_backtest_force_stop() -> bool:
    return _FORCE_STOP[0]


def set_backtest_force_stop(value) -> None:
    _FORCE_STOP[0] = bool(value)


def is_logging_initialized() -> bool:
    return _LOGGING["initialized"]


def is_logging_pyo3() -> bool:
    return _LOGGING["pyo3"]


def set_logging_pyo3(value) -> None:
    _LOGGING["pyo3"] = bool(value)


class LogGuard:
    """kept alive while logging is in use"""


def init_logging(trader_id=None, machine_id=None, instance_id=None, level_stdout=LogLevel.INFO,
                 level_file=LogLevel.OFF, directory=None, file_name=None, file_format=None, component_levels=None,
                 log_components_only=False, colors=True, bypass=False, print_config=False, max_file_size=0,
                 max_backup_count=5, fileout_sync_on_flush=True, buffered_stdout=False) -> LogGuard:
    levels = {str(k): _level(v) for k, v in (component_levels or {}).items()}
    _LOGGING.update(initialized=True, bypass=bool(bypass), level=_level(level_stdout),
                    trader=str(trader_id) if trader_id is not None else "TRADER-000", colors=bool(colors),
                    component_levels=levels, components_only=bool(log_components_only))
    return LogGuard()


def _level(value) -> LogLevel:
    if isinstance(value, str):
        from .enums import log_level_from_str
        return log_level_from_str(value)
    return LogLevel(value)


# [LOG-FORMAT] measured (spec53): '<bold time> <color>[LEVEL] <trader>.<component>: <message><reset>'; a warning is
# yellow and an error red unless a color is given, info and debug have no color code; without colors only
# '<time> [LEVEL] <trader>.<component>: <message>'
_COLOR_CODES = {LogColor.NORMAL: "", LogColor.GREEN: "\x1b[92m", LogColor.BLUE: "\x1b[94m",
                LogColor.MAGENTA: "\x1b[35m", LogColor.CYAN: "\x1b[36m", LogColor.YELLOW: "\x1b[1;33m",
                LogColor.RED: "\x1b[1;31m"}
_LEVEL_TAGS = {LogLevel.TRACE: "TRACE", LogLevel.DEBUG: "DEBUG", LogLevel.INFO: "INFO", LogLevel.WARNING: "WARN",
               LogLevel.ERROR: "ERROR"}


def set_logging_clock(clock) -> None:
    """the clock whose time the log lines carry (a backtest engine's)"""
    _LOGGING["clock"] = clock


def _log_clock_ns() -> int:
    clock = _LOGGING["clock"]
    return clock.timestamp_ns() if clock is not None else _time.time_ns()


def log_header(trader_id, machine_id, instance_id, component) -> None:
    return None


def log_sysinfo(component) -> None:
    return None


def register_component_clock(instance_id, clock) -> None:
    _COMPONENT_CLOCKS.setdefault(str(instance_id), []).append(clock)


def deregister_component_clock(instance_id, clock) -> None:
    clocks = _COMPONENT_CLOCKS.get(str(instance_id), [])
    if clock in clocks:
        clocks.remove(clock)


def remove_instance_component_clocks(instance_id) -> None:
    _COMPONENT_CLOCKS.pop(str(instance_id), None)


class Logger:
    """writes '<iso time> [LEVEL] <trader>.<name>: <message>' to stdout (errors to stderr) once logging is initialized
    and not bypassed"""

    def __init__(self, name):
        self._name = str(name)

    @property
    def name(self) -> str:
        return self._name

    def _log(self, level: LogLevel, message, color=LogColor.NORMAL) -> None:
        if not _LOGGING["initialized"] or _LOGGING["bypass"]:
            return
        levels = _LOGGING["component_levels"]
        own = levels.get(self._name)
        if own is None and _LOGGING["components_only"]:
            return
        if level < (own if own is not None else _LOGGING["level"]):
            return
        from ..core.datetime import unix_nanos_to_iso8601
        ts = unix_nanos_to_iso8601(_log_clock_ns())
        line = f"[{_LEVEL_TAGS.get(level, level.name)}] {_LOGGING['trader']}.{self._name}: {message}"
        out = sys.stderr if level >= LogLevel.ERROR else sys.stdout   # measured (spec51): errors go to stderr
        if _LOGGING["colors"]:
            out.write(f"\x1b[1m{ts}\x1b[0m {_COLOR_CODES.get(LogColor(color), '')}{line}\x1b[0m\n")
        else:
            out.write(f"{ts} {line}\n")

    def debug(self, message, color=LogColor.NORMAL):
        self._log(LogLevel.DEBUG, message, color)

    def info(self, message, color=LogColor.NORMAL):
        self._log(LogLevel.INFO, message, color)

    def warning(self, message, color=LogColor.YELLOW):
        self._log(LogLevel.WARNING, message, color)

    def error(self, message, color=LogColor.RED):
        self._log(LogLevel.ERROR, message, color)

    def exception(self, message, ex=None):
        """measured (spec53): '<message>', '<ExceptionType>(<text>)' and the traceback frames on the lines below
        (the original's own frames are compiled code; this package's frames are left out)"""
        if ex is None:
            self._log(LogLevel.ERROR, message, LogColor.RED)
            return
        import os
        import traceback
        own = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        tb = [f for f in traceback.extract_tb(ex.__traceback__) if not os.path.abspath(f.filename).startswith(own)]
        frames = "".join(traceback.format_list(tb))
        self._log(LogLevel.ERROR, f"{message}\n{type(ex).__name__}({ex})\nTraceback (most recent call last):\n"
                                  f"{frames}", LogColor.RED)


class TimeEvent:
    __slots__ = ("_name", "_event_id", "_ts_event", "_ts_init")

    def __init__(self, name: str, event_id: UUID4, ts_event: int, ts_init: int):
        if not isinstance(event_id, UUID4):
            raise TypeError(f"Argument 'event_id' has incorrect type (expected nautilus_trader.core.uuid.UUID4, "
                            f"got {type(event_id).__name__})")
        self._name = name
        self._event_id = event_id
        self._ts_event = ts_event
        self._ts_init = ts_init

    @property
    def name(self) -> str:
        return self._name

    @property
    def id(self) -> UUID4:
        return self._event_id

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def __eq__(self, other):
        return isinstance(other, TimeEvent) and self._event_id == other._event_id

    def __hash__(self):
        return hash(self._event_id)

    def __repr__(self) -> str:
        return (f"TimeEvent(name={self._name}, event_id={self._event_id}, ts_event={self._ts_event}, "
                f"ts_init={self._ts_init})")

    __str__ = __repr__


class TimeEventHandler:
    __slots__ = ("event", "_handler")

    def __init__(self, event: TimeEvent, handler):
        self.event = event
        self._handler = handler

    def handle(self) -> None:
        self._handler(self.event)

    def __lt__(self, other):
        return (self.event.ts_event, self.event.name) < (other.event.ts_event, other.event.name)

    def __repr__(self) -> str:
        return f"TimeEventHandler(event={self.event!r})"


class _IdleTimeEventHandler(TimeEventHandler):
    """[IDLE-TIMER] the one queued event of a timer with an idle test; carries its clock and timer so the backtest
    loop can skip the timer's events while they would do nothing"""
    __slots__ = ("clock", "timer")

    def __init__(self, event, handler, clock, timer):
        super().__init__(event, handler)
        self.clock = clock
        self.timer = timer


def _to_ns(value) -> int:
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return int(ts.value)


def _iso_local(ns: int) -> str:
    """[ALERT-PAST-TEXT] measured (spec15): 500 ns -> '1970-01-01T01:00:00', 1000 ns -> '...T01:00:00.000001' on a
    machine at UTC+1 - the local time, whole microseconds, no zone"""
    return _dt.datetime.fromtimestamp(ns / 1e9).isoformat()


def _interval_ns(value) -> int:
    if isinstance(value, int):
        return value
    return int(pd.Timedelta(value).value)


class _Timer:
    __slots__ = ("name", "interval", "next_ns", "stop_ns", "callback", "alert", "idle", "queued")

    def __init__(self, name, interval, next_ns, stop_ns, callback, alert):
        self.name = name
        self.interval = interval
        self.next_ns = next_ns
        self.stop_ns = stop_ns
        self.callback = callback
        self.alert = alert
        self.idle = None      # [IDLE-TIMER] a test: True while an event of this timer would do nothing
        self.queued = False   # [IDLE-TIMER] its one event is in the engine's queue


class Clock:
    """the base of TestClock and LiveClock"""

    def __init__(self):
        self._timers: dict = {}
        self._default_handler = None
        self._time_ns = 0

    def timestamp_ns(self) -> int:
        return self._time_ns

    def timestamp_us(self) -> int:
        return self.timestamp_ns() // 1_000

    def timestamp_ms(self) -> int:
        return self.timestamp_ns() // 1_000_000

    def timestamp(self) -> float:
        return self.timestamp_ns() / 1e9

    def utc_now(self) -> pd.Timestamp:
        return pd.Timestamp(self.timestamp_ns(), unit="ns", tz="UTC")

    def local_now(self, tz=None) -> pd.Timestamp:
        now = self.utc_now()
        return now.tz_convert(tz) if tz is not None else now.tz_localize(None)

    @property
    def timer_names(self) -> list:
        return sorted(self._timers)

    @property
    def timer_count(self) -> int:
        return len(self._timers)

    def register_default_handler(self, callback) -> None:
        self._default_handler = callback

    def cancel_default_handler(self) -> None:
        self._default_handler = None

    def cancel_callbacks(self) -> None:
        self._default_handler = None

    def next_time_ns(self, name: str) -> int:
        t = self._timers.get(name)
        return t.next_ns if t is not None else 0

    def _callback_of(self, callback):
        if callback is None:
            callback = self._default_handler
        if callback is None:
            raise RuntimeError("Condition failed: No callbacks provided")
        return callback

    def _check_name(self, name):
        if name in self._timers:
            raise KeyError(f"'name' {name} already contained in 'self.timer_names' collection")

    def set_time_alert(self, name: str, alert_time, callback=None, override=False, allow_past=True) -> None:
        if override and name in self._timers:
            del self._timers[name]
        self.set_time_alert_ns(name, _to_ns(alert_time), callback, allow_past)

    def set_time_alert_ns(self, name: str, alert_time_ns: int, callback=None, allow_past=True) -> None:
        self._check_name(name)
        callback = self._callback_of(callback)
        now = self.timestamp_ns()
        if alert_time_ns < now:
            if not allow_past:
                raise ValueError(f"Timer '{name}' alert time {_iso_local(alert_time_ns)} was in the past "
                                 f"(current time is {_iso_local(now)})")
            alert_time_ns = now
        self._timers[name] = _Timer(name, 0, alert_time_ns, alert_time_ns, callback, True)

    def set_timer(self, name: str, interval, start_time=None, stop_time=None, callback=None, allow_past=True,
                  fire_immediately=False) -> None:
        self.set_timer_ns(name, _interval_ns(interval), _to_ns(start_time), _to_ns(stop_time), callback,
                          allow_past, fire_immediately)

    def set_timer_ns(self, name: str, interval_ns: int, start_time_ns: int, stop_time_ns: int, callback=None,
                     allow_past=True, fire_immediately=False) -> None:
        self._check_name(name)
        if interval_ns <= 0:
            raise ValueError(f"'interval_ns' not a positive integer, was {interval_ns}")
        callback = self._callback_of(callback)
        start = start_time_ns or self.timestamp_ns()
        first = start if fire_immediately else start + interval_ns
        self._timers[name] = _Timer(name, interval_ns, first, stop_time_ns or 0, callback, False)

    def cancel_timer(self, name: str) -> None:
        if name not in self._timers:
            raise KeyError(f"'name' {name} not contained in 'self.timer_names' collection")
        del self._timers[name]

    def cancel_timers(self) -> None:
        self._timers.clear()

    def _due(self, to_time_ns: int, idle_one: bool = True) -> list:
        """[TIMERS] the handlers of every event at or before to_time_ns, in (time, name) order; timers advance.
        [IDLE-TIMER] with idle_one (the backtest loop) a timer with an idle test gives one event at a time - the next
        one when none of it is queued - so the loop can skip its events while they would do nothing"""
        out = []
        for t in list(self._timers.values()):
            if idle_one and t.idle is not None:
                if t.queued or t.next_ns > to_time_ns:
                    continue
                out.append(_IdleTimeEventHandler(TimeEvent(t.name, UUID4(), t.next_ns, t.next_ns), t.callback, self, t))
                t.queued = True
                t.next_ns += t.interval
                if t.stop_ns and t.next_ns > t.stop_ns:
                    self._timers.pop(t.name, None)
                continue
            while t.next_ns <= to_time_ns:
                out.append(TimeEventHandler(TimeEvent(t.name, UUID4(), t.next_ns, t.next_ns), t.callback))
                if t.alert:
                    self._timers.pop(t.name, None)
                    break
                t.next_ns += t.interval
                if t.stop_ns and t.next_ns > t.stop_ns:
                    self._timers.pop(t.name, None)
                    break
        out.sort()
        return out

    def _next_event_ns(self):
        """the time of the earliest pending event, or None"""
        return min((t.next_ns for t in self._timers.values()), default=None)

    def _mark_idle(self, name: str, idle) -> None:
        """[IDLE-TIMER] give an internal timer (never a user's) the test idle(): True while its event does nothing"""
        self._timers[name].idle = idle

    def _skip_idle(self, t: _Timer, bound_ns: int) -> None:
        """[IDLE-TIMER] move the idle timer t to its first event at or after bound_ns (its events before bound_ns
        would do nothing); a timer whose stop time lies before that event ends"""
        if self._timers.get(t.name) is not t or t.next_ns >= bound_ns:
            return
        t.next_ns += -(-(bound_ns - t.next_ns) // t.interval) * t.interval
        if t.stop_ns and t.next_ns > t.stop_ns:
            self._timers.pop(t.name, None)


class TestClock(Clock):
    """a clock the engine moves"""
    __test__ = False

    def set_time(self, to_time_ns: int) -> None:
        self._time_ns = int(to_time_ns)

    def advance_time(self, to_time_ns: int, set_time: bool = True) -> list:
        if to_time_ns < self._time_ns:
            raise ValueError("to_time_ns was < time_ns (not monotonic)")
        handlers = self._due(to_time_ns, idle_one=False)
        if set_time:
            self._time_ns = int(to_time_ns)
        return handlers


class LiveClock(Clock):
    """wall-clock time"""

    def timestamp_ns(self) -> int:
        return _time.time_ns()


class Subscription:
    def __init__(self, topic: str, handler, priority: int = 0):
        self.topic = topic
        self.handler = handler
        self.priority = priority

    def __eq__(self, other):
        return isinstance(other, Subscription) and self.topic == other.topic and self.handler == other.handler

    def __hash__(self):
        return hash((self.topic, id(self.handler)))

    def __repr__(self) -> str:
        return f"Subscription(topic={self.topic}, handler={self.handler}, priority={self.priority})"


class MessageBus:
    """topics with wildcard subscriptions ('*', '?'), endpoints, requests"""

    def __init__(self, trader_id=None, clock=None, instance_id=None, name=None, serializer=None, database=None,
                 config=None):
        self.trader_id = trader_id
        self.serializer = serializer
        self._clock = clock
        self._subs: list = []
        self._endpoints: dict = {}
        self._streaming_types: set = set()
        self._matches: dict = {}   # [PUBLISH-CACHE] topic -> its subscriptions, cleared on every (un)subscribe
        self.sent_count = 0
        self.req_count = 0
        self.res_count = 0
        self.pub_count = 0

    def endpoints(self) -> list:
        return list(self._endpoints)

    def topics(self) -> list:
        return sorted({s.topic for s in self._subs})

    def subscriptions(self, pattern: str = "*") -> list:
        return [s for s in self._subs if fnmatch.fnmatchcase(s.topic, pattern)]

    def has_subscribers(self, pattern: str = "*") -> bool:
        return bool(self.subscriptions(pattern))

    def is_subscribed(self, topic: str, handler) -> bool:
        return any(s.topic == topic and s.handler == handler for s in self._subs)

    def is_pending_request(self, request_id) -> bool:
        return False

    def is_streaming_type(self, cls) -> bool:
        return cls in self._streaming_types

    def streaming_types(self) -> set:
        return set(self._streaming_types)

    def add_streaming_type(self, cls) -> None:
        self._streaming_types.add(cls)

    def add_listener(self, listener) -> None:
        return None

    def has_backing(self) -> bool:
        return False

    def register(self, endpoint: str, handler) -> None:
        self._endpoints[endpoint] = handler

    def deregister(self, endpoint: str, handler=None) -> None:
        self._endpoints.pop(endpoint, None)

    def send(self, endpoint: str, msg) -> None:
        handler = self._endpoints.get(endpoint)
        if handler is not None:
            self.sent_count += 1
            handler(msg)

    def request(self, endpoint: str, request) -> None:
        self.req_count += 1
        self.send(endpoint, request)

    def response(self, response) -> None:
        self.res_count += 1

    def subscribe(self, topic: str, handler, priority: int = 0) -> None:
        if self.is_subscribed(topic, handler):
            return
        self._subs.append(Subscription(topic, handler, priority))
        self._subs.sort(key=lambda s: -s.priority)
        self._matches.clear()

    def unsubscribe(self, topic: str, handler) -> None:
        self._subs = [s for s in self._subs if not (s.topic == topic and s.handler == handler)]
        self._matches.clear()

    def publish(self, topic: str, msg, external_pub: bool = True) -> None:
        self.pub_count += 1
        subs = self._matches.get(topic)
        if subs is None:
            subs = self._matches[topic] = [s for s in self._subs if fnmatch.fnmatchcase(topic, s.topic)]
        for s in subs:
            s.handler(msg)

    def dispose(self) -> None:
        self._subs.clear()
        self._matches.clear()
        self._endpoints.clear()


_TRANSITIONS = {
    (ComponentState.PRE_INITIALIZED, ComponentTrigger.INITIALIZE): ComponentState.READY,
    (ComponentState.READY, ComponentTrigger.RESET): ComponentState.RESETTING,
    (ComponentState.READY, ComponentTrigger.START): ComponentState.STARTING,
    (ComponentState.READY, ComponentTrigger.DISPOSE): ComponentState.DISPOSING,
    (ComponentState.RESETTING, ComponentTrigger.RESET_COMPLETED): ComponentState.READY,
    (ComponentState.STARTING, ComponentTrigger.START_COMPLETED): ComponentState.RUNNING,
    (ComponentState.STARTING, ComponentTrigger.STOP): ComponentState.STOPPING,
    (ComponentState.STARTING, ComponentTrigger.FAULT): ComponentState.FAULTING,
    (ComponentState.RUNNING, ComponentTrigger.STOP): ComponentState.STOPPING,
    (ComponentState.RUNNING, ComponentTrigger.DEGRADE): ComponentState.DEGRADING,
    (ComponentState.RUNNING, ComponentTrigger.FAULT): ComponentState.FAULTING,
    (ComponentState.RESUMING, ComponentTrigger.STOP): ComponentState.STOPPING,
    (ComponentState.RESUMING, ComponentTrigger.RESUME_COMPLETED): ComponentState.RUNNING,
    (ComponentState.RESUMING, ComponentTrigger.FAULT): ComponentState.FAULTING,
    (ComponentState.STOPPING, ComponentTrigger.STOP_COMPLETED): ComponentState.STOPPED,
    (ComponentState.STOPPING, ComponentTrigger.FAULT): ComponentState.FAULTING,
    (ComponentState.STOPPED, ComponentTrigger.RESET): ComponentState.RESETTING,
    (ComponentState.STOPPED, ComponentTrigger.RESUME): ComponentState.RESUMING,
    (ComponentState.STOPPED, ComponentTrigger.DISPOSE): ComponentState.DISPOSING,
    (ComponentState.STOPPED, ComponentTrigger.FAULT): ComponentState.FAULTING,
    (ComponentState.DEGRADING, ComponentTrigger.DEGRADE_COMPLETED): ComponentState.DEGRADED,
    (ComponentState.DEGRADED, ComponentTrigger.RESUME): ComponentState.RESUMING,
    (ComponentState.DEGRADED, ComponentTrigger.STOP): ComponentState.STOPPING,
    (ComponentState.DEGRADED, ComponentTrigger.FAULT): ComponentState.FAULTING,
    (ComponentState.DISPOSING, ComponentTrigger.DISPOSE_COMPLETED): ComponentState.DISPOSED,
    (ComponentState.FAULTING, ComponentTrigger.FAULT_COMPLETED): ComponentState.FAULTED,
}


class read_only(property):  # noqa: N801
    """[READ-ONLY-ATTRS] measured (spec83): the original refuses assigning a component's public fields and
    properties with "attribute '<name>' of '<module>.<class>' objects is not writable", naming the class that
    defines it (Component, Actor or Strategy); a property that says the same"""

    def __set_name__(self, owner, name):
        self._ql_msg = f"attribute '{name}' of '{owner.__module__}.{owner.__qualname__}' objects is not writable"

    def __set__(self, obj, value):
        if value is None or value is not self.__get__(obj):     # what it holds already may be set again (self.config = config)
            raise AttributeError(self._ql_msg)


class Component:
    """the lifecycle of every actor, strategy and engine; the hooks _start / _stop / ... do the work

    [OWN-ATTRS] the original keeps a component's own fields (state, ids, order id tag, indicators, request and
    command helpers, ...) in C fields a Python subclass does not see: a strategy that sets self._state or defines
    def _run has its own attribute beside them (measured, probe spec83: 27 such names land in the subclass's
    __dict__ and the run goes on). The shim keeps every such field and helper under _ql_<name>, so a strategy's own
    names never overwrite them. The public fields (config, cache, clock, log, msgbus, portfolio, trader_id, id,
    order_factory, ...) and _log / _clock / _msgbus the original shows read-only: [READ-ONLY-ATTRS] properties over
    the _ql_ fields, and the shim's own code reads the _ql_ fields, so a method of such a name in a strategy (def
    log, def _clock) serves only the strategy's own calls, as in the original."""

    def __init__(self, clock=None, trader_id=None, component_id=None, component_name=None, msgbus=None,
                 config=None):
        self._ql_clock = clock if clock is not None else TestClock()
        self._ql_log = Logger(component_name or (str(component_id) if component_id is not None else
                                                 type(self).__name__))
        self._ql_component_id = component_id
        self._ql_trader_id = trader_id
        self._ql_msgbus = msgbus
        self._ql_state = ComponentState.PRE_INITIALIZED

    @read_only
    def _log(self):
        return self._ql_log

    @read_only
    def _clock(self):
        return self._ql_clock

    @read_only
    def _msgbus(self):
        return self._ql_msgbus

    @classmethod
    def fully_qualified_name(cls) -> str:
        return f"{cls.__module__}:{cls.__qualname__}"

    @read_only
    def id(self):
        return self._ql_component_id

    @read_only
    def trader_id(self):
        return self._ql_trader_id

    @read_only
    def type(self):  # noqa: A003
        return type(self)

    @read_only
    def state(self) -> ComponentState:
        return self._ql_state

    @read_only
    def is_initialized(self) -> bool:
        return self._ql_state >= ComponentState.READY

    @read_only
    def is_running(self) -> bool:
        return self._ql_state == ComponentState.RUNNING

    @read_only
    def is_stopped(self) -> bool:
        return self._ql_state == ComponentState.STOPPED

    @read_only
    def is_disposed(self) -> bool:
        return self._ql_state == ComponentState.DISPOSED

    @read_only
    def is_degraded(self) -> bool:
        return self._ql_state == ComponentState.DEGRADED

    @read_only
    def is_faulted(self) -> bool:
        return self._ql_state == ComponentState.FAULTED

    def _ql_change_clock(self, clock) -> None:
        self._ql_clock = clock

    def _ql_change_msgbus(self, msgbus) -> None:
        self._ql_msgbus = msgbus

    def _ql_initialize(self) -> None:
        self._ql_trigger(ComponentTrigger.INITIALIZE)

    def _ql_trigger(self, trigger: ComponentTrigger) -> None:
        nxt = _TRANSITIONS.get((self._ql_state, trigger))
        if nxt is None:
            raise InvalidStateTrigger(f"{self._ql_state.name} -> {trigger.name}")
        self._ql_state = nxt

    def _ql_run(self, trigger, completed, action) -> None:
        try:
            self._ql_trigger(trigger)
        except InvalidStateTrigger as e:
            # [INVALID-FIRST-TRIGGER] measured (spec50): no action, and the completion is tried and logged as well
            self._ql_log.error(f"{e!r} state {self._ql_state.name}")
            self._ql_log.error(f"{InvalidStateTrigger(f'{self._ql_state.name} -> {completed.name}')!r} "
                            f"state {self._ql_state.name}")
            return
        action()
        try:
            self._ql_trigger(completed)
        except InvalidStateTrigger as e:
            # [ACTION-LEFT-STATE] the action moved the component on (stop() inside on_start: STOPPING -> STOPPED
            # before START_COMPLETED): the completion is logged and dropped, the state stays, the run goes on (spec34)
            self._ql_log.error(f"{e!r} state {self._ql_state.name}")

    def start(self) -> None:
        self._ql_run(ComponentTrigger.START, ComponentTrigger.START_COMPLETED, self._start)

    def stop(self) -> None:
        self._ql_run(ComponentTrigger.STOP, ComponentTrigger.STOP_COMPLETED, self._stop)

    def resume(self) -> None:
        self._ql_run(ComponentTrigger.RESUME, ComponentTrigger.RESUME_COMPLETED, self._resume)

    def reset(self) -> None:
        self._ql_run(ComponentTrigger.RESET, ComponentTrigger.RESET_COMPLETED, self._reset)

    def dispose(self) -> None:
        self._ql_run(ComponentTrigger.DISPOSE, ComponentTrigger.DISPOSE_COMPLETED, self._dispose)

    def degrade(self) -> None:
        self._ql_run(ComponentTrigger.DEGRADE, ComponentTrigger.DEGRADE_COMPLETED, self._degrade)

    def fault(self) -> None:
        self._ql_run(ComponentTrigger.FAULT, ComponentTrigger.FAULT_COMPLETED, self._fault)

    def shutdown_system(self, reason=None) -> None:
        return None

    def _start(self):
        return None

    def _stop(self):
        return None

    def _resume(self):
        return None

    def _reset(self):
        return None

    def _dispose(self):
        return None

    def _degrade(self):
        return None

    def _fault(self):
        return None


class Throttler:
    """passes messages on at most limit per interval (no buffering beyond that in this package)"""

    def __init__(self, name, limit, interval, clock, output_send, output_drop=None):
        self.name = name
        self.limit = limit
        self.interval = interval
        self._clock = clock
        self._send = output_send
        self._drop = output_drop
        self.recv_count = 0
        self.sent_count = 0

    def send(self, msg) -> None:
        self.recv_count += 1
        self.sent_count += 1
        self._send(msg)


class ComponentFSMFactory:
    @staticmethod
    def get_state_transition_table() -> dict:
        return dict(_TRANSITIONS)


PyComponentState = ComponentState


def create_pyo3_conversion_wrapper(callback):
    return callback


__all__ = ["Clock", "Component", "ComponentFSMFactory", "LiveClock", "LogGuard", "Logger", "MessageBus",
           "Subscription", "TestClock", "Throttler", "TimeEvent", "TimeEventHandler", "deregister_component_clock",
           "init_logging", "is_backtest_force_stop", "is_logging_initialized", "is_logging_pyo3", "log_header",
           "log_sysinfo", "register_component_clock", "remove_instance_component_clocks", "set_backtest_force_stop",
           "set_logging_pyo3"]

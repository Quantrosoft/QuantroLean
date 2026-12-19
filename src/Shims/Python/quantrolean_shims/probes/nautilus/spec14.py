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
"""black-box probe, part 14: UUID4, core.message, PyCondition, common.component functions (argv[1] = site)"""
import inspect
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
import nautilus_trader.core.message as M  # noqa: E402
from nautilus_trader.core.correctness import PyCondition  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
import nautilus_trader.common.component as C  # noqa: E402


def attempt(label, fn):
    try:
        r = fn()
        print(label, "->", repr(r)[:400])
    except Exception as e:  # noqa: BLE001
        print(label, "-> !", type(e).__name__, str(e)[:300])


def pub(x):
    return [n for n in dir(x) if not n.startswith("_")]


u = UUID4.from_str("2d89666b-1a1e-4a75-b193-4eb3b454c757")
attempt("dir UUID4", lambda: pub(u))
attempt("UUID4 value", lambda: u.value)
attempt("UUID4 eq", lambda: u == UUID4.from_str("2d89666b-1a1e-4a75-b193-4eb3b454c757"))
attempt("UUID4 eq str", lambda: u == "2d89666b-1a1e-4a75-b193-4eb3b454c757")
attempt("UUID4 hash", lambda: isinstance(hash(u), int))
attempt("UUID4 bad", lambda: UUID4.from_str("abc"))
attempt("UUID4 lt", lambda: u < UUID4.from_str("3d89666b-1a1e-4a75-b193-4eb3b454c757"))
attempt("dir M", lambda: pub(M))
for n in pub(M):
    v = getattr(M, n)
    if inspect.isclass(v):
        attempt("M." + n + " dir", lambda v=v: pub(v))
        attempt("M." + n + " sig", lambda v=v: str(inspect.signature(v)))
attempt("Event()", lambda: M.Event())
attempt("Event().id", lambda: M.Event().id)
attempt("Command(UUID4(), 5)", lambda: M.Command(UUID4(), 5))
attempt("Command kw", lambda: M.Command(command_id=UUID4(), ts_init=5))
attempt("dir PyCondition", lambda: pub(PyCondition))
for n in pub(PyCondition):
    attempt("PyCondition." + n, lambda n=n: str(inspect.signature(getattr(PyCondition, n))))
attempt("pc.positive_int 0", lambda: PyCondition.positive_int(0, "x"))
attempt("pc.positive 0", lambda: PyCondition.positive(0, "x"))
attempt("pc.not_none None", lambda: PyCondition.not_none(None, "x"))
attempt("pc.type str", lambda: PyCondition.type("a", int, "x"))
attempt("pc.in_range", lambda: PyCondition.in_range(5, 0, 1, "x"))
attempt("pc.in_range_int", lambda: PyCondition.in_range_int(5, 0, 1, "x"))
attempt("pc.is_true", lambda: PyCondition.is_true(False, "msg here"))
attempt("pc.valid_string", lambda: PyCondition.valid_string("", "x"))
attempt("pc.not_negative", lambda: PyCondition.not_negative(-1, "x"))
attempt("pc.not_empty", lambda: PyCondition.not_empty([], "x"))
attempt("pc.equal", lambda: PyCondition.equal(1, 2, "a", "b"))
attempt("pc.callable", lambda: PyCondition.callable(5, "x"))
attempt("dir C", lambda: pub(C))
for n in ["is_backtest_force_stop", "set_backtest_force_stop", "is_logging_initialized", "init_logging",
          "log_header", "register_component_clock", "deregister_component_clock", "remove_instance_component_clocks",
          "set_logging_pyo3", "log_sysinfo", "is_logging_pyo3"]:
    if hasattr(C, n):
        attempt("C." + n + " sig", lambda n=n: str(inspect.signature(getattr(C, n))))
attempt("is_backtest_force_stop()", lambda: C.is_backtest_force_stop())
attempt("is_logging_initialized()", lambda: C.is_logging_initialized())
for n in ["MessageBus", "Component", "Clock", "LiveClock", "TimeEventHandler", "LogGuard", "Logger"]:
    v = getattr(C, n, None)
    if v is not None:
        attempt(n + " dir", lambda v=v: pub(v))
        attempt(n + " sig", lambda v=v: str(inspect.signature(v)))
lc = C.LiveClock()
attempt("LiveClock now type", lambda: type(lc.utc_now()).__name__)
attempt("Logger kinds", lambda: str(inspect.signature(C.Logger.info)))
log = C.Logger("x")
attempt("Logger.info", lambda: log.info("hello"))
attempt("Logger.info color", lambda: log.info("hello", color=C.LogColor.GREEN) if hasattr(C, "LogColor") else None)

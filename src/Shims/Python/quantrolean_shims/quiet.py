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
"""[QUIET-MODULES] Stand-ins for packages that show, log, repeat or announce something and decide nothing about a trade: a strategy file
that imports one this environment does not have still runs. Every name taken from such a module answers every use of it with
itself: calls, attributes, items, with-blocks, operators; used as a decorator it hands the function back unchanged
(@retry, @retry(stop=stop_after_attempt(3)), @st.cache_data(ttl=60)); a name that ends in Error or Exception is an exception
class. It has no numeric value and no order, so a script that computes with one stops instead of trading on it.

[PAGE-SCRIPTS] streamlit is a page whose visitor touches nothing but the buttons that start something: a slider, a number, a text, a
box or a list gives the value the script sets it to, as the page does before anyone touches it; a button is pressed when its
label names a run (run, start, backtest, analyse, ...) and nothing to be cleared, any other is not; st.stop() and st.rerun() end the script."""
from __future__ import annotations

import datetime
import re
import types

from . import machine

MODULES = frozenset({
    "IPython", "alphalens", "altair", "bokeh", "coloredlogs", "discord", "django", "git", "itables", "logbook", "logzero", "matplotlib", "mlflow", "mplfinance",
    "netifaces", "plotly", "prometheus_client", "pyfolio", "pylab", "retrying", "seaborn", "slack_sdk", "streamlit", "structlog",
    "telegram", "tenacity", "wandb"})
RUN_LABEL = re.compile(r"run|start|back\s*-?test|analy|calc|simul|execut|optimi|generat|fetch|load|show|go\b|submit|apply|compute|test|"
                       r"\u00e7al\u0131\u015ft\u0131r|hesapla|ba\u015flat|ejecutar|iniciar|calcular|\u0437\u0430\u043f\u0443\u0441\u043a|rodar|\u56de\u6d4b|\u8fd0\u884c|\u5f00\u59cb", re.I)


class Quiet:
    """answers everything with itself"""

    def __init__(self, name: str = "quiet"):
        object.__setattr__(self, "_ql_name", name)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Quiet(f"{self._ql_name}.{name}")

    def __setattr__(self, name, value):
        pass

    def __mro_entries__(self, bases):
        """class Panel(FigureCanvas): the class derived from such a name"""
        return (Own,) if next(b for b in bases if isinstance(b, Quiet)) is self else ()

    def __await__(self):
        return self
        yield       # a coroutine that is done at once

    def __call__(self, *args, **kwargs):
        if len(args) == 1 and not kwargs and isinstance(args[0], (types.FunctionType, types.MethodType, type)):
            return args[0]          # a decorator: the function stays what it is
        return self

    def __repr__(self):
        return f"<{self._ql_name}: not shown>"

    def __str__(self):
        return ""

    def _same(self, *args, **kwargs):
        return self

    __getitem__ = __enter__ = _same
    __invert__ = _same      # telegram: filters.TEXT & ~filters.COMMAND
    __add__ = __radd__ = __or__ = __ror__ = __and__ = __rand__ = _same      # tenacity: stop_after_attempt(3) | stop_after_delay(9)

    __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = __rtruediv__ = __neg__ = _same

    def _less(self, other):
        return False        # table.columnWidth(1) > 240: there is no table

    __lt__ = __le__ = __gt__ = __ge__ = _less

    def _none(self):
        return 0

    __int__ = __index__ = _none

    def __float__(self):
        return 0.0

    def __exit__(self, *exc):
        return False

    def __setitem__(self, key, value):
        pass

    def __iter__(self):
        return iter(())

    def __len__(self):
        return 0

    def __bool__(self):
        return True

    def __contains__(self, item):
        return False


class Own(Quiet):
    """the base of a class of the program's own; it keeps what the program sets"""
    _ql_name = "quiet"
    __setattr__ = object.__setattr__

    def __init__(self, *args, **kwargs):
        pass

    def __init_subclass__(cls, **kwargs):
        pass


class State(dict):
    """st.session_state, st.query_params: a dictionary whose keys are attributes too"""

    def __getattr__(self, name):
        if name in self:
            return self[name]
        raise AttributeError(name)

    def __setattr__(self, name, value):
        self[name] = value


class Secrets(State):
    """st.secrets: every key is there and empty"""

    def __missing__(self, key):
        return ""

    def __getattr__(self, name):
        return "" if name[:2] != "__" and name not in self else super().__getattr__(name)


def _day(value):
    if value is None or isinstance(value, (tuple, list)):
        return value if value is None else tuple(_day(v) for v in value)
    return datetime.date.today() if value == "today" else value.date() if isinstance(value, datetime.datetime) else value


def _choice(label="", options=(), index=0, *args, **kwargs):
    options = list(options)
    return options[index] if options and index is not None else None


def _choices(label="", options=(), default=None, *args, **kwargs):
    return [] if default is None else list(default) if isinstance(default, (list, tuple, set)) else [default]


def _pressed(label="", *args, **kwargs):
    return bool(RUN_LABEL.search(str(label))) and not re.search(r"(?i)\b(clear|reset|delete)\b", str(label))


def _end(*args, **kwargs):
    raise SystemExit(0)


def _subplots(nrows=1, ncols=1, *args, **kwargs):
    """plt.subplots: a figure and as many axes as asked for"""
    import numpy as np
    axes = np.empty((nrows, ncols), dtype=object)
    for i in range(nrows * ncols):
        axes.flat[i] = Quiet("axes")
    if kwargs.get("squeeze", True):
        axes = axes[0, 0] if axes.size == 1 else axes.ravel() if 1 in (nrows, ncols) else axes
    return Quiet("figure"), axes


WIDGETS = {
    "slider": lambda label="", min_value=None, max_value=None, value=None, *a, **k: value if value is not None else 0 if min_value is None else min_value,
    "number_input": lambda label="", min_value=None, max_value=None, value="min", *a, **k:
        value if not isinstance(value, str) else 0.0 if min_value is None else min_value,
    "text_input": lambda label="", value="", *a, **k: value, "text_area": lambda label="", value="", *a, **k: value,
    "color_picker": lambda label="", value=None, *a, **k: value or "#000000",
    "checkbox": lambda label="", value=False, *a, **k: value, "toggle": lambda label="", value=False, *a, **k: value,
    "date_input": lambda label="", value="today", *a, **k: _day(value),
    "time_input": lambda label="", value="now", *a, **k: datetime.datetime.now().time() if value == "now" else value,
    "select_slider": lambda label="", options=(), value=None, *a, **k: value if value is not None else _choice(label, options),
    "selectbox": _choice, "radio": _choice, "multiselect": _choices, "pills": _choices, "button": _pressed,
    "form_submit_button": lambda *a, **k: True, "download_button": lambda *a, **k: False, "link_button": lambda *a, **k: False,
    "file_uploader": lambda *a, **k: None, "camera_input": lambda *a, **k: None, "chat_input": lambda *a, **k: None,
    "audio_input": lambda *a, **k: None, "stop": _end, "rerun": _end, "experimental_rerun": _end, "switch_page": _end}


class Page(Quiet):
    """streamlit and each part of its page (sidebar, a column, a tab, a form): all have the same widgets"""

    def __getattr__(self, name):
        if name in WIDGETS:
            return WIDGETS[name]
        if name in ("columns", "beta_columns", "tabs"):
            return lambda spec=1, *a, **k: [Page(name) for _ in range(spec if isinstance(spec, int) else len(spec))]
        if name in ("sidebar", "container", "expander", "form", "empty", "popover", "status", "spinner", "beta_expander", "beta_container"):
            return Page(name)
        return Quiet.__getattr__(self, name)

    def __call__(self, *args, **kwargs):
        return self


class QuietModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name.endswith(("Error", "Exception")) or name[:1].isupper() and self.__name__.rsplit(".", 1)[-1] in ("error", "errors", "exceptions"):       # telegram.error.TimedOut
            value = type(name, (Exception,), {"__module__": self.__name__})
        elif name in ("is_pressed", "kbhit"):          # keyboard, msvcrt: nobody presses a key
            value = lambda *args, **kwargs: False      # noqa: E731
        elif self.__name__ == "streamlit":
            value = {"session_state": State, "query_params": State, "secrets": Secrets}.get(name, lambda: getattr(Page("streamlit"), name))()
        elif self.__name__ == "matplotlib.pyplot" and name == "subplots":
            value = _subplots
        elif self.__name__ == "IPython" and name == "get_ipython":
            value = lambda: None        # noqa: E731 - not in a notebook
        else:
            value = Quiet(f"{self.__name__}.{name}")
        setattr(self, name, value)
        return value


def quiet(name: str) -> bool:
    """is it such a package; freqtrade3cw: the module of a bot service's customers that passes the strategy's entries on to it"""
    return name.split(".")[0] in MODULES or machine.is_hand(name) or name.split(".")[-1] == "freqtrade3cw"


def module(name: str) -> types.ModuleType:
    m = QuietModule(name)
    m.__path__, m.__all__ = [], []
    return m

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
"""Loading of hyperopt parameter values (`buy_params`, `sell_params`, `protection_params`, `params` of the strategy
class) into the parameter objects, and the old import path of the parameter classes.

[PARAMETER-FILE] The platform writes what an optimisation found to a file named like the strategy's (MyStrategy.py, MyStrategy.json)
and takes it before the values in the program: the parameters of every space, minimal_roi, the stop loss and the trailing
stop. PARAMETER_FILE holds the contents, set by the worker."""
from __future__ import annotations

from freqtrade.strategy.parameters import (BaseParameter, BooleanParameter, CategoricalParameter,  # noqa: F401
                                           DecimalParameter, IntParameter, NumericParameter, RealParameter)

SPACES = ("buy", "sell", "protection", "enter", "exit")
PARAMETER_FILE: dict = {}      # {"strategy_name": ..., "params": {space: {name: value}}}
SETTINGS = ("roi", "stoploss", "trailing", "max_open_trades")      # what the file holds besides the spaces of parameters


class HyperStrategyMixin:
    def ft_load_params_from_file(self) -> dict:
        """[PARAMETER-FILE] the values of the file that names this strategy; the platform's own settings among them are set here"""
        if PARAMETER_FILE.get("strategy_name") != type(self).__name__ or not isinstance(PARAMETER_FILE.get("params"), dict):
            return {}
        found = {k: v for k, v in PARAMETER_FILE["params"].items() if isinstance(v, dict)}
        if "roi" in found:
            self.minimal_roi = dict(found["roi"])
        if "stoploss" in found.get("stoploss", {}):
            self.stoploss = found["stoploss"]["stoploss"]
        for name in ("trailing_stop", "trailing_stop_positive", "trailing_stop_positive_offset", "trailing_only_offset_is_reached"):
            if name in found.get("trailing", {}):
                setattr(self, name, found["trailing"][name])
        return found

    def ft_load_hyper_params(self, hyperopt: bool = False) -> None:
        """every BaseParameter attribute gets its space (given, or the name's prefix) and, when it may load, the value
        under its attribute name in the strategy's parameter dicts"""
        params = {}
        for attr in ("buy_params", "sell_params", "protection_params", "entry_params", "exit_params"):
            d = getattr(self, attr, None)
            if isinstance(d, dict):
                params.update(d)
        extra = getattr(self, "params", None)   # newer layout: {"buy": {...}, "sell": {...}}
        if isinstance(extra, dict):
            for v in extra.values():
                if isinstance(v, dict):
                    params.update(v)
        for space, v in self._ft_params_from_file.items():
            if space not in SETTINGS:
                params.update(v)
        self.ft_buy_params, self.ft_sell_params, self.ft_protection_params = [], [], []
        seen = set()
        for cls in type(self).__mro__:
            for name, obj in list(vars(cls).items()):
                if name in seen or name.startswith("__") or not isinstance(obj, BaseParameter):
                    continue
                seen.add(name)
                obj.name = name
                space = obj.category
                if space is None:
                    space = next((s for s in SPACES if name.startswith(s + "_")), None)
                    obj.category = space
                obj.in_space = hyperopt and space is not None
                if obj.load and name in params:
                    obj.value = params[name]
                {"buy": self.ft_buy_params, "enter": self.ft_buy_params, "sell": self.ft_sell_params,
                 "exit": self.ft_sell_params, "protection": self.ft_protection_params}.get(space, []).append(obj)

    def enumerate_parameters(self, category: str | None = None):
        for name in dir(self):
            obj = getattr(type(self), name, None)
            if isinstance(obj, BaseParameter) and (category is None or obj.category == category):
                yield name, obj

    @classmethod
    def detect_all_parameters(cls):
        out = {}
        for name in dir(cls):
            obj = getattr(cls, name, None)
            if isinstance(obj, BaseParameter):
                out.setdefault(obj.category or "other", []).append(obj)
        return out

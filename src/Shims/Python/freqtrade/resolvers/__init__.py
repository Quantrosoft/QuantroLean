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
"""Strategy loading by name [NAMED-STRATEGIES]: a strategy that combines others gets them from the file that runs and from the
module folder of its repository (FOLDER, set by the worker): the file named like the strategy, else the first one that defines it."""
import importlib.util
import os
import re
import sys

from freqtrade.exceptions import OperationalException

FOLDER = None
_classes = {}


def _find(name: str):
    own = getattr(sys.modules.get("ql_strategy"), name, None)
    if isinstance(own, type):
        return own
    named, others = [], []
    for base, _dirs, files in os.walk(FOLDER) if FOLDER else ():
        for f in sorted(files):
            if f.endswith(".py"):
                (named if f == name + ".py" else others).append(os.path.join(base, f))
    for path in named + others:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            if not re.search(rf"^class {re.escape(name)}\b", f.read(), re.M):
                continue
        from quantrolean_shims.readable import _Loader as Loader
        spec = importlib.util.spec_from_file_location(f"ql_named_{name}", path, loader=Loader(f"ql_named_{name}", path))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return getattr(mod, name)
    return None


class StrategyResolver:
    @staticmethod
    def load_strategy(config=None):
        config = config or {}
        name = str(config.get("strategy", "?"))
        if name not in _classes:
            _classes[name] = _find(name)
        if _classes[name] is None:
            raise OperationalException(f"Impossible to load Strategy '{name}': no file of the strategy's repository here defines it")
        strategy = _classes[name](config)
        if config.get("timeframe"):     # the configuration's value goes before the strategy's own, as in freqtrade
            strategy.timeframe = config["timeframe"]
        return strategy


class IResolver:
    pass

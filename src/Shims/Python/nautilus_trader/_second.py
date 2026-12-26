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
"""What programs for the platform's second edition find [SECOND-EDITION]: its packages hand out at the top what the first one keeps in
the modules below, `trading.StrategyConfig` and `common.DataActorConfig` are open classes (a program's own __init__ sets the fields;
in the first edition a config is a frozen struct), and quotes and trades have shorter method names (common/actor.py)."""
import importlib
import importlib.abc
import importlib.util
import inspect
import sys

REQUIRED = object()


def flat(package: str, *below: str, **other: str):
    """a package's __getattr__: a class, function or constant of the modules below it; other = {name: "module:name there"}"""
    def __getattr__(name: str):
        if not name.startswith("_"):
            if name in other:
                module, _, there = other[name].partition(":")
                return getattr(importlib.import_module(module), there)
            for module in below:
                found = vars(importlib.import_module(module)).get(name)
                if found is not None and not inspect.ismodule(found) and (name.isupper() or str(getattr(found, "__module__", "")).startswith("nautilus_trader")):
                    return found
        raise AttributeError(f"module {package!r} has no attribute {name!r}")
    return __getattr__


class OpenConfig:
    """a config whose fields are plain attributes; the ones of the first edition are there from the start"""
    _first = None

    def __init_subclass__(cls, **options):      # frozen=True and the like
        super().__init_subclass__()

    def __new__(cls, *args, **kwargs):
        one = super().__new__(cls)
        first = cls._first()
        one.__dict__.update({name: kwargs.get(name, getattr(first, name)) for name in type(first).__struct_fields__})
        return one

    def __init__(self, **kwargs):
        for name, _, default in self.fields():
            if name in kwargs or default is not REQUIRED:
                self.__dict__[name] = kwargs.get(name, default)
        self.__dict__.update(kwargs)

    @classmethod
    def fields(cls):
        """(name, annotation, default or REQUIRED) of what the author adds: the parameters of an own __init__, else the annotated names"""
        if cls.__init__ is not OpenConfig.__init__:
            for p in list(inspect.signature(cls.__init__).parameters.values())[1:]:
                if p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
                    yield p.name, "" if p.annotation is p.empty else p.annotation, REQUIRED if p.default is p.empty else p.default
            return
        for k in reversed(cls.__mro__):
            for name, ann in vars(k).get("__annotations__", {}).items():
                yield name, ann, getattr(cls, name, REQUIRED)

    def dict(self) -> dict:
        return dict(self.__dict__)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(f'{k}={v!r}' for k, v in self.__dict__.items())})"


class DataActorConfig(OpenConfig):
    @staticmethod
    def _first():
        return importlib.import_module("nautilus_trader.common.config").ActorConfig()


class StrategyConfig(OpenConfig):
    @staticmethod
    def _first():
        return importlib.import_module("nautilus_trader.trading.config").StrategyConfig()


class Moved(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """[MOVED-MODULES] modules at the place older or later releases have them: every indicator in a module of its own
    (`indicators.average.ema`, `indicators.rsi`), the test kit as `testkit`"""
    INDICATORS, KIT = "nautilus_trader.indicators.", "nautilus_trader.testkit"

    def find_spec(self, name, path=None, target=None):
        if name.rpartition(".")[2][:1].islower() and (name.startswith(self.INDICATORS) or name == self.KIT or name.startswith(self.KIT + ".")):
            return importlib.util.spec_from_loader(name, self, is_package=True)
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        if module.__name__.startswith(self.KIT):
            there = importlib.import_module(module.__name__.replace(self.KIT, "nautilus_trader.test_kit", 1))
            vars(module).update({k: v for k, v in vars(there).items() if not k.startswith("__")})
        else:
            module.__getattr__ = flat(module.__name__, "nautilus_trader.indicators", "nautilus_trader.indicators.base", "nautilus_trader.indicators.averages")


def install() -> None:
    from nautilus_trader.common.config import ActorConfig
    from nautilus_trader.trading.config import StrategyConfig as First
    ActorConfig._ql_open, First._ql_open = staticmethod(lambda: DataActorConfig), staticmethod(lambda: StrategyConfig)
    if not any(isinstance(f, Moved) for f in sys.meta_path):
        sys.meta_path.append(Moved())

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
"""black-box probe, part 13: how a config class behaves (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402
from typing import ClassVar  # noqa: E402

from nautilus_trader.config import StrategyConfig, NautilusConfig, ActorConfig  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId  # noqa: E402


def attempt(label, fn):
    try:
        r = fn()
        print(label, "->", repr(r)[:300])
    except Exception as e:  # noqa: BLE001
        print(label, "-> !", type(e).__name__, str(e)[:300])


def define_req_after_opt():
    class C(StrategyConfig, frozen=True):
        a: int = 1
        b: int
    return C.__struct_fields__


def define_list_default():
    class C(StrategyConfig, frozen=True):
        a: list = []
    return C(), C().a is C().a


def define_nonempty_list_default():
    class C(StrategyConfig, frozen=True):
        a: list = [1]
    return C()


def define_unannotated():
    class C(StrategyConfig, frozen=True):
        a = 5
        b: int = 2
    return C.__struct_fields__, C().a, C(b=3)


def define_classvar():
    class C(StrategyConfig, frozen=True):
        a: ClassVar[int] = 5
        b: int = 2
    return C.__struct_fields__


def define_no_frozen():
    class C(StrategyConfig):
        b: int = 2
    c = C()
    c.b = 3
    return c


def define_kw_only_false():
    class C(StrategyConfig, frozen=True, kw_only=True):
        a: int
        b: int = 2
    return C.__struct_fields__, C(a=1)


def define_post_init():
    class C(StrategyConfig, frozen=True):
        a: int = 1

        def __post_init__(self):
            print("   post_init called", self.a)
    return C(a=4)


def define_nested():
    class A(StrategyConfig, frozen=True):
        a: int = 1

    class B(A, frozen=True):
        b: int = 2
    return B.__struct_fields__, B(5, 6), B()


def define_plain_actor():
    class C(ActorConfig, frozen=True):
        x: InstrumentId = None
    return C.__struct_fields__, C()


def define_nautilus():
    class C(NautilusConfig, frozen=True):
        x: int = 1
        y: str = "a"
    return C.__struct_fields__, C(), C(2, "b"), C().json(), C().dict(), C().id


attempt("req after opt", define_req_after_opt)
attempt("list default", define_list_default)
attempt("nonempty list default", define_nonempty_list_default)
attempt("unannotated", define_unannotated)
attempt("classvar", define_classvar)
attempt("no frozen", define_no_frozen)
attempt("kw_only", define_kw_only_false)
attempt("post_init", define_post_init)
attempt("nested", define_nested)
attempt("actor", define_plain_actor)
attempt("nautilus", define_nautilus)
attempt("missing required", lambda: define_kw_only_false() and None)


def missing():
    class C(StrategyConfig, frozen=True):
        a: int
    return C()


def extra_pos():
    class C(StrategyConfig, frozen=True):
        a: int = 1
    return C(1, 2)


def dup_kw():
    class C(StrategyConfig, frozen=True):
        a: int = 1
    return C(1, a=2)


attempt("missing", missing)
attempt("extra positional", extra_pos)
attempt("dup kw", dup_kw)
attempt("StrategyConfig(1)", lambda: StrategyConfig(1))
attempt("StrategyConfig json", lambda: StrategyConfig(strategy_id="A-1").json())
attempt("StrategyConfig id", lambda: StrategyConfig().id)
attempt("NautilusConfig.parse", lambda: StrategyConfig.parse('{"strategy_id": "A-1"}'))
attempt("copy", lambda: __import__("copy").copy(StrategyConfig()))
attempt("replace", lambda: type(StrategyConfig())(**{**StrategyConfig().dict(), "strategy_id": "X-1"}))
attempt("eq other", lambda: StrategyConfig() == ActorConfig())
attempt("str", lambda: str(StrategyConfig(strategy_id="A-1"))[:80])
attempt("dir", lambda: [n for n in dir(StrategyConfig()) if not n.startswith("_")])
attempt("Decimal json", lambda: type("D", (StrategyConfig,), {"__annotations__": {"q": Decimal}, "q": Decimal("1.5")})().json())

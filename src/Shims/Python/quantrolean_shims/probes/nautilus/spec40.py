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
"""spec40: the enum modules of the Rust core - nautilus_trader.core.rust.model / .common (the model and common enum
classes) and nautilus_trader.core.nautilus_pyo3 (own enum classes: repr, str, int, ==, hash, from_str, variants;
orders made with them) and NANOSECONDS_IN_SECOND (argv[1] = site path)"""
import sys
import warnings

sys.path.insert(0, sys.argv[1])
warnings.filterwarnings("ignore")

from nautilus_trader.common.component import TestClock  # noqa: E402
from nautilus_trader.common.factories import OrderFactory  # noqa: E402
from nautilus_trader.model import enums  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId, StrategyId, TraderId  # noqa: E402
from nautilus_trader.model.objects import Price, Quantity  # noqa: E402

fac = OrderFactory(TraderId("T-001"), StrategyId("S-001"), TestClock())
IID = InstrumentId.from_str("EUR/USD.SIM")


def tryit(label, f):
    try:
        print(label, "->", f())
    except Exception as e:  # noqa: BLE001
        print(label, "raised", type(e).__name__, str(e)[:200])


for modname in ("nautilus_trader.core.rust.model", "nautilus_trader.core.nautilus_pyo3"):
    mod = __import__(modname, fromlist=["x"])
    for name in ("TimeInForce", "OrderSide", "AggressorSide", "BookType", "OrderStatus", "OrderType"):
        cls = getattr(mod, name, None)
        print(modname, name, "type", type(cls).__name__ if cls is not None else None)
        if cls is None:
            continue
        tryit("  members", lambda: [m for m in dir(cls) if not m.startswith("_")][:14])
        first = "GTC" if name == "TimeInForce" else "BUY" if name in ("OrderSide", "AggressorSide") else \
            "L2_MBP" if name == "BookType" else "FILLED" if name == "OrderStatus" else "LIMIT"
        if name == "AggressorSide":
            first = "BUYER"
        x = getattr(cls, first, None)
        tryit("  value", lambda: (type(x).__name__, repr(x), str(x)))
        tryit("  int", lambda: int(x))
        tryit("  .value", lambda: x.value)
        tryit("  .name", lambda: x.name)
        tryit("  == model enum", lambda: x == getattr(enums, name)[first])
        tryit("  hash eq", lambda: hash(x) == hash(getattr(enums, name)[first]))
        tryit("  model enum(x)", lambda: repr(getattr(enums, name)(x)))
    tif = getattr(mod, "TimeInForce")
    tryit("  limit order tif", lambda: repr(fac.limit(IID, enums.OrderSide.BUY, Quantity.from_int(1), Price(1.1, 5),
                                                      time_in_force=tif.GTC).time_in_force))
    tryit("  limit order tif ioc", lambda: repr(fac.limit(IID, enums.OrderSide.BUY, Quantity.from_int(1),
                                                          Price(1.1, 5), time_in_force=tif.IOC).time_in_force))
    side = getattr(mod, "OrderSide")
    tryit("  market order side", lambda: repr(fac.market(IID, side.SELL, Quantity.from_int(1)).side))

from nautilus_trader.common import enums as common_enums  # noqa: E402
from nautilus_trader.core import nautilus_pyo3 as p3  # noqa: E402
from nautilus_trader.core.rust import common as rust_common  # noqa: E402
from nautilus_trader.core.rust import model as rust_model  # noqa: E402

tryit("rust.model is model.enums", lambda: [(n, getattr(rust_model, n) is getattr(enums, n))
                                            for n in ("TimeInForce", "TriggerType", "BookType", "AggressorSide")])
tryit("rust.common is common.enums", lambda: [(n, getattr(rust_common, n) is getattr(common_enums, n))
                                              for n in ("LogColor", "LogLevel", "ComponentState")])
x = p3.TimeInForce.GTC
tryit("from_str lower", lambda: repr(p3.TimeInForce.from_str("gtc")))
tryit("from_str bad", lambda: p3.TimeInForce.from_str("bad"))
tryit("variants", lambda: [repr(v) for v in p3.TimeInForce.variants()])
tryit("== 1, == itself, is, != IOC, == str", lambda: (x == 1, x == p3.TimeInForce.GTC, x is p3.TimeInForce.GTC,
                                                      x != enums.TimeInForce.IOC, x == "GTC"))
tryit("dict by model member", lambda: {enums.TimeInForce.GTC: "a"}.get(x))
tryit("hash", lambda: hash(x))
try:
    print("lt ->", x < p3.TimeInForce.IOC)
except TypeError:
    print("lt raised TypeError")
tryit("ns in second", lambda: (type(p3.NANOSECONDS_IN_SECOND).__name__, p3.NANOSECONDS_IN_SECOND))
tryit("log color", lambda: (repr(p3.LogColor.GREEN), int(p3.LogColor.GREEN)))
tryit("trigger type", lambda: repr(fac.stop_market(IID, enums.OrderSide.SELL, Quantity.from_int(1), Price(1.0, 5),
                                                   trigger_type=rust_model.TriggerType.LAST_PRICE).trigger_type))

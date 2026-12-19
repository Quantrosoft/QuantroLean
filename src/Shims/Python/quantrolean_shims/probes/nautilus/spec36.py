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
"""spec36: the names strategy files import beside the engine - customdataclass (init, repr, equality, dict, bytes,
arrow), register_serializable_type, register_arrow, new_generic_spread_id, the fee model configs,
TestDataGenerator.generate_monotonic_bars, Strategy.is_exiting as a method a subclass may shadow, the re-exports of
nautilus_trader.model and backtest.engine, the name of the no-default marker (argv[1] = site path)"""
import sys
import warnings

sys.path.insert(0, sys.argv[1])
warnings.filterwarnings("ignore")

import pyarrow as pa  # noqa: E402

from nautilus_trader.core.data import Data  # noqa: E402
from nautilus_trader.model.custom import customdataclass  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId, new_generic_spread_id  # noqa: E402

SITE = sys.argv[1]


def tryit(label, f):
    try:
        print(label, "->", f())
    except Exception as e:  # noqa: BLE001 - the probe prints what each side raises
        print(label, "raised", type(e).__name__, str(e).replace(SITE, "<site>")[:160])


print("===== customdataclass")


@customdataclass
class S(Data):
    instrument_id: InstrumentId
    last: int = 0
    mx: float = 0.0


@customdataclass
class P(Data):
    value: float = 1.0
    name: str = "x"


@customdataclass
class Q(Data):
    a: int
    b: float = 2.0


iid = InstrumentId.from_str("EUR/USD.SIM")
tryit("kw", lambda: repr(S(ts_event=5, ts_init=6, instrument_id=iid, last=3, mx=1.5)))
tryit("pos ts", lambda: repr(S(5, 6, instrument_id=iid)))
tryit("pos3", lambda: repr(S(5, 6, iid)))
tryit("none", lambda: repr(S()))
tryit("P()", lambda: repr(P()))
tryit("P(1,2)", lambda: repr(P(1, 2)))
tryit("P kw", lambda: repr(P(value=3.0, name="y", ts_event=7)))
p = P(value=3.0, name="y", ts_event=7, ts_init=8)
tryit("fields", lambda: (p.value, p.name, p.ts_event, p.ts_init))
tryit("to_dict", lambda: p.to_dict())
tryit("from_dict", lambda: repr(P.from_dict(p.to_dict())))
tryit("eq", lambda: p == P(value=3.0, name="y", ts_event=7, ts_init=8))
tryit("eq ts", lambda: P(value=3.0, ts_event=1) == P(value=3.0, ts_event=2))
tryit("hash", lambda: type(hash(p)).__name__)
tryit("set", lambda: (setattr(p, "value", 4.0), p.value))
tryit("to_bytes", lambda: p.to_bytes().hex())
tryit("from_bytes", lambda: repr(P.from_bytes(p.to_bytes())))
tryit("S bytes", lambda: S(1, 2, iid, 300, -2.5).to_bytes().hex())
tryit("is_signal", lambda: P.is_signal())
tryit("fqn", lambda: P.fully_qualified_name())
tryit("isinstance", lambda: (isinstance(p, Data), type(p).__mro__[1].__name__))
tryit("fields_init(5.0)", lambda: (p.fields_init(5.0, "z"), p.value, p.name, p.ts_event))
tryit("fields_init()", lambda: (p.fields_init(), p.value, p.name, p.ts_event))
tryit("fields_repr", lambda: p.fields_repr())
tryit("str", lambda: str(p))
tryit("extra kw", lambda: repr(P(foo=1)))
tryit("dict keys order", lambda: list(P(ts_event=1).to_dict()))
tryit("schema", lambda: str(P._schema).replace(chr(10), " | "))
tryit("S schema", lambda: str(S._schema).replace(chr(10), " | "))
q = P(value=2.5, name="n", ts_event=3, ts_init=4)
tryit("to_arrow", lambda: (type(q.to_arrow()).__name__, q.to_arrow().num_rows))
tryit("from_arrow", lambda: repr(P.from_arrow(q.to_arrow())))
tryit("ts set", lambda: (setattr(q, "ts_event", 99), q.ts_event))
tryit("non Data", lambda: repr(customdataclass(type("N", (), {"__annotations__": {"a": int}, "a": 1}))()))
tryit("Q pos", lambda: repr(Q(1, 2, 3)))
tryit("Q pos4", lambda: repr(Q(1, 2, 3, 4.0)))
tryit("Q kw", lambda: repr(Q(a=1)))
tryit("Q ts kw only", lambda: repr(Q(ts_event=1, a=2)))
tryit("Q dict", lambda: Q(a=5, b=1.5).to_dict())
tryit("Q from_dict extra", lambda: repr(Q.from_dict({"a": 1, "b": 2.0, "type": "Q", "ts_event": 1, "ts_init": 2})))
tryit("Q from_dict no ts", lambda: repr(Q.from_dict({"a": 1})))

print("===== serialization registries")
from nautilus_trader.serialization.arrow.serializer import register_arrow  # noqa: E402
from nautilus_trader.serialization.base import register_serializable_type  # noqa: E402


class D:
    def to_dict(self):
        return {}

    @staticmethod
    def from_dict(d):
        return D()


tryit("reg1", lambda: register_serializable_type(D, D.to_dict, D.from_dict))
tryit("reg2", lambda: register_serializable_type(D, D.to_dict, D.from_dict))
tryit("regstr", lambda: register_serializable_type("x", D.to_dict, D.from_dict))
schema = pa.schema([("x", pa.int64())])
tryit("arrow1", lambda: register_arrow(D, schema))
tryit("arrow2", lambda: register_arrow(D, schema, None, None))
tryit("arrow codecs", lambda: register_arrow(P, schema, lambda x: x, lambda x: x))
tryit("arrow none", lambda: register_arrow(Q, None))
tryit("arrow str", lambda: register_arrow("E", schema))

print("===== new_generic_spread_id")
a, b, c = InstrumentId.from_str("B.XCBO"), InstrumentId.from_str("A.XCBO"), InstrumentId.from_str("A.OTHER")
for legs in ([(a, 1)], [(a, 1), (b, 3)], [(a, 0), (b, 1)], [(a, 1), (c, 1)], [(a, 1), (a, 2)], [], [(b, -1), (a, -1)],
             [(a, 2), (b, -3), (InstrumentId.from_str("C.XCBO"), 1)]):
    tryit(str([(str(i), r) for i, r in legs]), lambda: repr(new_generic_spread_id(legs)))

print("===== fee model configs")
import nautilus_trader.backtest.config as bc  # noqa: E402

for n in ("FeeModelConfig", "FixedFeeModelConfig", "MakerTakerFeeModelConfig", "PerContractFeeModelConfig"):
    tryit(n, lambda: (getattr(bc, n).__struct_fields__, getattr(bc, n).__struct_defaults__,
                      [k.__name__ for k in getattr(bc, n).__mro__[1:2]]))
tryit("fixed", lambda: repr(bc.FixedFeeModelConfig(commission="1.00 USD")))
tryit("fixed none", lambda: repr(bc.FixedFeeModelConfig()))
tryit("base", lambda: repr(bc.FeeModelConfig()))


class OwnFee(bc.FeeModelConfig, frozen=True):
    rate: float = 0.1


tryit("own", lambda: (repr(OwnFee()), OwnFee.__struct_fields__))

print("===== TestDataGenerator")
from nautilus_trader.model.data import Bar, BarType  # noqa: E402
from nautilus_trader.model.objects import Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestDataGenerator, TestInstrumentProvider  # noqa: E402

inst = TestInstrumentProvider.default_fx_ccy("EUR/USD")
fb = Bar(BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL"), inst.make_price(1.1), inst.make_price(1.1003),
         inst.make_price(1.0995), inst.make_price(1.1001), Quantity.from_int(7), 1_000, 2_000)
for kw in ({"bar_count": 4}, {"bar_count": 3, "increasing_series": False, "price_change_ticks": 3,
                              "time_change_nanos": 5}, {"bar_count": 1}):
    bars = TestDataGenerator.generate_monotonic_bars(inst, fb, **kw)
    print(kw, len(bars))
    for x in bars:
        print(" ", x.bar_type, x.open, x.high, x.low, x.close, x.volume, x.ts_event, x.ts_init, x is fb)

print("===== Strategy.is_exiting")
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

tryit("method", lambda: (Strategy().is_exiting(), callable(Strategy().is_exiting)))


class Own(Strategy):
    def __init__(self):
        super().__init__()
        self.is_exiting = False


tryit("shadowed", lambda: Own().is_exiting)

print("===== re-exports")
import nautilus_trader.backtest.engine as be  # noqa: E402
import nautilus_trader.model as model  # noqa: E402

for n in ("Bar", "BarType", "BarSpecification", "QuoteTick", "TradeTick", "DataType", "InstrumentId", "Venue",
          "Symbol", "TraderId", "StrategyId", "ClientId", "Price", "Quantity", "Money", "Currency", "Position",
          "AccountBalance", "MarginBalance"):
    tryit(n, lambda: getattr(model, n).__name__)
tryit("Venue('SIM')", lambda: repr(model.Venue("SIM")))
tryit("Price", lambda: repr(model.Price(1.5, 2)))
tryit("Quantity.from_int", lambda: repr(model.Quantity.from_int(3)))
tryit("engine config", lambda: be.BacktestEngineConfig.__name__)

print("===== no-default marker")
import nautilus_trader.config as cfg  # noqa: E402


class C(cfg.StrategyConfig, frozen=True):
    bar_type: str


tryit("required default type", lambda: [type(d).__name__ for d in C.__struct_defaults__])

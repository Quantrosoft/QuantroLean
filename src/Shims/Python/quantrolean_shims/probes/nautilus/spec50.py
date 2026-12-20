# MIT License
#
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
"""black-box probe, part 50: the component state of a Strategy / Actor through its life: constructed, added to an
engine, inside each handler, after run, reset, dispose; direct lifecycle calls on an unregistered component; enum
classes as flags (iteration, len, unknown values, or, in) (argv[1] = site)"""
import enum
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.common.actor import Actor  # noqa: E402
from nautilus_trader.common.enums import ComponentState, LogLevel  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, OrderType, PriceType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9


def st(c):
    return f"{c.state.name} init={c.is_initialized} run={c.is_running} stop={c.is_stopped} disp={c.is_disposed}"


def call(label, f):
    try:
        r = f()
        print("  ", label, "->", r)
    except Exception as e:  # noqa: BLE001
        print("  ", label, "-> !", type(e).__name__, str(e)[:120])


print("enum checks")
for cls in (ComponentState, LogLevel, OrderSide, OrderType, PriceType):
    print("  ", cls.__name__, "flag", issubclass(cls, enum.Flag), "len", len(cls), "iter", [m.name for m in cls][:6])
call("OrderSide(7)", lambda: repr(OrderSide(7)))
call("OrderSide(-1)", lambda: repr(OrderSide(-1)))
call("OrderSide.BUY | OrderSide.SELL", lambda: repr(OrderSide.BUY | OrderSide.SELL))
call("OrderSide.BUY in OrderSide.SELL", lambda: OrderSide.BUY in OrderSide.SELL)
call("list(OrderType.MARKET)", lambda: list(OrderType.MARKET))
call("~OrderSide.BUY", lambda: repr(~OrderSide.BUY))
call("OrderSide.BUY + 1", lambda: OrderSide.BUY + 1)
call("str(OrderSide.BUY)", lambda: str(OrderSide.BUY))
call("f'{OrderSide.BUY}'", lambda: f"{OrderSide.BUY}")
call("OrderSide['BUY']", lambda: repr(OrderSide["BUY"]))
call("OrderSide(1) is OrderSide.BUY", lambda: OrderSide(1) is OrderSide.BUY)
call("OrderType(3) name", lambda: OrderType(3).name)
call("hash(OrderSide.BUY) == hash(1)", lambda: hash(OrderSide.BUY) == hash(1))
call("sorted members by value", lambda: [m.value for m in OrderType])

print("bare components")
s = Strategy()
a = Actor()
print("  strategy", st(s))
print("  actor", st(a))
for name in ("start", "stop", "resume", "reset", "dispose", "degrade", "fault"):
    t = Strategy()
    call(f"Strategy().{name}()", lambda t=t, name=name: (getattr(t, name)(), st(t))[1])

print("engine life")
inst = TestInstrumentProvider.default_fx_ccy("EUR/USD")
seen = []


class P(Strategy):
    def on_start(self):
        seen.append(("on_start", st(self)))
        self.subscribe_quote_ticks(inst.id)

    def on_quote_tick(self, t):
        if len([x for x in seen if x[0] == "on_quote_tick"]) < 1:
            seen.append(("on_quote_tick", st(self)))

    def on_stop(self):
        seen.append(("on_stop", st(self)))

    def on_reset(self):
        seen.append(("on_reset", st(self)))

    def on_dispose(self):
        seen.append(("on_dispose", st(self)))

    def on_resume(self):
        seen.append(("on_resume", st(self)))


e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
            starting_balances=[Money(10000, USD)], base_currency=USD)
e.add_instrument(inst)
ticks = [QuoteTick(inst.id, Price.from_str(f"1.1{i:03d}0"), Price.from_str(f"1.1{i:03d}2"), Quantity.from_int(100000),
                   Quantity.from_int(100000), i * NS, i * NS) for i in range(1, 6)]
e.add_data(ticks)
p = P()
print("  constructed", st(p))
e.add_strategy(p)
print("  added", st(p))
e.run()
for w, x in seen:
    print("  ", w, x)
print("  after run", st(p))
seen.clear()
e.reset()
for w, x in seen:
    print("  ", w, x)
print("  after reset", st(p))
seen.clear()
e.run()
print("  after second run", st(p), "handlers", [w for w, _ in seen])
seen.clear()
e.dispose()
for w, x in seen:
    print("  ", w, x)
print("  after dispose", st(p))

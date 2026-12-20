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
"""black-box probe, part 85: nautilus_trader.test_kit.stubs.identifiers.TestIdStubs - every member with no argument,
a counter, a wrong argument; the type, repr and str of what it returns, whether two calls return the same object, the
names the module exports. Found on 9 corpus files that build their ids from it. (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
import nautilus_trader.test_kit.stubs.identifiers as m  # noqa: E402
from nautilus_trader.test_kit.stubs.identifiers import TestIdStubs as T  # noqa: E402

print("module names", [x for x in dir(m) if not x.startswith("__")])
print("members", sorted(x for x in dir(T) if not x.startswith("_")))
for n in sorted(x for x in dir(T) if not x.startswith("_")):
    print(n, type(T.__dict__[n]).__name__)
    for args in ((), (2,), (17,), ("x", 1)):
        try:
            v = getattr(T, n)(*args)
            print("  ", args, type(v).__name__, repr(v), repr(str(v)))
        except Exception as e:  # noqa: BLE001
            msg = str(e).replace("TestIdStubs.", "")
            print("  ", args, "ERR", type(e).__name__, msg[:100])
    try:
        a, b = getattr(T, n)(), getattr(T, n)()
        print("   same object", a is b, "equal", bool(a == b), "hash equal", hash(a) == hash(b))
    except Exception as e:  # noqa: BLE001
        print("   ERR", type(e).__name__)
print("value", T.uuid().value, T.client_order_id(5).value, T.trader_id().get_tag(), T.strategy_id().get_tag())
print("instrument parts", T.audusd_id().symbol, T.audusd_id().venue, T.btcusdt_perp_binance_id().symbol.value)

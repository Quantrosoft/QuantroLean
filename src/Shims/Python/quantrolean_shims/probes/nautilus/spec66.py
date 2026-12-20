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
"""black-box probe, part 66: OptionContract: positional arguments, repr, notional, to_dict round trip, the test kit's
aapl_option (argv[1] = site)"""
import sys
from decimal import Decimal

sys.path.insert(0, sys.argv[1])

from nautilus_trader.model.enums import AssetClass, OptionKind  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId, Symbol  # noqa: E402
from nautilus_trader.model.instruments import OptionContract  # noqa: E402
from nautilus_trader.model.objects import Currency, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402

iid = InstrumentId.from_str("SPY250117P00500000.OPRA")
USD = Currency.from_str("USD")
args = [iid, Symbol("SPY250117P00500000"), AssetClass.EQUITY, USD, 2, Price.from_str("0.05"), Quantity.from_int(100),
        Quantity.from_int(1), "SPY", OptionKind.PUT, Price.from_str("500.00"), 1704067200000000000,
        1737072000000000000, 7, 8]
for n in range(len(args), len(args) + 8):
    extra = [Decimal("0.1"), Decimal("0.05"), Decimal("0.001"), Decimal("0.002"), "XCBO", Quantity.from_int(500),
             Quantity.from_int(2), Price.from_str("999.00"), Price.from_str("0.05"), None, {"k": 1}][:n - len(args)]
    try:
        o = OptionContract(*(args + extra))
        print(n, "->", repr(o))
    except Exception as ex:  # noqa: BLE001
        print(n, "!", type(ex).__name__, ex)
o = OptionContract(*args)
print("attrs", o.underlying, o.option_kind, o.strike_price, o.activation_ns, o.expiration_ns, o.activation_utc,
      o.expiration_utc, o.exchange, o.size_precision, o.size_increment, o.min_quantity, o.max_quantity, o.lot_size,
      o.multiplier, o.is_inverse, o.instrument_class, o.get_base_currency(), o.get_cost_currency())
print("notional", o.notional_value(Quantity.from_int(3), Price.from_str("2.55")))
d = OptionContract.to_dict(o)
print("dict", d)
print("roundtrip", OptionContract.from_dict(d) == o, repr(OptionContract.from_dict(d)))
try:
    k = OptionContract(instrument_id=iid, raw_symbol=Symbol("X"), asset_class=AssetClass.EQUITY, currency=USD,
                       price_precision=2, price_increment=Price.from_str("0.01"), multiplier=Quantity.from_int(100),
                       lot_size=Quantity.from_int(1), underlying="SPY", option_kind=OptionKind.CALL,
                       strike_price=Price.from_str("400.00"), activation_ns=0, expiration_ns=1, ts_event=0, ts_init=0)
    print("keywords", repr(k))
except Exception as ex:  # noqa: BLE001
    print("keywords !", type(ex).__name__, ex)
a = TestInstrumentProvider.aapl_option()
print("aapl", repr(a))
print("aapl dict", OptionContract.to_dict(a))
print("eq", a == OptionContract.from_dict(OptionContract.to_dict(a)), hash(a) == hash(a.id))

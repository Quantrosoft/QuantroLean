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
"""black-box probe, part 67: OptionContract: the 21st/22nd positional, validation of strike, dates, multiplier, option
kind, currency, symbol, increment, margins and fees (argv[1] = site)"""
import sys
from decimal import Decimal

sys.path.insert(0, sys.argv[1])

from nautilus_trader.model.enums import AssetClass, OptionKind  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId, Symbol  # noqa: E402
from nautilus_trader.model.instruments import OptionContract  # noqa: E402
from nautilus_trader.model.objects import Currency, Price, Quantity  # noqa: E402

iid = InstrumentId.from_str("SPY250117P00500000.OPRA")
USD = Currency.from_str("USD")
args = [iid, Symbol("SPY250117P00500000"), AssetClass.EQUITY, USD, 2, Price.from_str("0.05"), Quantity.from_int(100),
        Quantity.from_int(1), "SPY", OptionKind.PUT, Price.from_str("500.00"), 1704067200000000000,
        1737072000000000000, 7, 8]


def show(label, fn):
    try:
        o = fn()
        print(label, "->", repr(o))
        print("   ", o.max_quantity, o.min_quantity, o.max_price, o.min_price, o.tick_scheme_name, o.info,
              o.margin_init, o.maker_fee, o.exchange)
    except Exception as ex:  # noqa: BLE001
        print(label, "!", type(ex).__name__, ex)


show("p21 str", lambda: OptionContract(*args, Decimal(0), Decimal(0), Decimal(0), Decimal(0), "XCBO", "FIXED_PRECISION"))
show("p22", lambda: OptionContract(*args, Decimal(0), Decimal(0), Decimal(0), Decimal(0), "XCBO", None, {"a": 1}))
show("strike precision 3", lambda: OptionContract(*args[:10], Price.from_str("500.000"), *args[11:]))
show("expiry<activation", lambda: OptionContract(*args[:11], 2, 1, *args[13:]))
show("underlying empty", lambda: OptionContract(*args[:8], "", *args[9:]))
show("multiplier 0", lambda: OptionContract(*args[:6], Quantity.from_int(0), *args[7:]))
show("str option_kind", lambda: OptionContract(*args[:9], "PUT", *args[10:]))
show("int option_kind", lambda: OptionContract(*args[:9], 2, *args[10:]))
show("currency str", lambda: OptionContract(*args[:3], "USD", *args[4:]))
show("raw str", lambda: OptionContract(args[0], "SPYX", *args[2:]))
show("price_inc mismatch", lambda: OptionContract(*args[:5], Price.from_str("0.005"), *args[6:]))
show("negative margin", lambda: OptionContract(*args, Decimal("-1")))
show("fee float", lambda: OptionContract(*args, 0.1))
o = OptionContract(*args)
try:
    print("next bid", o.next_bid_price(1.237))
except Exception as ex:  # noqa: BLE001
    print("next bid !", type(ex).__name__, ex)
print("make", o.make_price(1.234), o.make_qty(3.6))
print("cls", o.instrument_class, type(o.option_kind).__name__, o.option_kind.name, type(o.strike_price).__name__,
      type(o.underlying).__name__, type(o.activation_utc).__name__)
print("eq hash", o == OptionContract(*args[:10], Price.from_str("400.00"), *args[11:]), hash(o) == hash(iid))
print("str", str(o) == repr(o))

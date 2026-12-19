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
"""black-box probe, part 3: mixed arithmetic of the value types"""
import sys
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402,F401

from nautilus_trader.model.objects import Currency, Money, Price, Quantity  # noqa: E402,F401
from nautilus_trader.model.currencies import USD, EUR, USDT, BTC, JPY  # noqa: E402,F401

EXPRS = r"""
Price.from_str("1.1") * Price.from_str("2")
Price.from_str("1.1") * Quantity.from_int(3)
Quantity.from_int(3) * Price.from_str("1.1")
Quantity.from_int(3) * 1.5
1.5 * Quantity.from_int(3)
2 + Price.from_str("1.1")
2 - Price.from_str("1.1")
Decimal("2") - Price.from_str("1.1")
2.0 - Price.from_str("1.1")
Price.from_str("1.1") - Price.from_str("2.25")
Price.from_str("1.10") + Price.from_str("2.255")
Price.from_str("3.3") / Price.from_str("1.1")
Price.from_str("3.3") // 1
Price.from_str("3.3") % 1
Quantity.from_int(10) / 4
Quantity.from_int(10) / Quantity.from_int(4)
Quantity.from_int(10) + Quantity.from_str("0.5")
Quantity.from_int(10) > 5
Quantity.from_int(10) == 10
Quantity.from_int(10) == 10.0
Price.from_str("1.5") == 1.5
bool(Quantity.from_int(0))
bool(Quantity.from_int(1))
int(Price.from_str("3.7"))
int(Quantity.from_str("3.7"))
float(Quantity.from_str("3.7"))
Price.from_str("1e-5")
Price.from_str("0.00001")
Price.from_str("-0.5")
Price.from_str("100")
Quantity.from_str("100")
Price(1.123, 10)
Price(1.123, 9)
Price(1e18, 0)
Quantity.from_str("1.123456789")
Price(float("nan"), 2)
Price(1, 2)
Price(Decimal("1.234"), 2)
Price("1.2", 2)
Quantity(100, 0)
Quantity(100.0, 2)
Quantity.from_raw(1500000000, 1)
Price.from_raw(1100000000, 5)
Price.from_str("1.1").to_formatted_str()
Quantity.from_int(1000000).to_formatted_str()
Quantity.from_str("1234.5").to_formatted_str()
Money(100, USD) - Money(150, USD)
Money(100, USD) * 2
Money(100, USD) * Decimal("0.5")
Money(100, USD) / 3
Money(100, USD) > Money(50, USD)
Money(100, USD) > 50
Money(100, USD) == Money(100, USD)
Money(100, USD) + Money(1, EUR)
Money(100, USD) == Money(100, EUR)
Money(2.2002, USD)
Money(2.205, USD)
Money(2.215, USD)
Money(-2.205, USD)
Money(0.123456789, BTC)
Money(100, JPY)
Money(100.5, JPY)
Money(100, USD).as_decimal()
Money(100, USD).raw
Money(100, USD).to_formatted_str()
Money(1234567.891, USD).to_formatted_str()
-Money(100, USD)
abs(Money(-100, USD))
float(Money(100, USD))
Money("100", USD)
Money(None, USD)
sum([Money(1, USD), Money(2, USD)], Money(0, USD))
sum([Price.from_str("1.1"), Price.from_str("2.2")])
max(Price.from_str("1.1"), Price.from_str("2.2"))
sorted([Quantity.from_int(3), Quantity.from_int(1)])
Price.from_str("1.10") < Price.from_str("1.1")
str(Quantity.from_int(100000))
Quantity.from_int(100000).as_double()
Quantity.from_str("0.5").as_decimal()
round(Quantity.from_str("2.5"))
round(Price.from_str("2.5"))
Price.from_str("2.345").as_decimal()
Currency("ABC", 3, 999, "Test", 1)
Currency.from_str("XYZ")
Currency.from_str("usd")
USD == Currency.from_str("USD")
hash(USD) == hash(Currency.from_str("USD"))
USD.currency_type
USD.iso4217
USD.name
JPY.precision
"""


def show(expr):
    try:
        v = eval(expr)
        print(f"{expr} -> {v!r}")
    except Exception as e:  # noqa: BLE001
        print(f"{expr} -> !{type(e).__name__}: {e}")


for line in EXPRS.strip().splitlines():
    show(line)

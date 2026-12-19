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
"""black-box probe, part 4: Decimal views and rounding of Price, Quantity and Money (argv[1] = site)"""
import sys
sys.path.insert(0, sys.argv[1])
from decimal import Decimal
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.model.currencies import USD
for e in ['Price.from_str("1.10000").as_decimal()', 'Price.from_str("1.10000") * 1', 'Price.from_str("100").as_decimal()',
          'Price.from_str("100.00").as_decimal()', 'Quantity.from_str("1.50").as_decimal()', 'Money(100, USD).as_decimal()',
          'Money(1.5, USD).as_decimal()', 'Price.from_str("1.10000") + Decimal("0")', 'Price(1.1, 5).as_decimal()',
          'Price.from_str("2.50") / 2', 'Quantity.from_str("0.10") * 3', 'Price(0.1 + 0.2, 9)', 'Price(2.0000000005, 0)',
          'Price(2.5000000004, 0)', 'Price(1.0000000005, 9)', 'Quantity(0.5, 0)', 'Quantity(1.0000000015, 9)',
          'Price.from_str("1.10000").__hash__() == hash(Decimal("1.1"))', 'Price.from_str("1.1") + Price.from_str("2")',
          'Price.from_str("1.10000") - Price.from_str("1.10000")', 'Quantity.from_str("1.50") + Quantity.from_str("1")']:
    try:
        print(e, '->', repr(eval(e)))
    except Exception as x:
        print(e, '-> !', type(x).__name__, x)

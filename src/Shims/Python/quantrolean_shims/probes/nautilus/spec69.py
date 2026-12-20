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
"""black-box probe, part 69: tiered tick lists, find_tick_index, round_down/round_up on 400 values, fixed scheme bounds
(argv[1] = site)"""
import random
import sys

import numpy as np

sys.path.insert(0, sys.argv[1])

from nautilus_trader.model.objects import Price  # noqa: E402
from nautilus_trader.model.tick_scheme import (TOPIX100_TICK_SCHEME, FixedTickScheme,  # noqa: E402
                                               TieredTickScheme)
from nautilus_trader.model.tick_scheme.base import round_down, round_up  # noqa: E402

ti = TieredTickScheme(name="ES_OPT", tiers=[(0.05, 10.00, 0.05), (10.00, np.inf, 0.25)], price_precision=2,
                      max_ticks_per_tier=1000)
tk = ti.ticks
print("ticks", type(tk).__name__, getattr(tk, "dtype", None), len(tk), list(tk[:3]), list(tk[197:203]), list(tk[-3:]))
for v in (0.0, 0.05, 0.07, 9.95, 9.99, 10.0, 10.1, 259.75, 259.9, 260.0, 300.0):
    try:
        print("find", v, ti.find_tick_index(v))
    except Exception as ex:  # noqa: BLE001
        print("find", v, "!", type(ex).__name__, ex)
for tiers, mx in (([(0.0, 1.0, 0.1)], None), ([(1.0, 2.0, 0.5), (2.0, 3.0, 0.25)], None),
                  ([(1.0, 5.0, 1.0)], 2), ([(0.1, 0.3, 0.1), (0.3, 1.0, 0.1)], None)):
    kw = {} if mx is None else {"max_ticks_per_tier": mx}
    s = TieredTickScheme(name="T", tiers=tiers, price_precision=2, **kw)
    print("tiers", tiers, mx, [float(x) for x in s.ticks], s.min_price, s.max_price)
t = TOPIX100_TICK_SCHEME.ticks
print("topix", len(t), [float(x) for x in t[:3]], [float(x) for x in t[-3:]])
fx = FixedTickScheme("F", 2, Price.from_str("0.05"), Price.from_str("100.00"), 0.05)
print("fixed", fx.min_price, fx.max_price, fx.increment, fx.price_precision)
fx2 = FixedTickScheme("F2", 3, Price.from_str("0.001"), Price.from_str("10.000"))
print("fixed2", fx2.min_price, fx2.max_price, fx2.increment, fx2.price_precision)
for v in (10.0, 10.0004, 9.9999, 10.0006):
    print("fixed2", v, fx2.next_bid_price(v, 0), fx2.next_ask_price(v, 0), fx2.next_bid_price(v, 1),
          fx2.next_ask_price(v, 1))
rnd = random.Random(7)
bases = (0.1, 0.01, 0.05, 0.25, 0.0001, 0.0005, 0.00001, 0.5, 1.0, 0.2, 0.3, 0.7)
for i in range(400):
    b = rnd.choice(bases)
    k = rnd.randint(-2000, 20000)
    v = k * b if rnd.random() < 0.5 else round(rnd.uniform(-50, 500), rnd.randint(0, 6))
    print("r", repr(v), repr(b), repr(round_down(v, b)), repr(round_up(v, b)))

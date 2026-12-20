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
"""black-box probe, part 68: tick schemes: the built-in fixed and tiered grids, custom fixed and tiered grids, the
registry, round_down/round_up, the FX test instruments' grids (argv[1] = site)"""
import sys

import numpy as np

sys.path.insert(0, sys.argv[1])

from nautilus_trader.model.tick_scheme import (FOREX_3DECIMAL_TICK_SCHEME, FOREX_5DECIMAL_TICK_SCHEME,  # noqa: E402
                                               TOPIX100_TICK_SCHEME, FixedTickScheme, TieredTickScheme,
                                               get_tick_scheme, register_tick_scheme)
from nautilus_trader.model.tick_scheme.base import round_down, round_up  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.model.objects import Price  # noqa: E402


def t(label, fn):
    try:
        r = fn()
        print(label, "->", repr(r), type(r).__name__)
    except Exception as ex:  # noqa: BLE001
        print(label, "!", type(ex).__name__, ex)


for s in (FOREX_3DECIMAL_TICK_SCHEME, FOREX_5DECIMAL_TICK_SCHEME, TOPIX100_TICK_SCHEME):
    print(type(s).__name__, repr(s), s.name, getattr(s, "min_price", None), getattr(s, "max_price", None),
          getattr(s, "price_precision", None), getattr(s, "increment", None))
    for v in (0.0, 0.00001, 1.234565, 1.23456, 1.2345649, 99.9999, 1000.0, 3000.4, 30000.0, 5e7, 1e10):
        for n in (0, 1, 3):
            t(f"  {s.name} bid({v},{n})", lambda: s.next_bid_price(v, n))
            t(f"  {s.name} ask({v},{n})", lambda: s.next_ask_price(v, n))
print([a for a in dir(FOREX_5DECIMAL_TICK_SCHEME) if not a.startswith("_")])
print([a for a in dir(TOPIX100_TICK_SCHEME) if not a.startswith("_")])
t("fixed kw", lambda: FixedTickScheme(name="FX2", price_precision=2, min_tick=Price.from_str("0.01"), max_tick=Price.from_str("100.00")))
t("fixed incr", lambda: FixedTickScheme(name="FX2b", price_precision=2, min_tick=Price.from_str("0.05"), max_tick=Price.from_str("100.00"),
                                        increment=0.05))
fx = FixedTickScheme(name="FX2c", price_precision=2, min_tick=Price.from_str("0.05"), max_tick=Price.from_str("100.00"), increment=0.05)
for v in (0.0, 0.02, 0.05, 0.07, 1.23, 99.99, 100.0, 150.0):
    for n in (0, 1, 2):
        t(f"  fixed bid({v},{n})", lambda: fx.next_bid_price(v, n))
        t(f"  fixed ask({v},{n})", lambda: fx.next_ask_price(v, n))
ti = TieredTickScheme(name="ES_OPT", tiers=[(0.05, 10.00, 0.05), (10.00, np.inf, 0.25)], price_precision=2,
                      max_ticks_per_tier=1000)
print("tiered", repr(ti), ti.name, ti.min_price, ti.max_price, getattr(ti, "price_precision", None))
print([a for a in dir(ti) if not a.startswith("_")])
for v in (0.0, 0.05, 0.07, 9.99, 10.0, 10.1, 12.4, 259.9, 260.0, 300.0, 1e6):
    for n in (0, 1, 2, 5):
        t(f"  tiered bid({v},{n})", lambda: ti.next_bid_price(v, n))
        t(f"  tiered ask({v},{n})", lambda: ti.next_ask_price(v, n))
t("tiered bad tiers", lambda: TieredTickScheme(name="B", tiers=[(1.0, 0.5, 0.1)], price_precision=2))
t("tiered default ticks", lambda: TieredTickScheme(name="C", tiers=[(0.0, 1.0, 0.1)], price_precision=1))
t("register", lambda: register_tick_scheme(ti))
t("register again", lambda: register_tick_scheme(ti))
t("get", lambda: get_tick_scheme("ES_OPT"))
t("get unknown", lambda: get_tick_scheme("NOPE"))
t("get forex", lambda: get_tick_scheme("FOREX_5DECIMAL"))
for v, inc in ((1.23456, 0.0001), (1.2345, 0.0005), (-1.23, 0.1), (100.0, 0.25), (100.1, 0.25), (0.3, 0.1)):
    t(f"round_down({v},{inc})", lambda: round_down(v, inc))
    t(f"round_up({v},{inc})", lambda: round_up(v, inc))
eu = TestInstrumentProvider.default_fx_ccy("EUR/USD")
jp = TestInstrumentProvider.default_fx_ccy("USD/JPY")
print("fx schemes", eu.tick_scheme_name, jp.tick_scheme_name)
t("eu bid", lambda: eu.next_bid_price(1.234567, 2))
t("jp ask", lambda: jp.next_ask_price(150.1234, 2))
t("eu bid list", lambda: eu.next_bid_prices(1.234567, 3))
t("eu ask list", lambda: eu.next_ask_prices(1.234567, 3))
t("jp bid list", lambda: jp.next_bid_prices(150.1234))

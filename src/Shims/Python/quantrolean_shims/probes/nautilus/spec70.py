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
"""black-box probe, part 70: the TOPIX100 tiers, tiered defaults and checks, the trimming line, instrument tick lists,
the registry at instrument construction (argv[1] = site)"""
import sys

import numpy as np

sys.path.insert(0, sys.argv[1])

from nautilus_trader.model.objects import Price  # noqa: E402
from nautilus_trader.model.tick_scheme import TOPIX100_TICK_SCHEME, FixedTickScheme, TieredTickScheme  # noqa: E402
from nautilus_trader.model.tick_scheme import get_tick_scheme  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402


def t(label, fn):
    try:
        r = fn()
        print(label, "->", repr(r), type(r).__name__, flush=True)
    except Exception as ex:  # noqa: BLE001
        print(label, "!", type(ex).__name__, ex, flush=True)


ticks = [float(x) for x in TOPIX100_TICK_SCHEME.ticks]
start = 0
seg = []
for i in range(1, len(ticks)):
    step = round(ticks[i] - ticks[i - 1], 6)
    if not seg or seg[-1][2] != step:
        seg.append([ticks[i - 1], None, step, 0])
    seg[-1][1] = ticks[i]
    seg[-1][3] += 1
for s in seg:
    print("topix seg", s)
print("topix types", type(TOPIX100_TICK_SCHEME.ticks[0]).__name__, TOPIX100_TICK_SCHEME.ticks[0].precision,
      TOPIX100_TICK_SCHEME.min_price, TOPIX100_TICK_SCHEME.max_price)
t("default max", lambda: len(TieredTickScheme("D", [(0.0, 1000.0, 1.0)], 2).ticks))
t("max+1 finite", lambda: len(TieredTickScheme("E", [(1.0, 4.5, 1.0)], 2, 3).ticks))
t("inf tier small", lambda: [float(x) for x in TieredTickScheme("F", [(1.0, np.inf, 1.0)], 2, 3).ticks])
t("overlap", lambda: [float(x) for x in TieredTickScheme("G", [(1.0, 2.0, 0.5), (1.5, 3.0, 0.5)], 2).ticks])
t("gap", lambda: [float(x) for x in TieredTickScheme("H", [(1.0, 2.0, 0.5), (3.0, 4.0, 0.5)], 2).ticks])
t("unsorted", lambda: [float(x) for x in TieredTickScheme("I", [(3.0, 4.0, 0.5), (1.0, 2.0, 0.5)], 2).ticks])
t("step 0", lambda: TieredTickScheme("J", [(1.0, 2.0, 0.0)], 2))
t("step neg", lambda: TieredTickScheme("K", [(1.0, 2.0, -0.5)], 2))
t("step big", lambda: [float(x) for x in TieredTickScheme("L", [(1.0, 2.0, 5.0)], 2).ticks])
t("equal", lambda: TieredTickScheme("M", [(1.0, 1.0, 0.5)], 2))
t("empty", lambda: TieredTickScheme("N", [], 2))
t("triple", lambda: TieredTickScheme("O", [(1.0, 2.0)], 2))
t("prec 0", lambda: [str(x) for x in TieredTickScheme("P", [(1.0, 3.0, 0.5)], 0).ticks])
t("name none", lambda: TieredTickScheme(None, [(1.0, 3.0, 0.5)], 2).name)
t("fixed inc price", lambda: FixedTickScheme("Q", 2, Price.from_str("0.05"), Price.from_str("1.00"),
                                             Price.from_str("0.05")).increment)
t("fixed inc type", lambda: type(FixedTickScheme("R", 2, Price.from_str("0.05"), Price.from_str("1.00")).increment))
t("fixed min > max", lambda: FixedTickScheme("S", 2, Price.from_str("2.00"), Price.from_str("1.00")))
t("fixed prec mismatch", lambda: FixedTickScheme("T", 3, Price.from_str("0.05"), Price.from_str("1.00")))
t("fixed int value", lambda: FixedTickScheme("U", 2, Price.from_str("0.05"), Price.from_str("1.00")).next_bid_price(1))
t("fixed Price value", lambda: FixedTickScheme("V", 2, Price.from_str("0.05"),
                                               Price.from_str("1.00")).next_bid_price(Price.from_str("0.57")))
t("tier Price value", lambda: TOPIX100_TICK_SCHEME.next_bid_price(Price.from_str("1.23")))
t("fixed neg n", lambda: get_tick_scheme("FOREX_5DECIMAL").next_bid_price(1.23456, -2))
t("tier neg n", lambda: TOPIX100_TICK_SCHEME.next_ask_price(1.23, -2))
eu = TestInstrumentProvider.default_fx_ccy("EUR/USD")
t("eu bids near min", lambda: eu.next_bid_prices(0.00003, 5))
t("eu asks near max", lambda: eu.next_ask_prices(9.99997, 5))
t("eu bids 0", lambda: eu.next_bid_prices(1.2, 0))
t("eu bid none", lambda: eu.next_bid_price(0.0))
t("eu asks default", lambda: len(eu.next_ask_prices(1.2)))
t("eu bids kw", lambda: eu.next_bid_prices(value=1.2, num_ticks=2))
for name in ("AUD/USD", "USD/JPY", "EUR/JPY", "GBP/USD", "USD/CHF", "EUR/GBP"):
    i = TestInstrumentProvider.default_fx_ccy(name)
    print("fx", name, i.tick_scheme_name, i.price_precision)
for fn in ("btcusdt_binance", "ethusdt_binance", "equity", "es_future", "aapl_option", "audusd_cfd" if hasattr(
        TestInstrumentProvider, "audusd_cfd") else "equity"):
    try:
        i = getattr(TestInstrumentProvider, fn)() if fn != "es_future" else TestInstrumentProvider.es_future(2025, 3)
        print("kit", fn, i.tick_scheme_name)
    except Exception as ex:  # noqa: BLE001
        print("kit", fn, "!", type(ex).__name__, ex)
TieredTickScheme("W", [(1.0, 9.0, 1.0)], 2, 3)
print("after trim", flush=True)

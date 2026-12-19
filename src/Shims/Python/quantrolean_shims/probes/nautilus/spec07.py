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
"""black-box probe, part 7: the instruments the corpus worker and the corpus use"""
import sys
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402,F401

from nautilus_trader.model.currencies import USD, USDT, EUR, JPY  # noqa: E402,F401
from nautilus_trader.model.identifiers import InstrumentId, Venue, Symbol  # noqa: E402,F401
from nautilus_trader.model.instruments import (Instrument, CurrencyPair, Equity, CryptoPerpetual,  # noqa: E402,F401
                                               FuturesContract)
from nautilus_trader.model.objects import Price, Quantity  # noqa: E402,F401
from nautilus_trader.test_kit.providers import TestInstrumentProvider as P  # noqa: E402

FX = P.default_fx_ccy("EUR/USD")
JP = P.default_fx_ccy("USD/JPY")
XAU = P.default_fx_ccy("XAU/USD")
EQ = P.equity("AAPL", "XNAS")
EQ2 = P.equity()
BTC = P.btcusdt_binance()
ETH = P.ethusdt_binance()
PERP = P.btcusdt_perp_binance()
for name in ("FX", "JP", "XAU", "EQ", "EQ2", "BTC", "ETH", "PERP"):
    inst = globals()[name]
    print(name, type(inst).__name__, type(inst).to_dict(inst))
print("Instrument members:", ", ".join(n for n in dir(FX) if not n.startswith("_")))
print("Equity members:", ", ".join(n for n in dir(EQ) if not n.startswith("_")))
print("providers:", ", ".join(n for n in dir(P) if not n.startswith("_")))
EXPRS = r"""
FX.make_price(1.123456)
FX.make_price(1.123455)
FX.make_price(1.123445)
FX.make_price(Decimal("1.123455"))
FX.make_price("1.1")
FX.make_qty(1234.5)
FX.make_qty(1234.4)
FX.make_qty(0.4)
FX.make_qty(0.5)
FX.make_qty(1234.5, round_down=True)
FX.make_qty(Decimal("100.7"))
FX.make_qty(-5)
BTC.make_qty(0.1234567)
BTC.make_qty(0.1234565)
BTC.make_price(50000.123)
EQ.make_price(150.123)
EQ.make_qty(10.6)
FX.notional_value(Quantity.from_int(100000), Price.from_str("1.10000"))
JP.notional_value(Quantity.from_int(100000), Price.from_str("150.000"))
JP.notional_value(Quantity.from_int(100000), Price.from_str("150.000"), use_quote_for_inverse=True)
PERP.notional_value(Quantity.from_str("1.000"), Price.from_str("50000.0"))
EQ.notional_value(Quantity.from_int(10), Price.from_str("150.00"))
FX.get_cost_currency()
JP.get_cost_currency()
PERP.get_cost_currency()
FX.get_base_currency()
EQ.get_base_currency()
FX.get_settlement_currency()
FX.is_inverse
PERP.is_inverse
FX.multiplier
EQ.multiplier
FX.lot_size
EQ.lot_size
BTC.lot_size
FX.price_increment
FX.size_increment
FX.min_quantity
FX.max_quantity
FX.min_notional
FX.min_price
FX.margin_init
FX.margin_maint
EQ.margin_init
BTC.margin_init
PERP.margin_init
EQ.maker_fee
EQ.taker_fee
BTC.maker_fee
BTC.taker_fee
PERP.maker_fee
PERP.taker_fee
FX.symbol
FX.venue
FX.raw_symbol
FX.asset_class
FX.instrument_class
EQ.instrument_class
PERP.instrument_class
FX.ts_event
FX.info
FX == P.default_fx_ccy("EUR/USD")
hash(FX) == hash(P.default_fx_ccy("EUR/USD"))
repr(FX)
str(FX)
repr(EQ)
P.default_fx_ccy("EUR/USD", Venue("IDEALPRO")).id
P.default_fx_ccy("GBP/JPY").price_precision
P.default_fx_ccy("XAG/USD").price_precision
P.default_fx_ccy("EURUSD")
P.equity("SPY").id
P.equity("SPY", "ARCA").id
P.equity(symbol="SPY", venue="ARCA").id
P.es_future
P.aapl_equity().id
P.audusd_cfd
"""


def show(expr):
    try:
        v = eval(expr)
        print(f"{expr[:110]} -> {v!r}"[:900])
    except Exception as e:  # noqa: BLE001
        print(f"{expr[:110]} -> !{type(e).__name__}: {e}"[:600])


for line in EXPRS.strip().splitlines():
    show(line)

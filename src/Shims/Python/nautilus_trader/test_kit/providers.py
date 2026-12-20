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
"""nautilus_trader.test_kit.providers: TestInstrumentProvider with the instrument values measured on
nautilus_trader 1.231 (to_dict of each, field by field)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ..model.enums import AssetClass, OptionKind
from ..model.identifiers import InstrumentId, Symbol, Venue
from ..model.instruments import (BettingInstrument, BinaryOption, Cfd, Commodity, CryptoFuture, CryptoOption,
                                 CryptoPerpetual, CurrencyPair, Equity, FuturesContract, FuturesSpread,
                                 IndexInstrument, OptionContract, OptionSpread, SyntheticInstrument)
from ..model.objects import Currency, Money, Price, Quantity

_MONTH_CODES = "FGHJKMNQUVXZ"


def _crypto_pair(symbol, base, quote, venue, pp, sp, max_qty, max_price, min_price, margin_init, margin_maint, fee):
    inc = Quantity.from_raw(10 ** (9 - sp), sp)
    return CurrencyPair(InstrumentId(Symbol(symbol), Venue(venue)), Symbol(symbol), Currency.from_str(base),
                        Currency.from_str(quote), pp, sp, Price.from_raw(10 ** (9 - pp), pp), inc, 0, 0,
                        Quantity.from_int(1), None, Quantity(float(max_qty), sp), inc, None,
                        Money(10, Currency.from_str(quote)), Price(float(max_price), pp), Price(float(min_price), pp),
                        Decimal(margin_init), Decimal(margin_maint), Decimal(fee), Decimal(fee))


def _perp(symbol, base, quote, venue, pp, sp, max_qty, max_price, min_price, margin_init, margin_maint, maker, taker):
    inc = Quantity.from_raw(10 ** (9 - sp), sp)
    return CryptoPerpetual(InstrumentId(Symbol(f"{symbol}-PERP"), Venue(venue)), Symbol(symbol),
                           Currency.from_str(base), Currency.from_str(quote), Currency.from_str(quote), False, pp, sp,
                           Price.from_raw(10 ** (9 - pp), pp), inc, 1646199312128000000, 1646199342953849862,
                           Quantity.from_int(1), Quantity.from_int(1), Quantity(float(max_qty), sp), inc, None,
                           Money(10, Currency.from_str(quote)), Price.from_str(max_price), Price.from_str(min_price),
                           Decimal(margin_init), Decimal(margin_maint), Decimal(maker), Decimal(taker))


def _ns(dt: datetime) -> int:
    return int(dt.timestamp()) * 1_000_000_000


def _third_friday(year: int, month: int) -> datetime:
    first = datetime(year, month, 1, tzinfo=timezone.utc)
    return first + timedelta(days=(4 - first.weekday()) % 7 + 14)


class TestInstrumentProvider:
    """instruments for tests and backtests"""

    @staticmethod
    def default_fx_ccy(symbol: str, venue: Venue | None = None) -> CurrencyPair:
        """lot 1000, quantity 1000 .. 10000000, notional 1000.00 .. 50000000.00 USD, margin 0.03, fees 0.00002;
        price precision 3 for a JPY quote, else 5 (measured)"""
        venue = venue or Venue("SIM")
        base, quote = (symbol.split("/") if "/" in symbol else (symbol[:3], symbol[-3:]))
        pp = 3 if quote == "JPY" else 5
        usd = Currency.from_str("USD")
        return CurrencyPair(InstrumentId(Symbol(symbol), venue), Symbol(symbol), Currency.from_str(base),
                            Currency.from_str(quote), pp, 0, Price.from_raw(10 ** (9 - pp), pp), Quantity.from_int(1),
                            0, 0, Quantity.from_int(1), Quantity.from_int(1000), Quantity.from_int(10_000_000),
                            Quantity.from_int(1000), Money(50_000_000, usd), Money(1000, usd), None, None,
                            Decimal("0.03"), Decimal("0.03"), Decimal("0.00002"), Decimal("0.00002"),
                            "FOREX_3DECIMAL" if pp == 3 else "FOREX_5DECIMAL")

    @staticmethod
    def equity(symbol: str = "AAPL", venue: str = "XNAS") -> Equity:
        return Equity(InstrumentId(Symbol(symbol), Venue(venue)), Symbol(symbol), Currency.from_str("USD"), 2,
                      Price.from_str("0.01"), Quantity.from_int(100), 0, 0, isin="US0378331005")

    @staticmethod
    def btcusdt_binance() -> CurrencyPair:
        return _crypto_pair("BTCUSDT", "BTC", "USDT", "BINANCE", 2, 6, "9000", "1000000", "0.01", "0", "0", "0.001")

    @staticmethod
    def ethusdt_binance() -> CurrencyPair:
        return _crypto_pair("ETHUSDT", "ETH", "USDT", "BINANCE", 2, 5, "9000", "1000000", "0.01", "1.00", "0.35",
                            "0.0001")

    @staticmethod
    def adausdt_binance() -> CurrencyPair:
        return _crypto_pair("ADAUSDT", "ADA", "USDT", "BINANCE", 4, 1, "90000000", "1000", "0.0001", "0", "0",
                            "0.001")

    @staticmethod
    def adabtc_binance() -> CurrencyPair:
        return _crypto_pair("ADABTC", "ADA", "BTC", "BINANCE", 8, 0, "90000000", "1000", "0.00000001", "0", "0",
                            "0.001")

    @staticmethod
    def btcusdt_perp_binance() -> CryptoPerpetual:
        return _perp("BTCUSDT", "BTC", "USDT", "BINANCE", 1, 3, "1000", "809484.0", "261.1", "0.0500", "0.0250",
                     "0.000200", "0.000180")

    @staticmethod
    def ethusdt_perp_binance() -> CryptoPerpetual:
        return _perp("ETHUSDT", "ETH", "USDT", "BINANCE", 2, 3, "10000", "152588.43", "29.91", "1.00", "0.35",
                     "0.0002", "0.0004")

    @staticmethod
    def audusd_cfd() -> Cfd:
        return Cfd(InstrumentId(Symbol("AUDUSD"), Venue("OANDA")), Symbol("AUD/USD"), AssetClass.FX,
                   Currency.from_str("USD"), 5, 0, Price.from_str("0.00001"), Quantity.from_int(1), 0, 0,
                   Currency.from_str("AUD"), Quantity.from_int(1000), margin_init=Decimal("0.03"),
                   margin_maint=Decimal("0.03"), maker_fee=Decimal("0.00002"), taker_fee=Decimal("0.00002"))

    @staticmethod
    def es_future(expiry_year: int, expiry_month: int, venue: Venue | None = None) -> FuturesContract:
        """expires on the third Friday of the month at 14:30 UTC, activates two weeks after the third Friday 30
        months earlier at 21:30 UTC (measured for 2023-09, 2024-03, 2024-12, 2025-06)"""
        venue = venue or Venue("GLBX")
        sym = f"ES{_MONTH_CODES[expiry_month - 1]}{expiry_year % 10}"
        exp = _third_friday(expiry_year, expiry_month).replace(hour=14, minute=30)
        m0 = expiry_year * 12 + expiry_month - 1 - 30
        act = (_third_friday(m0 // 12, m0 % 12 + 1) - timedelta(days=14)).replace(hour=21, minute=30)
        return FuturesContract(InstrumentId(Symbol(sym), venue), Symbol(sym), AssetClass.INDEX,
                               Currency.from_str("USD"), 2, Price.from_str("0.25"), Quantity.from_int(1),
                               Quantity.from_int(1), "ES", _ns(act), _ns(exp), _ns(act), _ns(act), exchange="XCME")

    @staticmethod
    def future(symbol: str = "ESZ1", underlying: str = "ES", venue: str = "GLBX",
               exchange: str = "XCME") -> FuturesContract:
        return FuturesContract(InstrumentId(Symbol(symbol), Venue(venue)), Symbol(symbol), AssetClass.INDEX,
                               Currency.from_str("USD"), 2, Price.from_str("0.01"), Quantity.from_int(1),
                               Quantity.from_int(1), underlying, 1616160600000000000, 1639751400000000000,
                               1638133151389539971, 1638316800000000000, exchange=exchange)

    @staticmethod
    def index_instrument(symbol: str = "SPX", venue: str = "CBOE") -> IndexInstrument:
        return IndexInstrument(InstrumentId(Symbol(symbol), Venue(venue)), currency="USD", price_precision=2)

    @staticmethod
    def commodity(symbol: str = "XAUUSD", venue: str = "SIM") -> Commodity:
        return Commodity(InstrumentId(Symbol(symbol), Venue(venue)), currency="USD", price_precision=2)

    @staticmethod
    def btcusdt_future_binance(expiry=None) -> CryptoFuture:
        return CryptoFuture(InstrumentId(Symbol("BTCUSDT_220325"), Venue("BINANCE")), currency="USDT",
                            price_precision=2, size_precision=6, base_currency="BTC", settlement_currency="USDT")

    @staticmethod
    def crypto_option() -> CryptoOption:
        return CryptoOption(InstrumentId(Symbol("BTC-13JAN23-16000-P"), Venue("DERIBIT")), currency="USD",
                            price_precision=2, size_precision=1)

    @staticmethod
    def aapl_option() -> OptionContract:
        # measured (spec54): the original's test option
        return OptionContract(InstrumentId(Symbol("AAPL211217C00150000"), Venue("OPRA")),
                              Symbol("AAPL211217C00150000"), AssetClass.EQUITY, Currency.from_str("USD"), 2,
                              Price.from_str("0.01"), Quantity.from_int(100), Quantity.from_int(1), "AAPL",
                              OptionKind.CALL, Price.from_str("149.00"), 1631836800000000000, 1639699200000000000,
                              0, 0, exchange="GMNI")

    @staticmethod
    def option_spread() -> OptionSpread:
        return OptionSpread(InstrumentId(Symbol("UD:U$: GN 2534559"), Venue("XCME")), currency="USD",
                            price_precision=2)

    @staticmethod
    def futures_spread() -> FuturesSpread:
        return FuturesSpread(InstrumentId(Symbol("ESM4-ESU4"), Venue("GLBX")), currency="USD", price_precision=2)

    @staticmethod
    def binary_option() -> BinaryOption:
        # [BINARY-OPTION] measured: the original's test instrument, a POLYMARKET market token
        sym = ("0x12a0cb60174abc437bf1178367c72d11f069e1a3add20b148fb0ab4279b772b2-"
               "92544998123698303655208967887569360731013655782348975589292031774495159624905")
        return BinaryOption(InstrumentId(Symbol(sym), Venue("POLYMARKET")), Symbol(sym), AssetClass.ALTERNATIVE,
                            Currency.from_str("USDC"), 3, 2, Price.from_str("0.001"), Quantity.from_str("0.01"), 0,
                            1704067200000000000, 0, 0, min_quantity=Quantity.from_int(5), maker_fee=Decimal(0),
                            taker_fee=Decimal(0), outcome="Yes",
                            description="Will the outcome of this market be 'Yes'?")

    @staticmethod
    def betting_instrument(venue: str | None = None) -> BettingInstrument:
        return BettingInstrument(InstrumentId(Symbol("1-123456789"), Venue(venue or "BETFAIR")), currency="GBP",
                                 price_precision=2, size_precision=2)

    @staticmethod
    def synthetic_instrument() -> SyntheticInstrument:
        return SyntheticInstrument(Symbol("BTC-ETH"), 8,
                                   [InstrumentId.from_str("BTCUSDT.BINANCE"), InstrumentId.from_str("ETHUSDT.BINANCE")],
                                   "(BTCUSDT.BINANCE + ETHUSDT.BINANCE) / 2")

    @staticmethod
    def xbtusd_bitmex() -> CryptoPerpetual:
        return CryptoPerpetual(InstrumentId(Symbol("BTC/USD"), Venue("BITMEX")), Symbol("XBTUSD"),
                               Currency.from_str("BTC"), Currency.from_str("USD"), Currency.from_str("BTC"), True, 1,
                               0, Price.from_str("0.5"), Quantity.from_int(1), 0, 0, margin_init=Decimal("0.01"),
                               margin_maint=Decimal("0.0035"), maker_fee=Decimal("-0.00025"),
                               taker_fee=Decimal("0.00075"))

    @staticmethod
    def ethusd_bitmex() -> CryptoPerpetual:
        return CryptoPerpetual(InstrumentId(Symbol("ETH/USD"), Venue("BITMEX")), Symbol("ETHUSD"),
                               Currency.from_str("ETH"), Currency.from_str("USD"), Currency.from_str("ETH"), True, 2,
                               0, Price.from_str("0.05"), Quantity.from_int(1), 0, 0, margin_init=Decimal("0.02"),
                               margin_maint=Decimal("0.007"), maker_fee=Decimal("-0.00025"),
                               taker_fee=Decimal("0.00075"))

    @staticmethod
    def xrpusdt_linear_bybit() -> CryptoPerpetual:
        return _perp("XRPUSDT", "XRP", "USDT", "BYBIT", 4, 1, "1000000", "199.9998", "0.0001", "0.1", "0.1",
                     "0.0001", "0.0006")

    @staticmethod
    def onethousandrats_perp_binance() -> CryptoPerpetual:
        return _perp("1000RATSUSDT", "1000RATS", "USDT", "BINANCE", 5, 0, "10000000", "200", "0.00001", "0.05",
                     "0.025", "0.0002", "0.0005")

    @staticmethod
    def eurusd_future(expiry_year: int = 2024, expiry_month: int = 3, venue_name: str = "GLBX") -> FuturesContract:
        sym = f"6E{_MONTH_CODES[expiry_month - 1]}{expiry_year % 10}"
        exp = _third_friday(expiry_year, expiry_month).replace(hour=14, minute=30)
        return FuturesContract(InstrumentId(Symbol(sym), Venue(venue_name)), Symbol(sym), AssetClass.FX,
                               Currency.from_str("USD"), 5, Price.from_str("0.00005"), Quantity.from_int(125000),
                               Quantity.from_int(1), "EUR", 0, _ns(exp), 0, 0, exchange="XCME")


class TestDataProvider:
    """the original reads bundled test data files; the corpus runs bring their own data"""

    def __init__(self, *args, **kwargs):
        raise FileNotFoundError("QuantroLean's nautilus_trader carries no bundled test data")


class TestDataGenerator:
    """[DATA-GENERATOR] measured on the original (19.12.2026): generate_monotonic_bars returns first_bar itself and
    bar_count - 1 bars after it, each one time_change_nanos later (ts_event and ts_init) with all four prices
    price_change_ticks price increments above (below with increasing_series=False) the bar before, the same volume"""

    @staticmethod
    def generate_monotonic_bars(instrument, first_bar, bar_count: int = 20, time_change_nanos: int = 60_000_000_000,
                                price_change_ticks: int = 10, increasing_series: bool = True) -> list:
        from ..model.data import Bar
        step = (1 if increasing_series else -1) * int(price_change_ticks) * instrument.price_increment.raw
        bars = [first_bar]
        prev = first_bar
        for _ in range(int(bar_count) - 1):
            moved = [Price.from_raw(p.raw + step, p.precision) for p in (prev.open, prev.high, prev.low, prev.close)]
            prev = Bar(prev.bar_type, *moved, prev.volume, prev.ts_event + int(time_change_nanos),
                       prev.ts_init + int(time_change_nanos))
            bars.append(prev)
        return bars

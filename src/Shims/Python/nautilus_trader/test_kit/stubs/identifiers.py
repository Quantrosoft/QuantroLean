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
"""nautilus_trader.test_kit.stubs.identifiers: TestIdStubs, fixed identifiers for tests.

[TEST-ID-STUBS] measured (spec85): every member is a static method without arguments returning a new object each
call, except client_order_id / order_list_id, which take a counter (default 1) as the last part of the id;
betting_instrument_id needs the betfair parser, which the shim does not have (ModuleNotFoundError, as the original
without it)."""
from ...core.uuid import UUID4
from ...model.identifiers import (AccountId, ClientOrderId, InstrumentId, OrderListId, PositionId, StrategyId, Symbol,
                                  TradeId, TraderId, Venue, VenueOrderId)

__all__ = ["AccountId", "ClientOrderId", "InstrumentId", "OrderListId", "PositionId", "StrategyId", "Symbol",
           "TestIdStubs", "TradeId", "TraderId", "UUID4", "Venue", "VenueOrderId"]


class TestIdStubs:
    @staticmethod
    def uuid() -> UUID4:
        return UUID4.from_str("2d89666b-1a1e-4a75-b193-4eb3b454c757")

    @staticmethod
    def trader_id() -> TraderId:
        return TraderId("TESTER-000")

    @staticmethod
    def account_id() -> AccountId:
        return AccountId("SIM-000")

    @staticmethod
    def strategy_id() -> StrategyId:
        return StrategyId("S-001")

    @staticmethod
    def client_order_id(counter: int = 1) -> ClientOrderId:
        return ClientOrderId(f"O-20210410-022422-001-001-{counter}")

    @staticmethod
    def order_list_id(counter: int = 1) -> OrderListId:
        return OrderListId(f"OL-20210410-022422-001-001-{counter}")

    @staticmethod
    def venue_order_id() -> VenueOrderId:
        return VenueOrderId("1")

    @staticmethod
    def trade_id() -> TradeId:
        return TradeId("1")

    @staticmethod
    def position_id() -> PositionId:
        return PositionId("001")

    @staticmethod
    def position_id_long() -> PositionId:
        return PositionId("001-LONG")

    @staticmethod
    def position_id_short() -> PositionId:
        return PositionId("001-SHORT")

    @staticmethod
    def position_id_both() -> PositionId:
        return PositionId("001-BOTH")

    @staticmethod
    def synthetic_id() -> InstrumentId:
        return InstrumentId.from_str("BTC-ETH.SYNTH")

    @staticmethod
    def audusd_id() -> InstrumentId:
        return InstrumentId.from_str("AUD/USD.SIM")

    @staticmethod
    def audusd_idealpro_id() -> InstrumentId:
        return InstrumentId.from_str("AUD/USD.IDEALPRO")

    @staticmethod
    def gbpusd_id() -> InstrumentId:
        return InstrumentId.from_str("GBP/USD.SIM")

    @staticmethod
    def usdjpy_id() -> InstrumentId:
        return InstrumentId.from_str("USD/JPY.SIM")

    @staticmethod
    def btcusdt_binance_id() -> InstrumentId:
        return InstrumentId.from_str("BTCUSDT.BINANCE")

    @staticmethod
    def btcusdt_perp_binance_id() -> InstrumentId:
        return InstrumentId.from_str("BTCUSDT-PERP.BINANCE")

    @staticmethod
    def ethusdt_binance_id() -> InstrumentId:
        return InstrumentId.from_str("ETHUSDT.BINANCE")

    @staticmethod
    def ethusdt_perp_binance_id() -> InstrumentId:
        return InstrumentId.from_str("ETHUSDT-PERP.BINANCE")

    @staticmethod
    def adabtc_binance_id() -> InstrumentId:
        return InstrumentId.from_str("ADABTC.BINANCE")

    @staticmethod
    def aapl_xnas_id() -> InstrumentId:
        return InstrumentId.from_str("AAPL.XNAS")

    @staticmethod
    def msft_xnas_id() -> InstrumentId:
        return InstrumentId.from_str("MSFT.XNAS")

    @staticmethod
    def betting_instrument_id() -> InstrumentId:
        raise ModuleNotFoundError("No module named 'betfair_parser'", name="betfair_parser")

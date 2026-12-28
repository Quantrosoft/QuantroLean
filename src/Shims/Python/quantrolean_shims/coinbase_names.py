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
"""coinbase_names.py: Coinbase on the account of exchange.py: the client of its advanced trading (coinbase.rest.RESTClient, coinbase.websocket.WSClient), the
client of its exchange before it (cbpro, gdax, coinbasepro: PublicClient, AuthenticatedClient, WebsocketClient), the prices of coinbase.wallet.client and
the same three asked at their addresses or over a socket of the program's own.

[ONE-CURRENCY] A product is priced in dollars whatever its second name says (BTC-USD, BTC-USDC, BTC-EUR); the money stands in the one account the program's
text names most.
[SAID] An answer of the newer client is read by name, by key or as a dict, as the client's own objects are.
[FUTURES] A contract of the futures house (BIT-29JAN27-CDE, BIP-20DEC30-CDE) is so much of its coin (`CODES`, from the public list of 28.12.2026), a perpetual
(BTC-PERP-INTX) one coin; an order for either makes the account one that trades on margin.
[PENDING] The older exchange answers a new order before it is filled: the fill stands in what is asked afterwards."""
from __future__ import annotations

import asyncio
import collections
import datetime
import json
import math
import re
import threading
import time
import types
import urllib.parse
import uuid

import numpy as np

from . import binance_names, exchange as ex
from .bybit_names import number, show, true
from .venue_names import Refusal, Venue, at

UTC = datetime.timezone.utc
CASH = ("USD", "USDC", "USDT", "EUR", "GBP", "DAI")
FRAMES = {"ONE_MINUTE": 60, "FIVE_MINUTE": 300, "FIFTEEN_MINUTE": 900, "THIRTY_MINUTE": 1800, "ONE_HOUR": 3600, "TWO_HOUR": 7200, "FOUR_HOUR": 14400, "SIX_HOUR": 21600, "ONE_DAY": 86400}
CODES = {"BIP": ("BTC", 0.01), "BIT": ("BTC", 0.01), "ETP": ("ETH", 0.1), "ET": ("ETH", 0.1), "SLP": ("SOL", 5.0), "SOL": ("SOL", 5.0), "XPP": ("XRP", 500.0), "XRP": ("XRP", 500.0), "LCP": ("LTC", 5.0), "LC": ("LTC", 5.0),
         "BCP": ("BCH", 1.0), "BCH": ("BCH", 1.0), "AVP": ("AVAX", 10.0), "AVA": ("AVAX", 10.0), "DOP": ("DOGE", 5000.0), "DOG": ("DOGE", 5000.0), "POP": ("DOT", 100.0), "DOT": ("DOT", 100.0), "ADP": ("ADA", 1000.0),
         "ADA": ("ADA", 1000.0), "LNP": ("LINK", 50.0), "LNK": ("LINK", 50.0), "BNB": ("BNB", 1.0), "BNF": ("BNB", 1.0)}       # by turns the one that runs on and the monthly one


class Said(dict):
    """[SAID]"""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:        # programs ask hasattr(answer, "error_response")
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        self[name] = value

    def to_dict(self):
        return {k: plain(v) for k, v in self.items()}


def plain(x):
    return x.to_dict() if isinstance(x, Said) else [plain(y) for y in x] if isinstance(x, list) else x


def said(x):
    return Said({k: said(v) for k, v in x.items()}) if isinstance(x, dict) else [said(y) for y in x] if isinstance(x, list) else x


class Coinbase(Venue):
    """what both generations share"""
    WORDS = {"balance": ("INSUFFICIENT_FUND", "Insufficient balance in source account"), "quantity": ("INVALID_SIZE", "Order size is not valid"), "price": ("INVALID_LIMIT_PRICE", "The limit price is not valid"),
             "symbol": ("UNKNOWN_PRODUCT_ID", "ProductID is invalid"), "reduce": ("INSUFFICIENT_FUND", "Insufficient balance in source account"), "trigger": ("INVALID_STOP_PRICE", "The stop price is not valid"), "order": ("NOT_FOUND", "order not found")}

    @staticmethod
    def name(symbol) -> str:
        coin, _, cash = str(symbol or "").upper().replace("/", "-").partition("-")
        if cash.endswith("CDE") or cash.startswith("PERP"):
            return (CODES.get(coin, (coin, 1))[0] if cash.endswith("CDE") else coin) + "USD"
        return coin + ("USD" if cash in CASH else cash)

    @staticmethod
    def on_margin(product) -> bool:
        """[FUTURES]"""
        return bool(re.search(r"-CDE$|-PERP", str(product).upper()))

    def lot(self, symbol) -> float:
        code, _, kind = str(symbol).upper().partition("-")
        return CODES.get(code, ("", 1.0))[1] if kind.endswith("CDE") else 1.0

    def cash_name(self) -> str:
        """[ONE-CURRENCY]"""
        a = self.account
        if getattr(a, "cash_said", None) is None:
            found = collections.Counter(re.findall(r"\b[A-Z0-9]{2,6}[-/](USD|USDC|EUR|GBP)\b", a.text or ""))
            a.cash_said = found.most_common(1)[0][0] if found else "USD"
        return a.cash_said

    def seen(self, product, listed=False) -> dict:
        """a product's day; `listed`: one of a list, which uses none of its markets"""
        if not listed:
            return self.day(product)
        a, m = self.account, self.account.look(self.name(product))
        k, i = int(np.searchsorted(m.t, math.ceil(a.now - 86400))), max(m.i, 0)
        first, volume = float(m.o[min(k, i)]), float(m.v[k:i].sum())
        return {"lastPrice": m.price, "openPrice": first, "highPrice": float(m.h[k:i].max(initial=m.price)), "lowPrice": float(m.l[k:i].min(initial=m.price)), "volume": volume, "quoteVolume": volume * m.price, "bid": m.price - m.tick / 2,
                "ask": m.price + m.tick / 2, "change": m.price / first - 1, "tick": m.tick, "step": m.step}

    def coins(self) -> list:
        """the coins with an account: those listed here and those the program names"""
        a = self.account
        if getattr(a, "coins_said", None) is None:
            a.coins_said = list(dict.fromkeys([c for c in ex.COINS if c + "USD" in a.available] + re.findall(r"\b([A-Z0-9]{2,6})[-/](?:USD|USDC|EUR|GBP)\b", a.text or "")))[:80]
        return [c for c in a.coins_said if c not in CASH]

    def products(self) -> list:
        return [f"{c}-{self.cash_name()}" for c in self.coins()]

    def money(self) -> dict:
        """currency -> (free, held)"""
        rows = {}
        for c, x in self.purse().items():
            c = self.cash_name() if c == "USDT" else re.sub("USD$", "", c)
            rows[c] = tuple(rows.get(c, (0.0, 0.0))[k] + x[k] for k in (0, 1))
        return rows | {c: (0.0, 0.0) for c in self.coins() if c not in rows}

    @staticmethod
    def key(*what) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_OID, "-".join(str(x) for x in what)))

    def stamp(self, t=None) -> str:
        return datetime.datetime.fromtimestamp(self.account.now if t is None else t, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def number_of(self, o) -> str:
        return self.key("order", o.id)

    def order_of(self, number_=None, tag=None) -> ex.Order:
        self.ask(("order", str(number_ or tag)))
        for o in reversed(self.account.orders.values()):
            if o.note.get("key") == str(number_) or o.id == str(number_) or tag and o.tag == str(tag) or number_ and o.tag == str(number_).replace("client:", ""):
                return o
        return self.fail("order")

    def make(self, product, way, size=None, money=None, price=None, stop=None, rising=None, **more) -> ex.Order:
        o = Venue.put(self, product, way, size, price, stop, rising, spot=not self.on_margin(product), money=money, **more)
        o.note["key"] = self.number_of(o)
        return o

    def bracket(self, product, way, size, aim, stop, tag="") -> ex.Order:
        """a target and a stop for coins that are held: one ends the other"""
        a, group, note, size = self.account, "tb" + str(self.account.number), {"asked": product, "spot": True}, (number(size) or 0.0) * self.lot(product)
        try:
            o = a.order(self.name(product), way, size, "limit", price=float(aim), group=group, tag=str(tag or ""), note=dict(note))
            if o.open:
                a.order(self.name(product), way, size, "stop", stop=float(stop), group=group, note={**note, "guard": True})
        except ex.Refused as e:
            self.fail(e.args[0], e.args[-1])
        o.note["key"] = self.number_of(o)
        self.ask()
        return o

    def candle_rows(self, product, seconds, start=None, end=None, most=300) -> list:
        """newest first: (start, open, high, low, close, volume)"""
        return self.bars(product, seconds, None if at(start) else most, at(start), at(end))[-most:][::-1]

    def spot(self, product) -> str:
        self.ask(("price", product))
        self.count(self.m(product), 60)
        return show(self.m(product).price)


# ---------------------------------------------------------------- advanced trading
class Advanced(Coinbase):
    def rules(self, p, listed=False) -> dict:
        d, coin = self.seen(p, listed), str(p).partition("-")
        if self.on_margin(p):
            coin = (self.name(p)[:-3], "-", "USD")
        last, low = show(d["lastPrice"]), "1" if p.upper().endswith("CDE") else show(d["step"])
        out = {"product_id": p, "price": last, "price_percentage_change_24h": show(d["change"] * 100), "volume_24h": show(d["volume"]), "volume_percentage_change_24h": "0", "base_increment": low, "quote_increment": show(d["tick"]), "quote_min_size": "1",
                "quote_max_size": "150000000", "base_min_size": low, "base_max_size": "3400", "base_name": coin[0], "quote_name": coin[2], "watched": False, "is_disabled": False, "new": False, "status": "online", "cancel_only": False, "limit_only": False,
                "post_only": False, "trading_disabled": False, "auction_mode": False, "product_type": "SPOT", "quote_currency_id": coin[2], "base_currency_id": coin[0], "fcm_trading_session_details": None, "mid_market_price": "", "alias": "", "alias_to": [],
                "base_display_symbol": coin[0], "quote_display_symbol": coin[2], "view_only": False, "price_increment": show(d["tick"]), "display_name": p, "product_venue": "CBE", "approximate_quote_24h_volume": show(round(d["quoteVolume"]))}
        if self.on_margin(p):
            code, _, day = p.upper().partition("-")
            own, day = day.endswith("CDE"), day.replace("-CDE", "")
            ends = datetime.datetime.strptime(day.title(), "%d%b%y").replace(hour=16, tzinfo=UTC) if own else None
            out |= {"product_type": "FUTURE", "product_venue": "FCM" if own else "INTX", "future_product_details": {
                "venue": "cde" if own else "intx", "contract_code": code, "contract_expiry": ends.strftime("%Y-%m-%dT%H:%M:%SZ") if own else None, "contract_size": show(self.lot(p)), "contract_root_unit": coin[0],
                "contract_expiry_type": "EXPIRING" if own else "PERPETUAL", "contract_expiry_timezone": "Europe/London", "risk_managed_by": "MANAGED_BY_FCM" if own else "MANAGED_BY_VENUE", "contract_display_name": p, "non_crypto": False,
                "time_to_expiry_ms": str(int((ends.timestamp() - self.account.now) * 1000)) if own else None, "perpetual_details": {"open_interest": "257840", "funding_rate": "0.000011", "funding_time": None, "max_leverage": "10"},
                "intraday_margin_rate": {"long_margin_rate": "0.1", "short_margin_rate": "0.1"}, "overnight_margin_rate": {"long_margin_rate": "0.21", "short_margin_rate": "0.21"}}}
        return out

    def contracts(self, kind=None) -> list:
        """[FUTURES] the products of both houses: the one that runs on and the next two months of each coin"""
        have, now, days = set(self.coins()), datetime.datetime.fromtimestamp(self.account.now, UTC), []
        for k in range(3):
            y, m = divmod(now.year * 12 + now.month - 1 + k, 12)
            last = datetime.date(y + m // 11, (m + 1) % 12 + 1, 1) - datetime.timedelta(1)
            last -= datetime.timedelta((last.weekday() - 4) % 7)
            if last > now.date():
                days.append(last)
        own = [f"{c}-{d.strftime('%d%b%y').upper()}-CDE" for n, (c, (coin, size)) in enumerate(CODES.items()) if coin in have for d in (days[:2] if n % 2 else [datetime.date(2030, 12, 20)])]
        return ([] if kind == "PERPETUAL" else own) + ([] if kind == "EXPIRING" else [f"{c}-PERP-INTX" for c in ex.COINS if c in have])

    def get_product(self, product_id, **k):
        return said(self.rules(product_id))

    def get_products(self, limit=None, offset=None, product_type=None, product_ids=None, contract_expiry_type=None, **k):
        self.ask("products")
        names = product_ids or (self.contracts(contract_expiry_type) if str(product_type) == "FUTURE" else self.products())
        rows = [self.rules(p, True) for p in names][int(offset or 0):][:int(limit or 1000)]
        return said({"products": rows, "num_products": len(rows)})

    def get_candles(self, product_id, start=None, end=None, granularity="ONE_HOUR", limit=None, **k):
        rows = self.candle_rows(product_id, FRAMES.get(str(granularity), 3600), start, end, min(int(limit or 350), 350))
        return said({"candles": [{"start": str(int(t)), "low": show(lo), "high": show(h), "open": show(o), "close": show(c), "volume": show(v)} for t, o, h, lo, c, v in rows]})

    def book_of(self, product_id, limit=None) -> dict:
        bids, asks = self.book(product_id, limit or 50)
        return {"product_id": product_id, "bids": [{"price": show(p), "size": show(q)} for p, q in bids], "asks": [{"price": show(p), "size": show(q)} for p, q in asks], "time": self.stamp()}

    def get_product_book(self, product_id, limit=None, **k):
        b = self.book_of(product_id, limit)
        low, high = float(b["bids"][0]["price"]), float(b["asks"][0]["price"])
        middle = show((low + high) / 2)
        return said({"pricebook": b, "last": middle, "mid_market": middle, "spread_bps": show((high - low) / low * 1e4), "spread_absolute": show(high - low)})

    def get_best_bid_ask(self, product_ids=None, **k):
        ids = [product_ids] if isinstance(product_ids, str) else product_ids
        return said({"pricebooks": [self.book_of(p, 1) for p in ids or self.products()]})

    def get_market_trades(self, product_id, limit=100, start=None, end=None, **k):
        b = self.book_of(product_id, 1)
        rows = [{"trade_id": str(t["id"]), "product_id": product_id, "price": t["price"], "size": t["qty"], "time": self.stamp(t["time"] / 1000), "side": "SELL" if t.get("isBuyerMaker") else "BUY", "bid": "", "ask": "", "exchange": "coinbase"}
                for t in self.recent_trades(product_id, min(int(limit or 100), 1000))]
        return said({"trades": rows[::-1], "best_bid": b["bids"][0]["price"], "best_ask": b["asks"][0]["price"]})

    get_public_product, get_public_products, get_public_candles, get_public_product_book, get_public_market_trades = get_product, get_products, get_candles, get_product_book, get_market_trades

    # ---- money
    def purse_row(self, c, free, held) -> dict:
        return {"uuid": self.key("account", c), "name": f"{c} Wallet", "currency": c, "available_balance": {"value": show(free), "currency": c}, "default": True, "active": True, "created_at": "2024-01-01T00:00:00Z", "updated_at": self.stamp(), "deleted_at": None,
                "type": "ACCOUNT_TYPE_FIAT" if c in ("USD", "EUR", "GBP") else "ACCOUNT_TYPE_CRYPTO", "ready": True, "hold": {"value": show(held), "currency": c}, "retail_portfolio_id": self.key("portfolio"), "platform": "ACCOUNT_PLATFORM_CONSUMER"}

    def get_accounts(self, limit=None, cursor=None, **k):
        self.ask("accounts")
        rows = [self.purse_row(c, *x) for c, x in self.money().items()]
        return said({"accounts": rows, "has_next": False, "cursor": "", "size": len(rows)})

    def get_account(self, account_uuid, **k):
        return said({"account": next((r for r in self.get_accounts()["accounts"] if account_uuid in (r["uuid"], r["currency"])), None)})

    def get_portfolios(self, *a, **k):
        self.ask()
        return said({"portfolios": [{"name": "Default", "uuid": self.key("portfolio"), "type": "DEFAULT", "deleted": False}]})

    def get_portfolio_breakdown(self, portfolio_uuid=None, **k):
        self.ask("breakdown")
        c, a = self.cash_name(), self.account
        value = lambda x: {"value": show(x), "currency": c}      # noqa: E731
        cash = sum(self.money()[c])
        spots = [{"asset": c, "account_uuid": self.key("account", c), "total_balance_fiat": cash, "total_balance_crypto": cash, "available_to_trade_fiat": self.money()[c][0], "is_cash": True, "average_entry_price": value(1), "cost_basis": value(cash), "allocation": cash / a.equity()}]
        for p in a.positions.values():
            if p.quantity:
                coin = re.sub("USD$", "", p.name)
                spots.append({"asset": coin, "account_uuid": self.key("account", coin), "total_balance_fiat": p.quantity * p.market.price, "total_balance_crypto": p.quantity, "available_to_trade_fiat": p.quantity * p.market.price, "is_cash": False,
                              "average_entry_price": value(p.average), "cost_basis": value(p.quantity * p.average), "allocation": p.quantity * p.market.price / a.equity(), "unrealized_pnl": a.profit(p)})
        return said({"breakdown": {"portfolio": self.get_portfolios()["portfolios"][0], "portfolio_balances": {"total_balance": value(a.equity()), "total_futures_balance": value(0), "total_cash_equivalent_balance": value(cash), "total_crypto_balance": value(a.equity() - cash),
                                                                                                         "futures_unrealized_pnl": value(0), "perp_unrealized_pnl": value(0)},
                                   "spot_positions": spots, "perp_positions": [], "futures_positions": []}})

    def get_transaction_summary(self, *a, **k):
        self.ask()
        return said({"total_volume": 0, "total_fees": 0, "fee_tier": {"pricing_tier": "Advanced 1", "usd_from": "0", "usd_to": "10000", "taker_fee_rate": "0.006", "maker_fee_rate": "0.004"}, "margin_rate": None, "goods_and_services_tax": None,
                     "advanced_trade_only_volume": 0, "advanced_trade_only_fees": 0, "coinbase_pro_volume": 0, "coinbase_pro_fees": 0})

    def get_api_key_permissions(self, **k):
        return said({"can_view": True, "can_trade": True, "can_transfer": False, "portfolio_uuid": self.key("portfolio"), "portfolio_type": "DEFAULT"})

    def get_unix_time(self, **k):
        self.ask()
        return said({"iso": self.stamp(), "epochSeconds": str(int(self.account.now)), "epochMillis": str(self.ms())})

    def contracts_held(self, perpetual: bool) -> list:
        a, out = self.account, []
        self.ask("positions")
        for p in [] if a.spot else a.positions.values():
            product = self.told(p)
            if p.quantity and product.upper().endswith("CDE") != perpetual:
                out.append((product, p, abs(p.quantity) / self.lot(product)))
        return out

    def list_futures_positions(self, *a, **k):
        return said({"positions": [{"product_id": s, "expiration_time": "2030-12-20T16:00:00Z", "side": "LONG" if p.quantity > 0 else "SHORT", "number_of_contracts": show(n), "current_price": show(p.market.price), "avg_entry_price": show(p.average),
                                    "unrealized_pnl": show(self.account.profit(p)), "daily_realized_pnl": "0"} for s, p, n in self.contracts_held(False)]})

    def get_futures_position(self, product_id, **k):
        return said({"position": next((r for r in self.list_futures_positions()["positions"] if r["product_id"] == product_id), None)})

    def list_perps_positions(self, *a, **k):
        value = lambda x: {"value": show(x), "currency": "USDC"}      # noqa: E731
        return said({"positions": [{"product_id": s, "symbol": s, "vwap": value(p.average), "entry_vwap": value(p.average), "position_side": "POSITION_SIDE_" + ("LONG" if p.quantity > 0 else "SHORT"), "net_size": show(math.copysign(n, p.quantity)),
                                    "leverage": show(self.account.leverage), "margin_type": "MARGIN_TYPE_CROSS", "unrealized_pnl": value(self.account.profit(p)), "mark_price": value(p.market.price), "liquidation_price": value(0),
                                    "position_notional": value(abs(p.quantity) * p.market.price)} for s, p, n in self.contracts_held(True)], "summary": {"aggregated_pnl": value(self.account.equity() - self.account.cash)}})

    def get_perps_position(self, portfolio_uuid=None, symbol=None, **k):
        return said({"position": next((r for r in self.list_perps_positions()["positions"] if r["symbol"] == symbol), None)})

    def on_margin_now(self, currency) -> dict:
        w = self.worth()
        self.ask("balance")
        return {k: {"value": show(x), "currency": currency} for k, x in {"futures_buying_power": w["free"] * self.account.leverage, "buying_power": w["free"] * self.account.leverage, "total_usd_balance": w["equity"], "total_balance": w["equity"],
                                                                         "cbi_usd_balance": 0.0, "cfm_usd_balance": w["equity"], "collateral": w["cash"], "total_open_orders_hold_amount": 0.0, "unrealized_pnl": w["equity"] - w["cash"],
                                                                         "daily_realized_pnl": 0.0, "initial_margin": w["bound"], "available_margin": w["free"], "liquidation_threshold": w["bound"] / 2, "max_withdrawal_amount": w["free"],
                                                                         "liquidation_buffer_amount": w["equity"] - w["bound"] / 2}.items()}

    def get_futures_balance_summary(self, **k):
        return said({"balance_summary": {**self.on_margin_now("USD"), "liquidation_buffer_percentage": "1000"}})

    def get_perps_portfolio_summary(self, *a, **k):
        w = self.on_margin_now("USDC")
        return said({"portfolios": [{"portfolio_uuid": self.key("portfolio"), **w}], "summary": w})

    def get_perps_portfolio_balances(self, *a, **k):
        w = self.on_margin_now("USDC")
        return said({"portfolio_balances": [{"portfolio_uuid": self.key("portfolio"), "balances": [{"asset": {"asset_id": "USDC", "asset_name": "USDC", "status": "ACTIVE", "collateral_weight": "1"}, "quantity": w["total_balance"]["value"], "hold": "0",
                                                                                              "collateral_value": w["total_balance"]["value"], "max_withdraw_amount": w["available_margin"]["value"]}]}]})

    # ---- orders
    def order_row(self, o) -> dict:
        state = "OPEN" if o.open else {"filled": "FILLED", "rejected": "FAILED"}.get(o.status, "CANCELLED")
        full, lot = o.filled * o.average, self.lot(self.told(o))
        return {"order_id": o.note.get("key") or self.number_of(o), "product_id": self.told(o), "user_id": "demo", "order_configuration": o.note.get("config") or {}, "side": "BUY" if o.side > 0 else "SELL", "client_order_id": o.tag, "status": state,
                "time_in_force": {"ioc": "IMMEDIATE_OR_CANCEL", "fok": "FILL_OR_KILL"}.get(o.tif, "GOOD_UNTIL_CANCELLED") if o.price or o.stop else "IMMEDIATE_OR_CANCEL", "created_time": self.stamp(o.created), "completion_percentage": "100" if state == "FILLED" else "0",
                "filled_size": show(o.filled / lot), "average_filled_price": show(o.average), "fee": "", "number_of_fills": str(int(o.filled > 0)), "filled_value": show(full), "pending_cancel": False, "size_in_quote": False, "total_fees": "0", "size_inclusive_of_fees": False,
                "total_value_after_fees": show(full), "trigger_status": "STOP_PENDING" if o.open and o.stop else "INVALID_ORDER_TYPE", "order_type": "STOP_LIMIT" if o.stop and o.price else "LIMIT" if o.price else "MARKET", "reject_reason": "REJECT_REASON_UNSPECIFIED",
                "settled": state == "FILLED", "product_type": "FUTURE" if self.on_margin(self.told(o)) else "SPOT", "reject_message": "", "cancel_message": "", "order_placement_source": "RETAIL_ADVANCED", "outstanding_hold_amount": "0", "is_liquidation": False, "last_fill_time": self.stamp(o.updated) if o.filled else None,
                "edit_history": [], "leverage": "", "margin_type": "UNKNOWN_MARGIN_TYPE", "retail_portfolio_id": self.key("portfolio")}

    def create_order(self, client_order_id=None, product_id=None, side=None, order_configuration=None, **k):
        config = order_configuration or {}
        kind, q = next(iter(config.items())) if config else ("market_market_ioc", {})
        q, way = dict(q or {}), 1 if str(side).upper().endswith("BUY") else -1
        base, price, stop = q.get("base_size"), q.get("limit_price"), q.get("stop_price")
        again = next((o for o in self.account.orders.values() if client_order_id and o.tag == str(client_order_id)), None)
        try:
            if again is not None:       # the same name again is the same order again
                o = again
            elif kind.startswith("trigger_bracket"):
                o = self.bracket(product_id, way, base, price, q.get("stop_trigger_price"), client_order_id)
            else:
                rising = {"STOP_DIRECTION_STOP_UP": True, "STOP_DIRECTION_STOP_DOWN": False}.get(str(q.get("stop_direction") or ""))
                tif = "ioc" if kind.endswith("ioc") else "fok" if kind.endswith("fok") else "gtc"
                o = self.make(product_id, way, base, None if number(base) else q.get("quote_size"), None if kind.startswith("market") else price, stop, rising, tif=tif, post=true(q.get("post_only")), tag=client_order_id,
                              **({"config": config}))
            o.note["config"] = config
        except Refusal as e:
            code, words = self.WORDS[e.args[0]]
            return said({"success": False, "failure_reason": "UNKNOWN_FAILURE_REASON", "order_id": "", "error_response": {"error": code, "message": words, "error_details": "", "preview_failure_reason": "PREVIEW_" + code, "new_order_failure_reason": code},
                         "order_configuration": config})
        done = {"order_id": o.note["key"], "product_id": product_id, "side": "BUY" if way > 0 else "SELL", "client_order_id": o.tag, "attached_order_id": ""}
        return said({"success": True, "failure_reason": "UNKNOWN_FAILURE_REASON", "order_id": o.note["key"], "success_response": done, "order_configuration": config})

    def preview_order(self, product_id=None, side=None, order_configuration=None, **k):
        q = next(iter((order_configuration or {}).values()), {}) or {}
        d, way = self.day(product_id), 1 if str(side).upper() == "BUY" else -1
        price = number(q.get("limit_price")) or (d["ask"] if way > 0 else d["bid"])
        base = number(q.get("base_size")) or (number(q.get("quote_size")) or 0.0) / price
        money = self.money()
        short = base * price > money[self.cash_name()][0] * (1 + 1e-9) if way > 0 else base > money.get(str(product_id).split("-")[0], (0, 0))[0] * (1 + 1e-9)
        return said({"order_total": show(base * price), "commission_total": "0", "errs": ["PREVIEW_INSUFFICIENT_FUND"] if short else [], "warning": [], "quote_size": show(base * price), "base_size": show(base), "best_bid": show(d["bid"]), "best_ask": show(d["ask"]),
                     "is_max": False, "order_margin_total": "0", "leverage": "0", "long_leverage": "0", "short_leverage": "0", "slippage": "0", "preview_id": self.key("preview", self.account.now), "average_filled_price": show(price)})

    def get_order(self, order_id, **k):
        return said({"order": self.order_row(self.order_of(order_id))})

    def list_orders(self, order_ids=None, product_ids=None, product_id=None, order_status=None, limit=None, start_date=None, end_date=None, order_side=None, order_types=None, **k):
        self.ask("orders")
        many = lambda x: [x] if isinstance(x, str) else list(x or [])      # noqa: E731
        rows = [self.order_row(o) for o in reversed(self.account.orders.values()) if o.status != "held" and not o.note.get("guard")]
        wanted, names, ids, sides = many(order_status), {self.name(p) for p in many(product_ids) + many(product_id)}, many(order_ids), many(order_side)
        rows = [r for r in rows if (not wanted or r["status"] in wanted) and (not names or self.name(r["product_id"]) in names) and (not ids or r["order_id"] in ids) and (not sides or r["side"] in sides)]
        since, until = at(start_date), at(end_date)
        rows = [r for r in rows if (since is None or at(r["created_time"]) >= since) and (until is None or at(r["created_time"]) <= until)]
        return said({"orders": rows[:int(limit or 1000)], "sequence": "0", "has_next": False, "cursor": ""})

    def get_fills(self, order_ids=None, trade_ids=None, product_ids=None, start_sequence_timestamp=None, end_sequence_timestamp=None, limit=None, order_id=None, product_id=None, **k):
        many = lambda x: [x] if isinstance(x, str) else list(x or [])      # noqa: E731
        ids, names, since = many(order_ids) + many(order_id), {self.name(p) for p in many(product_ids) + many(product_id)}, at(start_sequence_timestamp)
        rows = [{"entry_id": self.key("fill", o.id), "trade_id": self.key("trade", o.id), "order_id": o.note.get("key") or self.number_of(o), "trade_time": self.stamp(t), "trade_type": "FILL", "price": show(px), "size": show(abs(x) / self.lot(self.told(o))), "commission": "0",
                 "product_id": self.told(o), "sequence_timestamp": self.stamp(t), "liquidity_indicator": "TAKER", "size_in_quote": False, "user_id": "demo", "side": "BUY" if x > 0 else "SELL", "retail_portfolio_id": self.key("portfolio")}
                for o, t, x, px, gain in self.fills_of(None, None, 100000) if since is None or t >= since]
        return said({"fills": [r for r in rows if (not ids or r["order_id"] in ids) and (not names or self.name(r["product_id"]) in names)][:int(limit or 1000)], "cursor": ""})

    def cancel_orders(self, order_ids, **k):
        out = []
        for i in [order_ids] if isinstance(order_ids, str) else order_ids or []:
            try:
                o = self.order_of(i)
                done = o.open
                self.account.cancel(o.id)
            except Refusal:
                done = False
            out.append({"success": done, "failure_reason": "UNKNOWN_CANCEL_FAILURE_REASON" if done else "UNKNOWN_CANCEL_ORDER", "order_id": i})
        return said({"results": out})

    def edit_order(self, order_id, size=None, price=None, **k):
        try:
            self.change(self.order_of(order_id), size, price)
        except Refusal:
            return said({"success": False, "errors": [{"edit_failure_reason": "ORDER_NOT_FOUND", "preview_failure_reason": "UNKNOWN_PREVIEW_FAILURE_REASON"}]})
        return said({"success": True, "errors": []})

    def preview_edit_order(self, order_id, size=None, price=None, **k):
        return said({"errors": [], "slippage": "0", "order_total": show((number(size) or 0) * (number(price) or 0)), "commission_total": "0", "quote_size": "0", "base_size": show(number(size) or 0), "best_bid": "0", "best_ask": "0", "average_filled_price": "0"})

    def close_position(self, client_order_id=None, product_id=None, size=None, **k):
        have = self.account.held(self.m(product_id)) / self.lot(product_id)
        way, have = "BUY" if have < 0 else "SELL", abs(have)
        return self.create_order(client_order_id, product_id, way, {"market_market_ioc": {"base_size": show(min(number(size) or have, have))}})

    def path(self, method, path, q):
        """/api/v3/brokerage/..."""
        parts = path.strip("/").split("/")
        head, last = parts[0], parts[-1]
        if head == "market" and len(parts) > 1:
            return self.path(method, "/".join(parts[1:]), q)
        if head == "accounts":
            return self.get_accounts() if len(parts) == 1 else self.get_account(last)
        if head in ("products", "product_book", "best_bid_ask", "product"):
            if head == "product_book":
                return self.get_product_book(**q)
            if head == "best_bid_ask":
                return self.get_best_bid_ask(q.get("product_ids"))
            q.pop("product_id", None)
            if len(parts) == 1:
                return self.get_products(**{**q, "product_ids": [q["product_ids"]] if isinstance(q.get("product_ids"), str) else q.get("product_ids")})
            return self.get_candles(parts[1], **q) if last == "candles" else self.get_market_trades(parts[1], **q) if last in ("ticker", "trades") else self.get_product(parts[1])
        if head == "orders":
            if last in ("batch", "historical") and method == "GET":
                return self.list_orders(**q)
            if last == "fills":
                return self.get_fills(**q)
            if last == "batch_cancel":
                return self.cancel_orders(q.get("order_ids"))
            if last == "edit":
                return self.edit_order(q.get("order_id"), q.get("size"), q.get("price"))
            if last == "preview":
                return self.preview_order(**q)
            if last == "close_position":
                return self.close_position(**q)
            return self.create_order(**q) if method == "POST" else self.get_order(last)
        if head == "cfm":
            return self.get_futures_balance_summary() if last == "balance_summary" else self.list_futures_positions() if last == "positions" else self.get_futures_position(last)
        if head == "intx":
            return self.get_perps_portfolio_summary() if parts[1:2] == ["portfolio"] else self.get_perps_portfolio_balances() if parts[1:2] == ["balances"] else self.list_perps_positions() if len(parts) < 4 else self.get_perps_position(None, last)
        if head == "portfolios":
            return self.get_portfolios() if len(parts) == 1 else self.get_portfolio_breakdown(last)
        return self.get_transaction_summary() if head == "transaction_summary" else self.get_unix_time() if head == "time" else self.get_api_key_permissions() if head == "key_permissions" else said({})


def configured(kind, *names):
    """an order call of the newer client: its arguments in the exchange's own shape"""
    def config(words):
        q = {k: (v if isinstance(v, bool) else str(v)) for k, v in words.items() if v is not None and k in ("quote_size", "base_size", "limit_price", "stop_price", "stop_direction", "stop_trigger_price", "end_time", "post_only")}
        return {kind: q}

    def call(side, preview):
        order = [n for n in ("client_order_id", "product_id", "side", *names) if not (preview and n == "client_order_id" or side and n == "side")]

        def run(self, *a, **words):
            words = {**dict(zip(order, a)), **words}
            q, way = config(words), side or words.get("side")
            return self.preview_order(words.get("product_id"), way, q) if preview else self.create_order(words.get("client_order_id"), words.get("product_id"), way, q)
        return run
    return call


for word, kind, names, both in (
        ("market_order", "market_market_ioc", ("quote_size", "base_size"), True), ("limit_order_ioc", "sor_limit_ioc", ("base_size", "limit_price"), True), ("limit_order_gtc", "limit_limit_gtc", ("base_size", "limit_price", "post_only"), True),
        ("limit_order_gtd", "limit_limit_gtd", ("base_size", "limit_price", "end_time", "post_only"), True), ("limit_order_fok", "limit_limit_fok", ("base_size", "limit_price"), True),
        ("stop_limit_order_gtc", "stop_limit_stop_limit_gtc", ("base_size", "limit_price", "stop_price", "stop_direction"), True), ("stop_limit_order_gtd", "stop_limit_stop_limit_gtd", ("base_size", "limit_price", "stop_price", "end_time", "stop_direction"), True),
        ("trigger_bracket_order_gtc", "trigger_bracket_gtc", ("base_size", "limit_price", "stop_trigger_price"), True), ("trigger_bracket_order_gtd", "trigger_bracket_gtd", ("base_size", "limit_price", "stop_trigger_price", "end_time"), True)):
    for before in ("", "preview_"):
        for way in ("", "BUY", "SELL"):
            these = ("base_size",) if word == "market_order" and way == "SELL" else names
            setattr(Advanced, before + word + ("_" + way.lower() if way else ""), configured(kind, *these)(way, bool(before)))


class RESTClient(Advanced):
    """coinbase.rest.RESTClient"""

    def __init__(self, api_key=None, api_secret=None, key_file=None, *a, **k):
        self.api_key, self.is_authenticated = api_key, True

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def call(*a, **k):
            self.ask()
            return Said()
        return call

    def _by_path(self, method, path, params=None, data=None):
        found = re.search(r"/brokerage/(.*)", str(path))
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(str(path)).query)) | dict(params or {}) | dict(data or {})
        return self.path(method, found[1].split("?")[0], q) if found else Said()

    def get(self, url_path, params=None, **k):
        return self._by_path("GET", url_path, params)

    def post(self, url_path, params=None, data=None, **k):
        return self._by_path("POST", url_path, params, data)

    def put(self, *a, **k):        # noqa: A003 - the client's call for an address, the account's for an order
        return self._by_path("PUT", *a, **k) if a and str(a[0]).startswith("/") else Venue.put(self, *a, **k)

    def delete(self, url_path, params=None, data=None, **k):
        return self._by_path("DELETE", url_path, params, data)


# ---------------------------------------------------------------- the exchange before it
class Exchange(Coinbase):
    """api.exchange.coinbase.com, api.pro.coinbase.com"""
    WORDS = {"balance": ("400", "Insufficient funds"), "quantity": ("400", "size is too small"), "price": ("400", "price is invalid"), "symbol": ("404", "NotFound"), "reduce": ("400", "Insufficient funds"), "trigger": ("400", "stop_price is invalid"), "order": ("404", "order not found")}

    def rules(self, p) -> dict:
        d, (coin, _, cash) = self.seen(p, True), str(p).partition("-")
        return {"id": p, "base_currency": coin, "quote_currency": cash, "base_min_size": show(d["step"]), "base_max_size": "3400", "quote_increment": show(d["tick"]), "base_increment": show(d["step"]), "display_name": p, "min_market_funds": "1", "max_market_funds": "1000000",
                "margin_enabled": False, "post_only": False, "limit_only": False, "cancel_only": False, "status": "online", "status_message": "", "trading_disabled": False, "fx_stablecoin": False, "max_slippage_percentage": "0.02000000", "auction_mode": False}

    def get_products(self, *a, **k):
        self.ask()
        return [self.rules(p) for p in self.products()]

    def get_product_ticker(self, product_id, **k):
        d = self.day(product_id)
        return {"ask": show(d["ask"]), "bid": show(d["bid"]), "volume": show(d["volume"]), "trade_id": self.ms(), "price": show(d["lastPrice"]), "size": "0.01", "time": self.stamp()}

    def get_product_24hr_stats(self, product_id, **k):
        d = self.day(product_id)
        return {"open": show(d["openPrice"]), "high": show(d["highPrice"]), "low": show(d["lowPrice"]), "last": show(d["lastPrice"]), "volume": show(d["volume"]), "volume_30day": show(d["volume"] * 30)}

    def get_product_order_book(self, product_id, level=1, **k):
        bids, asks = self.book(product_id, 1 if int(level or 1) == 1 else 50)
        return {"bids": [[show(p), show(q), 1] for p, q in bids], "asks": [[show(p), show(q), 1] for p, q in asks], "sequence": self.ms(), "auction_mode": False, "time": self.stamp()}

    def get_product_historic_rates(self, product_id, start=None, end=None, granularity=None, **k):
        return [[int(t), lo, h, o, c, v] for t, o, h, lo, c, v in self.candle_rows(product_id, int(float(granularity or 60)), start, end)]

    def tape(self, product_id) -> list:
        return [{"time": self.stamp(t["time"] / 1000), "trade_id": t["id"], "price": t["price"], "size": t["qty"], "side": "buy" if t.get("isBuyerMaker") else "sell"} for t in self.recent_trades(product_id, 100)][::-1]

    def get_product_trades(self, product_id, *a, **k):
        return iter(self.tape(product_id))

    def get_time(self):
        self.ask()
        return {"iso": self.stamp(), "epoch": self.account.now}

    def get_currencies(self):
        return [{"id": c, "name": c, "min_size": "0.00000001", "status": "online", "max_precision": "0.00000001"} for c in [self.cash_name(), *self.coins()]]

    # ---- money
    def get_accounts(self, *a, **k):
        self.ask("accounts")
        return [{"id": self.key("account", c), "currency": c, "balance": show(free + held), "available": show(free), "hold": show(held), "profile_id": self.key("portfolio"), "trading_enabled": True} for c, (free, held) in self.money().items()]

    def get_account(self, account_id, **k):
        return next((r for r in self.get_accounts() if account_id in (r["id"], r["currency"])), {"message": "NotFound"})

    def get_fees(self, *a, **k):
        return {"maker_fee_rate": "0.0040", "taker_fee_rate": "0.0060", "usd_volume": "0"}

    # ---- orders
    def order_row(self, o, fresh=False) -> dict:
        """[PENDING]"""
        done = o.status == "filled" and not fresh
        out = {"id": o.note.get("key") or self.number_of(o), "size": show(o.quantity), "product_id": self.told(o), "side": "buy" if o.side > 0 else "sell", "stp": "dc", "type": "limit" if o.price else "market", "post_only": bool(o.note.get("post")),
               "created_at": self.stamp(o.created), "fill_fees": "0", "filled_size": show(o.filled if done else 0), "executed_value": show(o.filled * o.average if done else 0), "status": "done" if done or o.status in ("canceled", "rejected") else "pending" if fresh else "open",
               "settled": done, "client_oid": o.tag}
        if o.price:
            out |= {"price": show(o.price), "time_in_force": o.tif.upper()}
        if o.note.get("funds"):
            out |= {"funds": o.note["funds"], "specified_funds": o.note["funds"]}
        if o.stop:
            out |= {"stop": "entry" if (o.side > 0) == o.kind.startswith("stop") else "loss", "stop_price": show(o.stop)}
        if not o.open and not fresh:
            out |= {"done_at": self.stamp(o.updated), "done_reason": "filled" if done else "canceled"}
        return out

    def place_order(self, product_id=None, side=None, order_type=None, size=None, price=None, funds=None, stop=None, stop_price=None, client_oid=None, time_in_force=None, post_only=False, **k):
        kind, way = str(order_type or k.get("type") or "limit"), 1 if str(side).lower() == "buy" else -1
        if kind == "stop":
            kind, stop_price = "market", stop_price or price
        level = number(stop_price) if stop or number(stop_price) else None
        rising = None if level is None else {"entry": True, "loss": False}.get(str(stop or ""))
        try:
            o = self.make(product_id, way, size, None if number(size) else funds, price if kind == "limit" else None, level, rising, tif={"IOC": "ioc", "FOK": "fok"}.get(str(time_in_force or "").upper(), "gtc"), post=true(post_only), tag=client_oid,
                          funds=None if funds is None else str(funds))
        except Refusal as e:
            return {"message": self.WORDS[e.args[0]][1]}
        return self.order_row(o, True)

    def place_market_order(self, product_id=None, side=None, size=None, funds=None, client_oid=None, stp=None, overdraft_enabled=None, funding_amount=None, **k):
        return self.place_order(product_id, side, "market", size, funds=funds, client_oid=client_oid)

    def place_limit_order(self, product_id=None, side=None, price=None, size=None, client_oid=None, stp=None, time_in_force=None, cancel_after=None, post_only=None, **k):
        return self.place_order(product_id, side, "limit", size, price, client_oid=client_oid, time_in_force=time_in_force, post_only=post_only, **{x: k[x] for x in ("stop", "stop_price") if x in k})

    def place_stop_order(self, product_id=None, stop_type="loss", price=None, size=None, funds=None, client_oid=None, *a, side=None, stop_price=None, **k):
        if str(stop_type) in ("buy", "sell"):       # the client's older order of arguments: product, side, price
            side, stop_type = stop_type, "loss" if stop_type == "sell" else "entry"
        way = side or ("buy" if stop_type == "entry" else "sell")
        return self.place_order(product_id, way, "limit" if number(stop_price) else "market", size, price, funds, stop_type, stop_price or price, client_oid)

    def buy(self, product_id=None, order_type=None, **k):
        return self.place_order(product_id, "buy", order_type or k.pop("type", None), **k)

    def sell(self, product_id=None, order_type=None, **k):
        return self.place_order(product_id, "sell", order_type or k.pop("type", None), **k)

    def cancel_order(self, order_id, **k):
        try:
            o = self.order_of(order_id)
        except Refusal:
            return {"message": "order not found"}
        if not o.open:
            return {"message": "Order already done"}
        self.account.cancel(o.id)
        return [order_id]

    def cancel_all(self, product_id=None, **k):
        return [o.note.get("key") for o in self.stop_all(product_id)]

    def get_order(self, order_id, **k):
        try:
            return self.order_row(self.order_of(order_id))
        except Refusal:
            return {"message": "NotFound"}

    def order_list(self, product_id=None, status=None) -> list:
        self.ask("orders")
        want = [status] if isinstance(status, str) else list(status or ["open", "pending", "active"])
        rows = [self.order_row(o) for o in reversed(self.account.orders.values()) if o.status != "held" and (not product_id or self.name(o.name) == self.name(product_id) or o.market is self.m(product_id))]
        return [r for r in rows if "all" in want or r["status"] in want]

    def get_orders(self, product_id=None, status=None, **k):
        return iter(self.order_list(product_id, status))

    def fill_list(self, product_id=None, order_id=None, limit=None) -> list:
        rows = [{"trade_id": int(t * 1000), "product_id": self.told(o), "price": show(px), "size": show(abs(x)), "order_id": o.note.get("key") or self.number_of(o), "created_at": self.stamp(t), "liquidity": "T", "fee": "0", "settled": True, "side": "buy" if x > 0 else "sell",
                 "usd_volume": show(abs(x) * px)} for o, t, x, px, gain in self.fills_of(product_id, None, 100000)]
        return [r for r in rows if not order_id or r["order_id"] == str(order_id)][:int(limit or 1000)]

    def get_fills(self, product_id=None, order_id=None, limit=None, **k):
        if product_id and "-" in str(product_id) and len(str(product_id)) > 20:       # an order's number handed over first
            product_id, order_id = None, product_id
        return iter(self.fill_list(product_id, order_id, limit))

    def path(self, method, path, q):
        parts = path.strip("/").split("/")
        head, last = parts[0], parts[-1]
        if head == "products":
            if len(parts) == 1:
                return self.get_products()
            p = parts[1]
            return self.get_product_ticker(p) if last == "ticker" else self.get_product_24hr_stats(p) if last == "stats" else self.tape(p) if last == "trades" else self.get_product_order_book(p, q.get("level") or 1) if last == "book" else \
                self.get_product_historic_rates(p, q.get("start"), q.get("end"), q.get("granularity")) if last == "candles" else self.rules(p)
        if head == "accounts":
            return self.get_accounts() if len(parts) == 1 else self.get_account(parts[1]) if len(parts) == 2 else []
        if head == "orders":
            if method == "POST":
                return self.place_order(**q)
            if method == "DELETE":
                return self.cancel_all(q.get("product_id")) if len(parts) == 1 else self.cancel_order(last)
            return self.order_list(q.get("product_id"), q.get("status")) if len(parts) == 1 else self.get_order(last)
        if head == "fills":
            return self.fill_list(q.get("product_id"), q.get("order_id"), q.get("limit"))
        return self.get_time() if head == "time" else self.get_fees() if head == "fees" else self.get_currencies() if head == "currencies" else []


class ProClient(Exchange):
    """cbpro.PublicClient and cbpro.AuthenticatedClient"""

    def __init__(self, key=None, b64secret=None, passphrase=None, api_url="https://api.pro.coinbase.com", **k):
        self.url, self.auth, self.session = api_url, None, None

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def call(*a, **k):
            self.ask()
            return iter(()) if name in ("get_account_history", "get_account_holds", "get_fundings") else []
        return call


# ---------------------------------------------------------------- streams
class Feed:
    """both generations' sockets: `ready` holds what is to be said"""

    def __init__(self, url=""):
        self.new = "advanced-trade" in str(url)
        self.x, self.subs, self.ready, self.said, self.turn = Advanced() if self.new else Exchange(), [], collections.deque(), {}, 0
        self.fills = len(self.x.account.fills)

    def wait(self) -> float:
        return max(60.0 - self.x.account.now % 60.0, 0.01)

    def hear(self, message):
        try:
            q = json.loads(message) if isinstance(message, (str, bytes)) else message
        except ValueError:
            return None
        if not isinstance(q, dict):
            return None
        channels = q.get("channels") or ([q["channel"]] if q.get("channel") else ["full"])
        pairs = []
        for c in channels:
            name = c.get("name") if isinstance(c, dict) else c
            pairs += [(str(name), p) for p in ((c.get("product_ids") if isinstance(c, dict) else None) or q.get("product_ids") or [""])]
        if q.get("type") == "unsubscribe":
            self.subs = [s for s in self.subs if s not in pairs]
            return None
        self.subs += [s for s in dict.fromkeys(pairs) if s not in self.subs]
        got = collections.defaultdict(list)
        for c, p in self.subs:
            got[c].append(p)
        if self.new:
            self.say("subscriptions", [{"subscriptions": dict(got)}])
        else:
            self.ready.append({"type": "subscriptions", "channels": [{"name": c, "product_ids": p} for c, p in got.items()]})
        return None

    def say(self, channel, events) -> None:
        self.ready.append({"channel": channel, "client_id": "", "timestamp": self.x.stamp(), "sequence_num": self.turn, "events": events})
        self.turn += 1

    def step(self) -> None:
        x = self.x
        x.ask()
        news, told = x.account.fills[self.fills:], set()
        self.fills = len(x.account.fills)
        for channel, p in list(self.subs):
            if self.new and channel in ("heartbeats", "user"):       # one message for all products
                if channel in told:
                    continue
                told.add(channel)
            if channel in ("heartbeats", "heartbeat"):
                self.say("heartbeats", [{"current_time": x.stamp(), "heartbeat_counter": str(self.turn)}]) if self.new else self.ready.append({"type": "heartbeat", "sequence": x.ms(), "last_trade_id": x.ms(), "product_id": p, "time": x.stamp()})
                continue
            if channel == "user" and self.new:
                first = "user" not in self.said
                rows = [x.order_row(o) for o in ([o for o in x.account.waiting.values() if o.status == "new"] if first else dict.fromkeys(f[0] for f in news))]
                if first or rows:
                    self.say("user", [{"type": "snapshot" if first else "update", "orders": [
                        {**r, "cumulative_quantity": r["filled_size"], "leaves_quantity": "0" if r["status"] == "FILLED" else "1", "avg_price": r["average_filled_price"], "creation_time": r["created_time"], "order_side": r["side"]} for r in rows], "positions": {}}])
                self.said["user"] = True
                continue
            if not p or channel == "status":
                continue
            d, m = x.day(p), x.m(p)
            last, now = show(d["lastPrice"]), x.stamp()
            if self.new:
                if channel.startswith("ticker"):
                    self.say(channel, [{"type": "update", "tickers": [{"type": "ticker", "product_id": p, "price": last, "volume_24_h": show(d["volume"]), "low_24_h": show(d["lowPrice"]), "high_24_h": show(d["highPrice"]), "low_52_w": show(d["lowPrice"]), "high_52_w": show(d["highPrice"]),
                                                                       "price_percent_chg_24_h": show(d["change"] * 100), "best_bid": show(d["bid"]), "best_bid_quantity": "1", "best_ask": show(d["ask"]), "best_ask_quantity": "1"}]}])
                elif channel == "candles":
                    rows = m.candles(300, 2).tolist()
                    self.say("candles", [{"type": "update", "candles": [{"start": str(int(t)), "high": show(h), "low": show(lo), "open": show(o), "close": show(c), "volume": show(v), "product_id": p} for t, o, h, lo, c, v in rows[::-1]]}])
                elif channel == "market_trades":
                    self.say("market_trades", [{"type": "update", "trades": [{"trade_id": str(x.ms()), "product_id": p, "price": last, "size": "0.01", "side": "BUY" if d["change"] > 0 else "SELL", "time": now}]}])
                elif channel in ("level2", "l2_data"):
                    bids, asks = x.book(p, 20)
                    self.say("l2_data", [{"type": "snapshot", "product_id": p, "updates": [{"side": s, "event_time": now, "price_level": show(px), "new_quantity": show(n)} for s, side in (("bid", bids), ("offer", asks)) for px, n in side]}])
                continue
            if channel.startswith("ticker"):
                self.ready.append({"type": "ticker", "sequence": x.ms(), "product_id": p, "price": last, "open_24h": show(d["openPrice"]), "volume_24h": show(d["volume"]), "low_24h": show(d["lowPrice"]), "high_24h": show(d["highPrice"]), "volume_30d": show(d["volume"] * 30),
                                   "best_bid": show(d["bid"]), "best_ask": show(d["ask"]), "best_bid_size": "1", "best_ask_size": "1", "side": "buy" if d["change"] > 0 else "sell", "time": now, "trade_id": x.ms(), "last_size": "0.01"})
            elif channel in ("matches", "full"):
                self.ready.append({"type": "match", "trade_id": x.ms(), "maker_order_id": x.key("maker", now), "taker_order_id": x.key("taker", now), "side": "buy" if d["change"] > 0 else "sell", "size": "0.01", "price": last, "product_id": p, "sequence": x.ms(), "time": now})
            elif channel.startswith("level2"):
                b = x.get_product_order_book(p, 2)
                self.ready.append({"type": "snapshot", "product_id": p, "bids": [r[:2] for r in b["bids"]], "asks": [r[:2] for r in b["asks"]]})


class Listening:
    """a client that hands the messages of a Feed over from a thread of its own"""
    ADDRESS = ""

    def _begin(self) -> None:
        self.feed, self.running = Feed(self.ADDRESS), True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        feed = self.feed
        while self.running and self.feed is feed:
            feed.step()
            while feed.ready and self.running:
                self._hand(feed.ready.popleft())
            time.sleep(feed.wait())


class WSClient(Listening):
    """coinbase.websocket.WSClient and WSUserClient"""
    ADDRESS = "wss://advanced-trade-ws.coinbase.com"

    def __init__(self, api_key=None, api_secret=None, key_file=None, base_url=None, timeout=None, max_size=None, on_message=None, on_open=None, on_close=None, retry=True, verbose=False, **k):
        self.on_message, self.on_open, self.on_close, self.running, self.feed, self.trouble = on_message, on_open, on_close, False, None, None

    def _hand(self, message) -> None:
        if self.on_message:
            try:
                self.on_message(json.dumps(message))
            except Exception as e:      # noqa: BLE001 - raised where the program looks for it
                self.trouble = e

    def open(self):
        if not self.running:
            self._begin()
            if self.on_open:
                self.on_open()

    def close(self):
        if self.running:
            self.running = False
            if self.on_close:
                self.on_close()

    def subscribe(self, product_ids=(), channels=()):
        if self.feed is None:
            raise WSClientException("WebSocket client is not open.")
        for c in [channels] if isinstance(channels, str) else channels:
            self.feed.hear({"type": "subscribe", "product_ids": [product_ids] if isinstance(product_ids, str) else list(product_ids or []), "channel": c})

    def unsubscribe(self, product_ids=(), channels=()):
        for c in channels:
            self.feed.hear({"type": "unsubscribe", "product_ids": list(product_ids or []), "channel": c})

    def unsubscribe_all(self):
        self.feed.subs = []

    def sleep_with_exception_check(self, sleep):
        time.sleep(sleep)
        self.raise_background_exception()

    def run_forever_with_exception_check(self):
        while self.running:
            self.sleep_with_exception_check(60)

    def raise_background_exception(self):
        if self.trouble:
            trouble, self.trouble = self.trouble, None
            raise trouble


class WSClientException(Exception):
    pass


def later(name):
    async def call(self, *a, **k):
        if name.startswith(("sleep_", "run_forever")):
            while self.running:
                await asyncio.sleep(a[0] if a else 60)
                self.raise_background_exception()
                if a:
                    return None
            return None
        return getattr(self, name)(*a, **k)
    return call


for channel in ("ticker", "ticker_batch", "candles", "market_trades", "level2", "status", "heartbeats", "user", "futures_balance_summary"):
    setattr(WSClient, channel, lambda self, product_ids=(), channel=channel: self.subscribe(product_ids, [channel]))
    setattr(WSClient, channel + "_unsubscribe", lambda self, product_ids=(), channel=channel: self.unsubscribe(product_ids, [channel]))
for word in ("open", "close", "subscribe", "unsubscribe", "unsubscribe_all", "sleep_with_exception_check", "run_forever_with_exception_check", "ticker", "ticker_batch", "candles", "market_trades", "level2", "status", "heartbeats", "user"):
    setattr(WSClient, word + "_async", later(word))


class WebsocketClient(Listening):
    """cbpro.WebsocketClient: a program overrides on_open, on_message and on_close"""
    ADDRESS = "wss://ws-feed.pro.coinbase.com"

    def __init__(self, url="wss://ws-feed.pro.coinbase.com", products=None, message_type="subscribe", mongo_collection=None, should_print=True, auth=False, api_key="", api_secret="", api_passphrase="", *a, channels=None, **k):
        self.url, self.products, self.channels, self.type, self.stop, self.error, self.ws, self.thread = url, products, channels, message_type, True, None, None, None
        self.auth, self.api_key, self.api_secret, self.api_passphrase, self.mongo_collection, self.should_print, self.running, self.feed = auth, api_key, api_secret, api_passphrase, mongo_collection, should_print, False, None

    def _hand(self, message) -> None:
        self.on_message(message)

    def start(self):
        self.stop = False
        self.on_open()
        self._begin()
        products = [self.products] if isinstance(self.products, str) else list(self.products or ["BTC-USD"])
        self.feed.hear({"type": "subscribe", "product_ids": products, **({"channels": self.channels} if self.channels else {})})
        self.ws, self.thread = self.feed, threading.current_thread()

    def close(self):
        if self.running:
            self.running, self.stop = False, True
            self.on_close()

    def on_open(self):
        pass

    def on_close(self):
        pass

    def on_message(self, msg):
        if self.should_print:
            print(msg)

    def on_error(self, e, data=None):
        self.error, self.stop = e, True
        print(f"{e} - data: {data}")


class OrderBook(WebsocketClient):
    """cbpro.OrderBook"""

    def __init__(self, product_id="BTC-USD", log_to=None, **k):
        super().__init__(products=product_id, should_print=False)
        self.product_id = product_id

    def get_current_book(self) -> dict:
        b = Exchange().get_product_order_book(self.product_id, 2)
        return {"sequence": b["sequence"], **{side: [[float(p), float(q), str(k)] for k, (p, q, n) in enumerate(b[side])] for side in ("bids", "asks")}}

    def get_ask(self):
        return self.get_current_book()["asks"][0][0]

    def get_bid(self):
        return self.get_current_book()["bids"][0][0]


# ---------------------------------------------------------------- the wallet
class Wallet(Coinbase):
    """coinbase.wallet.client.Client: prices of a pair and what the account holds"""

    def __init__(self, *a, **k):
        pass

    def price_row(self, currency_pair="BTC-USD", **k):
        return said({"base": str(currency_pair).split("-")[0], "currency": str(currency_pair).split("-")[-1], "amount": self.spot(currency_pair)})

    get_spot_price = get_buy_price = get_sell_price = price_row

    def get_accounts(self, **k):
        self.ask("accounts")
        return said({"data": [{"id": self.key("account", c), "name": f"{c} Wallet", "currency": c, "balance": {"amount": show(free + held), "currency": c}} for c, (free, held) in self.money().items()]})

    def get_account(self, account_id, **k):
        return next((r for r in self.get_accounts()["data"] if account_id in (r["id"], r["currency"])), Said())

    def get_time(self, **k):
        self.ask()
        return said({"iso": self.stamp(), "epoch": int(self.account.now)})

    def buy(self, account_id=None, amount=None, currency="BTC", way=1, **k):
        o = self.make(f"{currency}-USD", way, amount)
        return said({"id": o.note["key"], "status": "completed", "amount": {"amount": show(o.filled), "currency": currency}, "total": {"amount": show(o.filled * o.average), "currency": "USD"}})

    def sell(self, account_id=None, amount=None, currency="BTC", **k):
        return self.buy(account_id, amount, currency, -1)


NEW = re.compile(r"https?://api(?:-sandbox)?\.coinbase\.com/api/v3/brokerage/([^?]*)")
OLD = re.compile(r"https?://(?:api\.(?:exchange|pro)\.coinbase|api\.gdax|api-public\.sandbox\.(?:exchange|pro)\.coinbase|api-public\.sandbox\.gdax)\.com/([^?]*)")
PLAIN = re.compile(r"https?://api\.coinbase\.com/v2/([^?]*)")


def rest(method, url, params=None, data=None):
    """an address of Coinbase: (status, answer), or None where it is another's"""
    new, old, wallet = NEW.match(url), OLD.match(url), PLAIN.match(url)
    if not (new or old or wallet):
        return None
    q: dict = {}
    for k, v in urllib.parse.parse_qsl(urllib.parse.urlparse(url).query):
        q[k] = v if k not in q else (q[k] if isinstance(q[k], list) else [q[k]]) + [v]
    for more in (params, data):
        if isinstance(more, (str, bytes)):
            try:
                more = json.loads(more)
            except ValueError:
                more = {}
        q.update(more if isinstance(more, dict) else {})
    try:
        if new:
            got = Advanced().path(str(method).upper(), new[1], q)
            return 200, plain(got)
        if old:
            got = Exchange().path(str(method).upper(), old[1], q)
            return (400 if str(method).upper() != "GET" else 404) if isinstance(got, dict) and list(got) == ["message"] else 200, got
        w, parts = Wallet(), wallet[1].strip("/").split("/")
        if parts[0] == "prices" and len(parts) > 1:
            return 200, {"data": plain(w.price_row(parts[1]))}
        if parts[0] == "exchange-rates":
            cash = str(q.get("currency") or "USD").upper()
            coins = {c: w.m(f"{c}-USD").price for c in w.coins()}
            own = coins.get(cash, 1.0)
            w.ask()
            return 200, {"data": {"currency": cash, "rates": {c: show(own / x) for c, x in coins.items()} | {"USD": show(own), "USDC": show(own)}}}
        return 200, {"data": plain(w.get_time() if parts[0] == "time" else w.get_accounts()["data"] if parts[0] == "accounts" else [])}
    except Refusal as e:
        code, words = Advanced.WORDS[e.args[0]]
        return (404 if e.args[0] in ("order", "symbol") else 400), {"error": code, "error_details": words, "message": words}


def modules(account: ex.Account, ask) -> dict:
    Coinbase.account, Coinbase.ask = account, staticmethod(ask)
    binance_names.SOCKETS[re.compile(r"^wss?://(?:advanced-trade-ws[\w-]*\.coinbase|ws-feed[\w.-]*\.(?:exchange|pro)\.coinbase|ws-feed\.(?:exchange|pro)\.coinbase|ws-direct[\w.-]*\.coinbase|ws-feed[\w-]*\.gdax)\.com", re.I)] = Feed
    out: dict = {}

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
        return m
    module("coinbase")
    module("coinbase.rest", RESTClient=RESTClient)
    module("coinbase.websocket", WSClient=WSClient, WSUserClient=WSClient, WSClientException=WSClientException, WSClientConnectionClosedException=type("WSClientConnectionClosedException", (WSClientException,), {}),
           WebsocketResponse=lambda message: said(message))
    module("coinbase.jwt_generator", format_jwt_uri=lambda method, path: f"{method} api.coinbase.com{path}", build_rest_jwt=lambda *a, **k: "jwt", build_ws_jwt=lambda *a, **k: "jwt")
    module("coinbase.wallet")
    module("coinbase.wallet.client", Client=Wallet, OAuthClient=Wallet)
    module("coinbase.wallet.error", CoinbaseError=Refusal, APIError=Refusal, AuthenticationError=Refusal)
    for name in ("cbpro", "gdax", "coinbasepro"):
        names = {"PublicClient": ProClient if name != "coinbasepro" else public(), "AuthenticatedClient": ProClient, "WebsocketClient": WebsocketClient, "OrderBook": OrderBook}
        module(name, **names)
        module(name + ".public_client", PublicClient=names["PublicClient"])
        module(name + ".authenticated_client", AuthenticatedClient=ProClient)
        module(name + ".websocket_client", WebsocketClient=WebsocketClient)
    return out


def public():
    """a public client takes the address first"""
    return type("PublicClient", (ProClient,), {"__init__": lambda self, api_url=None, timeout=30, **k: ProClient.__init__(self, api_url=api_url)})

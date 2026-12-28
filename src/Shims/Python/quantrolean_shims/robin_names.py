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
"""robin_names.py: Robinhood's client (robin_stocks) on the account of exchange.py. Its functions are plain ones, to be had from robin_stocks.robinhood, from
its parts (stocks, orders, account, profiles, crypto, markets ...) and, as in the versions before the third, from robin_stocks itself. Numbers come as text,
a list of names is answered by a list, info= picks one field.

[HELD-SHARES] Only what is held can be sold, and nothing twice; an order that cannot be is answered by {'detail': ...} or {'non_field_errors': [...]}, not raised.
[GOOD-FOR-DAY] gfd ends with the session, gtc stays; an order of the night waits for the opening (queued). There are no trades outside 9:30 to 16:00 here.
[HISTORY] A day's candle is there once the day is over, the ones within a day as they form. The spans are day, week, month, 3month, year and 5year.
[NO-OPTIONS] Lists of options are empty, an order for one is refused."""
from __future__ import annotations

import datetime as dt
import inspect
import types
import uuid

from . import exchange as ex
from . import quiet

SPANS = {"day": (1, 1), "week": (5, 7), "month": (21, 30), "3month": (63, 91), "year": (252, 365), "5year": (1260, 1826), "all": (3000, 4000)}         # days of trading, of the calendar
STEPS = {"15second": 60, "5minute": 300, "10minute": 600, "30minute": 1800, "hour": 3600, "day": 86400, "week": 604800}
STATES = {"new": "confirmed", "held": "queued", "filled": "filled", "canceled": "cancelled", "expired": "cancelled", "rejected": "rejected"}
HOME = "https://api.robinhood.com/"
WHAT: dict = {}         # part -> its functions


class Reply:
    """what jsonify=False brings"""

    def __init__(self, data):
        self.data, self.status_code, self.ok, self.text = data, 400 if "id" not in data else 201, "id" in data, str(data)

    def json(self):
        return self.data

    def raise_for_status(self):
        pass


def part(*names):
    def keep(f):
        for n in names:
            WHAT.setdefault(n, {})[f.__name__] = f
        return f
    return keep


def num(x, digits=6) -> str:
    return f"{float(x):.{digits}f}"


def utc(t) -> str:
    return dt.datetime.fromtimestamp(int(t), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def many(names) -> list:
    if isinstance(names, str):
        names = names.replace(" ", "").split(",")
    return list(dict.fromkeys(str(n).upper().strip() for n in names or [] if n))


def pick(data, info=None):
    if info is None:
        return data
    return [d.get(info) for d in data] if isinstance(data, list) else data.get(info) if isinstance(data, dict) else data


class Robin:
    account, ask, known, seen = None, staticmethod(lambda question=None: 0.0), {}, {}

    # ---------------------------------------------------------------- markets
    def m(self, symbol, coin=False) -> ex.Market | None:
        s = str(symbol or "").upper().strip()
        if coin:
            s = s.replace("-", "").removesuffix("USD") + "USD"
        try:
            m = self.account.market(s) if s and len(s) < 10 else None
        except (ex.Refused, FileNotFoundError):
            return None
        return m if m is not None and m.i >= 0 and m.coin == coin else None

    def key(self, symbol) -> str:
        """the id a name has at the broker"""
        s = str(symbol).upper().strip()
        k = str(uuid.uuid5(uuid.NAMESPACE_DNS, s))
        self.known[k] = s
        return k

    def link(self, symbol) -> str:
        return f"{HOME}instruments/{self.key(symbol)}/"

    def of(self, url) -> str:
        """an address or an id -> the name"""
        k = str(url or "").rstrip("/").split("/")[-1]
        return self.known.get(k, k if len(k) < 10 else "")

    def bars(self, m, seconds, count) -> list:
        self.account.asked[(m.name, seconds)] = self.account.asked.get((m.name, seconds), 0) + 1
        self.ask((m.name, seconds, count))
        return m.candles(seconds, count).tolist()

    def day(self, m) -> tuple:
        rows = self.bars(m, 86400, 2)
        return rows[-1], rows[-2][4] if len(rows) > 1 else rows[-1][1]

    def history(self, m, symbol, interval, span, info) -> list:
        """[HISTORY]"""
        step = STEPS.get(str(interval), 3600)
        traded, days = SPANS.get(str(span), (5, 7))
        if str(span) == "hour":
            count = max(3600 // step, 1)
        elif step >= 86400:
            count = max(days // 7, 1) if step > 86400 else days if m.coin else traded
        else:
            count = days * 86400 // step if m.coin else traded * (23400 // step + (step == 3600))
        rows = self.bars(m, step, count + 1)
        if step >= 86400 and not m.coin and rows and self.account.now < ex.sessions(rows[-1][0] + 43200)[0][2]:
            rows = rows[:-1]
        if str(span) == "day" and step < 86400 and not m.coin and rows:
            rows = [r for r in rows if ex.new_york(r[0]) // 86400 == ex.new_york(rows[-1][0]) // 86400]
        out = [{"begins_at": utc(r[0]), "open_price": num(r[1]), "close_price": num(r[4]), "high_price": num(r[2]), "low_price": num(r[3]), "volume": int(r[5]), "session": "reg", "interpolated": False, "symbol": symbol} for r in rows[-count:]]
        return pick(out, info)

    # ---------------------------------------------------------------- stocks
    @part("stocks")
    def get_latest_price(self, inputSymbols, priceType=None, includeExtendedHours=True):
        out = []
        for s in many(inputSymbols):
            m = self.m(s)
            if m:
                self.bars(m, 60, 1)
            out.append(num(m.price) if m else None)
        return out

    @part("stocks")
    def get_quotes(self, inputSymbols, info=None):
        out = []
        for s in many(inputSymbols):
            m = self.m(s)
            if m is None:
                out.append(None)
                continue
            r, before = self.day(m)
            out.append({"ask_price": num(m.price + m.tick / 2), "ask_size": 100, "bid_price": num(m.price - m.tick / 2), "bid_size": 100, "last_trade_price": num(m.price), "last_extended_hours_trade_price": None, "previous_close": num(before),
                        "adjusted_previous_close": num(before), "previous_close_date": utc(r[0] - 86400)[:10], "symbol": s, "trading_halted": False, "has_traded": True, "last_trade_price_source": "consolidated", "updated_at": utc(self.account.now),
                        "instrument": self.link(s), "instrument_id": self.key(s), "state": "active"})
        return out if info is None else [q and q.get(info) for q in out]

    @part("stocks")
    def get_stock_quote_by_symbol(self, symbol, info=None):
        return pick(self.get_quotes(symbol)[0], info)

    @part("stocks")
    def get_stock_quote_by_id(self, stock_id, info=None):
        return self.get_stock_quote_by_symbol(self.of(stock_id), info)

    @part("stocks")
    def get_pricebook_by_symbol(self, symbol, info=None):
        q = self.get_stock_quote_by_symbol(symbol)
        return q and pick({"asks": [{"side": "ask", "price": {"amount": q["ask_price"], "currency_code": "USD"}, "quantity": 100}], "bids": [{"side": "bid", "price": {"amount": q["bid_price"], "currency_code": "USD"}, "quantity": 100}], "instrument_id": self.key(symbol),
                           "updated_at": q["updated_at"]}, info)

    @part("stocks")
    def get_stock_historicals(self, inputSymbols, interval="hour", span="week", bounds="regular", info=None):
        out = []
        for s in many(inputSymbols):
            m = self.m(s)
            out += self.history(m, s, interval, span, info) if m else [None]
        return out

    @part("stocks")
    def get_fundamentals(self, inputSymbols, info=None):
        out = []
        for s in many(inputSymbols):
            m = self.m(s)
            if m is None:
                out.append(None)
                continue
            rows = self.bars(m, 86400, 252)
            volume = sum(r[5] for r in rows[-11:-1]) / max(len(rows[-11:-1]), 1)
            r = rows[-1]
            out.append({"open": num(r[1]), "high": num(r[2]), "low": num(r[3]), "volume": num(r[5]), "bounds": "regular", "market_date": utc(r[0])[:10], "average_volume_2_weeks": num(volume), "average_volume": num(volume), "average_volume_30_days": num(volume),
                        "high_52_weeks": num(max(x[2] for x in rows)), "low_52_weeks": num(min(x[3] for x in rows)), "dividend_yield": None, "float": None, "market_cap": num(m.price * 1e9), "pb_ratio": "3.000000", "pe_ratio": "20.000000", "shares_outstanding": "1000000000.000000",
                        "description": s, "instrument": self.link(s), "ceo": "", "headquarters_city": "", "headquarters_state": "", "sector": "Technology Services", "industry": "", "num_employees": 1000, "year_founded": 1990, "symbol": s})
        return out if info is None else [q and q.get(info) for q in out]

    def instrument(self, symbol) -> dict | None:
        s = str(symbol).upper().strip()
        if self.m(s) is None:
            return None
        return {"id": self.key(s), "url": self.link(s), "quote": f"{HOME}quotes/{s}/", "fundamentals": f"{HOME}fundamentals/{s}/", "splits": "", "state": "active", "market": f"{HOME}markets/XNAS/", "simple_name": s, "name": s, "tradeable": True, "tradability": "tradable",
                "symbol": s, "bloomberg_unique": "", "margin_initial_ratio": "0.5000", "maintenance_ratio": "0.2500", "country": "US", "day_trade_ratio": "0.2500", "list_date": "2000-01-03", "min_tick_size": None, "type": "stock", "tradable_chain_id": None,
                "rhs_tradability": "tradable", "fractional_tradability": "tradable", "default_collar_fraction": "0.05"}

    @part("stocks")
    def get_instruments_by_symbols(self, inputSymbols, info=None):
        out = [self.instrument(s) for s in many(inputSymbols)]
        return [x if info is None or x is None else x.get(info) for x in out]

    @part("stocks")
    def get_instrument_by_url(self, url, info=None):
        return pick(self.instrument(self.of(url)), info)

    @part("stocks")
    def find_instrument_data(self, query):
        x = self.instrument(query)
        return [x] if x else [None]

    @part("stocks")
    def get_symbol_by_url(self, url):
        return self.of(url)

    @part("stocks")
    def get_name_by_symbol(self, symbol):
        return str(symbol).upper()

    @part("stocks")
    def get_name_by_url(self, url):
        return self.of(url)

    @part("stocks")
    def get_news(self, symbol, info=None):
        return []

    @part("stocks")
    def get_earnings(self, symbol, info=None):
        return []

    @part("stocks")
    def get_events(self, symbol, info=None):
        return []

    @part("stocks")
    def get_splits(self, symbol, info=None):
        return []

    @part("stocks")
    def get_ratings(self, symbol, info=None):
        return pick({"summary": None, "ratings": [], "instrument_id": self.key(symbol), "ratings_published_at": None}, info)

    # ---------------------------------------------------------------- markets as a whole
    def hours(self, day) -> dict:
        s = ex.session(day)
        first, last = s if s else (None, None)
        return {"date": str(day), "is_open": s is not None, "opens_at": first and utc(first), "closes_at": last and utc(last), "extended_opens_at": first and utc(first - 9000), "extended_closes_at": last and utc(last + 7200), "late_option_closes_at": last and utc(last + 900),
                "previous_open_hours": "", "next_open_hours": ""}

    def today(self) -> dt.date:
        return dt.date(1970, 1, 1) + dt.timedelta(int(ex.new_york(int(self.account.now)) // 86400))

    @part("markets")
    def get_market_hours(self, market, date, info=None):
        self.ask("hours")
        return pick(self.hours(dt.date.fromisoformat(str(date)[:10])), info)

    @part("markets")
    def get_market_today_hours(self, market="XNYS", info=None):
        self.ask("hours")
        return pick(self.hours(self.today()), info)

    @part("markets")
    def get_market_next_open_hours(self, market="XNYS", info=None):
        self.ask("hours")
        d = self.today() + dt.timedelta(1)
        while ex.session(d) is None:
            d += dt.timedelta(1)
        return pick(self.hours(d), info)

    @part("markets")
    def get_markets(self, info=None):
        return pick([{"url": f"{HOME}markets/{k}/", "todays_hours": "", "mic": k, "operating_mic": k, "acronym": n, "name": n, "city": "New York", "country": "US", "timezone": "US/Eastern", "website": ""} for k, n in (("XNYS", "NYSE"), ("XNAS", "NASDAQ"))], info)

    def largest(self, info=None) -> list:
        return pick([x for x in (self.instrument(s) for s in list(self.account.names or [])[:20]) if x], info)

    @part("markets")
    def get_top_100(self, info=None):
        return self.largest(info)

    @part("markets")
    def get_top_movers(self, info=None):
        return self.largest(info)

    @part("markets")
    def get_all_stocks_from_market_tag(self, tag, info=None):
        return self.largest(info)

    @part("markets")
    def get_top_movers_sp500(self, direction, info=None):
        return []

    @part("markets")
    def get_currency_pairs(self, info=None):
        return self.get_crypto_currency_pairs(info)

    # ---------------------------------------------------------------- account
    def held(self, coin=False) -> list:
        return [p for p in self.account.positions.values() if p.quantity and p.market.coin == coin]

    def promised(self, m, way=-1) -> float:
        """[HELD-SHARES]"""
        return sum(o.quantity - o.filled for o in self.account.waiting.values() if o.market is m and o.side == way)

    def name_of(self, m) -> str:
        return next((o.name for o in reversed(self.account.orders.values()) if o.market is m), m.name).removesuffix("USD" if m.coin else " ")

    @part("account")
    def get_open_stock_positions(self, account_number=None, info=None):
        self.ask("positions")
        out = []
        for p in self.held():
            s = self.name_of(p.market)
            out.append({"url": f"{HOME}positions/5AB12345/{self.key(s)}/", "instrument": self.link(s), "instrument_id": self.key(s), "account": f"{HOME}accounts/5AB12345/", "account_number": "5AB12345", "average_buy_price": num(p.average, 4), "pending_average_buy_price": num(p.average, 4),
                        "quantity": num(p.quantity, 8), "intraday_average_buy_price": "0.0000", "intraday_quantity": "0.00000000", "shares_available_for_exercise": num(p.quantity, 8), "shares_held_for_buys": num(self.promised(p.market, 1), 8),
                        "shares_held_for_sells": num(self.promised(p.market), 8), "shares_held_for_stock_grants": "0.00000000", "shares_available_for_closing_short_position": "0.00000000", "symbol": s, "type": "long", "updated_at": utc(self.account.now), "created_at": utc(p.since or 0)})
        return pick(out, info)

    @part("account")
    def get_all_positions(self, info=None):
        return self.get_open_stock_positions(None, info)

    @part("account")
    def get_current_positions(self, info=None):
        return self.get_open_stock_positions(None, info)

    @part("account")
    def build_holdings(self, with_dividends=False):
        self.ask("holdings")
        out, equity = {}, self.account.equity()
        for p in self.held():
            s, px = self.name_of(p.market), p.market.price
            _, before = self.day(p.market)
            out[s] = {"price": num(px), "quantity": num(p.quantity, 8), "average_buy_price": num(p.average, 4), "equity": num(p.quantity * px, 2), "percent_change": num((px / p.average - 1) * 100, 2), "intraday_percent_change": num((px / before - 1) * 100, 2),
                      "equity_change": num(p.quantity * (px - p.average)), "type": "stock", "name": s, "id": self.key(s), "pe_ratio": "20.000000", "percentage": num(p.quantity * px / equity * 100, 2)} | ({"amount_paid_to_date": "0.00"} if with_dividends else {})
        return out

    @part("account")
    def build_user_profile(self, account_number=None):
        self.ask("profile")
        return {"equity": num(self.account.equity(), 4), "extended_hours_equity": num(self.account.equity(), 4), "cash": num(self.cash(), 4), "dividend_total": 0.0}

    def cash(self) -> float:
        """with what waiting orders hold back"""
        return self.account.equity() - sum(p.quantity * p.market.price for p in self.account.positions.values())

    @part("profiles")
    def load_account_profile(self, account_number=None, info=None, dataType="indexzero"):
        self.ask("account")
        cash, free = num(self.cash(), 4), num(max(self.account.free(), 0.0), 4)
        row = {"url": f"{HOME}accounts/5AB12345/", "portfolio_cash": cash, "can_downgrade_to_cash": "", "user": f"{HOME}user/", "account_number": "5AB12345", "type": "cash", "brokerage_account_type": "individual", "created_at": "2015-01-05T15:00:00Z", "updated_at": utc(self.account.now),
               "deactivated": False, "deposit_halted": False, "withdrawal_halted": False, "only_position_closing_trades": False, "buying_power": free, "onbp": free, "cash_available_for_withdrawal": free, "cash_available_for_withdrawal_without_margin": free, "cash": cash,
               "amount_eligible_for_deposit_cancellation": "0.0000", "cash_held_for_orders": num(self.account.reserved(), 4), "uncleared_deposits": "0.0000", "sma": "0.0000", "sma_held_for_orders": "0.0000", "unsettled_funds": "0.0000", "unsettled_debit": "0.0000",
               "crypto_buying_power": free, "max_ach_early_access_amount": "0.00", "cash_balances": None, "margin_balances": None, "sweep_enabled": False, "option_level": "option_level_0", "is_pinnacle_account": True, "state": "active", "affiliate": "rhf",
               "active_subscription_id": None, "positions": f"{HOME}positions/?account_number=5AB12345", "portfolio": f"{HOME}portfolios/5AB12345/", "instant_eligibility": {"state": "ok", "reason": ""}}
        return pick([row] if dataType in ("regular", "results", "pagination") else row, info)

    @part("profiles")
    def load_portfolio_profile(self, account_number=None, info=None):
        self.ask("portfolio")
        equity = self.account.equity()
        before = equity - sum(p.quantity * (p.market.price - self.day(p.market)[1]) for p in self.held())      # as if today's positions were yesterday's
        value = num(sum(p.quantity * p.market.price for p in self.held()), 4)
        return pick({"url": f"{HOME}portfolios/5AB12345/", "account": f"{HOME}accounts/5AB12345/", "start_date": "2015-01-05", "market_value": value, "equity": num(equity, 4), "extended_hours_market_value": value, "extended_hours_equity": num(equity, 4),
                     "extended_hours_portfolio_equity": num(equity, 4), "last_core_market_value": value, "last_core_equity": num(equity, 4), "last_core_portfolio_equity": num(equity, 4), "excess_margin": num(self.cash(), 4), "excess_maintenance": num(self.cash(), 4),
                     "equity_previous_close": num(before, 4), "portfolio_equity_previous_close": num(before, 4), "adjusted_equity_previous_close": num(before, 4), "adjusted_portfolio_equity_previous_close": num(before, 4), "withdrawable_amount": num(max(self.account.free(), 0), 4),
                     "unwithdrawable_deposits": "0.0000", "unwithdrawable_grants": "0.0000"}, info)

    @part("account")
    def load_phoenix_account(self, info=None):
        self.ask("account")
        money = lambda x: {"amount": num(x, 2), "currency_code": "USD", "currency_id": self.key("USD")}      # noqa: E731
        coins, shares = (sum(p.quantity * p.market.price for p in self.held(c)) for c in (True, False))
        free = max(self.account.free(), 0.0)
        return pick({"account_buying_power": money(free), "cash_available_from_instant_deposits": money(0), "cash_held_for_currency_orders": money(0), "cash_held_for_dividends": money(0), "cash_held_for_equity_orders": money(self.account.reserved()), "cash_held_for_options_collateral": money(0),
                     "cash_held_for_orders": money(self.account.reserved()), "crypto": {"equity": money(coins), "market_value": money(coins)}, "crypto_buying_power": money(free), "equities": {"equity": money(shares), "market_value": money(shares), "active_subscription_id": None},
                     "extended_hours_portfolio_equity": money(self.account.equity()), "instant_allocated": money(0), "levered_amount": money(0), "near_margin_call": False, "options_buying_power": money(free), "portfolio_equity": money(self.account.equity()),
                     "portfolio_previous_close": money(self.account.equity()), "previous_close": money(self.account.equity()), "regular_hours_portfolio_equity": money(self.account.equity()), "total_equity": money(self.account.equity()), "total_extended_hours_equity": money(self.account.equity()),
                     "total_market_value": money(coins + shares), "total_regular_hours_equity": money(self.account.equity()), "uninvested_cash": money(self.cash()), "withdrawable_cash": money(free)}, info)

    @part("account")
    def get_day_trades(self, info=None):
        return pick({"equity_day_trades": [], "option_day_trades": []}, info)

    @part("account")
    def get_watchlist_by_name(self, name="My First List", info=None):
        self.ask("watchlist")
        rows = [{"symbol": s, "name": s, "object_id": self.key(s), "object_type": "instrument", "price": float(self.m(s).price)} for s in self.seen.get(str(name), list(self.account.names or [])[:10]) if self.m(s)]
        return {"results": rows} if info is None else [r.get(info) for r in rows]

    @part("account")
    def get_all_watchlists(self, info=None):
        return pick({"results": [{"display_name": n, "id": self.key(n)} for n in {"My First List": 1, **self.seen}]}, info)

    @part("account")
    def post_symbols_to_watchlist(self, inputSymbols, name="My First List"):
        self.seen.setdefault(str(name), []).extend(s for s in many(inputSymbols) if s not in self.seen.get(str(name), []))
        return {}

    @part("account")
    def delete_symbols_from_watchlist(self, inputSymbols, name="My First List"):
        self.seen[str(name)] = [s for s in self.seen.get(str(name), []) if s not in many(inputSymbols)]
        return []

    @part("account")
    def get_historical_portfolio(self, interval=None, span="week", bounds="regular", info=None):
        return pick({"equity_historicals": [], "interval": interval, "span": span, "bounds": bounds, "total_return": "0.0"}, info)

    @part("account")
    def get_total_dividends(self):
        return 0.0

    # ---------------------------------------------------------------- orders
    def shown(self, o, fresh=False) -> dict:
        n, waits = o.note, o.status in ("new", "held")
        state = "queued" if waits and not self.account.trades(o.market) else STATES[o.status]
        coin, at = o.market.coin, utc(o.updated)
        state, filled = ("unconfirmed", 0.0) if fresh else (state, o.filled)         # the answer to an order comes before it is worked on
        run = [{"price": num(px, 8), "quantity": num(abs(q), 8), "settlement_date": utc(t + 86400)[:10], "timestamp": utc(t), "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{o.id}{t}")), "effective_price": num(px, 8)} for x, t, q, px, _ in self.account.fills if x is o and not fresh]
        key = str(uuid.UUID(int=int(o.id)))
        row = {"id": key, "ref_id": o.tag or key, "account": f"{HOME}accounts/5AB12345/", "cancel": f"{HOME}orders/{key}/cancel/" if waits or fresh else None, "cumulative_quantity": num(filled, 8), "average_price": num(o.average, 8) if filled else None, "fees": "0.00", "state": state,
               "type": "limit" if o.price is not None else "market", "side": "buy" if o.side > 0 else "sell", "time_in_force": n.get("tif", "gfd"), "price": num(o.price if o.price is not None else n.get("price", o.market.price), 8), "quantity": num(o.quantity, 8), "created_at": utc(o.created),
               "updated_at": at, "last_transaction_at": at, "executions": run}
        if coin:
            return row | {"currency_pair_id": self.key(o.name), "rounded_executed_notional": num(filled * o.average, 2), "initiator_type": None}
        s = str(o.name)
        return row | {"url": f"{HOME}orders/{key}/", "position": f"{HOME}positions/5AB12345/{self.key(s)}/", "instrument": self.link(s), "instrument_id": self.key(s), "symbol": s, "trigger": "stop" if o.stop is not None or o.kind == "trail" else "immediate",
                      "stop_price": None if o.stop is None else num(o.stop, 8), "reject_reason": None, "extended_hours": n.get("late", False), "override_dtbp_checks": False, "override_day_trade_checks": False, "stop_triggered_at": None, "dollar_based_amount": n.get("money"),
                      "last_trail_price": None, "market_hours": "regular_hours", "response_category": None}

    def send(self, symbol, way, quantity=None, money=None, limit=None, stop=None, tif="gtc", late=False, jsonify=True, coin=False, **more):
        wrap = lambda d: d if jsonify else Reply(d)     # noqa: E731
        m = self.m(symbol, coin)
        if m is None:
            return wrap({"detail": f"{symbol} is not to be traded here"} if not coin else {"non_field_errors": [f"{symbol} is not to be traded here"]})
        price = float(limit) if limit not in (None, "") else m.price
        try:
            quantity = float(quantity) if money is None else float(money) / price
        except (TypeError, ValueError):
            return wrap({"quantity": ["A valid number is required."]})
        if way < 0 and quantity > (self.account.held(m) - self.promised(m)) * (1 + 1e-6):         # [HELD-SHARES]
            return wrap({"detail": "Not enough shares to sell."} if not coin else {"non_field_errors": ["Insufficient holdings."]})
        kind = "trail" if more else {(0, 0): "market", (1, 0): "limit", (0, 1): "stop", (1, 1): "stop_limit"}[limit not in (None, ""), stop not in (None, "")]
        if str(tif) == "gfd" and not coin:          # [GOOD-FOR-DAY]
            more["expires"] = ex.sessions(self.account.now)[0][2]
        try:
            o = self.account.order(str(symbol).upper() if not coin else str(symbol).upper().replace("-", "").removesuffix("USD") + "USD", way, quantity, kind, price=price if "limit" in kind else None, stop=float(stop) if kind.startswith("stop") else None, tif="gtc", tag=str(uuid.uuid4()),
                                   note={"tif": str(tif), "late": bool(late), "price": price, "money": None if money is None else {"amount": num(money, 2), "currency_code": "USD"}}, **more)
        except ex.Refused as e:
            words = {"balance": f"You can only purchase {num(max(self.account.free(), 0) / m.price, 4)} shares of {symbol}.", "quantity": "Order quantity has invalid increment.", "price": "Invalid price."}.get(e.args[0], str(e.args[-1]))
            return wrap({"detail": words} if not coin else {"non_field_errors": [words]})
        self.ask()
        return wrap(self.shown(o, True))

    @part("orders")
    def order(self, symbol, quantity, side, limitPrice=None, stopPrice=None, account_number=None, timeInForce="gtc", extendedHours=False, jsonify=True, market_hours="regular_hours"):
        return self.send(symbol, -1 if str(side).lower() == "sell" else 1, quantity, None, limitPrice, stopPrice, timeInForce, extendedHours, jsonify)

    @part("orders")
    def order_crypto(self, symbol, side, quantityOrPrice, amountIn="quantity", limitPrice=None, timeInForce="gtc", jsonify=True):
        q = {"quantity": quantityOrPrice} if amountIn == "quantity" else {"money": quantityOrPrice}
        return self.send(symbol, -1 if str(side).lower() == "sell" else 1, limit=limitPrice, tif=timeInForce, jsonify=jsonify, coin=True, **q)

    def find(self, key) -> ex.Order | None:
        try:
            return self.account.orders.get(str(uuid.UUID(str(key)).int))
        except ValueError:
            return None

    def listed(self, coin, waiting, info=None) -> list:
        self.ask("orders")
        return pick([self.shown(o) for o in reversed(self.account.orders.values()) if o.market.coin == coin and (o.open or not waiting)], info)

    def drop(self, key):
        self.ask()
        o = self.find(key)
        if o is None:
            return {"detail": "Not found."}
        if o.open:
            self.account.cancel(o.id)
            return {}
        return {"detail": "Order cannot be cancelled at this time."}

    def drop_all(self, coin) -> list:
        out = self.listed(coin, True)
        for x in out:
            self.account.cancel(self.find(x["id"]).id)
        return out

    @part("orders")
    def get_all_stock_orders(self, info=None, account_number=None, start_date=None):
        return self.listed(False, False, info)

    @part("orders")
    def get_all_open_stock_orders(self, info=None, account_number=None):
        return self.listed(False, True, info)

    @part("orders")
    def get_all_crypto_orders(self, info=None):
        return self.listed(True, False, info)

    @part("orders")
    def get_all_open_crypto_orders(self, info=None):
        return self.listed(True, True, info)

    @part("orders")
    def get_stock_order_info(self, orderID):
        self.ask(("order", orderID))
        o = self.find(orderID)
        return self.shown(o) if o else {"detail": "Not found."}

    @part("orders")
    def get_crypto_order_info(self, order_id):
        return self.get_stock_order_info(order_id)

    @part("orders")
    def find_stock_orders(self, **arguments):
        rows = self.listed(False, False)
        if "symbol" in arguments:
            arguments["instrument"] = self.link(arguments.pop("symbol"))
        return [r for r in rows if all(str(r.get(k)) == str(v) or k == "quantity" and float(r[k]) == float(v) for k, v in arguments.items())]

    @part("orders")
    def cancel_stock_order(self, orderID):
        return self.drop(orderID)

    @part("orders")
    def cancel_crypto_order(self, orderID):
        return self.drop(orderID)

    @part("orders")
    def cancel_order(self, orderID):
        return self.drop(orderID)

    @part("orders")
    def cancel_all_stock_orders(self, account_number=None):
        return self.drop_all(False)

    @part("orders")
    def cancel_all_open_orders(self):
        return self.drop_all(False)

    @part("orders")
    def get_all_open_orders(self, info=None):
        return self.listed(False, True, info)

    @part("orders")
    def cancel_all_crypto_orders(self):
        return self.drop_all(True)

    @part("orders")
    def cancel_all_option_orders(self):
        return []

    @part("orders")
    def get_all_option_orders(self, info=None, account_number=None, start_date=None):
        return []

    @part("orders")
    def get_all_open_option_orders(self, info=None, account_number=None):
        return []

    # ---------------------------------------------------------------- coins
    @part("crypto")
    def get_crypto_quote(self, symbol, info=None):
        m = self.m(symbol, True)
        if m is None:
            return None
        r, _ = self.day(m)
        s = m.name[:-3]
        return pick({"ask_price": num(m.price + m.tick / 2), "bid_price": num(m.price - m.tick / 2), "mark_price": num(m.price), "high_price": num(r[2]), "low_price": num(r[3]), "open_price": num(r[1]), "symbol": s + "USD", "id": self.key(s + "USD"), "volume": num(r[5]),
                     "updated_at": utc(self.account.now)}, info)

    @part("crypto")
    def get_crypto_quote_from_id(self, id, info=None):       # noqa: A002
        return self.get_crypto_quote(self.of(id), info)

    @part("crypto")
    def get_crypto_historicals(self, symbol, interval="hour", span="week", bounds="24_7", info=None):
        m = self.m(symbol, True)
        return self.history(m, m.name, interval, span, info) if m else [None]

    @part("crypto")
    def get_crypto_info(self, symbol, info=None):
        m = self.m(symbol, True)
        if m is None:
            return None
        s = m.name[:-3]
        return pick({"asset_currency": {"code": s, "id": self.key(s), "increment": "0.000000010000000000", "name": s, "type": "cryptocurrency"}, "display_only": False, "id": self.key(s + "USD"), "max_order_size": "20.0000000000000000", "min_order_size": "0.000001000000000000",
                     "min_order_price_increment": "0.010000000000000000", "min_order_quantity_increment": "0.000000010000000000", "name": f"{s} to US Dollar", "quote_currency": {"code": "USD", "id": self.key("USD"), "increment": "0.01", "name": "US Dollar", "type": "fiat"},
                     "symbol": f"{s}-USD", "tradability": "tradable"}, info)

    @part("crypto")
    def get_crypto_id(self, symbol):
        return self.get_crypto_info(symbol, "id")

    @part("crypto")
    def get_crypto_currency_pairs(self, info=None):
        return pick([self.get_crypto_info(s) for s in ex.COINS if self.account.available and s + "USD" in self.account.available], info)

    @part("crypto")
    def get_crypto_positions(self, info=None):
        self.ask("positions")
        out = []
        for p in self.held(True):
            s, promised = p.market.name[:-3], self.promised(p.market)
            out.append({"account_id": self.key("account"), "cost_bases": [{"currency_id": self.key("USD"), "direct_cost_basis": num(p.quantity * p.average), "direct_quantity": num(p.quantity, 8), "id": self.key(s + "cost"), "intraday_cost_basis": "0.00", "intraday_quantity": "0.00",
                                                                            "marked_cost_basis": "0.00", "marked_quantity": "0.00"}],
                        "currency": {"code": s, "id": self.key(s), "increment": "0.000000010000000000", "name": s, "type": "cryptocurrency", "brand_color": ""}, "created_at": utc(p.since or 0), "id": self.key(s + "position"), "quantity": num(p.quantity, 8),
                        "quantity_available": num(p.quantity - promised, 8), "quantity_held_for_buy": num(self.promised(p.market, 1), 8), "quantity_held_for_sell": num(promised, 8), "updated_at": utc(self.account.now)})
        return pick(out, info)

    @part("crypto", "profiles")
    def load_crypto_profile(self, info=None):
        return pick({"apex_account_number": None, "created_at": "2015-01-05T15:00:00Z", "id": self.key("account"), "rhs_account_number": "5AB12345", "status": "active", "status_reason_code": "", "updated_at": "2015-01-05T15:00:00Z", "user_id": self.key("user")}, info)

    # ---------------------------------------------------------------- signing on, helpers
    @part("authentication")
    def login(self, username=None, password=None, expiresIn=86400, scope="internal", by_sms=True, store_session=True, mfa_code=None, pickle_path="", pickle_name="", **more):
        return {"access_token": "token", "token_type": "Bearer", "expires_in": expiresIn, "scope": scope, "detail": "logged in with brand new authentication code.", "mfa_code": None, "backup_code": None, "refresh_token": "token"}

    @part("authentication")
    def logout(self):
        return None

    @part("helper")
    def id_for_stock(self, symbol):
        return self.key(symbol)

    @part("helper")
    def round_price(self, price):
        price = float(price)
        return round(price, 6) if price <= 1e-2 else round(price, 4) if price < 1 else round(price, 2)

    @part("helper")
    def filter_data(self, data, info):
        return pick(data, info)

    @part("helper")
    def set_login_state(self, logged_in):
        return None

    @part("helper")
    def update_session(self, key, value):
        return None

    @part("helper")
    def set_output(self, output):
        return None

    @part("helper")
    def request_get(self, url, dataType="regular", payload=None, jsonify_data=True):
        self.ask(("address", url))
        s = str(url).removeprefix(HOME).split("?")[0].strip("/").split("/")
        found = {"accounts": lambda: self.load_account_profile(), "portfolios": lambda: self.load_portfolio_profile(), "positions": lambda: self.get_open_stock_positions(), "instruments": lambda: self.get_instrument_by_url(url) if len(s) > 1 else self.get_instruments_by_symbols(
            (payload or {}).get("symbol") or (payload or {}).get("query")), "quotes": lambda: self.get_stock_quote_by_symbol(s[1]) if len(s) > 1 else self.get_quotes((payload or {}).get("symbols")), "orders": lambda: self.get_stock_order_info(s[1]) if len(s) > 1 else
            self.get_all_stock_orders()}.get(s[0], lambda: None)()
        if dataType in ("results", "pagination"):
            return found if isinstance(found, list) else [found] if found else []
        return found[0] if dataType == "indexzero" and isinstance(found, list) and found else {"results": found, "next": None} if isinstance(found, list) else found


def _bought_and_sold() -> None:
    """order_buy_market, order_sell_limit, order_buy_crypto_by_price ... : the same few things in every wording"""
    def make(name, words, way, coin):
        args = [w for w in words if w != "account_number" or not coin]
        spec = inspect.Signature([inspect.Parameter(w.split("=")[0], inspect.Parameter.POSITIONAL_OR_KEYWORD, default={"gtc": "gtc", "gfd": "gfd", "None": None, "False": False, "True": True, "percentage": "percentage"}[w.split("=")[1]] if "=" in w else inspect.Parameter.empty)
                                  for w in args])

        def call(self, *a, **k):
            x = spec.bind(*a, **k)
            x.apply_defaults()
            g = x.arguments
            more = {}
            if "trailAmount" in g:
                more = {"trail_percent" if g["trailType"] == "percentage" else "trail": float(g["trailAmount"])}
            return self.send(g["symbol"], way, g.get("quantity"), g.get("amountInDollars"), g.get("limitPrice"), g.get("stopPrice"), g["timeInForce"], g.get("extendedHours", False), g["jsonify"], coin, **more)
        call.__name__ = name
        part("orders")(call)
        setattr(Robin, name, call)

    tail = ["account_number=None", "timeInForce=gtc", "extendedHours=False", "jsonify=True", "market_hours=None"]
    some = ["account_number=None", "timeInForce=gfd", "extendedHours=False", "jsonify=True", "market_hours=None"]
    for side, way in (("buy", 1), ("sell", -1)):
        for name, words in {"market": ["symbol", "quantity"] + tail, "fractional_by_quantity": ["symbol", "quantity"] + some, "fractional_by_price": ["symbol", "amountInDollars"] + some, "limit": ["symbol", "quantity", "limitPrice"] + tail,
                            "stop_loss": ["symbol", "quantity", "stopPrice"] + tail, "stop_limit": ["symbol", "quantity", "limitPrice", "stopPrice"] + tail, "trailing_stop": ["symbol", "quantity", "trailAmount", "trailType=percentage", "timeInForce=gtc", "extendedHours=False", "jsonify=True"]}.items():
            make(f"order_{side}_{name}", words, way, False)
        for name, words in {"by_price": ["symbol", "amountInDollars"], "by_quantity": ["symbol", "quantity"], "limit": ["symbol", "quantity", "limitPrice"], "limit_by_price": ["symbol", "amountInDollars", "limitPrice"]}.items():
            make(f"order_{side}_crypto_{name}", words + ["timeInForce=gtc", "jsonify=True"], way, True)


_bought_and_sold()
EMPTY = ("get_open_option_positions get_all_option_positions get_aggregate_positions get_aggregate_open_positions get_market_options find_options_by_expiration find_options_by_strike find_options_by_expiration_and_strike find_options_by_specific_profitability find_tradable_options "
         "get_option_market_data get_option_market_data_by_id get_option_instrument_data get_option_instrument_data_by_id get_option_historicals get_dividends get_dividends_by_instrument get_notifications get_bank_transfers get_card_transactions get_linked_bank_accounts get_wire_transfers "
         "get_documents get_margin_calls get_margin_interest get_stock_loan_payments get_interest_payments get_subscription_fees get_referrals get_top_movers_sp500 find_options_for_list_of_stocks_by_expiration_date get_stock_split_by_symbol").split()
PARTS = "account authentication crypto export globals helper markets options orders profiles stocks urls".split()


def modules(account: ex.Account, ask) -> dict:
    Robin.account, Robin.ask, Robin.known, Robin.seen = account, staticmethod(ask), {}, {}
    robin = Robin()
    out = {f"robin_stocks.{v}{p}": types.ModuleType(f"robin_stocks.{v}{p}") for v in ("", "robinhood.") for p in PARTS}
    top, old = types.ModuleType("robin_stocks.robinhood"), types.ModuleType("robin_stocks")
    out |= {"robin_stocks": old, "robin_stocks.robinhood": top}
    flat = {n: getattr(robin, n) for f in WHAT.values() for n in f}

    def nothing(name):
        def call(*a, **k):
            ask()
            return {"detail": "not to be had here"} if name.startswith("order_") else []
        call.__name__ = name
        return call
    flat |= {n: nothing(n) for n in EMPTY}

    def other(name):
        """a function nobody listed: an order is refused, everything else is empty"""
        if name.startswith("_") or name in PARTS:
            raise AttributeError(name)
        return nothing(name)
    for full, m in out.items():
        name = full.split(".")[-1]
        if name in PARTS:
            m.__dict__.update({n: getattr(robin, n) for n in WHAT.get(name, {})})
        else:
            m.__path__ = []
            m.__dict__.update(flat)
        m.__getattr__ = other
        m.__dict__["SESSION"] = quiet.Quiet("SESSION")
    for p in PARTS:
        setattr(top, p, out["robin_stocks.robinhood." + p])
        setattr(old, p, out["robin_stocks." + p])
    old.robinhood = top
    return out

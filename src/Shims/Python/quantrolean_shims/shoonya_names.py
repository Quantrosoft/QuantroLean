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
"""shoonya_names.py: NorenRestApiPy, the client of Shoonya, Flattrade and other brokers of India that run on Noren, on the account of exchange.py.

The prices, the stand-ins for India's shares, the day of its exchange and what the broker does by itself are those of india_names.py. Written after the
public description of the client: every number of an answer is a text, a list has its newest row first, a failure is {"stat": "Not_Ok", "emsg": ...}
(a dictionary) from the lists of orders and prices and None from the others."""
from __future__ import annotations

import enum
import json
import re
import time
import types

from . import exchange as ex
from . import india_names as india

KINDS = {"MKT": "MARKET", "LMT": "LIMIT", "SL-LMT": "SL", "SL-MKT": "SL-M"}
PRODUCTS = {"I": "MIS", "C": "CNC", "M": "NRML", "B": "BO", "H": "CO"}
STATES = {"complete": "COMPLETE", "rejected": "REJECTED", "cancelled": "CANCELED", "trigger": "TRIGGER_PENDING", "open": "OPEN"}


class FeedType(enum.Enum):
    TOUCHLINE = 1
    SNAPQUOTE = 2


class ProductType:
    Delivery, Intraday, Normal, CF = "C", "I", "M", "M"


class PriceType:
    Market, Limit, StopLossLimit, StopLossMarket = "MKT", "LMT", "SL-LMT", "SL-MKT"


class BuyorSell:
    Buy, Sell = "B", "S"


class NorenApi(india.Core, india.Feed):
    def __init__(self, host="", websocket="", eodhost="", *a, **k):
        self.host, self.on, self.calls, self.susertoken = host, False, {}, "demo"
        self.start(self)

    # ---- the session
    def login(self, userid="", password="", twoFA="", vendor_code="", api_secret="", imei="", *a, **k):
        self.user = userid or "FA0001"
        return {"request_time": self.clock(), "stat": "Ok", "susertoken": "demo", "actid": self.user, "uname": "DEMO", "uid": self.user, "brkname": "FINV", "email": "demo@example.com", "lastaccesstime": str(int(self.account.now)),
                "prarr": [{"prd": p, "s_prdt_ali": n, "exch": ["NSE", "BSE"]} for p, n in PRODUCTS.items()], "exarr": ["NSE", "BSE", "NFO", "MCX", "CDS"]}

    def set_session(self, userid="", password="", usertoken="", *a, **k):
        self.user, self.susertoken = userid or "FA0001", usertoken
        return True

    injectOAuthHeader = set_session

    def logout(self):
        return {"stat": "Ok", "request_time": self.clock()}

    def clock(self, t=None) -> str:
        return f"{india.wall(self.account.now if t is None else t):%H:%M:%S %d-%m-%Y}"

    # ---- the instruments
    def _named(self, symbol) -> str:
        """RELIANCE-EQ, Nifty 50, NIFTY30JAN25F"""
        r = self.row(symbol)
        return {"NIFTY 50": "Nifty 50", "NIFTY BANK": "Nifty Bank"}.get(symbol, symbol) if r.kind == "INDEX" else f"{india.SHORT.get(r.base, r.base)}{r.expiry:%d%b%y}F".upper() if r.expiry else symbol + "-EQ"

    def _symbol(self, name, exchange="NSE"):
        """the symbol behind a trading symbol or a token; None: an option"""
        s = str(name or "").strip().upper()
        if re.search("[0-9]{2}[A-Z]{3}[0-9]{2}[CP][0-9.]+$", s):
            return None
        dated = next((k for k, r in self.rows().items() if r.expiry and self._named(k) == s), None) if s[-1:] == "F" and any(c.isdigit() for c in s) else None
        return dated or self.symbol(s, exchange)

    def _scrip(self, symbol) -> dict:
        r = self.row(symbol)
        return {"exch": r.exchange, "token": str(r.token), "tsym": self._named(symbol), "cname": r.base, "instname": {"INDEX": "UNDIND", "FUT": "FUTIDX" if r.base in india.INDICES else "FUTSTK"}.get(r.kind, "EQ"), "pp": "2", "ls": str(r.lot),
                "ti": "0.05", **({"dname": f"{india.SHORT.get(r.base, r.base)} {r.expiry:%d%b%y} FUT".upper(), "exd": f"{r.expiry:%d-%b-%Y}".upper()} if r.expiry else {})}

    def searchscrip(self, exchange="NSE", searchtext="", *a, **k):
        words = str(searchtext).upper().replace("-EQ", "").split()
        want = [w for w in words if w not in ("FUT", "INDEX")]
        if not words or {"CE", "PE"} & set(words) or india.plain(searchtext) is None:       # [NO-OPTIONS]
            return None
        rows = [s for s, r in self.rows().items() if (r.exchange == str(exchange).upper() or r.kind == "INDEX" and str(exchange).upper() == "NSE") and all(w in s.upper() or w in self._named(s).upper() for w in want)]
        base = india.plain(" ".join(want))
        if not rows and str(exchange).upper() in ("NSE", "BSE") and base:
            rows = [self.row(base).symbol]
        rows.sort(key=lambda s: (s != base, self.row(s).expiry or self.table_day, len(s)))
        return {"stat": "Ok", "values": [self._scrip(s) for s in rows[:50]]} if rows else None

    def get_security_info(self, exchange="NSE", token="", *a, **k):
        s = self._symbol(token, exchange)
        return None if s is None else {"stat": "Ok", "request_time": self.clock(), **self._scrip(s)}

    def get_option_chain(self, *a, **k):
        return None

    # ---- prices
    def _shown(self, symbol) -> dict | None:
        x = self.shown(symbol)
        if x is None:
            return None
        return {**self._scrip(symbol), "lp": f"{x.price:.2f}", "o": f"{x.open:.2f}", "h": f"{x.high:.2f}", "l": f"{x.low:.2f}", "c": f"{x.before:.2f}", "v": str(x.volume), "ltq": "1", "ltt": f"{x.at:%H:%M:%S}", "ap": f"{x.price:.2f}",
                "pc": f"{100 * (x.price / x.before - 1) if x.before else 0.0:.2f}", "ft": str(int(self.account.now)), "uc": f"{x.before * 1.1:.2f}", "lc": f"{x.before * 0.9:.2f}",
                **{k + str(n): v for n in range(1, 6) for k, v in (("bp", f"{x.price - 0.05 * (n - 1):.2f}"), ("sp", f"{x.price + 0.05 * (n - 1):.2f}"), ("bq", "100"), ("sq", "100"), ("bo", "1"), ("so", "1"))}}

    def get_quotes(self, exchange="NSE", token="", *a, **k):
        s = self._symbol(token, exchange)
        got = self._shown(s) if s else None
        return got and {"request_time": self.clock(), "stat": "Ok", **got}

    def get_time_price_series(self, exchange="NSE", token="", starttime=None, endtime=None, interval=None, *a, **k):
        s, seconds = self._symbol(token, exchange), 60 * int(float(interval or 1))
        since = india.moment(starttime)
        r = self.candles(s, seconds, self.account.now // 86400 * 86400 if since is None else since, india.moment(endtime)) if s else ()
        if not len(r):
            return None
        return [{"stat": "Ok", "time": f"{india.wall(t):%d-%m-%Y %H:%M:%S}", "ssboe": str(int(t)), "into": f"{o:.2f}", "inth": f"{h:.2f}", "intl": f"{lo:.2f}", "intc": f"{c:.2f}", "intvwap": f"{(h + lo + c) / 3:.2f}", "intv": str(int(v)),
                 "intoi": "0", "v": str(int(v)), "oi": "0"} for t, o, h, lo, c, v in r[::-1].tolist()]

    def get_daily_price_series(self, exchange="NSE", tradingsymbol="", startdate=None, enddate=None, *a, **k):
        s = self._symbol(tradingsymbol, exchange)
        r = self.candles(s, 86400, india.moment(startdate), india.moment(enddate)) if s else ()
        return [json.dumps({"time": f"{india.wall(t):%d-%b-%Y}".upper(), "into": f"{o:.2f}", "inth": f"{h:.2f}", "intl": f"{lo:.2f}", "intc": f"{c:.2f}", "ssboe": str(int(t)), "intv": f"{v:.2f}"}) for t, o, h, lo, c, v in r[::-1].tolist()] if len(r) else None

    # ---- orders
    def place_order(self, buy_or_sell="B", product_type="I", exchange="NSE", tradingsymbol="", quantity=0, discloseqty=0, price_type="MKT", price=0.0, trigger_price=None, retention="DAY", amo="NO", remarks=None, bookloss_price=0.0,
                    bookprofit_price=0.0, trail_price=0.0, **more):
        s = self._symbol(tradingsymbol, exchange)
        side = 1 if str(buy_or_sell).upper()[:1] == "B" else -1
        o = self.place(s, side, quantity, KINDS.get(str(price_type).upper(), "MARKET"), price, trigger_price, PRODUCTS.get(str(product_type).upper(), "MIS"), remarks, named=str(tradingsymbol))
        loss, gain = india.number(bookloss_price), india.number(bookprofit_price)
        if (loss or gain) and o.status != "rejected" and str(product_type).upper() in ("B", "H"):        # a bracket: its ways from the entry's price
            base = o.average or india.number(price) or o.market.price
            self.account.attach(o, loss=base - side * loss if loss else None, gain=base + side * gain if gain else None, gain_kind="limit", note={**o.note, "asked": "LIMIT"})
        return {"request_time": self.clock(), "stat": "Ok", "norenordno": o.id}

    def modify_order(self, orderno="", exchange="NSE", tradingsymbol="", newquantity=None, newprice_type=None, newprice=0.0, newtrigger_price=None, *a, **k):
        o = self.change(orderno, newquantity, KINDS.get(str(newprice_type).upper()) if newprice_type else None, newprice, newtrigger_price)
        return o and {"request_time": self.clock(), "stat": "Ok", "result": o.id}

    def cancel_order(self, orderno="", *a, **k):
        o = self.account.orders.get(str(orderno))
        if o is None or not o.open:
            return None
        self.account.cancel(o.id)
        return {"request_time": self.clock(), "stat": "Ok", "result": o.id}

    def exit_order(self, orderno="", product_type="H", *a, **k):
        """a bracket is left: what waits is cancelled, what is held closed"""
        o = self.account.orders.get(str(orderno))
        if o is None:
            return None
        for c in [c for c in self.account.waiting.values() if c.parent == o.id]:
            self.account.cancel(c.id)
        self.account.cancel(o.id)
        have = self.account.held(o.market, o.bucket)
        if have * o.side > 0:
            self.place(o.name, -o.side, min(abs(have), o.quantity), "MARKET", None, None, "MIS", None, symbol=o.name)
        return {"request_time": self.clock(), "stat": "Ok", "dmsg": o.id}

    def _order(self, o) -> dict:
        r, state = self.row(o.name), self.state(o)
        row = {"stat": "Ok", "norenordno": o.id, "uid": "FA0001", "actid": "FA0001", "exch": r.exchange, "tsym": o.note.get("named") or self._named(o.name), "token": str(r.token), "qty": str(int(o.quantity or o.note.get("quantity") or 0)),
               "trantype": "B" if o.side > 0 else "S", "prctyp": next((k for k, v in KINDS.items() if v == o.note.get("asked")), "MKT"), "ret": "DAY", "prd": next((k for k, v in PRODUCTS.items() if v == o.note.get("product")), "I"),
               "status": STATES[state], "prc": f"{o.price or o.note.get('price') or 0.0:.2f}", "trgprc": f"{o.stop or o.note.get('trigger') or 0.0:.2f}", "fillshares": str(int(o.filled)), "avgprc": f"{o.average or 0.0:.2f}", "remarks": o.tag or "",
               "norentm": self.clock(o.updated), "exch_tm": self.clock(o.updated), "exchordid": o.id, "rejreason": o.note.get("words", ""), "pp": "2", "ls": str(r.lot), "ti": "0.05"}
        return row

    def get_order_book(self):
        self.ask("orders")
        return [self._order(o) for o in reversed(self.today())] or None

    def single_order_history(self, orderno="", *a, **k):
        self.ask(("order", str(orderno)))
        o = self.account.orders.get(str(orderno))
        if o is None:
            return None
        now = self._order(o)
        return [now] + [{**now, "status": s, "fillshares": "0", "avgprc": "0.00", "rejreason": ""} for s in ("OPEN", "PENDING") if s != now["status"]]

    def get_trade_book(self):
        self.ask("trades")
        done = [o for o in reversed(self.today()) if o.filled]
        return [{**self._order(o), "flid": o.id, "fltm": self.clock(o.updated), "flqty": str(int(o.filled)), "flprc": f"{o.average:.2f}", "flleg": "1"} for o in done] or None

    # ---- the account
    def get_positions(self):
        self.ask("positions")
        return [{"stat": "Ok", "uid": "FA0001", "actid": "FA0001", "exch": p.row.exchange, "tsym": self._named(p.symbol), "token": str(p.row.token), "prd": next((k for k, v in PRODUCTS.items() if v == p.product), "I"), "netqty": str(p.quantity),
                 "netavgprc": f"{p.average:.2f}", "daybuyqty": str(int(p.nb)), "daysellqty": str(int(p.ns)), "daybuyavgprc": f"{p.ab:.2f}", "daysellavgprc": f"{p.as_:.2f}", "lp": f"{p.ltp:.2f}", "urmtom": f"{p.open_gain:.2f}",
                 "rpnl": f"{p.gain - p.open_gain:.2f}", "ls": str(p.row.lot), "mult": "1", "prcftr": "1.000000", "cfbuyqty": str(max(p.over, 0)), "cfsellqty": str(max(-p.over, 0)), "openbuyqty": "0", "opensellqty": "0"}
                for p in self.positions() if not p.holding] or None

    def get_holdings(self, product_type=None):
        self.ask("holdings")
        return [{"stat": "Ok", "exch_tsym": [{"exch": "NSE", "token": str(p.row.token), "tsym": self._named(p.symbol)}], "holdqty": str(p.quantity), "npoadqty": str(p.quantity), "upldprc": f"{p.average:.2f}", "usedqty": "0", "prd": "C"}
                for p in self.positions() if p.holding] or None

    def get_limits(self, product_type=None, segment=None, exchange=None):
        self.ask("limits")
        free, whole, bound = self.money()
        return {"request_time": self.clock(), "stat": "Ok", "prfname": "SHOONYA", "cash": f"{free + bound:.2f}", "payin": "0.00", "payout": "0.00", "marginused": f"{bound:.2f}", "brkcollamt": "0.00", "collateral": "0.00", "unclearedcash": "0.00"}

    def position_product_conversion(self, *a, **k):
        return {"request_time": self.clock(), "stat": "Ok"}

    def span_calculator(self, *a, **k):
        return {"request_time": self.clock(), "stat": "Ok", "span": "0.00", "expo": "0.00"}

    # ---- the socket
    def start_websocket(self, subscribe_callback=None, order_update_callback=None, socket_open_callback=None, socket_close_callback=None, socket_error_callback=None, *a, **k):
        self.calls = {"tick": subscribe_callback, "order": order_update_callback, "open": socket_open_callback, "close": socket_close_callback}
        if not self.on:
            self.begin(True)

    def close_websocket(self):
        self.on = False
        if self.calls.get("close"):
            self.calls["close"]()

    def subscribe(self, instrument, feed_type=None, *a, **k):
        for name in [instrument] if isinstance(instrument, str) else instrument:
            exchange, _, token = str(name).partition("|")
            s = self._symbol(token or exchange, exchange if token else "NSE")
            if s:
                self.wanted[s] = "tk"

    def unsubscribe(self, instrument, feed_type=None, *a, **k):
        for name in [instrument] if isinstance(instrument, str) else instrument:
            self.wanted.pop(self._symbol(str(name).partition("|")[2] or name), None)

    def subscribe_orders(self, *a, **k):
        return None

    unsubscribe_orders = subscribe_orders

    def opened(self) -> None:
        if self.calls.get("open"):
            self.calls["open"]()

    def changed(self, o) -> None:
        if self.calls.get("order"):
            state = self.state(o)
            self.calls["order"]({"t": "om", **self._order(o), "reporttype": {"complete": "Fill", "rejected": "Rejected", "cancelled": "Canceled"}.get(state, "NewAck")})

    def tell(self, symbols) -> None:
        for s in symbols:
            x = self._shown(s)
            if x and self.calls.get("tick"):
                kind = self.wanted.get(s, "tf")
                self.wanted[s] = "tf"       # the first is the acknowledgement, with the names
                self.calls["tick"]({"t": kind, "e": x["exch"], "tk": x["token"], "ts": x["tsym"], **{k: x[k] for k in ("lp", "pc", "o", "h", "l", "c", "ap", "v", "ft", "bp1", "sp1", "bq1", "sq1")}})


def modules(account: ex.Account, ask) -> dict:
    out = {}
    for path, names in (("NorenRestApiPy", {}), ("NorenRestApiPy.NorenApi", {"NorenApi": NorenApi, "FeedType": FeedType, "ProductType": ProductType, "PriceType": PriceType, "BuyorSell": BuyorSell, "time": time})):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
    out["NorenRestApiPy"].NorenApi = out["NorenRestApiPy.NorenApi"]
    return out | {"NorenRestApi": out["NorenRestApiPy"], "NorenRestApi.NorenApi": out["NorenRestApiPy.NorenApi"]}

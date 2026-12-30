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
"""india_names.py: what programs around the clients of India's brokers ask for, on the account of exchange.py: kiteconnect (Zerodha), dhanhq, SmartApi
(Angel One), fyers_apiv3 and openalgo.

[INDIAN-DAY] Nobody has the prices of India's shares here. Shares of New York stand in for them, and their session is moved: 9:30 to 15:45 in New York
is 9:15 to 15:30 of the same date in India, so that a program which waits for the open, counts the candles since 9:15 or leaves at 15:15 does so at the
same place of the day. Gold, silver and crude oil keep their own hours, 9:00 to 23:30 in India. The trades in the results carry the moment of the price
in the world (`Market.real`).
[STAND-INS] NIFTY 50 is the S&P 500 times four, NIFTY BANK the Nasdaq 100 times 2.4, SENSEX the Dow times two: programs count in points of the index. Each
share has one of New York's of its trade; the result's `substituted` names them.
[NO-OPTIONS] An option has no price here: no instrument list has one, an order for one is refused.
[SQUARE-OFF] The broker closes an intraday position at 15:20, as it does there.
[HOLDINGS] What is bought for delivery cannot be sold before it is held; from the next day on it is a holding and no position."""
from __future__ import annotations

import csv
import datetime as dt
import functools
import io
import json
import logging
import os
import re
import threading
import time
import types
import urllib.parse
import zlib
from collections import namedtuple

import numpy as np
import pandas as pd

from . import exchange as ex
from .quiet import Quiet

EAST = 19800
IST = dt.timezone(dt.timedelta(seconds=EAST))
OPEN, CLOSE = 13500, 36000      # 9:15 and 15:30 in India, seconds of the UTC day
FRAMES = {"minute": 60, "day": 86400, "d": 86400, "1d": 86400, "week": 604800, "w": 604800, "hour": 3600, "h": 3600, "one_minute": 60, "three_minute": 180, "five_minute": 300, "ten_minute": 600,
          "fifteen_minute": 900, "thirty_minute": 1800, "one_hour": 3600, "one_day": 86400}
FRAMES |= {f"{n}{word}": 60 * n for word in ("minute", "m", "min", "") for n in (1, 2, 3, 5, 10, 15, 20, 25, 30, 45, 60, 75, 120, 240)} | {f"{n}{word}": 3600 * n for word in ("hour", "h") for n in (1, 2, 3, 4)}

SHARES = """RELIANCE:XOM:2885 TCS:MSFT:11536 HDFCBANK:JPM:1333 ICICIBANK:BAC:4963 INFY:ORCL:1594 HINDUNILVR:PG:1394 ITC:KO:1660 SBIN:WFC:3045 BHARTIARTL:VZ:10604 KOTAKBANK:C:1922
LT:CAT:11483 AXISBANK:MS:5900 ASIANPAINT:LOW:236 MARUTI:F:10999 SUNPHARMA:JNJ:3351 TITAN:COST:3506 BAJFINANCE:AXP:317 BAJAJFINSV:V:16675 WIPRO:IBM:3787 HCLTECH:CSCO:7229 TECHM:INTC:13538
ULTRACEMCO:LIN:11532 NESTLEIND:PEP:17963 NTPC:NEE:11630 POWERGRID:SO:14977 ONGC:CVX:2475 TATAMOTORS:GM:3456 TATASTEEL:NUE:3499 JSWSTEEL:FCX:11723 HINDALCO:APD:1363 COALINDIA:COP:20374
ADANIENT:GE:25 ADANIPORTS:UPS:15083 CIPLA:MRK:694 DRREDDY:PFE:881 DIVISLAB:LLY:10940 EICHERMOT:DE:910 GRASIM:DOW:1232 HEROMOTOCO:TSLA:1348 INDUSINDBK:GS:5258 BPCL:MPC:526 BRITANNIA:GIS:547
M&M:CMI:2031 SBILIFE:MET:21808 HDFCLIFE:PRU:467 UPL:CTVA:11287 BAJAJ-AUTO:PCAR:16669 APOLLOHOSP:UNH:157 TATACONSUM:MDLZ:3432 VEDL:NEM:3063 IOC:VLO:1624 GAIL:KMI:4717 SHREECEM:SHW:3103
ZEEL:DIS:3812 TATAPOWER:DUK:3426 BANKBARODA:USB:4668 PNB:PNC:10666 CANBK:TFC:10794 YESBANK:KEY:11915 IDEA:T:14366 DLF:AMT:14732 LICHSGFIN:SCHW:1997 VOLTAS:CARR:3718 HINDPETRO:PSX:1406
BHEL:EMR:438 INDIGO:DAL:11195 HAVELLS:ETN:9819 PIDILITIND:ECL:2664 BIOCON:AMGN:11373 SIEMENS:HON:3150 DABUR:CL:772 GODREJCP:KMB:10099 MARICO:HSY:4067 LUPIN:BMY:10440 AUROPHARMA:ABBV:275
AMBUJACEM:FAST:1270 ACC:MMM:22 SAIL:AA:2963 NMDC:SLB:15332 RECLTD:AIG:15355 PFC:ALL:14299 IRCTC:BKNG:13611 TRENT:TJX:1964 JIOFIN:PYPL:18143 SHRIRAMFIN:COF:4306 BEL:RTX:383 HAL:LMT:2303
ETERNAL:UBER:5097 ZOMATO:UBER:5097 TATACHEM:DD:3405 BHARATFORG:PH:422 MUTHOOTFIN:SPGI:23650 SRF:PPG:3273 ICICIPRULI:AFL:18652 CHOLAFIN:BLK:685 TVSMOTOR:HAS:8479 BERGEPAINT:EL:404
COLPAL:CHD:15141 FEDERALBNK:FITB:1023 IDFCFIRSTB:RF:11184 ASHOKLEY:URI:212 MOTHERSON:APTV:4204 NAUKRI:EXPE:13751 IGL:ED:11262 GLENMARK:GILD:7406 JINDALSTEL:STLD:6733 TORNTPHARM:REGN:3518
UNIONBANK:HBAN:10753 IDBI:MTB:1476 SUZLON:FSLR:12018 HDFC:MA:1330 MCDOWELL-N:STZ:10447 INFRATEL:CCI:29135 CENTURYTEX:IP:625 RBLBANK:CFG:18391""".split()
POOL = """AAPL NVDA AMZN GOOGL META AMD NFLX ADBE CRM QCOM TXN AVGO WMT HD MCD NKE SBUX TGT BA UNP FDX LMT MU AMAT LRCX KLAC PANW ISRG VRTX MDT ABT TMO DHR BMY CVS CI HUM ELV BK STT CME ICE MCO
MMC AON CB TRV PGR SYK BDX BSX ZTS ADP PAYX INTU NOW SNPS CDNS ROST DG DLTR EBAY MAR HLT YUM CMG KR SYY ADM MO PM OXY EOG DVN HAL BKR WMB OKE AEP EXC SRE D PEG XEL WM RSG CSX NSC ITW ROK DOV""".split()
STAND = {a: b for a, b, _ in (s.split(":") for s in SHARES)}
NSE = {a: int(n) for a, _, n in (s.split(":") for s in SHARES)}
# an index: the market here, how many of its points make one there, the numbers Kite, Angel One and Dhan give it, its other names
Index = namedtuple("Index", "market points kite angel dhan names")
INDICES = {"NIFTY 50": Index("US500", 4.0, 256265, 99926000, 13, "NIFTY NIFTY50 ^NSEI NSEI NIFTYFIFTY NIFTY-50"),
           "NIFTY BANK": Index("NAS100", 2.4, 260105, 99926009, 25, "BANKNIFTY NIFTYBANK ^NSEBANK NSEBANK BANK-NIFTY"),
           "SENSEX": Index("US30", 2.0, 265, 99919000, 51, "^BSESN BSESN BSESENSEX SENSEX50 BANKEX"),
           "NIFTY FIN SERVICE": Index("SPY", 40.0, 257801, 99926037, 27, "FINNIFTY NIFTYFINSERVICE NIFTYFINSRV2550"),
           "NIFTY MID SELECT": Index("IWM", 55.0, 288009, 99926074, 442, "MIDCPNIFTY NIFTYMIDSELECT NIFTYMIDCAPSELECT"),
           "NIFTY IT": Index("XLK", 170.0, 259849, 99926008, 29, "NIFTYIT CNXIT ^CNXIT"),
           "INDIA VIX": Index("VIX", 1.0, 264969, 99926017, 21, "INDIAVIX ^INDIAVIX")}
OTHER = {n: k for k, x in INDICES.items() for n in x.names.split()} | {k.replace(" ", ""): k for k in INDICES}
GOODS = {"GOLD": ("XAUUSD", 29.0), "GOLDM": ("XAUUSD", 29.0), "GOLDPETAL": ("XAUUSD", 29.0), "GOLDGUINEA": ("XAUUSD", 29.0), "GOLDTEN": ("XAUUSD", 29.0), "SILVER": ("XAGUSD", 3000.0), "SILVERM": ("XAGUSD", 3000.0),
         "SILVERMIC": ("XAGUSD", 3000.0), "CRUDEOIL": ("SPOTCRUDE", 85.0), "CRUDEOILM": ("SPOTCRUDE", 85.0), "BRCRUDEOIL": ("SPOTBRENT", 85.0), "NATURALGAS": ("SPOTBRENT", 3.5), "NATGASMINI": ("SPOTBRENT", 3.5),
         "COPPER": ("XAGUSD", 28.0), "ZINC": ("XAGUSD", 9.0), "USDINR": ("USDJPY", 0.57)}
POINTS = {x.market: x.points for x in INDICES.values()} | {m: p for m, p in reversed(GOODS.values())}
LOTS = {"NIFTY 50": 75, "NIFTY BANK": 30, "SENSEX": 20, "NIFTY FIN SERVICE": 65, "NIFTY MID SELECT": 120}
SHORT = {"NIFTY 50": "NIFTY", "NIFTY BANK": "BANKNIFTY", "NIFTY FIN SERVICE": "FINNIFTY", "NIFTY MID SELECT": "MIDCPNIFTY"}
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
WHERE = r"(?:NSE|BSE|NFO|BFO|MCX|CDS|BCD|NCO|INDICES|IDX_I|(?:NSE|BSE)_(?:EQ|INDEX|FNO|FO|CURRENCY)|MCX_(?:COMM|FO))[:|]"
FUTURE = re.compile(rf"([A-Z][A-Z0-9 &-]*?)-?\d{{0,2}}-?(?:{'|'.join(MONTHS)})-?\d{{0,4}}-?FUT")
WORDS = set("""BUY SELL NSE BSE NFO MCX CDS BFO EQ MARKET LIMIT SL SL-M MIS CNC NRML DAY IOC CE PE FUT OPT OPEN HIGH LOW CLOSE VOLUME DATE TIME TRUE FALSE NONE LONG SHORT COMPLETE REJECTED CANCELLED INTRADAY INTRA DELIVERY UTC IST
BUYING SELLING GET POST API KEY TOKEN ERROR INFO DEBUG WARNING ATR RSI MACD EMA SMA VWAP ADX INDEX EQUITY MARGIN LTP SYMBOL SIGNAL ENTRY EXIT TARGET STOP STOPLOSS PROFIT LOSS HOLD WAIT UP DOWN RED GREEN BULLISH BEARISH FLAT OPTIDX
OPTSTK FUTIDX FUTSTK BO CO AMO NORMAL STRONG WEAK PENDING FILLED TRADED TRANSIT YES NO ALL ANY AND OR NOT ID PNL QTY PRICE""".split())
Row = namedtuple("Row", "symbol base token exchange kind expiry lot")


class SessionMarket(ex.Market):
    """[INDIAN-DAY] a market whose session stands at India's hours; `unit`: how many of its points a point of the program's market is"""

    def __init__(self, folders, name, begin, end, lead=500, unit=1.0):
        points = POINTS.get(name, 1.0)
        super().__init__(folders, name, begin, end + 86400, lead, points)
        self.unit, self.quote, self.pair, self.share = points, "USD", False, False
        if name in {m for m, _ in GOODS.values()}:
            self.from_, self.to_, self.anchor = 12600, 64800, 1800
            second = self.t % 86400
            keep = (second >= self.from_) & (second < self.to_)
            self._only(keep)
            self.was = self.t
        else:
            self.from_, self.to_, self.anchor = OPEN, CLOSE, 2700
            there = ex.new_york(self.t)
            second = there % 86400
            keep = (second >= 34200) & (second < 34200 + CLOSE - OPEN)
            self._only(keep)
            self.was, self.t = self.t, there[keep] - 34200 + OPEN
        self._only(self.t < end)
        self.was = self.was[:len(self.t)]
        self.day = self.t // 86400

    def _only(self, keep) -> None:
        for k in ("t", "o", "h", "l", "c", "v", "day"):
            setattr(self, k, getattr(self, k)[keep])

    def trading(self, now) -> bool:
        return self.i >= 0 and self.from_ <= now % 86400 < self.to_ and self.t[self.i] // 86400 == now // 86400 and now - self.t[self.i] < 3600

    def real(self, t: float) -> float:
        i = max(int(np.searchsorted(self.t, int(t), side="right")) - 1, 0)
        return float(self.was[i] + min(max(t - self.t[i], 0), 59))


def plain(name) -> str | None:
    """RELIANCE of NSE:RELIANCE-EQ, RELIANCE.NS or RELIANCE25JANFUT, NIFTY 50 of ^NSEI or NSE:NIFTY50-INDEX; None: an option"""
    s = re.sub("^" + WHERE, "", str(name or "").strip().upper())
    s = re.sub(r"\.(NS|BO|NSE|BSE)$|-(EQ|BE|SM|INDEX|I|II)$", "", s)
    if re.search(r"\d-?(CE|PE)$|\d-(CALL|PUT)$|-(CE|PE)$|\d(CALL|PUT)$", s):
        return None
    dated = FUTURE.fullmatch(s)
    s = dated[1] if dated else s
    return OTHER.get(s) or OTHER.get(s.replace(" ", "").replace("_", "")) or s


class Names(dict):
    """[STAND-INS] the market behind a name, as `Account.aliases`"""

    def __init__(self, account):
        super().__init__()
        self.account = account

    def get(self, name, default=None):
        base = plain(name)
        if not base:
            return default
        if base not in self:
            here = self.account.available
            market = INDICES[base].market if base in INDICES else GOODS[base][0] if base in GOODS else STAND.get(base)
            if market is None and base in here:         # a market of the world
                return base
            if market not in here:
                taken = set(self.values()) | set(STAND.values())
                market = next((m for m in POOL if m in here and m not in taken), None) or next((m for m in POOL if m in here), None)
            self[base] = self.account.substituted[base] = market
        return dict.get(self, base, default)

    def __getitem__(self, name):
        base = plain(name)
        return dict.__getitem__(self, base) if dict.__contains__(self, base) else base


@functools.lru_cache(200_000)
def wall(t: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(t, IST)


def moment(value, end: bool = False) -> float | None:
    """epoch seconds of a time in India: a date, a datetime, text, a number; a day alone counts to its end where it ends something"""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value) / (1000.0 if value > 1e11 else 1.0)
    alone = type(value) is dt.date or isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d?-\d\d?|\d\d-\d\d-\d{4}|\d{8}", value.strip())
    if isinstance(value, str) and re.fullmatch(r"\d{9,13}(\.\d+)?", value):
        return moment(float(value))
    t = pd.to_datetime(value, dayfirst=bool(isinstance(value, str) and re.match(r"\d\d-\d\d-\d{4}", value)))
    return (t.timestamp() if t.tzinfo else t.timestamp() - EAST) + (86399 if alone and end else 0)


def last_thursday(year: int, month: int) -> dt.date:
    day = dt.date(year + month // 12, month % 12 + 1, 1) - dt.timedelta(1)
    way = 1 if day >= dt.date(2025, 9, 1) else 3       # on Tuesdays since then
    return day - dt.timedelta((day.weekday() - way) % 7)


def number(x):
    """as the program wrote it: whole or not"""
    return None if x in (None, "") else float(x)


class Core:
    account, ask = None, staticmethod(lambda question=None: 0.0)
    table_day, table, numbers, kites = None, {}, {}, {}
    KINDS = {"MARKET": "market", "LIMIT": "limit", "SL": "stop_limit", "SL-M": "stop", "SLM": "stop", "SL-LIMIT": "stop_limit", "STOP_LOSS": "stop_limit", "STOP_LOSS_MARKET": "stop", "STOPLOSS_LIMIT": "stop_limit", "STOPLOSS_MARKET": "stop"}
    INTRADAY = ("MIS", "INTRADAY", "INTRA", "BO", "CO", "I")
    DELIVERY = ("CNC", "DELIVERY", "C")

    # ---- the instruments
    @classmethod
    def rows(cls) -> dict:
        """symbol -> Row of what can be traded on this day"""
        today = wall(cls.account.now).date()
        if cls.table_day != today:
            cls.table_day = today
            out = {}

            def add(symbol, base, token, exchange, kind, expiry=None, lot=1):
                r = out[symbol] = Row(symbol, base, token, exchange, kind, expiry, lot)
                cls.numbers[token] = symbol
                cls.kites[cls.kite_token(r)] = symbol
            for k in INDICES:
                add(k, k, 26000 + INDICES[k].dhan, "BSE" if k == "SENSEX" else "NSE", "INDEX")
            named = [s for s in dict.fromkeys(re.findall(r"[\"'](?:NSE:|BSE:)?([A-Z][A-Z0-9&-]{1,14}?)(?:-EQ|\.NS)?[\"']", cls.account.text)) if s not in WORDS and s not in NSE and s not in OTHER and s not in GOODS]
            for s in list(NSE) + named:
                add(s, s, NSE.get(s) or cls.made_up(s), "NSE", "EQ")
            for k in range(3):
                year, month = today.year, today.month + k
                year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
                if last_thursday(today.year, today.month) < today:
                    year, month = year + month // 12, month % 12 + 1
                due = last_thursday(year, month)
                for base in list(LOTS) + list(NSE) + list(GOODS):
                    short = SHORT.get(base, base)
                    symbol = f"{short}{due:%y}{MONTHS[due.month - 1]}FUT"
                    add(symbol, base, cls.made_up(symbol), "BFO" if base == "SENSEX" else "MCX" if base in GOODS else "NFO", "FUT", due, LOTS.get(base, 100 if base in GOODS else 500))
            cls.table = out
        return cls.table

    @staticmethod
    def made_up(symbol) -> int:
        return 100_000 + zlib.crc32(symbol.encode()) % 800_000

    @staticmethod
    def kite_token(r) -> int:
        return INDICES[r.symbol].kite if r.kind == "INDEX" else r.token * 256 + {"NSE": 1, "NFO": 2, "CDS": 3, "BSE": 4, "MCX": 5, "BFO": 6}[r.exchange]

    @classmethod
    def symbol(cls, name, segment="") -> str | None:
        """the trading symbol behind a name or a number; None: an option"""
        s = re.sub("^" + WHERE, "", str(name if name is not None else "").strip())
        if re.fullmatch(r"\d+(\.0)?", s):
            n = int(float(s))
            for k, x in INDICES.items():
                if n in (x.kite, x.angel) or n == x.dhan and str(segment).upper().startswith("IDX") or n == x.angel - 99900000:
                    return k
            cls.rows()
            return cls.kites.get(n) or cls.numbers.get(n) or cls.numbers.get(n >> 8 if n & 255 in (1, 4) else -1) or cls.unnamed(n)
        base = plain(s)
        if base is None or not base:
            return None
        return s.upper() if FUTURE.fullmatch(s.upper()) else base

    @classmethod
    def unnamed(cls, n) -> str:
        name = f"T{n}"
        cls.numbers[n] = name
        return name

    @classmethod
    def row(cls, symbol) -> Row:
        r = cls.rows().get(symbol)
        if r is None:
            base = plain(symbol) or symbol
            r = Row(symbol, base, NSE.get(base) or (int(symbol[1:]) if re.fullmatch(r"T\d+", symbol) else cls.made_up(symbol)), "NFO" if symbol.endswith("FUT") else "MCX" if base in GOODS else "NSE", "FUT" if symbol.endswith("FUT") else "EQ", None, 1)
        return r

    def m(self, symbol) -> ex.Market | None:
        return self.account.market(symbol) if symbol else None

    # ---- prices
    def count(self, m, seconds) -> None:
        key = (m.name, seconds)
        self.account.asked[key] = self.account.asked.get(key, 0) + 1

    def candles(self, symbol, seconds, since=None, until=None, count=None) -> np.ndarray:
        m = self.m(symbol)
        if m is None:
            return np.zeros((0, 6))
        self.count(m, seconds)
        self.ask((symbol, seconds, str(since), str(until)))
        return m.candles(seconds, count, since, until)

    def shown(self, symbol) -> types.SimpleNamespace | None:
        """price, day's open, high, low, volume, the close before"""
        m = self.m(symbol)
        if m is None or m.i < 0:
            return None
        self.count(m, 60)
        self.ask(("price", symbol))
        d = m.candles(86400, 2)
        today = len(d) and d[-1, 0] == self.account.now // 86400 * 86400
        before = d[-2, 4] if len(d) > 1 else d[-1, 1]
        p, step = round(m.price, 2), 0.05
        return types.SimpleNamespace(price=p, open=round(d[-1, 1], 2), high=round(d[-1, 2], 2), low=round(d[-1, 3], 2), volume=int(d[-1, 5]), before=round(float(before if today else d[-1, 4]), 2), bid=round(p - step, 2), ask=round(p + step, 2),
                                     at=wall(math_floor(self.account.now)))

    # ---- orders
    def place(self, symbol, side, quantity, kind, price, trigger, product, tag=None, **note) -> ex.Order:
        """an order as India's brokers take it: it has a number even where it is refused"""
        a, m = self.account, self.m(symbol)
        product, asked = str(product or "MIS").upper(), str(kind or "MARKET").upper().replace(" ", "_")
        kind = self.KINDS.get(asked, "market")
        price, trigger = number(price), number(trigger)
        note |= {"product": product, "asked": {"market": "MARKET", "limit": "LIMIT", "stop_limit": "SL", "stop": "SL-M"}[kind], "price": price or 0.0, "trigger": trigger or 0.0, "quantity": quantity}
        if m is None or m.i < 0:
            return self.refused(symbol, side, quantity, note, "instrument is not known or has no price here", tag)
        if kind == "stop_limit" and not price:
            kind = "stop"
        if side < 0 and product in self.DELIVERY and a.held(m) < float(quantity or 0):       # [HOLDINGS]
            return self.refused(symbol, side, quantity, note, "Insufficient stock holding", tag)
        try:
            o = a.order(symbol, side, quantity, kind, price=price if kind in ("limit", "stop_limit") else None, stop=trigger if kind in ("stop", "stop_limit") else None, strict=True, tag=tag, note=note)
        except ex.Refused as e:
            return self.refused(symbol, side, quantity, note, str(e), tag)
        if product in self.INTRADAY:
            self.square_off(symbol, m)
        return o

    def refused(self, symbol, side, quantity, note, words, tag=None) -> ex.Order:
        a = self.account
        o = a._new(str(symbol), self.m(symbol), side, quantity or 0, "market", tag=tag, note=note | {"words": words})
        o.status = "rejected"
        a.orders[o.id] = o
        a._tell(o)
        return o

    def square_off(self, symbol, m) -> None:
        """[SQUARE-OFF] one waiting order a side and day"""
        a = self.account
        due = a.now // 86400 * 86400 + (62100 if m.anchor == 1800 else CLOSE - 600)
        if a.now >= due or any(o.market is m and o.note.get("square_off") == due for o in a.waiting.values()):
            return
        for side in (1, -1):
            a.order(symbol, side, None, "market", whole=True, at_open=True, due=due, note={"square_off": due, "product": "MIS", "asked": "MARKET", "price": 0.0, "trigger": 0.0, "quantity": 0})

    def change(self, number_, quantity=None, kind=None, price=None, trigger=None) -> ex.Order | None:
        """a changed order keeps its number"""
        a, o = self.account, self.account.orders.get(str(number_))
        if o is None or not o.open:
            return None
        a.waiting.pop(o.id, None)
        kind = self.KINDS.get(str(kind).upper(), o.kind) if kind else o.kind
        listening, a.listeners = a.listeners, []
        try:
            new = a.order(o.name, o.side, float(quantity) if quantity else o.quantity, kind, price=(number(price) or o.price) if kind in ("limit", "stop_limit") else None, stop=(number(trigger) or o.stop) if kind in ("stop", "stop_limit") else None,
                          tag=o.tag, note=o.note | {k: v for k, v in (("price", number(price)), ("trigger", number(trigger))) if v})
        except ex.Refused:
            a.waiting[o.id] = o
            return None
        finally:
            a.listeners = listening
        a.orders.pop(new.id)
        waits = a.waiting.pop(new.id, None)
        new.id, new.created = o.id, o.created
        a.orders[o.id] = new
        if waits:
            a.waiting[o.id] = new
        a._tell(new)
        return new

    def today(self) -> list:
        """the orders of the day; the broker's own order at 15:20 is one from then on"""
        day = self.account.now // 86400
        out = [o for o in self.account.orders.values() if (o.created // 86400 == day or o.updated // 86400 == day) and (not o.note.get("square_off") or o.filled)]
        for o in out:
            if o.note.get("square_off"):
                o.created = o.updated
        return sorted(out, key=lambda o: o.created)

    @staticmethod
    def state(o) -> str:
        """open, trigger, complete, rejected, cancelled"""
        return {"filled": "complete", "rejected": "rejected"}.get(o.status) or ("cancelled" if not o.open else "trigger" if o.kind in ("stop", "stop_limit") else "open")

    # ---- positions
    def product_of(self, m) -> str:
        return next((o.note.get("product", "MIS") for o, *_ in reversed(self.account.fills) if o.market is m and not o.note.get("square_off")), "MIS")

    def positions(self) -> list:
        """one entry for each market held or traded on this day"""
        a, day, out = self.account, self.account.now // 86400, []
        for (key, _), p in a.positions.items():
            m = a.markets[key]
            fills = [(q, px) for o, t, q, px, _ in reversed(a.fills[-400:]) if o.market is m and t // 86400 == day]
            product = self.product_of(m)
            if not p.quantity and not fills:
                continue
            bought, sold = [(q, px) for q, px in fills if q > 0], [(-q, px) for q, px in fills if q < 0]
            nb, ns = sum(q for q, _ in bought), sum(q for q, _ in sold)
            vb, vs = sum(q * px for q, px in bought), sum(q * px for q, px in sold)
            over = p.quantity - nb + ns      # from the days before
            gain = vs - vb + p.quantity * m.price - over * float(m.candles(86400, 2)[0, 4] if over else 0.0)
            symbol = p.name
            out.append(types.SimpleNamespace(symbol=symbol, row=self.row(symbol), market=m, product=product, quantity=int(p.quantity), average=round(p.average, 2) if p.quantity else 0.0, ltp=round(m.price, 2), nb=int(nb), ns=int(ns), vb=vb, vs=vs,
                                             ab=round(vb / nb, 2) if nb else 0.0, as_=round(vs / ns, 2) if ns else 0.0, over=int(over), gain=round(gain, 2), open_gain=round((m.price - p.average) * p.quantity, 2) if p.quantity else 0.0,
                                             holding=bool(p.quantity > 0 and product in self.DELIVERY and p.since // 86400 < day)))
        return out

    def money(self) -> tuple:
        """(free, all of it, bound)"""
        a = self.account
        return round(a.free(), 2), round(a.equity(), 2), round(a.bound(), 2)


def math_floor(t) -> float:
    return float(int(t))


class Feed:
    """a client's socket: once a minute it tells the prices of what was asked for, and the orders that changed"""

    def start(self, core: Core) -> None:
        self.core, self.wanted, self.on, self.news = core, {}, False, []
        core.account.listeners.append(lambda o, fill: self.news.append(o) if not o.note.get("square_off") or fill else None)

    def begin(self, threaded: bool) -> None:
        self.on = True
        if threaded:
            threading.Thread(target=self.loop, daemon=True).start()
        else:
            self.loop()

    def loop(self) -> None:
        self.opened()
        a = self.core.account
        while self.on:
            news, self.news = self.news, []
            for o in news:
                self.changed(o)
            here = [s for s in list(self.wanted) if self.core.m(s) is not None and a.trades(self.core.m(s))]
            if here:
                self.tell(here)
            time.sleep(max(60.0 - a.now % 60.0, 0.01))

    def opened(self) -> None:
        pass

    def changed(self, o) -> None:
        pass

    def tell(self, symbols) -> None:
        pass


# ---- kiteconnect
class KiteException(Exception):
    def __init__(self, message="", code=500):
        super().__init__(message)
        self.message, self.code = message, code


ERRORS = {name: type(name, (KiteException,), {}) for name in ("GeneralException", "TokenException", "PermissionException", "OrderException", "InputException", "DataException", "NetworkException")}


class KiteConnect(Core):
    PRODUCT_MIS, PRODUCT_CNC, PRODUCT_NRML, PRODUCT_CO, PRODUCT_BO, PRODUCT_MTF = "MIS", "CNC", "NRML", "CO", "BO", "MTF"
    ORDER_TYPE_MARKET, ORDER_TYPE_LIMIT, ORDER_TYPE_SLM, ORDER_TYPE_SL = "MARKET", "LIMIT", "SL-M", "SL"
    VARIETY_REGULAR, VARIETY_CO, VARIETY_AMO, VARIETY_ICEBERG, VARIETY_AUCTION, VARIETY_BO = "regular", "co", "amo", "iceberg", "auction", "bo"
    TRANSACTION_TYPE_BUY, TRANSACTION_TYPE_SELL, VALIDITY_DAY, VALIDITY_IOC, VALIDITY_TTL = "BUY", "SELL", "DAY", "IOC", "TTL"
    POSITION_TYPE_DAY, POSITION_TYPE_OVERNIGHT = "day", "overnight"
    EXCHANGE_NSE, EXCHANGE_BSE, EXCHANGE_NFO, EXCHANGE_CDS, EXCHANGE_BFO, EXCHANGE_MCX, EXCHANGE_BCD, EXCHANGE_NCO = "NSE", "BSE", "NFO", "CDS", "BFO", "MCX", "BCD", "NCO"
    MARGIN_EQUITY, MARGIN_COMMODITY, GTT_TYPE_OCO, GTT_TYPE_SINGLE = "equity", "commodity", "two-leg", "single"
    STATUS_COMPLETE, STATUS_REJECTED, STATUS_CANCELLED = "COMPLETE", "REJECTED", "CANCELLED"
    GTT_STATUS_ACTIVE, GTT_STATUS_TRIGGERED, GTT_STATUS_DISABLED, GTT_STATUS_EXPIRED, GTT_STATUS_CANCELLED, GTT_STATUS_REJECTED, GTT_STATUS_DELETED = "active", "triggered", "disabled", "expired", "cancelled", "rejected", "deleted"

    def __init__(self, api_key="demo", access_token=None, root=None, *a, **k):
        self.api_key, self.access_token, self.root, self.reqsession, self.gtts = api_key, access_token, root or "https://api.kite.trade", None, {}
        self.enctoken, self.user_id, self.session_expiry_hook = access_token, "AB1234", None

    def historical(self, instrument_token, from_date, to_date, interval, continuous=False):
        """as the older versions called it"""
        return self.historical_data(instrument_token, from_date, to_date, interval, continuous)

    def login_url(self):
        return f"https://kite.zerodha.com/connect/login?api_key={self.api_key}&v=3"

    def set_access_token(self, access_token=None):
        self.access_token = access_token

    def set_session_expiry_hook(self, method):
        self.session_expiry_hook = method

    def generate_session(self, request_token=None, api_secret=None):
        return self.profile() | {"access_token": "demo", "public_token": "demo", "refresh_token": "", "enctoken": "demo", "login_time": wall(math_floor(self.account.now)), "api_key": self.api_key}

    renew_access_token = generate_session

    def invalidate_access_token(self, access_token=None):
        return True

    invalidate_refresh_token = invalidate_access_token

    def profile(self):
        return {"user_id": "AB1234", "user_type": "individual", "email": "demo@example.com", "user_name": "Demo", "user_shortname": "Demo", "broker": "ZERODHA", "exchanges": ["NSE", "BSE", "NFO", "MCX", "CDS"],
                "products": ["CNC", "NRML", "MIS", "BO", "CO"], "order_types": ["MARKET", "LIMIT", "SL", "SL-M"], "avatar_url": None, "meta": {"demat_consent": "physical"}}

    def margins(self, segment=None):
        free, all_, bound = self.money()
        one = {"enabled": True, "net": free, "available": {"adhoc_margin": 0, "cash": free, "opening_balance": all_, "live_balance": free, "collateral": 0, "intraday_payin": 0},
               "utilised": {"debits": bound, "exposure": bound, "m2m_realised": 0, "m2m_unrealised": 0, "option_premium": 0, "payout": 0, "span": 0, "holding_sales": 0, "turnover": 0, "liquid_collateral": 0, "stock_collateral": 0, "delivery": 0}}
        return one if segment else {"equity": one, "commodity": one}

    def instruments(self, exchange=None):
        self.ask(("instruments", exchange))
        return [{"instrument_token": self.kite_token(r), "exchange_token": str(r.token), "tradingsymbol": r.symbol, "name": SHORT.get(r.base, r.base) if r.kind == "FUT" else r.base, "last_price": 0.0, "expiry": r.expiry or "", "strike": 0.0,
                 "tick_size": 0.05, "lot_size": r.lot, "instrument_type": "FUT" if r.kind == "FUT" else "EQ", "segment": "INDICES" if r.kind == "INDEX" else r.exchange + ("-FUT" if r.kind == "FUT" else ""), "exchange": r.exchange}
                for r in self.rows().values() if exchange is None or r.exchange == exchange or exchange == "BSE" and r.kind == "EQ"]

    def _asked(self, names) -> dict:
        flat = [x for n in names for x in (n if isinstance(n, (list, tuple, set)) or hasattr(n, "tolist") else [n])]
        return {str(n): q for n in flat for q in [self._quote(n)] if q}

    def _quote(self, name):
        symbol = self.symbol(name)
        s = self.shown(symbol) if symbol else None
        if s is None:
            return None
        book = {"buy": [{"price": round(s.bid - 0.05 * i, 2), "quantity": 500 * (i + 1), "orders": i + 2} for i in range(5)], "sell": [{"price": round(s.ask + 0.05 * i, 2), "quantity": 500 * (i + 1), "orders": i + 2} for i in range(5)]}
        return {"instrument_token": self.kite_token(self.row(symbol)), "timestamp": s.at.replace(tzinfo=None), "last_trade_time": s.at.replace(tzinfo=None), "last_price": s.price, "last_quantity": 1, "buy_quantity": 7500, "sell_quantity": 7500,
                "volume": s.volume, "average_price": round((s.high + s.low + s.price) / 3, 2), "oi": 0, "oi_day_high": 0, "oi_day_low": 0, "net_change": round(s.price - s.before, 2), "lower_circuit_limit": round(0.8 * s.before, 2),
                "upper_circuit_limit": round(1.2 * s.before, 2), "ohlc": {"open": s.open, "high": s.high, "low": s.low, "close": s.before}, "depth": book}

    def quote(self, *instruments):
        return self._asked(instruments)

    def ltp(self, *instruments):
        return {n: {k: q[k] for k in ("instrument_token", "last_price")} for n, q in self._asked(instruments).items()}

    def ohlc(self, *instruments):
        return {n: {k: q[k] for k in ("instrument_token", "last_price", "ohlc")} for n, q in self._asked(instruments).items()}

    def historical_data(self, instrument_token, from_date, to_date, interval, continuous=False, oi=False):
        symbol = self.symbol(instrument_token)
        if symbol is None or str(interval).lower() not in FRAMES:
            raise ERRORS["InputException"]("invalid token" if symbol is None else "invalid interval")
        rows = self.candles(symbol, FRAMES[str(interval).lower()], moment(from_date), moment(to_date, True))
        back = EAST if FRAMES[str(interval).lower()] >= 86400 else 0       # a day begins at midnight in India
        out = [{"date": wall(t - back), "open": round(o, 2), "high": round(h, 2), "low": round(lo, 2), "close": round(c, 2), "volume": int(v)} for t, o, h, lo, c, v in rows.tolist()]
        return [r | {"oi": 0} for r in out] if oi else out

    # orders
    def place_order(self, variety=None, exchange="NSE", tradingsymbol=None, transaction_type="BUY", quantity=1, product="MIS", order_type="MARKET", price=None, validity=None, validity_ttl=None, disclosed_quantity=None, trigger_price=None,
                    iceberg_legs=None, iceberg_quantity=None, auction_number=None, tag=None, squareoff=None, stoploss=None, trailing_stoploss=None, **k):
        if not tradingsymbol or not float(quantity or 0) > 0:
            raise ERRORS["InputException"]("Missing or empty field `quantity`" if tradingsymbol else "Missing or empty field `tradingsymbol`", 400)
        symbol = self.symbol(tradingsymbol) if self.symbol(tradingsymbol) else str(tradingsymbol)
        if self.symbol(tradingsymbol) is None:
            raise ERRORS["InputException"]("The instrument you are placing an order for has either expired or does not exist.", 400)
        side = 1 if str(transaction_type).upper().startswith("B") else -1
        o = self.place(symbol, side, float(quantity), order_type, price, trigger_price if str(variety).lower() != "co" else None, "CO" if str(variety).lower() == "co" else "BO" if str(variety).lower() == "bo" else product, tag, exchange=exchange, variety=variety or "regular", name=str(tradingsymbol))
        if o.status != "rejected" and (str(variety).lower() == "co" and trigger_price or str(variety).lower() == "bo"):
            at = o.average or o.price or o.stop or o.market.price
            loss = float(trigger_price) if str(variety).lower() == "co" else at - side * float(stoploss) if stoploss else None
            self.account.attach(o, loss, at + side * float(squareoff) if squareoff else None, note=dict(o.note, asked="SL"))
        return o.id

    def modify_order(self, variety=None, order_id=None, parent_order_id=None, quantity=None, price=None, order_type=None, trigger_price=None, validity=None, disclosed_quantity=None, **k):
        if self.change(order_id, quantity, order_type, price, trigger_price) is None:
            raise ERRORS["OrderException"]("Order cannot be modified as it is being processed. Try later.", 400)
        return str(order_id)

    def cancel_order(self, variety=None, order_id=None, parent_order_id=None):
        o = self.account.orders.get(str(order_id if order_id is not None else variety))
        if o is None or not o.open:
            raise ERRORS["OrderException"]("Order cannot be cancelled as it is being processed. Try later.", 400)
        self.account.cancel(o.id)
        return o.id

    exit_order = cancel_order

    def _order(self, o) -> dict:
        note, r = o.note, self.row(o.name)
        state = {"open": "OPEN", "trigger": "TRIGGER PENDING", "complete": "COMPLETE", "rejected": "REJECTED", "cancelled": "CANCELLED"}[self.state(o)]
        q, at = int(o.quantity or note.get("quantity") or 0), wall(math_floor(o.created)).replace(tzinfo=None)
        return {"placed_by": "AB1234", "order_id": o.id, "exchange_order_id": "11" + o.id, "parent_order_id": o.parent, "status": state, "status_message": note.get("words"), "status_message_raw": note.get("words"), "order_timestamp": at,
                "exchange_update_timestamp": str(at), "exchange_timestamp": at, "variety": note.get("variety", "regular"), "modified": False, "exchange": note.get("exchange", r.exchange), "tradingsymbol": note.get("name", o.name),
                "instrument_token": self.kite_token(r), "order_type": note["asked"], "transaction_type": "BUY" if o.side > 0 else "SELL", "validity": "DAY", "validity_ttl": 0, "product": note["product"], "quantity": q, "disclosed_quantity": 0,
                "price": round(note.get("price") or 0.0, 2), "trigger_price": round(note.get("trigger") or 0.0, 2), "average_price": round(o.average, 2), "filled_quantity": int(o.filled), "pending_quantity": q if o.open else 0,
                "cancelled_quantity": q if state == "CANCELLED" else 0, "market_protection": 0, "meta": {}, "tag": o.tag, "guid": "demo"}

    def orders(self):
        self.ask("orders")
        return [self._order(o) for o in self.today()]

    def order_history(self, order_id=None):
        self.ask(("order", order_id))
        o = self.account.orders.get(str(order_id))
        if o is None:
            raise ERRORS["DataException"]("Couldn't find that `order_id`.", 404)
        last = self._order(o)
        return [last | {"status": "PUT ORDER REQ RECEIVED", "filled_quantity": 0, "average_price": 0.0}, last]

    def trades(self):
        day = self.account.now // 86400
        return [{"trade_id": str(i + 1), "order_id": o.id, "exchange": o.note.get("exchange", "NSE"), "tradingsymbol": o.note.get("name", o.name), "instrument_token": self.kite_token(self.row(o.name)), "product": o.note["product"], "average_price": round(px, 2),
                 "quantity": int(abs(q)), "exchange_order_id": "11" + o.id, "transaction_type": "BUY" if q > 0 else "SELL", "fill_timestamp": wall(math_floor(t)).replace(tzinfo=None), "order_timestamp": wall(math_floor(t)).strftime("%H:%M:%S"),
                 "exchange_timestamp": wall(math_floor(t)).replace(tzinfo=None)} for i, (o, t, q, px, _) in enumerate(self.account.fills) if t // 86400 == day]

    def order_trades(self, order_id=None):
        return [t for t in self.trades() if t["order_id"] == str(order_id)]

    # positions
    def _rows(self) -> list:
        self.ask("positions")
        return super().positions()

    def positions(self):
        def one(p, day):
            q = p.nb - p.ns if day else p.quantity
            return {"tradingsymbol": p.symbol, "exchange": p.row.exchange, "instrument_token": self.kite_token(p.row), "product": p.product, "quantity": q, "overnight_quantity": 0 if day else p.over, "multiplier": 1, "average_price": p.average,
                    "close_price": 0.0, "last_price": p.ltp, "value": round(p.vs - p.vb, 2), "pnl": p.gain, "m2m": p.gain, "unrealised": p.open_gain, "realised": round(p.gain - p.open_gain, 2), "buy_quantity": p.nb, "buy_price": p.ab,
                    "buy_value": round(p.vb, 2), "buy_m2m": round(p.vb, 2), "sell_quantity": p.ns, "sell_price": p.as_, "sell_value": round(p.vs, 2), "sell_m2m": round(p.vs, 2), "day_buy_quantity": p.nb, "day_buy_price": p.ab,
                    "day_buy_value": round(p.vb, 2), "day_sell_quantity": p.ns, "day_sell_price": p.as_, "day_sell_value": round(p.vs, 2)}
        rows = [p for p in self._rows() if not p.holding]
        return {"net": [one(p, False) for p in rows], "day": [one(p, True) for p in rows if p.nb or p.ns]}

    def holdings(self):
        return [{"tradingsymbol": p.symbol, "exchange": "NSE", "instrument_token": self.kite_token(p.row), "isin": "INE000A01000", "product": "CNC", "price": 0, "quantity": p.quantity, "used_quantity": 0, "t1_quantity": 0, "realised_quantity": p.quantity,
                 "authorised_quantity": 0, "authorised_date": "", "opening_quantity": p.quantity, "collateral_quantity": 0, "collateral_type": "", "discrepancy": False, "average_price": p.average, "last_price": p.ltp, "close_price": p.ltp,
                 "pnl": p.open_gain, "day_change": 0.0, "day_change_percentage": 0.0} for p in self._rows() if p.holding]

    def convert_position(self, *a, **k):
        return True

    # orders that wait with the broker
    def place_gtt(self, trigger_type="single", tradingsymbol=None, exchange="NSE", trigger_values=(), last_price=None, orders=(), **k):
        symbol, group, made = self.symbol(tradingsymbol), f"t{self.account.number}", []
        prices = sorted(float(v) for v in trigger_values)
        for v, q in zip(prices, sorted(orders, key=lambda q: float(q.get("price") or 0))):
            side = 1 if str(q["transaction_type"]).upper().startswith("B") else -1
            above = v > float(last_price or self.m(symbol).price)
            stop = above == (side > 0)
            try:
                made.append(self.account.order(symbol, side, float(q["quantity"]), "stop" if stop else "target", stop=v, reduce=False, group=group if len(prices) > 1 else None,
                                               note={"product": q.get("product", "CNC"), "asked": "LIMIT", "price": float(q.get("price") or v), "trigger": v, "quantity": q["quantity"], "exchange": exchange}))
            except ex.Refused as e:
                raise ERRORS["InputException"](str(e), 400)
        number_ = 100000 + len(self.gtts)
        self.gtts[number_] = (trigger_type, symbol, exchange, prices, list(orders), made)
        return {"trigger_id": number_}

    def _gtt(self, n) -> dict:
        kind, symbol, exchange, prices, orders, made = self.gtts[n]
        state = "triggered" if any(o.status == "filled" for o in made) else "active" if any(o.open for o in made) else "deleted"
        return {"id": n, "user_id": "AB1234", "type": kind, "status": state, "created_at": str(wall(math_floor(made[0].created)))[:19] if made else "", "condition": {"exchange": exchange, "tradingsymbol": symbol, "trigger_values": prices, "last_price": prices[0]},
                "orders": orders, "meta": None}

    def get_gtts(self):
        return [self._gtt(n) for n in self.gtts]

    def get_gtt(self, trigger_id):
        return self._gtt(int(trigger_id))

    def delete_gtt(self, trigger_id):
        for o in self.gtts.get(int(trigger_id), ([],))[-1]:
            self.account.cancel(o.id)
        return {"trigger_id": trigger_id}

    def modify_gtt(self, trigger_id, trigger_type="single", tradingsymbol=None, exchange="NSE", trigger_values=(), last_price=None, orders=(), **k):
        self.delete_gtt(trigger_id)
        new = self.place_gtt(trigger_type, tradingsymbol, exchange, trigger_values, last_price, orders)["trigger_id"]
        self.gtts[int(trigger_id)] = self.gtts.pop(new)
        return {"trigger_id": trigger_id}

    def order_margins(self, params=()):
        return [{"type": "equity", "tradingsymbol": q.get("tradingsymbol"), "exchange": q.get("exchange"), "total": round(float(q.get("quantity") or 1) * self.m(self.symbol(q["tradingsymbol"])).price / self.account.leverage, 2)} for q in params]

    def basket_order_margins(self, params=(), *a, **k):
        rows = self.order_margins(params)
        total = {"total": round(sum(r["total"] for r in rows), 2)}
        return {"initial": total, "final": total, "orders": rows}

    def mf_orders(self, *a, **k):
        return []

    mf_holdings = mf_sips = mf_instruments = mf_orders


class KiteTicker(Feed):
    MODE_FULL, MODE_QUOTE, MODE_LTP = "full", "quote", "ltp"
    EXCHANGE_MAP = {"nse": 1, "nfo": 2, "cds": 3, "bse": 4, "bfo": 5, "bcd": 6, "mcx": 7, "mcxsx": 8, "indices": 9}
    on_ticks = on_connect = on_close = on_error = on_message = on_order_update = on_open = on_reconnect = on_noreconnect = None

    def __init__(self, api_key="demo", access_token="demo", *a, **k):
        self.start(KiteConnect(api_key, access_token))
        self.subscribed_tokens, self.modes, self.factory = {}, {}, None

    def connect(self, threaded=False, *a, **k):
        self.begin(threaded)

    def is_connected(self):
        return self.on

    def subscribe(self, instrument_tokens):
        for n in instrument_tokens if hasattr(instrument_tokens, "__iter__") else [instrument_tokens]:
            symbol = self.core.symbol(n)
            if symbol:
                self.wanted[symbol] = int(n)
                self.modes.setdefault(int(n), "quote")
                self.subscribed_tokens[int(n)] = "quote"
        return True

    def unsubscribe(self, instrument_tokens):
        for s in [s for s, n in self.wanted.items() if n in [int(x) for x in instrument_tokens]]:
            self.wanted.pop(s)
        return True

    def set_mode(self, mode, instrument_tokens):
        self.modes.update({int(n): mode for n in instrument_tokens})
        return True

    def resubscribe(self):
        return True

    def close(self, code=None, reason=None):
        self.on = False
        if self.on_close:
            self.on_close(self, code or 1000, reason or "closed")

    def stop(self):
        self.on = False

    stop_retry = stop

    def opened(self):
        if self.on_connect:
            self.on_connect(self, {})

    def changed(self, o):
        if self.on_order_update:
            row = self.core._order(o)
            self.on_order_update(self, row | {k: str(row[k]) for k in ("order_timestamp", "exchange_timestamp")})

    def tell(self, symbols):
        out = []
        for s in symbols:
            n = self.wanted.get(s)
            q = self.core._quote(s) if n is not None else None
            if q:
                tick = {"tradable": self.core.row(s).kind != "INDEX", "mode": self.modes.get(n, "quote"), "instrument_token": n, "last_price": q["last_price"]}
                if tick["mode"] != "ltp":
                    tick |= {"last_traded_quantity": 1, "last_quantity": 1, "average_traded_price": q["average_price"], "average_price": q["average_price"], "volume_traded": q["volume"], "volume": q["volume"], "total_buy_quantity": 7500, "total_sell_quantity": 7500,
                             "buy_quantity": 7500, "sell_quantity": 7500, "ohlc": q["ohlc"], "change": round((q["last_price"] / q["ohlc"]["close"] - 1) * 100, 4) if q["ohlc"]["close"] else 0.0}
                if tick["mode"] == "full":
                    tick |= {"last_trade_time": q["last_trade_time"], "oi": 0, "oi_day_high": 0, "oi_day_low": 0, "exchange_timestamp": q["timestamp"], "timestamp": q["timestamp"], "depth": q["depth"]}
                out.append(tick)
        if out and self.on_ticks:
            self.on_ticks(self, out)


# ---- dhanhq
class One(dict):
    """an order asked for by its number: versions of the package gave it alone or as a list with one"""

    def __getitem__(self, key):
        return self if key == 0 else super().__getitem__(key)


class Dhan(Core):
    NSE = NSE_EQ = "NSE_EQ"
    BSE = BSE_EQ = "BSE_EQ"
    CUR, MCX, FNO, NSE_FNO, BSE_FNO, INDEX, IDX_I = "NSE_CURRENCY", "MCX_COMM", "NSE_FNO", "NSE_FNO", "BSE_FNO", "IDX_I", "IDX_I"
    BUY, SELL, CNC, INTRA, MARGIN, CO, BO, MTF = "BUY", "SELL", "CNC", "INTRADAY", "MARGIN", "CO", "BO", "MTF"
    LIMIT, MARKET, SL, SLM, SL_M, DAY, IOC, GTC = "LIMIT", "MARKET", "STOP_LOSS", "STOP_LOSS_MARKET", "STOP_LOSS_MARKET", "DAY", "IOC", "GTC"
    COMPACT_CSV_URL, DETAILED_CSV_URL = "https://images.dhan.co/api-data/api-scrip-master.csv", "https://images.dhan.co/api-data/api-scrip-master-detailed.csv"

    def __init__(self, client_id=None, access_token=None, *a, **k):
        self.client_id, self.access_token = getattr(client_id, "client_id", client_id), access_token or "demo"
        self.dhan_http, self.session = None, None

    @staticmethod
    def _fine(data):
        return {"status": "success", "remarks": "", "data": data}

    @staticmethod
    def _bad(words):
        return {"status": "failure", "remarks": {"error_code": "DH-905", "error_type": "Input_Exception", "error_message": words}, "data": ""}

    def place_order(self, security_id=None, exchange_segment="NSE_EQ", transaction_type="BUY", quantity=1, order_type="MARKET", product_type="INTRADAY", price=0, trigger_price=0, disclosed_quantity=0, after_market_order=False, validity="DAY",
                    amo_time="OPEN", bo_profit_value=None, bo_stop_loss_Value=None, tag=None, **k):
        symbol = self.symbol(security_id, exchange_segment)
        if symbol is None or not float(quantity or 0) > 0:
            return self._bad("Missing required fields, bad values for parameters etc.")
        side = 1 if str(transaction_type).upper().startswith("B") else -1
        o = self.place(symbol, side, float(quantity), order_type, price, trigger_price, product_type, tag or k.get("correlation_id"), segment=exchange_segment, security=str(security_id))
        if o.status != "rejected" and (bo_profit_value or bo_stop_loss_Value or k.get("targetPrice") or k.get("stopLossPrice")):
            at = o.average or o.price or o.market.price
            loss = k.get("stopLossPrice") or (at - side * float(bo_stop_loss_Value) if bo_stop_loss_Value else None)
            self.account.attach(o, loss, k.get("targetPrice") or (at + side * float(bo_profit_value) if bo_profit_value else None), note=dict(o.note, asked="SL"))
        return self._fine({"orderId": o.id, "orderStatus": "REJECTED" if o.status == "rejected" else "TRANSIT"})

    def place_super_order(self, security_id=None, exchange_segment="NSE_EQ", transaction_type="BUY", quantity=1, order_type="MARKET", product_type="INTRADAY", price=0, targetPrice=0, stopLossPrice=0, trailingJump=0, tag=None, **k):
        return self.place_order(security_id, exchange_segment, transaction_type, quantity, order_type, product_type, price, tag=tag, targetPrice=targetPrice, stopLossPrice=stopLossPrice)

    def place_forever(self, security_id=None, exchange_segment="NSE_EQ", transaction_type="BUY", product_type="CNC", order_type="LIMIT", quantity=1, price=0, trigger_Price=0, order_flag="SINGLE", price1=0, trigger_Price1=0, quantity1=0, tag=None, **k):
        symbol = self.symbol(security_id, exchange_segment)
        m, side, made = self.m(symbol), 1 if str(transaction_type).upper().startswith("B") else -1, []
        if m is None:
            return self._bad("unknown security")
        group = f"t{self.account.number}"
        for at, q in ((trigger_Price, quantity), (trigger_Price1, quantity1 or quantity)):
            if at:
                try:
                    made.append(self.account.order(symbol, side, float(q), "stop" if (float(at) > m.price) == (side > 0) else "target", stop=float(at), group=group, tag=tag,
                                                   note={"product": product_type, "asked": "LIMIT", "price": float(price or at), "trigger": float(at), "quantity": q, "segment": exchange_segment, "security": str(security_id)}))
                except ex.Refused as e:
                    return self._bad(str(e))
        return self._fine({"orderId": made[0].id if made else "0", "orderStatus": "PENDING"})

    def modify_order(self, order_id, order_type=None, leg_name=None, quantity=None, price=None, trigger_price=None, disclosed_quantity=None, validity=None, **k):
        o = self.change(order_id, quantity, order_type, price, trigger_price)
        return self._bad("order is not open") if o is None else self._fine({"orderId": o.id, "orderStatus": "TRANSIT"})

    def cancel_order(self, order_id, *a):
        o = self.account.orders.get(str(order_id))
        if o is None or not o.open:
            return self._bad("order is not open")
        self.account.cancel(o.id)
        return self._fine({"orderId": o.id, "orderStatus": "CANCELLED"})

    def _order(self, o) -> dict:
        note, r = o.note, self.row(o.name)
        state = {"open": "PENDING", "trigger": "PENDING", "complete": "TRADED", "rejected": "REJECTED", "cancelled": "CANCELLED"}[self.state(o)]
        q = int(o.quantity or note.get("quantity") or 0)
        return One({"dhanClientId": self.client_id, "orderId": o.id, "correlationId": o.tag, "orderStatus": state, "transactionType": "BUY" if o.side > 0 else "SELL", "exchangeSegment": note.get("segment", "NSE_EQ"), "productType": note["product"],
                    "orderType": {"SL": "STOP_LOSS", "SL-M": "STOP_LOSS_MARKET"}.get(note["asked"], note["asked"]), "validity": "DAY", "tradingSymbol": o.name, "securityId": note.get("security", str(r.token)), "quantity": q, "disclosedQuantity": 0,
                    "price": note.get("price") or 0.0, "triggerPrice": note.get("trigger") or 0.0, "afterMarketOrder": False, "createTime": str(wall(math_floor(o.created)))[:19], "updateTime": str(wall(math_floor(o.updated)))[:19],
                    "exchangeTime": str(wall(math_floor(o.updated)))[:19], "omsErrorDescription": note.get("words"), "omsErrorCode": "0", "algoId": "0", "remainingQuantity": q if o.open else 0, "averageTradedPrice": round(o.average, 2), "filledQty": int(o.filled),
                    "filled_qty": int(o.filled), "legName": "NA"})

    def get_order_list(self):
        self.ask("orders")
        return self._fine([self._order(o) for o in self.today()])

    def get_order_by_id(self, order_id):
        self.ask(("order", order_id))
        o = self.account.orders.get(str(order_id))
        return self._bad("no such order") if o is None else self._fine(self._order(o))

    def get_order_by_corelationID(self, tag):
        o = next((o for o in self.account.orders.values() if o.tag == tag), None)
        return self._bad("no such order") if o is None else self._fine(self._order(o))

    get_order_by_correlationID = get_order_by_corelationID

    def get_trade_book(self, order_id=None):
        return self._fine([self._order(o) | {"tradedPrice": round(o.average, 2), "tradedQuantity": int(o.filled)} for o in self.today() if o.filled and order_id in (None, o.id)])

    def get_trade_history(self, *a, **k):
        return self.get_trade_book()

    def get_positions(self):
        self.ask("positions")
        return self._fine([{"dhanClientId": self.client_id, "tradingSymbol": p.symbol, "securityId": str(p.row.token), "positionType": "LONG" if p.quantity > 0 else "SHORT" if p.quantity < 0 else "CLOSED", "exchangeSegment": self._segment(p.row),
                            "productType": p.product, "buyAvg": p.ab or (p.average if p.quantity > 0 else 0.0), "buyQty": p.nb, "costPrice": p.average, "sellAvg": p.as_ or (p.average if p.quantity < 0 else 0.0), "sellQty": p.ns, "netQty": p.quantity,
                            "realizedProfit": round(p.gain - p.open_gain, 2), "unrealizedProfit": p.open_gain, "rbiReferenceRate": 1.0, "multiplier": 1, "carryForwardBuyQty": max(p.over, 0), "carryForwardSellQty": max(-p.over, 0), "dayBuyQty": p.nb,
                            "daySellQty": p.ns, "drvExpiryDate": "0001-01-01", "drvOptionType": None, "drvStrikePrice": 0.0, "crossCurrency": False} for p in self.positions() if not p.holding])

    @staticmethod
    def _segment(r) -> str:
        return "IDX_I" if r.kind == "INDEX" else {"NSE": "NSE_EQ", "NFO": "NSE_FNO", "BFO": "BSE_FNO", "MCX": "MCX_COMM"}.get(r.exchange, "NSE_EQ")

    def get_holdings(self):
        return self._fine([{"exchange": "ALL", "tradingSymbol": p.symbol, "securityId": str(p.row.token), "isin": "INE000A01000", "totalQty": p.quantity, "dpQty": p.quantity, "t1Qty": 0, "availableQty": p.quantity, "collateralQty": 0, "avgCostPrice": p.average,
                            "lastTradedPrice": p.ltp} for p in self.positions() if p.holding])

    def get_fund_limits(self):
        free, all_, bound = self.money()
        return self._fine({"dhanClientId": self.client_id, "availabelBalance": free, "availableBalance": free, "sodLimit": all_, "collateralAmount": 0.0, "receiveableAmount": 0.0, "utilizedAmount": bound, "blockedPayoutAmount": 0.0, "withdrawableBalance": free})

    def margin_calculator(self, security_id, exchange_segment, transaction_type, quantity, product_type, price=0, trigger_price=0):
        return self._fine({"totalMargin": round(float(quantity) * self.m(self.symbol(security_id, exchange_segment)).price / self.account.leverage, 2), "availableBalance": self.money()[0], "leverage": str(self.account.leverage)})

    def _candles(self, security_id, segment, seconds, since, until):
        symbol = self.symbol(security_id, segment)
        if symbol is None:
            return self._bad("unknown security")
        rows = self.candles(symbol, seconds, moment(since), moment(until, True))
        back = EAST if seconds >= 86400 else 0
        columns = {k: np.round(rows[:, i], 2).tolist() for i, k in enumerate(("open", "high", "low", "close", "volume"), 1)}
        return self._fine(columns | {"timestamp": (rows[:, 0] - back).tolist(), "start_Time": (rows[:, 0] - back).tolist(), "open_interest": [0] * len(rows)})

    def intraday_minute_data(self, security_id, exchange_segment="NSE_EQ", instrument_type="EQUITY", from_date=None, to_date=None, interval=1, oi=False, **k):
        now = wall(math_floor(self.account.now))
        return self._candles(security_id, exchange_segment, FRAMES.get(str(interval).lower(), 60), from_date or now.date(), to_date or now.date())

    intraday_daily_minute_charts = historical_minute_charts = intraday_minute_data

    def historical_daily_data(self, security_id=None, exchange_segment="NSE_EQ", instrument_type="EQUITY", from_date=None, to_date=None, expiry_code=0, oi=False, symbol=None, **k):
        return self._candles(symbol or security_id, exchange_segment, 86400, from_date, to_date)

    def _quotes(self, securities, form):
        out = {}
        for segment, numbers in dict(securities).items():
            for n in numbers:
                symbol = self.symbol(n, segment)
                s = self.shown(symbol) if symbol else None
                if s:
                    out.setdefault(segment, {})[str(n)] = form(s)
        return self._fine({"data": out, "status": "success"})

    def ticker_data(self, securities):
        return self._quotes(securities, lambda s: {"last_price": s.price})

    def ohlc_data(self, securities):
        return self._quotes(securities, lambda s: {"last_price": s.price, "ohlc": {"open": s.open, "close": s.before, "high": s.high, "low": s.low}})

    def quote_data(self, securities):
        return self._quotes(securities, lambda s: {"last_price": s.price, "average_price": s.price, "volume": s.volume, "net_change": round(s.price - s.before, 2), "oi": 0, "ohlc": {"open": s.open, "close": s.before, "high": s.high, "low": s.low},
                                                   "last_trade_time": s.at.strftime("%d/%m/%Y %H:%M:%S"), "depth": {"buy": [{"quantity": 500, "orders": 2, "price": s.bid}], "sell": [{"quantity": 500, "orders": 2, "price": s.ask}]}})

    def option_chain(self, *a, **k):
        return self._bad("no options here")

    expiry_list = option_chain

    @staticmethod
    def convert_to_date_time(epoch):
        t = wall(float(epoch))
        return t.date() if t.hour == t.minute == 0 else t

    @classmethod
    def fetch_security_list(cls, mode="compact", filename="security_id_list.csv"):
        return pd.read_csv(io.StringIO(cls.listed()))

    @classmethod
    def listed(cls) -> str:
        f = io.StringIO()
        w = csv.writer(f, lineterminator="\n")
        w.writerow("SEM_EXM_EXCH_ID SEM_SEGMENT SEM_SMST_SECURITY_ID SEM_INSTRUMENT_NAME SEM_EXPIRY_CODE SEM_TRADING_SYMBOL SEM_LOT_UNITS SEM_CUSTOM_SYMBOL SEM_EXPIRY_DATE SEM_STRIKE_PRICE SEM_OPTION_TYPE SEM_TICK_SIZE SEM_EXPIRY_FLAG SEM_EXCH_INSTRUMENT_TYPE SEM_SERIES SM_SYMBOL_NAME".split())
        for r in cls.rows().values():
            index = r.kind == "INDEX"
            w.writerow([r.exchange if r.exchange in ("NSE", "BSE", "MCX") else r.exchange.replace("NFO", "NSE").replace("BFO", "BSE"), "I" if index else "D" if r.kind == "FUT" and r.exchange != "MCX" else "M" if r.exchange == "MCX" else "E",
                        INDICES[r.symbol].dhan if index else r.token, "INDEX" if index else "EQUITY" if r.kind == "EQ" else "FUTCOM" if r.exchange == "MCX" else "FUTIDX" if r.base in LOTS else "FUTSTK", 0, r.symbol, float(r.lot), r.symbol,
                        f"{r.expiry} 14:30:00" if r.expiry else "", "", "", 5.0, "M" if r.expiry else "", "INDEX" if index else "ES", "EQ" if r.kind == "EQ" else "X" if index else "", r.base])
        return f.getvalue()

    def generate_tpin(self, *a, **k):
        return self._fine({})

    kill_switch = open_browser_for_tpin = edis_inquiry = get_forever = generate_tpin


class DhanFeed(Feed):
    """marketfeed.DhanFeed and MarketFeed, OrderSocket"""
    IDX, NSE, NSE_FNO, NSE_CURR, BSE, MCX, BSE_CURR, BSE_FNO, Ticker, Quote, Depth, Full = 0, 1, 2, 3, 4, 5, 7, 8, 15, 17, 19, 21
    SEGMENTS = {0: "IDX_I", 1: "NSE_EQ", 2: "NSE_FNO", 4: "BSE_EQ", 5: "MCX_COMM", 8: "BSE_FNO"}

    def __init__(self, *a, **k):
        self.start(Dhan())
        many = next((x for x in list(a) + list(k.values()) if isinstance(x, (list, tuple)) and x and isinstance(x[0], (list, tuple))), [])
        calls = [x for x in list(a) + [k.get("on_message"), k.get("on_ticks")] if callable(x)]
        self.on_connect, self.on_message, self.on_order_update, self.on_close = k.get("on_connect"), calls[-1] if calls else None, None, k.get("on_close")
        self.ready = []
        self.subscribe_symbols(many)

    def subscribe_symbols(self, many, *a):
        for segment, n, *_ in many if isinstance(many, (list, tuple)) else []:
            symbol = self.core.symbol(n, self.SEGMENTS.get(segment, segment))
            if symbol:
                self.wanted[symbol] = (segment, str(n))

    def unsubscribe_symbols(self, many, *a):
        for segment, n, *_ in many:
            self.wanted.pop(self.core.symbol(n, self.SEGMENTS.get(segment, segment)), None)

    def run_forever(self, *a):
        if self.on_message or self.on_order_update:
            self.begin(False)

    run = connect_to_dhan_websocket_sync = run_forever

    def get_data(self):
        """the next message, for programs that ask in a loop of their own"""
        while not self.ready:
            time.sleep(max(60.0 - self.core.account.now % 60.0, 0.01))
            self.ready = [self._row(s) for s in self.wanted if self.core.account.trades(self.core.m(s))]
        return self.ready.pop(0)

    def disconnect(self, *a):
        self.on = False

    close_connection = disconnect

    def opened(self):
        if self.on_connect:
            self.on_connect(self)

    def _row(self, symbol) -> dict:
        s, (segment, n) = self.core.shown(symbol), self.wanted[symbol]
        return {"type": "Quote Data", "exchange_segment": segment, "security_id": int(n), "LTP": f"{s.price:.2f}", "LTQ": 1, "LTT": s.at.strftime("%H:%M:%S"), "avg_price": f"{s.price:.2f}", "volume": s.volume, "total_sell_quantity": 7500, "total_buy_quantity": 7500,
                "open": f"{s.open:.2f}", "close": f"{s.before:.2f}", "high": f"{s.high:.2f}", "low": f"{s.low:.2f}"}

    def tell(self, symbols):
        for s in symbols:
            if self.on_message:
                try:
                    self.on_message(self, self._row(s))
                except TypeError:
                    self.on_message(self._row(s))

    def changed(self, o):
        if self.on_order_update:
            self.on_order_update({"Type": "order_alert", "Data": self.core._order(o)})


# ---- SmartApi
class SmartConnect(Core):
    def __init__(self, api_key="demo", access_token=None, refresh_token=None, feed_token=None, userId=None, *a, **k):
        self.api_key, self.access_token, self.refresh_token, self.feed_token, self.userId = api_key, access_token, refresh_token, feed_token, userId

    @staticmethod
    def _fine(data):
        return {"status": True, "message": "SUCCESS", "errorcode": "", "data": data}

    @staticmethod
    def _bad(words, code="AB1004"):
        return {"status": False, "message": words, "errorcode": code, "data": None}

    def generateSession(self, clientCode=None, password=None, totp=None, *a, **k):
        self.access_token = self.refresh_token = self.feed_token = "demo"
        self.userId = clientCode or "A123456"
        return self._fine({"clientcode": self.userId, "name": "DEMO", "email": "", "mobileno": "", "exchanges": ["nse_fo", "nse_cm", "bse_cm", "mcx_fo"], "products": ["DELIVERY", "INTRADAY", "MARGIN"], "lastlogintime": "", "broker": "",
                           "jwtToken": "Bearer demo", "refreshToken": "demo", "feedToken": "demo"})

    generateSessionByMPIN = generateSession

    def generateToken(self, refresh_token=None):
        return self._fine({"jwtToken": "demo", "refreshToken": "demo", "feedToken": "demo"})

    renewAccessToken = generateToken

    def getProfile(self, refreshToken=None):
        return self._fine({"clientcode": self.userId or "A123456", "name": "DEMO", "email": "", "mobileno": "", "exchanges": ["nse_fo", "nse_cm", "bse_cm", "mcx_fo"], "products": ["DELIVERY", "INTRADAY", "MARGIN"]})

    def getfeedToken(self):
        return "demo"

    def getuserId(self):
        return self.userId

    def setAccessToken(self, token=None, *a):
        self.access_token = token

    setRefreshToken = setFeedToken = setUserId = setSessionExpiryHook = setAccessToken

    def terminateSession(self, clientCode=None):
        return self._fine("")

    logout = terminateSession

    def getCandleData(self, params=None, **k):
        q = dict(params or {}) | k
        symbol, seconds = self.symbol(q.get("symboltoken")), FRAMES.get(str(q.get("interval", "ONE_DAY")).lower(), 86400)
        if symbol is None:
            return self._bad("Invalid symboltoken")
        rows = self.candles(symbol, seconds, moment(q.get("fromdate")), moment(q.get("todate"), True))
        back = EAST if seconds >= 86400 else 0
        return self._fine([[wall(t - back).isoformat(), round(o, 2), round(h, 2), round(lo, 2), round(c, 2), int(v)] for t, o, h, lo, c, v in rows.tolist()])

    def getOIData(self, *a, **k):
        return self._fine([])

    def _named(self, exchange, tradingsymbol, symboltoken):
        symbol = self.symbol(symboltoken) if symboltoken not in (None, "") else None
        return self.symbol(tradingsymbol) if symbol is None or re.fullmatch(r"T\d+", symbol) and tradingsymbol else symbol

    def ltpData(self, exchange="NSE", tradingsymbol=None, symboltoken=None):
        symbol = self._named(exchange, tradingsymbol, symboltoken)
        s = self.shown(symbol) if symbol else None
        return self._bad("Failed to get symbol details") if s is None else self._fine({"exchange": exchange, "tradingsymbol": tradingsymbol, "symboltoken": str(symboltoken), "open": s.open, "high": s.high, "low": s.low, "close": s.before, "ltp": s.price})

    def getMarketData(self, mode="LTP", exchangeTokens=None):
        out, lost = [], []
        for exchange, numbers in dict(exchangeTokens or {}).items():
            for n in numbers:
                symbol = self.symbol(n)
                s = self.shown(symbol) if symbol else None
                if s is None:
                    lost.append({"exchange": exchange, "symbolToken": str(n), "message": "no data", "errorCode": "AB4018"})
                    continue
                row = {"exchange": exchange, "tradingSymbol": symbol, "symbolToken": str(n), "ltp": s.price}
                if str(mode).upper() != "LTP":
                    row |= {"open": s.open, "high": s.high, "low": s.low, "close": s.before}
                if str(mode).upper() == "FULL":
                    row |= {"lastTradeQty": 1, "exchFeedTime": s.at.strftime("%d-%b-%Y %H:%M:%S"), "exchTradeTime": s.at.strftime("%d-%b-%Y %H:%M:%S"), "netChange": round(s.price - s.before, 2), "percentChange": round((s.price / s.before - 1) * 100, 2),
                            "avgPrice": s.price, "tradeVolume": s.volume, "opnInterest": 0, "lowerCircuit": round(0.8 * s.before, 2), "upperCircuit": round(1.2 * s.before, 2), "totBuyQuan": 7500, "totSellQuan": 7500,
                            "depth": {"buy": [{"price": s.bid, "quantity": 500, "orders": 2}] * 5, "sell": [{"price": s.ask, "quantity": 500, "orders": 2}] * 5}}
                out.append(row)
        return self._fine({"fetched": out, "unfetched": lost})

    def searchScrip(self, exchange="NSE", searchscrip=""):
        text = str(searchscrip).upper().replace("-EQ", "")
        return self._fine([{"exchange": r.exchange, "tradingsymbol": r.symbol + ("-EQ" if r.kind == "EQ" else ""), "symboltoken": str(self._token(r))} for r in self.rows().values() if r.symbol.startswith(text) and r.exchange == exchange])

    @staticmethod
    def _token(r) -> int:
        return INDICES[r.symbol].angel if r.kind == "INDEX" else r.token

    # orders
    def placeOrder(self, orderparams=None, **k):
        got = self.placeOrderFullResponse(orderparams, **k)
        return got["data"]["orderid"] if got["status"] else None

    def placeOrderFullResponse(self, orderparams=None, **k):
        q = dict(orderparams or {}) | k
        symbol = self._named(q.get("exchange"), q.get("tradingsymbol"), q.get("symboltoken"))
        quantity = float(q.get("quantity") or 0)
        if symbol is None or not quantity > 0:
            return self._bad("Invalid Token" if symbol is None else "Invalid quantity", "AB1012")
        side = 1 if str(q.get("transactiontype", "BUY")).upper().startswith("B") else -1
        o = self.place(symbol, side, quantity, q.get("ordertype"), number(q.get("price")) or None, number(q.get("triggerprice")) or None, q.get("producttype", "INTRADAY"), q.get("ordertag"), name=q.get("tradingsymbol"), token=str(q.get("symboltoken")),
                       exchange=q.get("exchange", "NSE"), variety=q.get("variety", "NORMAL"))
        gain, loss = number(q.get("squareoff")) or 0, number(q.get("stoploss")) or 0
        if o.status != "rejected" and str(q.get("variety")).upper() == "ROBO" and (gain or loss):
            at = o.average or o.price or o.market.price
            self.account.attach(o, at - side * loss if loss else None, at + side * gain if gain else None, note=dict(o.note, asked="SL"))
        return self._fine({"script": q.get("tradingsymbol"), "orderid": o.id, "uniqueorderid": "u" + o.id})

    def modifyOrder(self, orderparams=None, **k):
        q = dict(orderparams or {}) | k
        o = self.change(q.get("orderid"), number(q.get("quantity")) or None, q.get("ordertype"), number(q.get("price")) or None, number(q.get("triggerprice")) or None)
        return self._bad("order not found", "AB1013") if o is None else self._fine({"orderid": o.id, "uniqueorderid": "u" + o.id})

    def cancelOrder(self, order_id=None, variety="NORMAL"):
        o = self.account.orders.get(str(order_id)) or self.account.orders.get(str(variety))
        if o is None or not o.open:
            return self._bad("order not found", "AB1013")
        self.account.cancel(o.id)
        return self._fine({"orderid": o.id, "uniqueorderid": "u" + o.id})

    def _order(self, o) -> dict:
        note, r = o.note, self.row(o.name)
        state = {"trigger": "trigger pending"}.get(self.state(o), self.state(o))
        q = int(o.quantity or note.get("quantity") or 0)
        return {"variety": note.get("variety", "NORMAL"), "ordertype": {"SL": "STOPLOSS_LIMIT", "SL-M": "STOPLOSS_MARKET"}.get(note["asked"], note["asked"]), "producttype": note["product"], "duration": "DAY", "price": note.get("price") or 0.0,
                "triggerprice": note.get("trigger") or 0.0, "quantity": str(q), "disclosedquantity": "0", "squareoff": 0.0, "stoploss": 0.0, "trailingstoploss": 0.0, "tradingsymbol": note.get("name") or o.name, "transactiontype": "BUY" if o.side > 0 else "SELL",
                "exchange": note.get("exchange", "NSE"), "symboltoken": note.get("token") or str(self._token(r)), "instrumenttype": "", "strikeprice": -1.0, "optiontype": "", "expirydate": "", "lotsize": "1", "cancelsize": "0", "averageprice": round(o.average, 2),
                "filledshares": str(int(o.filled)), "unfilledshares": str(q if o.open else 0), "orderid": o.id, "text": note.get("words") or "", "status": state, "orderstatus": state, "updatetime": wall(math_floor(o.updated)).strftime("%d-%b-%Y %H:%M:%S"),
                "exchtime": wall(math_floor(o.updated)).strftime("%d-%b-%Y %H:%M:%S"), "exchorderupdatetime": "", "fillid": "", "filltime": wall(math_floor(o.updated)).strftime("%H:%M:%S") if o.filled else "", "parentorderid": o.parent or "", "uniqueorderid": "u" + o.id,
                "ordertag": o.tag or ""}

    def orderBook(self):
        self.ask("orders")
        return self._fine([self._order(o) for o in self.today()] or None)

    def individual_order_details(self, qParam=None):
        o = self.account.orders.get(str(qParam).lstrip("u"))
        return self._bad("order not found") if o is None else self._fine(self._order(o))

    def tradeBook(self):
        return self._fine([self._order(o) | {"fillprice": round(o.average, 2), "fillsize": str(int(o.filled)), "tradevalue": round(o.average * o.filled, 2)} for o in self.today() if o.filled] or None)

    def position(self):
        self.ask("positions")
        rows = [{"exchange": p.row.exchange, "symboltoken": str(self._token(p.row)), "producttype": p.product, "tradingsymbol": p.symbol + ("-EQ" if p.row.kind == "EQ" else ""), "symbolname": p.row.base, "instrumenttype": "", "priceden": "1", "pricenum": "1", "genden": "1",
                 "gennum": "1", "precision": "2", "multiplier": "-1", "boardlotsize": "1", "buyqty": str(p.nb), "sellqty": str(p.ns), "buyamount": str(round(p.vb, 2)), "sellamount": str(round(p.vs, 2)), "strikeprice": "-1", "optiontype": "", "expirydate": "", "lotsize": "1",
                 "cfbuyqty": str(max(p.over, 0)), "cfsellqty": str(max(-p.over, 0)), "buyavgprice": str(p.ab), "sellavgprice": str(p.as_), "avgnetprice": str(p.average), "netvalue": str(round(p.vs - p.vb, 2)), "netqty": str(p.quantity), "netprice": str(p.average),
                 "totalbuyvalue": str(round(p.vb, 2)), "totalsellvalue": str(round(p.vs, 2)), "ltp": str(p.ltp), "pnl": str(p.gain), "realised": str(round(p.gain - p.open_gain, 2)), "unrealised": str(p.open_gain)} for p in self.positions() if not p.holding]
        return self._fine(rows or None)

    def holding(self):
        return self._fine([{"tradingsymbol": p.symbol + "-EQ", "exchange": "NSE", "isin": "INE000A01000", "t1quantity": 0, "realisedquantity": p.quantity, "quantity": p.quantity, "authorisedquantity": 0, "product": "DELIVERY", "averageprice": p.average, "ltp": p.ltp,
                            "symboltoken": str(p.row.token), "close": p.ltp, "profitandloss": p.open_gain, "pnlpercentage": 0.0} for p in self.positions() if p.holding] or None)

    def allholding(self):
        return self._fine({"holdings": self.holding()["data"] or [], "totalholding": {}})

    def rmsLimit(self):
        free, all_, bound = self.money()
        return self._fine({"net": str(free), "availablecash": str(free), "availableintradaypayin": "0", "availablelimitmargin": "0", "collateral": "0", "m2munrealized": "0", "m2mrealized": "0", "utiliseddebits": str(bound), "utilisedspan": None, "utilisedexposure": None})

    def gttCreateRule(self, createRuleParams=None):
        q = dict(createRuleParams or {})
        symbol, at = self._named(None, q.get("tradingsymbol"), q.get("symboltoken")), float(q.get("triggerprice") or q.get("price"))
        side = 1 if str(q.get("transactiontype", "BUY")).upper().startswith("B") else -1
        o = self.account.order(symbol, side, float(q.get("qty") or q.get("quantity") or 1), "stop" if (at > self.m(symbol).price) == (side > 0) else "target", stop=at, note={"product": q.get("producttype", "DELIVERY"), "asked": "LIMIT", "price": at, "trigger": at, "quantity": 0})
        return int(o.id)

    def gttCancelRule(self, params=None):
        self.account.cancel(dict(params or {}).get("id"))
        return self._fine({})

    def getMarginApi(self, params=None):
        rows = dict(params or {}).get("positions", [])
        return self._fine({"totalMarginRequired": round(sum(float(q.get("qty") or 0) * self.shown(self.symbol(q.get("token"))).price / self.account.leverage for q in rows if self.symbol(q.get("token"))), 2)})

    def optionGreek(self, *a, **k):
        return self._bad("no options here")

    putCallRatio = optionGreek


class SmartWebSocketV2(Feed):
    LTP_MODE, QUOTE, SNAP_QUOTE, DEPTH = 1, 2, 3, 4
    NSE_CM, NSE_FO, BSE_CM, BSE_FO, MCX_FO = 1, 2, 3, 4, 5
    on_open = on_data = on_error = on_close = on_message = on_control_message = None

    def __init__(self, *a, **k):
        self.start(SmartConnect())

    def connect(self):
        self.begin(False)

    def subscribe(self, correlation_id, mode, token_list):
        for q in token_list:
            for n in q["tokens"]:
                symbol = self.core.symbol(n)
                if symbol:
                    self.wanted[symbol] = (mode, q.get("exchangeType", 1), str(n))

    def unsubscribe(self, correlation_id, mode, token_list):
        for n in [str(n) for q in token_list for n in q["tokens"]]:
            for s in [s for s, v in self.wanted.items() if v[2] == n]:
                self.wanted.pop(s)

    def close_connection(self):
        self.on = False

    def opened(self):
        if self.on_open:
            self.on_open(self)

    def tell(self, symbols):
        for s in symbols:
            (mode, exchange, n), q = self.wanted[s], self.core.shown(s)
            say = {"subscription_mode": mode, "exchange_type": exchange, "token": n, "sequence_number": self.core.account.number, "exchange_timestamp": int(self.core.account.now * 1000), "last_traded_price": int(round(q.price * 100)),
                   "subscription_mode_val": {1: "LTP", 2: "QUOTE", 3: "SNAP_QUOTE"}.get(mode, "LTP")}
            if mode != 1:
                say |= {"last_traded_quantity": 1, "average_traded_price": int(round(q.price * 100)), "volume_trade_for_the_day": q.volume, "total_buy_quantity": 7500.0, "total_sell_quantity": 7500.0, "open_price_of_the_day": int(q.open * 100),
                        "high_price_of_the_day": int(q.high * 100), "low_price_of_the_day": int(q.low * 100), "closed_price": int(q.before * 100), "open_interest": 0}
            if self.on_data:
                self.on_data(self, say)


# ---- fyers_apiv3
class FyersModel(Core):
    TYPES = {1: "LIMIT", 2: "MARKET", 3: "SL-M", 4: "SL"}

    def __init__(self, is_async=False, log_path=None, client_id=None, token=None, log_level=None, *a, **k):
        self.client_id, self.token = client_id, token

    def get_profile(self):
        return {"s": "ok", "code": 200, "message": "", "data": {"name": "DEMO", "image": None, "display_name": None, "email_id": "", "PAN": "", "fy_id": "XA00001", "pin_change_date": "", "mobile_number": "", "totp": True, "pwd_to_expire": 42}}

    def funds(self):
        free, all_, bound = self.money()
        titles = ("Total Balance", all_), ("Utilized Amount", bound), ("Clear Balance", all_), ("Realized Profit and Loss", 0.0), ("Collaterals", 0.0), ("Fund Transfer", 0.0), ("Receivables", 0.0), ("Adhoc Limit", 0.0), ("Limit at start of the day", all_), ("Available Balance", free)
        return {"s": "ok", "code": 200, "message": "", "fund_limit": [{"id": i, "title": t, "equityAmount": v, "commodityAmount": 0} for i, (t, v) in enumerate(titles, 1)]}

    def _named(self, r) -> str:
        return (f"NSE:{SHORT.get(r.symbol, r.symbol).replace(' ', '')}{'50' if r.symbol == 'NIFTY 50' else ''}-INDEX" if r.kind == "INDEX" else f"{'NSE' if r.exchange == 'NFO' else r.exchange}:{r.symbol}" + ("-EQ" if r.kind == "EQ" else ""))

    def quotes(self, data=None):
        names = data.get("symbols", "") if isinstance(data, dict) else data
        out = []
        for n in names if isinstance(names, (list, tuple)) else str(names).split(","):
            symbol = self.symbol(n.strip())
            s = self.shown(symbol) if symbol else None
            if s is None:
                out.append({"n": n, "s": "error", "v": {"code": -300, "errmsg": "Invalid symbol provided", "s": "error"}})
                continue
            out.append({"n": n.strip(), "s": "ok", "v": {"ch": round(s.price - s.before, 2), "chp": round((s.price / s.before - 1) * 100, 2), "lp": s.price, "spread": round(s.ask - s.bid, 2), "ask": s.ask, "bid": s.bid, "open_price": s.open, "high_price": s.high,
                                                         "low_price": s.low, "prev_close_price": s.before, "atp": s.price, "volume": s.volume, "short_name": symbol, "exchange": "NSE", "description": n.strip(), "original_name": n.strip(), "symbol": n.strip(),
                                                         "fyToken": str(self.row(symbol).token), "tt": str(int(self.account.now)), "cmd": {"t": int(self.account.now // 60 * 60), "o": s.price, "h": s.price, "l": s.price, "c": s.price, "v": 0}}})
        return {"s": "ok", "code": 200, "message": "", "d": out}

    def depth(self, data=None):
        n = data["symbol"]
        s = self.shown(self.symbol(n))
        return {"s": "ok", "message": "", "d": {n: {"totalbuyqty": 7500, "totalsellqty": 7500, "bids": [{"price": round(s.bid - 0.05 * i, 2), "volume": 500, "ord": 2} for i in range(5)], "ask": [{"price": round(s.ask + 0.05 * i, 2), "volume": 500, "ord": 2} for i in range(5)],
                                                    "o": s.open, "h": s.high, "l": s.low, "c": s.before, "ltp": s.price, "v": s.volume, "oi": 0, "ltt": int(self.account.now), "lower_ckt": round(0.8 * s.before, 2), "upper_ckt": round(1.2 * s.before, 2)}}}

    def history(self, data=None):
        symbol, text = self.symbol(data.get("symbol")), str(data.get("resolution", "D"))
        if symbol is None:
            return {"s": "error", "code": -300, "message": "Invalid symbol provided"}
        seconds = 5 if text.upper().endswith("S") else FRAMES.get(text.lower(), 86400)
        plain_dates = str(data.get("date_format", "1")) == "1"
        since, until = (moment(data.get(k) if plain_dates else float(data.get(k)), k == "range_to") for k in ("range_from", "range_to"))
        rows = self.candles(symbol, max(seconds, 60), since, until)
        return {"s": "ok" if len(rows) else "no_data", "code": 200, "message": "", "candles": [[int(t), round(o, 2), round(h, 2), round(lo, 2), round(c, 2), int(v)] for t, o, h, lo, c, v in rows.tolist()]}

    def market_status(self):
        here = wall(math_floor(self.account.now))
        is_open = here.weekday() < 5 and OPEN <= self.account.now % 86400 < CLOSE
        return {"s": "ok", "code": 200, "marketStatus": [{"exchange": e, "segment": s, "market_type": "NORMAL", "status": "OPEN" if is_open else "CLOSED"} for e in (10, 11, 12) for s in (10, 11, 12, 20)]}

    def optionchain(self, data=None):
        return {"s": "error", "code": -300, "message": "no options here", "data": {"optionsChain": [], "expiryData": []}}

    # orders
    def place_order(self, data=None):
        q = dict(data or {})
        symbol, quantity = self.symbol(q.get("symbol")), float(q.get("qty") or 0)
        if symbol is None or not quantity > 0:
            return {"s": "error", "code": -50, "message": "Invalid symbol" if symbol is None else "Invalid quantity"}
        side, kind = 1 if int(q.get("side", 1)) > 0 else -1, self.TYPES.get(int(q.get("type", 2)), "MARKET")
        o = self.place(symbol, side, quantity, kind, number(q.get("limitPrice")) or None, number(q.get("stopPrice")) or None, q.get("productType", "INTRADAY"), q.get("orderTag"), name=q.get("symbol"))
        if o.status == "rejected":
            return {"s": "error", "code": -99, "message": o.note["words"], "id": o.id}
        gain, loss = number(q.get("takeProfit")) or 0, number(q.get("stopLoss")) or 0
        if str(q.get("productType")).upper() in ("BO", "CO") and (gain or loss):
            at = o.average or o.price or o.market.price
            self.account.attach(o, at - side * loss if loss else None, at + side * gain if gain else None, note=dict(o.note, asked="SL"))
        return {"s": "ok", "code": 1101, "message": f"Order submitted successfully. Your Order Ref. No.{o.id}", "id": o.id}

    def place_basket_orders(self, data=()):
        return {"s": "ok", "code": 200, "message": "", "data": [{"statusCode": 200, "body": self.place_order(q)} for q in data]}

    place_orders = place_basket_orders

    def modify_order(self, data=None):
        q = dict(data or {})
        o = self.change(q.get("id"), q.get("qty"), self.TYPES.get(q.get("type")), number(q.get("limitPrice")) or None, number(q.get("stopPrice")) or None)
        return {"s": "error", "code": -52, "message": "order is not pending"} if o is None else {"s": "ok", "code": 1102, "message": "Successfully modified order", "id": o.id}

    def cancel_order(self, data=None):
        n = str(data.get("id") if isinstance(data, dict) else data)
        o = self.account.orders.get(n) or self.account.orders.get(re.sub(r"-.*", "", n))
        if o is None or not o.open:
            return {"s": "error", "code": -52, "message": "order is not pending"}
        self.account.cancel(o.id)
        return {"s": "ok", "code": 1103, "message": "Successfully cancelled order", "id": o.id}

    def _order(self, o) -> dict:
        note, r = o.note, self.row(o.name)
        q = int(o.quantity or note.get("quantity") or 0)
        state = {"open": 6, "trigger": 6, "complete": 2, "rejected": 5, "cancelled": 1}[self.state(o)]
        return {"clientId": "XA00001", "exchange": 10, "fyToken": str(r.token), "id": o.id, "id_fyers": o.id, "exchOrdId": "11" + o.id, "instrument": 0, "offlineOrder": False, "source": "API", "status": state, "type": {"LIMIT": 1, "MARKET": 2, "SL-M": 3, "SL": 4}[note["asked"]],
                "pan": "", "limitPrice": note.get("price") or 0.0, "productType": note["product"], "qty": q, "disclosedQty": 0, "remainingQuantity": q if o.open else 0, "segment": 10, "symbol": note.get("name") or self._named(r), "description": o.name, "ex_sym": o.name,
                "orderDateTime": wall(math_floor(o.created)).strftime("%d-%b-%Y %H:%M:%S"), "side": o.side, "orderValidity": "DAY", "stopPrice": note.get("trigger") or 0.0, "tradedPrice": round(o.average, 2), "filledQty": int(o.filled), "message": note.get("words") or "",
                "dqQtyRem": 0, "orderNumStatus": f"{o.id}:{state}", "slNo": 1, "orderTag": o.tag or "", "ch": 0, "chp": 0, "lp": round(o.market.price, 2) if o.market else 0.0, "parentId": o.parent}

    def orderbook(self, data=None):
        self.ask("orders")
        only = str((data or {}).get("id", "")).split(",") if data else None
        return {"s": "ok", "code": 200, "message": "", "orderBook": [self._order(o) for o in (self.today() if not only or only == [""] else [self.account.orders[n] for n in only if n in self.account.orders])]}

    def tradebook(self, data=None):
        return {"s": "ok", "code": 200, "message": "", "tradeBook": [self._order(o) | {"tradePrice": round(o.average, 2), "tradedQty": int(o.filled), "orderNumber": o.id, "tradeNumber": o.id + "-1", "tradeValue": round(o.average * o.filled, 2)} for o in self.today() if o.filled]}

    def positions(self):
        self.ask("positions")
        rows = [{"symbol": self._named(p.row), "id": f"{self._named(p.row)}-{p.product}", "netQty": p.quantity, "qty": abs(p.quantity), "avgPrice": p.average, "netAvg": p.average, "side": (p.quantity > 0) - (p.quantity < 0), "productType": p.product,
                 "realized_profit": round(p.gain - p.open_gain, 2), "unrealized_profit": p.open_gain, "pl": p.gain, "ltp": p.ltp, "buyQty": p.nb, "buyAvg": p.ab, "buyVal": round(p.vb, 2), "sellQty": p.ns, "sellAvg": p.as_, "sellVal": round(p.vs, 2), "slNo": i, "fyToken": str(p.row.token),
                 "crossCurrency": "", "rbiRefRate": 1, "qtyMulti_com": 1, "segment": 10, "exchange": 10, "dayBuyQty": p.nb, "daySellQty": p.ns, "cfBuyQty": max(p.over, 0), "cfSellQty": max(-p.over, 0)} for i, p in enumerate(super().positions()) if not p.holding]
        return {"s": "ok", "code": 200, "message": "", "netPositions": rows, "overall": {"count_total": len(rows), "count_open": sum(1 for r in rows if r["netQty"]), "pl_total": round(sum(r["pl"] for r in rows), 2), "pl_realized": round(sum(r["realized_profit"] for r in rows), 2),
                                                                                         "pl_unrealized": round(sum(r["unrealized_profit"] for r in rows), 2)}}

    def holdings(self):
        rows = [{"holdingType": "HLD", "quantity": p.quantity, "costPrice": p.average, "marketVal": round(p.ltp * p.quantity, 2), "remainingQuantity": p.quantity, "pl": p.open_gain, "ltp": p.ltp, "id": i, "fyToken": str(p.row.token), "exchange": 10,
                 "symbol": self._named(p.row), "segment": 10, "isin": "", "qty_t1": 0, "remainingPledgeQuantity": 0, "collateralQuantity": 0} for i, p in enumerate(super().positions()) if p.holding]
        return {"s": "ok", "code": 200, "message": "", "holdings": rows, "overall": {"count_total": len(rows), "total_investment": 0, "total_current_value": 0, "total_pl": 0, "pnl_perc": 0}}

    def exit_positions(self, data=None):
        wanted = (data or {}).get("id") if isinstance(data, dict) else None
        wanted = [wanted] if isinstance(wanted, str) else wanted
        for p in super().positions():
            if p.quantity and (not wanted or any(w.startswith(self._named(p.row)) for w in wanted)):
                self.place(p.symbol, -1 if p.quantity > 0 else 1, abs(p.quantity), "MARKET", None, None, "INTRADAY")
        return {"s": "ok", "code": 200, "message": "The position is closed."}

    def convert_position(self, data=None):
        return {"s": "ok", "code": 200, "message": ""}


class SessionModel:
    def __init__(self, client_id=None, redirect_uri=None, response_type=None, scope=None, state=None, nonce=None, secret_key=None, grant_type=None, *a, **k):
        self.client_id = client_id

    def generate_authcode(self):
        return "https://api-t1.fyers.in/api/v3/generate-authcode?client_id=demo"

    def set_token(self, token):
        pass

    def generate_token(self):
        return {"s": "ok", "code": 200, "message": "", "access_token": "demo", "refresh_token": "demo"}


class FyersDataSocket(Feed):
    def __init__(self, access_token=None, write_to_file=False, log_path=None, litemode=False, reconnect=True, on_message=None, on_error=None, on_connect=None, on_close=None, *a, **k):
        self.start(FyersModel())
        self.on_message, self.on_error, self.on_connect, self.on_close = on_message, on_error, on_connect, on_close

    def connect(self):
        self.begin(True)

    def is_connected(self):
        return self.on

    def keep_running(self):
        pass

    def subscribe(self, symbols=(), data_type="SymbolUpdate", channel=11):
        for n in [symbols] if isinstance(symbols, str) else symbols:
            symbol = self.core.symbol(n)
            if symbol:
                self.wanted[symbol] = n

    def unsubscribe(self, symbols=(), *a, **k):
        for n in symbols:
            self.wanted.pop(self.core.symbol(n), None)

    def close_connection(self):
        self.on = False

    def opened(self):
        if self.on_connect:
            self.on_connect()

    def tell(self, symbols):
        for symbol in symbols:
            s = self.core.shown(symbol)
            if self.on_message:
                self.on_message({"symbol": self.wanted.get(symbol, symbol), "ltp": s.price, "vol_traded_today": s.volume, "last_traded_time": int(self.core.account.now), "exch_feed_time": int(self.core.account.now), "bid_size": 500, "ask_size": 500, "bid_price": s.bid,
                                 "ask_price": s.ask, "last_traded_qty": 1, "tot_buy_qty": 7500, "tot_sell_qty": 7500, "avg_trade_price": s.price, "low_price": s.low, "high_price": s.high, "open_price": s.open, "prev_close_price": s.before, "type": "sf",
                                 "ch": round(s.price - s.before, 2), "chp": round((s.price / s.before - 1) * 100, 2)})


class FyersOrderSocket(FyersDataSocket):
    def __init__(self, access_token=None, write_to_file=False, log_path=None, on_trades=None, on_positions=None, on_orders=None, on_general=None, on_error=None, on_connect=None, on_close=None, reconnect=True, *a, **k):
        super().__init__(access_token, on_error=on_error, on_connect=on_connect, on_close=on_close)
        self.on_trades, self.on_positions, self.on_orders = on_trades, on_positions, on_orders

    def subscribe(self, data_type="OnOrders", *a, **k):
        pass

    def changed(self, o):
        row = self.core._order(o)
        if self.on_orders:
            self.on_orders({"s": "ok", "orders": row})
        if o.filled and self.on_trades:
            self.on_trades({"s": "ok", "trades": row | {"tradePrice": row["tradedPrice"], "tradedQty": row["filledQty"], "orderNumber": o.id}})
        if o.filled and self.on_positions:
            for p in self.core.positions()["netPositions"]:
                self.on_positions({"s": "ok", "positions": p})


# ---- openalgo
class OpenAlgo(Core):
    def __init__(self, api_key=None, host=None, version="v1", ws_port=8765, ws_url=None, *a, **k):
        self.api_key, self.host, self.feed = api_key, host, None

    @staticmethod
    def _fine(data=None, **more):
        return {"status": "success"} | ({} if data is None else {"data": data}) | more

    @staticmethod
    def _bad(words):
        return {"status": "error", "message": words}

    def placeorder(self, *, strategy="Python", symbol=None, action="BUY", exchange="NSE", price_type="MARKET", product="MIS", quantity=1, price=0, trigger_price=0, disclosed_quantity=0, **k):
        name = self.symbol(symbol)
        if name is None or not float(quantity or 0) > 0:
            return self._bad("symbol not found" if name is None else "invalid quantity")
        o = self.place(name, 1 if str(action).upper().startswith("B") else -1, float(quantity), k.get("pricetype") or price_type, number(price) or None, number(trigger_price) or None, product, None, exchange=exchange, name=symbol, strategy=strategy)
        return self._bad(o.note["words"]) if o.status == "rejected" else self._fine(orderid=o.id)

    def placesmartorder(self, *, strategy="Python", symbol=None, action="BUY", exchange="NSE", price_type="MARKET", product="MIS", quantity=1, position_size=0, **k):
        """to the position asked for"""
        name = self.symbol(symbol)
        way = float(position_size) - (self.account.held(self.m(name)) if name else 0)
        if not way:
            return self._fine(message="Positions Already Matched. No Action needed.")
        return self.placeorder(strategy=strategy, symbol=symbol, action="BUY" if way > 0 else "SELL", exchange=exchange, price_type=price_type, product=product, quantity=abs(way), **k)

    def basketorder(self, *, strategy="Python", orders=()):
        return self._fine(results=[self.placeorder(strategy=strategy, **q) | {"symbol": q.get("symbol")} for q in orders])

    def modifyorder(self, *, order_id=None, strategy=None, symbol=None, action=None, exchange=None, price_type=None, product=None, quantity=None, price=None, trigger_price=None, **k):
        o = self.change(order_id, quantity, k.get("pricetype") or price_type, number(price) or None, number(trigger_price) or None)
        return self._bad("order is not open") if o is None else self._fine(orderid=o.id)

    def cancelorder(self, *, order_id=None, strategy=None, **k):
        o = self.account.orders.get(str(order_id))
        if o is None or not o.open:
            return self._bad("order is not open")
        self.account.cancel(o.id)
        return self._fine(orderid=o.id)

    def cancelallorder(self, *, strategy=None, **k):
        gone = [o.id for o in self.today() if o.open]
        for n in gone:
            self.account.cancel(n)
        return self._fine(canceled_orders=gone, failed_cancellations=[], message=f"Canceled {len(gone)} orders. Failed to cancel 0 orders.")

    def closeposition(self, *, strategy=None, **k):
        for p in self.positions():
            if p.quantity:
                self.place(p.symbol, -1 if p.quantity > 0 else 1, abs(p.quantity), "MARKET", None, None, "MIS")
        return self._fine(message="All Open Positions Squared Off")

    def _order(self, o) -> dict:
        note = o.note
        return {"action": "BUY" if o.side > 0 else "SELL", "average_price": round(o.average, 2), "exchange": note.get("exchange", "NSE"), "order_status": self.state(o).replace("trigger", "trigger pending"), "orderid": o.id, "price": note.get("price") or 0.0, "pricetype": note["asked"],
                "product": note["product"], "quantity": str(int(o.quantity or note.get("quantity") or 0)), "symbol": note.get("name") or o.name, "timestamp": wall(math_floor(o.created)).strftime("%d-%b-%Y %H:%M:%S"), "trigger_price": note.get("trigger") or 0.0}

    def orderstatus(self, *, order_id=None, strategy=None, **k):
        self.ask(("order", order_id))
        o = self.account.orders.get(str(order_id))
        return self._bad("Order not found") if o is None else self._fine(self._order(o))

    def openposition(self, *, strategy=None, symbol=None, exchange=None, product=None, **k):
        name = self.symbol(symbol)
        return self._fine(quantity=str(int(self.account.held(self.m(name)) if name else 0)))

    def orderbook(self):
        self.ask("orders")
        rows = [self._order(o) for o in self.today()]
        n = [r["order_status"] for r in rows]
        return self._fine({"orders": rows, "statistics": {"total_buy_orders": float(sum(r["action"] == "BUY" for r in rows)), "total_sell_orders": float(sum(r["action"] == "SELL" for r in rows)), "total_completed_orders": float(n.count("complete")),
                                                          "total_open_orders": float(n.count("open")), "total_rejected_orders": float(n.count("rejected"))}})

    def tradebook(self):
        return self._fine([self._order(o) | {"trade_value": round(o.average * o.filled, 2)} for o in self.today() if o.filled])

    def positionbook(self):
        self.ask("positions")
        return self._fine([{"symbol": p.symbol, "exchange": p.row.exchange, "product": p.product, "quantity": str(p.quantity), "average_price": f"{p.average:.2f}", "ltp": f"{p.ltp:.2f}", "pnl": f"{p.gain:.2f}"} for p in self.positions() if not p.holding])

    def holdings(self):
        return self._fine({"holdings": [{"symbol": p.symbol, "exchange": "NSE", "product": "CNC", "quantity": p.quantity, "pnl": p.open_gain, "pnlpercent": 0.0} for p in self.positions() if p.holding], "statistics": {"totalholdingvalue": 0.0, "totalinvvalue": 0.0,
                                                                                                                                                                                                                 "totalpnlpercentage": 0.0, "totalprofitandloss": 0.0}})

    def funds(self):
        free, _, bound = self.money()
        return self._fine({"availablecash": f"{free:.2f}", "collateral": "0.00", "m2mrealized": "0.00", "m2munrealized": "0.00", "utiliseddebits": f"{bound:.2f}"})

    # prices
    def quotes(self, *, symbol=None, exchange="NSE"):
        name = self.symbol(symbol)
        s = self.shown(name) if name else None
        return self._bad("symbol not found") if s is None else self._fine({"open": s.open, "high": s.high, "low": s.low, "ltp": s.price, "ask": s.ask, "bid": s.bid, "prev_close": s.before, "volume": s.volume, "oi": 0})

    def multiquotes(self, *, symbols=()):
        return self._fine(results=[{"symbol": q["symbol"], "exchange": q.get("exchange", "NSE"), "data": self.quotes(**q).get("data")} for q in symbols])

    def depth(self, *, symbol=None, exchange="NSE"):
        q = self.quotes(symbol=symbol, exchange=exchange)
        return q if q["status"] == "error" else self._fine(q["data"] | {"asks": [{"price": round(q["data"]["ask"] + 0.05 * i, 2), "quantity": 500} for i in range(5)], "bids": [{"price": round(q["data"]["bid"] - 0.05 * i, 2), "quantity": 500} for i in range(5)],
                                                                        "totalbuyqty": 7500, "totalsellqty": 7500, "ltq": 1})

    def history(self, *, symbol=None, exchange="NSE", interval="D", start_date=None, end_date=None, **k):
        name, seconds = self.symbol(symbol), FRAMES.get(str(interval).lower(), 86400)
        if name is None:
            return self._bad("symbol not found")
        rows = self.candles(name, seconds, moment(start_date), moment(end_date, True))
        if not len(rows):
            return self._bad("no data")
        at = pd.to_datetime(rows[:, 0].astype(np.int64), unit="s", utc=True)
        at = at.tz_localize(None) if seconds >= 86400 else at.tz_convert("Asia/Kolkata")
        return pd.DataFrame({"close": rows[:, 4], "high": rows[:, 2], "low": rows[:, 3], "open": rows[:, 1], "volume": rows[:, 5].astype(np.int64), "oi": 0}, index=pd.DatetimeIndex(at, name="timestamp")).round(2)

    def intervals(self):
        return self._fine({"months": [], "weeks": [], "days": ["D"], "hours": ["1h"], "minutes": ["1m", "3m", "5m", "10m", "15m", "30m"], "seconds": []})

    def symbol_info(self, *, symbol=None, exchange="NSE"):
        r = self.row(self.symbol(symbol))
        return self._fine({"brexchange": exchange, "brsymbol": symbol, "exchange": exchange, "expiry": str(r.expiry or ""), "instrumenttype": r.kind, "lotsize": r.lot, "name": r.base, "strike": 0, "symbol": symbol, "tick_size": 0.05, "token": str(r.token)})

    def analyzerstatus(self, *a, **k):
        return self._fine({"analyze_mode": False, "mode": "live", "total_logs": 0})

    analyzertoggle = telegram = analyzerstatus

    def optionsymbol(self, *a, **k):
        return self._bad("no options here")

    optionsorder = optionsmultiorder = optiongreeks = optionchain = syntheticfuture = optionsymbol

    def splitorder(self, *, splitsize=None, **k):
        return self.placeorder(**k)

    def expiry(self, *, symbol=None, exchange="NFO", instrumenttype="futures", **k):
        base = str(symbol).upper()
        return self._fine(sorted({r.expiry.strftime("%d-%b-%y").upper() for r in self.rows().values() if r.expiry and r.base in (base, self.symbol(base))}, key=lambda s: dt.datetime.strptime(s, "%d-%b-%y"))) if str(instrumenttype).lower().startswith("fut") else self.optionsymbol()

    def search(self, *, query="", exchange=None, **k):
        text = str(query).upper()
        return self._fine([self.symbol_info(symbol=r.symbol, exchange=r.exchange)["data"] for r in self.rows().values() if r.symbol.startswith(text) and exchange in (None, r.exchange)])

    def margin(self, *, positions=(), **k):
        need = sum(float(q.get("quantity") or 0) * self.shown(self.symbol(q["symbol"])).price / 5 for q in positions if self.symbol(q.get("symbol")))
        return self._fine({"total_margin_required": round(need, 2), "span_margin": 0, "exposure_margin": 0})

    # its socket
    def connect(self):
        if self.feed is None:
            self.feed = AlgoFeed(self)
            self.feed.begin(True)
        return True

    def disconnect(self):
        if self.feed is not None:
            self.feed.on, self.feed = False, None

    def subscribe_ltp(self, instruments=(), on_data_received=None, **k):
        self.connect()
        self.feed.call = on_data_received or self.feed.call
        self.feed.wanted.update({self.symbol(q["symbol"]): q for q in instruments if self.symbol(q["symbol"])})
        return True

    subscribe_quote = subscribe_depth = subscribe_ltp

    def unsubscribe_ltp(self, instruments=(), **k):
        for q in instruments if self.feed else ():
            self.feed.wanted.pop(self.symbol(q["symbol"]), None)
        return True

    unsubscribe_quote = unsubscribe_depth = unsubscribe_ltp

    def get_ltp(self, *a, **k):
        out: dict = {}
        for s, q in (self.feed.wanted if self.feed else {}).items():
            out.setdefault(q.get("exchange", "NSE"), {})[q["symbol"]] = {"ltp": self.shown(s).price, "timestamp": int(self.account.now * 1000)}
        return {"ltp": out}

    get_quotes = get_ltp


class AlgoFeed(Feed):
    call = None

    def __init__(self, core):
        self.start(core)

    def tell(self, symbols):
        for s in symbols:
            q, now = self.wanted[s], self.core.shown(s)
            if self.call:
                self.call({"type": "market_data", "symbol": q["symbol"], "exchange": q.get("exchange", "NSE"), "mode": 1, "data": {"ltp": now.price, "open": now.open, "high": now.high, "low": now.low, "close": now.before, "volume": now.volume, "timestamp": int(self.core.account.now * 1000)}})


class Ta:
    """openalgo's indicators"""

    @staticmethod
    def _s(x) -> pd.Series:
        return x if isinstance(x, pd.Series) else pd.Series(np.asarray(x, dtype=float))

    def ema(self, data, period=14):
        return self._s(data).ewm(span=period, adjust=False).mean()

    def sma(self, data, period=14):
        return self._s(data).rolling(period).mean()

    def _wilder(self, x, period):
        return x.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()

    def rsi(self, data, period=14):
        d = self._s(data).diff()
        up, down = self._wilder(d.clip(lower=0), period), self._wilder(-d.clip(upper=0), period)
        return 100 - 100 / (1 + up / down)

    def true_range(self, high, low, close):
        h, lo, c = map(self._s, (high, low, close))
        return pd.concat([h - lo, (h - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)

    def atr(self, high, low, close, period=14):
        return self._wilder(self.true_range(high, low, close), period)

    def supertrend(self, high, low, close, period=10, multiplier=3.0):
        """(line, direction: -1 up, 1 down)"""
        h, lo, c = map(self._s, (high, low, close))
        wide, mid = multiplier * self.atr(h, lo, c, period), (h + lo) / 2
        up, down, x = (mid + wide).to_numpy(), (mid - wide).to_numpy(), c.to_numpy()
        line, way, side = np.full(len(x), np.nan), np.full(len(x), np.nan), 1
        for i in range(len(x)):
            if np.isnan(up[i]):
                continue
            if i and not np.isnan(up[i - 1]):
                up[i] = min(up[i], up[i - 1]) if x[i - 1] <= up[i - 1] else up[i]
                down[i] = max(down[i], down[i - 1]) if x[i - 1] >= down[i - 1] else down[i]
                side = -1 if x[i] > up[i - 1] else 1 if x[i] < down[i - 1] else side
            line[i], way[i] = down[i] if side < 0 else up[i], side
        return pd.Series(line, index=c.index), pd.Series(way, index=c.index)

    def bbands(self, data, period=20, std_dev=2.0):
        s = self._s(data)
        mid, wide = s.rolling(period).mean(), std_dev * s.rolling(period).std(ddof=0)
        return mid + wide, mid, mid - wide

    def macd(self, data, fast_period=12, slow_period=26, signal_period=9):
        line = self.ema(data, fast_period) - self.ema(data, slow_period)
        signal = self.ema(line, signal_period)
        return line, signal, line - signal

    def vwap(self, high, low, close, volume, *a, **k):
        h, lo, c, v = map(self._s, (high, low, close, volume))
        day = c.index.date if isinstance(c.index, pd.DatetimeIndex) else np.zeros(len(c))
        return ((h + lo + c) / 3 * v).groupby(day).cumsum() / v.groupby(day).cumsum()

    def crossover(self, a, b):
        a, b = self._s(a), self._s(b) if np.ndim(b) else b
        return (a > b) & (a.shift() <= (b.shift() if np.ndim(b) else b))

    def crossunder(self, a, b):
        a, b = self._s(a), self._s(b) if np.ndim(b) else b
        return (a < b) & (a.shift() >= (b.shift() if np.ndim(b) else b))

    def highest(self, data, period):
        return self._s(data).rolling(period).max()

    def lowest(self, data, period):
        return self._s(data).rolling(period).min()


# ---- lists and prices asked for at an address
LIST_FILE = re.compile(r"""["']([^"'\n{}*?<>|]*(?:instrument|scrip|dhan_master)[^"'\n{}*?<>|]*\.(?:csv|json))["']""", re.I)


def no_name(name):
    raise AttributeError(name)


def lists_on_disk(texts, folders) -> list:
    """the instrument lists a program saved on another day, as runner_common.settings_files gives them"""
    out = []
    for name in dict.fromkeys(n for t in texts for n in LIST_FILE.findall(t) if "://" not in n):
        if name.lower().endswith(".json"):
            body = json.dumps(rest("GET", "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json")[1]).encode()
        elif re.search(r"scrip|dhan", name, re.I) and any("SEM_" in t for t in texts):
            body = Dhan.listed().encode()
        else:
            body = pd.DataFrame(KiteConnect().instruments("NFO" if "nfo" in name.lower() else None)).to_csv(index=False).encode()
        out.append((name, body, list(dict.fromkeys(os.path.abspath(p) for p in (os.path.expanduser(name), *(os.path.join(d, name) for d in folders))))))
    return out


def rest(method, url, params=None, data=None):
    """the instrument lists the brokers publish, and Kite's own address"""
    if Core.account is None:
        return None
    where, q = urllib.parse.urlparse(url), dict(params) if isinstance(params, dict) else {}
    q |= dict(urllib.parse.parse_qsl(where.query))
    host, path = where.netloc.lower(), where.path.strip("/")
    if host == "images.dhan.co" and "scrip-master" in path:
        return 200, Dhan.listed().encode()
    if "OpenAPIScripMaster" in path:
        return 200, [{"token": str(SmartConnect._token(r)), "symbol": SHORT.get(r.symbol, r.symbol) + ("-EQ" if r.kind == "EQ" else ""), "name": SHORT.get(r.base, r.base), "expiry": r.expiry.strftime("%d%b%Y").upper() if r.expiry else "", "strike": "-1.000000",
                      "lotsize": str(r.lot), "instrumenttype": "AMXIDX" if r.kind == "INDEX" else "" if r.kind == "EQ" else "FUTIDX" if r.base in LOTS else "FUTSTK", "exch_seg": r.exchange, "tick_size": "5.000000"} for r in Core.rows().values()]
    if host == "public.fyers.in" and "sym_details" in path:
        kind = "EQ" if "_CM" in path else "FUT"
        return 200, "".join(f"{r.token},{r.base},0,{r.lot},0.05,INE000A01000,0915-1530,,{int(moment(str(r.expiry))) if r.expiry else ''},NSE:{r.symbol}{'-EQ' if kind == 'EQ' else ''},10,10,{r.token},{r.base},{r.token},-1.0,XX,{r.token},None,0,0.0\n"
                            for r in Core.rows().values() if r.kind == kind).encode()
    if host not in ("api.kite.trade", "kite.zerodha.com"):
        return None
    kite, path = KiteConnect(), re.sub(r"^oms/", "", path)
    try:
        if path == "instruments" or path.startswith("instruments/") and "historical" not in path:
            return 200, pd.DataFrame(kite.instruments(path.partition("/")[2] or None)).to_csv(index=False).encode()
        if path.startswith("instruments/historical/"):
            _, _, token, frame = path.split("/")
            rows = kite.historical_data(token, q.get("from"), q.get("to"), frame)
            return 200, {"status": "success", "data": {"candles": [[r["date"].strftime("%Y-%m-%dT%H:%M:%S%z"), r["open"], r["high"], r["low"], r["close"], r["volume"]] for r in rows]}}
        if path.startswith("orders") and str(method).upper() in ("POST", "PUT", "DELETE"):
            body = dict(data or {}) if isinstance(data, dict) else {}
            _, variety, *n = path.split("/") + [""] * (path == "orders")
            got = kite.place_order(variety, **{k: v for k, v in body.items() if k != "variety"}) if str(method).upper() == "POST" else kite.cancel_order(variety, n[0]) if str(method).upper() == "DELETE" else kite.modify_order(variety, n[0], **{k: v for k, v in body.items() if k not in ("variety", "order_id")})
            return 200, {"status": "success", "data": {"order_id": got}}
        asked = re.findall(r"(?:^|&)i=([^&]+)", where.query)
        names = [urllib.parse.unquote_plus(x) for x in asked] or (q.get("i") if isinstance(q.get("i"), list) else [q["i"]] if q.get("i") else [])
        got = {"orders": kite.orders, "trades": kite.trades, "portfolio/positions": kite.positions, "portfolio/holdings": kite.holdings, "user/margins": kite.margins, "margins/equity": lambda: kite.margins("equity"), "user/margins/equity": lambda: kite.margins("equity"),
               "user/profile": kite.profile, "quote": lambda: kite.quote(names), "quote/ltp": lambda: kite.ltp(names), "quote/ohlc": lambda: kite.ohlc(names), "session/token": kite.generate_session}.get(path)
        if got is not None:
            return 200, {"status": "success", "data": json.loads(json.dumps(got(), default=str))}
        if path.startswith("orders/"):
            return 200, {"status": "success", "data": json.loads(json.dumps(kite.order_history(path.split("/")[1]), default=str))}
    except KiteException as e:
        return 400, {"status": "error", "message": e.message, "error_type": type(e).__name__}
    return 200, {"status": "success", "data": {"request_id": "demo", "user_id": "AB1234"}}


# ---- the packages
LOGIN = "https://127.0.0.1/?request_token=demo0000000000000000000000000000&auth_code=demo&code=demo&action=login&status=success"


class Browser(Quiet):
    """[WEB-LOGIN] selenium's browser once the login is through: it is back at the program's own address with a token that opens nothing"""
    current_url = LOGIN
    title = page_source = ""

    def get_cookies(self):
        return []


class Totp:
    """pyotp: a code that opens nothing"""

    def __init__(self, s="", *a, **k):
        self.secret = s

    def now(self):
        return "123456"

    def at(self, *a):
        return "123456"

    def verify(self, *a, **k):
        return True


def modules(account: ex.Account, ask) -> dict:
    Core.account, Core.ask = account, staticmethod(ask)
    Core.table_day, Core.table, Core.numbers, Core.kites = None, {}, {}, {}
    out: dict = {}

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
        return m

    module("kiteconnect", KiteConnect=KiteConnect, KiteTicker=KiteTicker, __version__="5.0.1")
    module("kiteconnect.exceptions", KiteException=KiteException, **ERRORS)
    module("kiteconnect.connect", KiteConnect=KiteConnect)
    module("kiteconnect.ticker", KiteTicker=KiteTicker)
    dhan = module("dhanhq", dhanhq=Dhan, DhanContext=types.SimpleNamespace, MarketFeed=DhanFeed, OrderUpdate=DhanFeed, OrderSocket=DhanFeed, DhanFeed=DhanFeed, FullDepth=DhanFeed)
    dhan.DhanLogin = type("DhanLogin", (), {"__init__": lambda self, client_id=None, *a, **k: setattr(self, "client_id", client_id), "__getattr__": lambda self, name: (
        lambda *a, **k: {"accessToken": "demo", "dhanClientId": self.client_id, "status": "success", "expiryTime": "2099-12-31T00:00:00"}) if not name.startswith("_") and name != "client_id" else None})
    dhan.DhanContext = lambda client_id=None, access_token=None, *a, **k: types.SimpleNamespace(client_id=client_id, access_token=access_token, get_client_id=lambda: client_id, get_access_token=lambda: access_token)
    feeds = {n: getattr(DhanFeed, n) for n in ("IDX", "NSE", "NSE_FNO", "NSE_CURR", "BSE", "MCX", "BSE_CURR", "BSE_FNO", "Ticker", "Quote", "Depth", "Full")}
    dhan.marketfeed = module("dhanhq.marketfeed", DhanFeed=DhanFeed, MarketFeed=DhanFeed, **feeds)
    module("dhanhq.orderupdate", OrderSocket=DhanFeed, OrderUpdate=DhanFeed)
    for name in ("SmartApi", "smartapi"):
        module(name, SmartConnect=SmartConnect, SmartWebSocket=SmartWebSocketV2)
        module(name + ".smartConnect", SmartConnect=SmartConnect)
        module(name + ".smartWebSocketV2", SmartWebSocketV2=SmartWebSocketV2)
        module(name + ".smartWebSocketOrderUpdate", SmartWebSocketOrderUpdate=SmartWebSocketV2)
        module(name + ".smartExceptions", SmartAPIException=ERRORS["GeneralException"], **{k: v for k, v in ERRORS.items()}, DataException_=ERRORS["DataException"])
    module("fyers_apiv3")
    module("fyers_apiv3.fyersModel", FyersModel=FyersModel, SessionModel=SessionModel, logging=logging)
    module("fyers_apiv3.FyersWebsocket")
    module("fyers_apiv3.FyersWebsocket.data_ws", FyersDataSocket=FyersDataSocket)
    module("fyers_apiv3.FyersWebsocket.order_ws", FyersOrderSocket=FyersOrderSocket)
    module("openalgo", api=OpenAlgo, ta=Ta())
    if all(re.search(rx, getattr(account, "texts", account.text), re.I) for rx in ("request_token|auth_code|current_url", "kite|fyers|upstox|smartapi")):
        for name in ("selenium", "selenium.webdriver", "selenium.webdriver.chrome", "selenium.webdriver.chrome.options", "selenium.webdriver.chrome.service", "selenium.webdriver.firefox",
                     "selenium.webdriver.firefox.options", "selenium.webdriver.firefox.service", "selenium.webdriver.common", "selenium.webdriver.common.by", "selenium.webdriver.common.keys",
                     "selenium.webdriver.common.action_chains", "selenium.webdriver.support", "selenium.webdriver.support.ui", "selenium.webdriver.support.wait",
                     "selenium.webdriver.support.expected_conditions", "webdriver_manager", "webdriver_manager.chrome", "webdriver_manager.firefox"):
            module(name, __getattr__=lambda n: no_name(n) if n.startswith("__") else Quiet(n))
        for name in ("Chrome", "Firefox", "Edge", "Safari", "Remote"):
            setattr(out["selenium.webdriver"], name, lambda *a, **k: Browser())
        module("selenium.common")
        module("selenium.common.exceptions", __getattr__=lambda n: no_name(n) if n.startswith("__") else ERRORS["NetworkException"])
    module("pyotp", TOTP=Totp, HOTP=Totp, random_base32=lambda *a, **k: "DEMO")
    return out

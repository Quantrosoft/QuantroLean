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
"""futu_names.py: Futu's client (futu, moomoo, futuquant) on the account of exchange.py: OpenQuoteContext, the trade contexts, the classes that hear what is
pushed, and the words it knows (TrdSide, KLType, SubType ...). Every call answers (RET_OK, data) or (RET_ERROR, words); tables are pandas'.

[HONG-KONG-DAY] No price of Hong Kong or China is here. A program of theirs trades US shares whose session is laid over 9:30 to 12:00 and 13:00 to 16:00 of
Hong Kong's day, its first five and a half hours; the clock is Hong Kong's.
[STAND-INS] Each of their codes has one US share behind it, an index or its future a US index's fund in points; what stands for what is in the result.
[LOTS] A lot is 100 shares in Hong Kong, one in the US.
[END-OF-BAR] A candle within the day carries the time of its end (9:31 for the first minute), a day's candle midnight.
[DAY-ORDERS] An order ends with the session it is for unless it says GTC. Buying and selling are the only two directions: selling more than is held goes short."""
from __future__ import annotations

import datetime as dt
import functools
import logging
import math
import os
import re
import sys
import threading
import time
import types
import typing

import numpy as np
import pandas as pd

from . import exchange as ex
from .india_names import POOL

RET_OK, RET_ERROR = 0, -1
OPEN, CLOSE, SHUT, AGAIN = 5400, 28800, 14400, 18000      # 9:30, 16:00, 12:00 and 13:00 of Hong Kong in seconds of the UTC day
HOME = "Asia/Hong_Kong"
KLINES = {"K_1M": 60, "K_3M": 180, "K_5M": 300, "K_10M": 600, "K_15M": 900, "K_30M": 1800, "K_60M": 3600, "K_120M": 7200, "K_180M": 10800, "K_240M": 14400, "K_DAY": 86400, "K_WEEK": 604800, "K_MON": 2592000, "K_QUARTER": 7776000, "K_YEAR": 31536000}
POINTS = {"SPY": 40.0}
FAR = ["HK." + c for c in "00700 09988 00005 00939 01299 03690 00941 01810 02318 00388 01211 00981 00883 09618 01398".split()]
FUNDS = {"02800": "DIA", "02828": "IWM", "03033": "QQQ", "03067": "QQQ"}


class SessionMarket(ex.Market):
    """[HONG-KONG-DAY]; `hours`: open, the noon's first and last second, close"""
    hours = (OPEN, SHUT, AGAIN, CLOSE)

    def __init__(self, folders, name, begin, end, lead=500, unit=1.0):
        points = POINTS.get(name, 1.0)
        super().__init__(folders, name, begin, end + 86400, lead, points)
        self.unit, self.quote, self.pair, self.share, self.anchor = points, "USD", False, False, 1800
        there = ex.new_york(self.t)
        since = there % 86400 - 34200
        first, noon, again, last = self.hours
        keep = (since >= 0) & (since < last - first - (again - noon))
        self._only(keep)
        self.was, since = self.t, since[keep]
        self.t = there[keep] // 86400 * 86400 + first + since + np.where(since >= noon - first, again - noon, 0)
        self._only(self.t < end)
        self.was = self.was[:len(self.t)]
        self.day = self.t // 86400

    def _only(self, keep) -> None:
        for k in ("t", "o", "h", "l", "c", "v", "day"):
            setattr(self, k, getattr(self, k)[keep])

    def trading(self, now) -> bool:
        s, (first, noon, again, last) = now % 86400, self.hours
        return self.i >= 0 and (first <= s < noon or again <= s < last) and self.t[self.i] // 86400 == now // 86400 and now - self.t[self.i] < 3600

    def real(self, t: float) -> float:
        i = max(int(np.searchsorted(self.t, int(t), side="right")) - 1, 0)
        return float(self.was[i] + min(max(t - self.t[i], 0), 59))


def plain(name) -> str | None:
    """HK.00700 of 0700.HK, hk.700 or SEHK:700; None: a market of the US or an option"""
    s = str(name or "").strip().upper()
    found = re.fullmatch(r"(?:HK[.:]?|SEHK:|HKEX:)?0*(\d{1,6})(?:\.HK)?", s) if re.search("HK", s) else None
    if found:
        return "HK." + found[1].zfill(5)
    return s if re.match(r"(HK|SH|SZ|SG|JP|CC|CN)\.\w", s) and not re.search(r"\d{6}[CP]\d+$", s) else None


class Names(dict):
    """[STAND-INS] as `Account.aliases`"""

    def __init__(self, account):
        super().__init__()
        self.account = account

    def get(self, name, default=None):
        base = plain(name)
        if not base:
            return default
        if base not in self:
            here, code = self.account.available, base[3:]
            market = "SPY" if re.match(r"80\d{4}$|HSI|MHI|HHI|MCH|HTI|(SH|SZ)\.(000300|000001|399\d+)", code if base[:2] == "HK" else base) else FUNDS.get(code)
            if market not in here:
                taken = set(self.values())
                market = next((m for m in POOL if m in here and m not in taken), None) or next((m for m in POOL if m in here), None)
            self[base] = self.account.substituted[base] = market
        return dict.get(self, base, default)


# ---------------------------------------------------------------- the words
class Words(type):
    """a word nobody listed is its own name"""

    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return name

    def __iter__(cls):
        return iter([v for k, v in vars(cls).items() if k.isupper() or k.startswith("K_")])


def words(name, listed="", **other):
    return Words(name, (), {k: k for k in listed.split()} | other)


WORDS = {
    "TrdSide": words("TrdSide", "BUY SELL SELL_SHORT BUY_BACK", NONE="N/A"), "TrdEnv": words("TrdEnv", "REAL SIMULATE"), "TrdMarket": words("TrdMarket", "HK US CN HKCC FUTURES SG JP", NONE="N/A"),
    "OrderType": words("OrderType", "NORMAL MARKET ABSOLUTE_LIMIT AUCTION AUCTION_LIMIT SPECIAL_LIMIT SPECIAL_LIMIT_ALL STOP STOP_LIMIT MARKET_IF_TOUCHED LIMIT_IF_TOUCHED TRAILING_STOP TRAILING_STOP_LIMIT", NONE="N/A"),
    "OrderStatus": words("OrderStatus", "UNSUBMITTED WAITING_SUBMIT SUBMITTING SUBMIT_FAILED TIMEOUT SUBMITTED FILLED_PART FILLED_ALL CANCELLING_PART CANCELLING_ALL CANCELLED_PART CANCELLED_ALL FAILED DISABLED DELETED", NONE="N/A"),
    "ModifyOrderOp": words("ModifyOrderOp", "NORMAL CANCEL DISABLE ENABLE DELETE", NONE="N/A"), "KLType": words("KLType", " ".join(KLINES), NONE="N/A"),
    "SubType": words("SubType", "TICKER QUOTE ORDER_BOOK RT_DATA BROKER " + " ".join(KLINES), NONE="N/A"), "AuType": words("AuType", QFQ="qfq", HFQ="hfq", NONE="None"),
    "Market": words("Market", "HK US SH SZ HK_FUTURE SG JP", NONE="N/A"), "TradeDateMarket": words("TradeDateMarket", "HK US CN NT ST JP_FUTURE SG_FUTURE", NONE="N/A"),
    "MarketState": words("MarketState", "NONE AUCTION WAITING_OPEN MORNING REST AFTERNOON CLOSED PRE_MARKET_BEGIN PRE_MARKET_END AFTER_HOURS_BEGIN AFTER_HOURS_END NIGHT_OPEN NIGHT_END OVERNIGHT"),
    "TimeInForce": words("TimeInForce", "DAY GTC"), "TrailType": words("TrailType", "RATIO AMOUNT", NONE="N/A"), "SecurityFirm": words("SecurityFirm", "FUTUSECURITIES FUTUINC FUTUSG FUTUAU FUTUCA FUTUMY FUTUJP", NONE="N/A"),
    "SecurityType": words("SecurityType", "STOCK IDX ETF WARRANT BOND BWRT DRVT FUTURE PLATE PLATESET", NONE="N/A"), "Currency": words("Currency", "HKD USD CNH JPY SGD AUD", NONE="N/A"),
    "PositionSide": words("PositionSide", "LONG SHORT", NONE="N/A"), "Session": words("Session", "RTH ETH ALL OVERNIGHT", NONE="N/A"), "PriceReminderFreq": words("PriceReminderFreq"), "KL_FIELD": words(
        "KL_FIELD", ALL="ALL", ALL_REAL="ALL", DATE_TIME="time_key", OPEN="open", CLOSE="close", HIGH="high", LOW="low", TRADE_VOL="volume", TRADE_VAL="turnover", PE_RATIO="pe_ratio", TURNOVER_RATE="turnover_rate", CHANGE_RATE="change_rate", LAST_CLOSE="last_close")}
for more in ("OptionType OptionCondType IndexOptionType WrtType WarrantStatus WarrantRequest SortField SortDir Issuer StockField FinancialQuarter RelativePosition Plate PlateType SecurityReferenceType StockHolder ModifyUserSecurityOp UserSecurityGroupType "
             "NewsSubType UserInfoField SysNotifyType GtwEventType ProgramStatusType PriceReminderType PriceReminderMarketStatus DealStatus TrdAccType TrdAccStatus TrdCategory SimAccType CltRiskLevel CltRiskStatus OrderOp TickerDirect TickDirection SecurityStatus "
             "DarkStatus PushDataType PeriodType AccumulateFilter ExpirationCycle AssetClass").split():
    WORDS[more] = words(more)


class SysConfig:
    @staticmethod
    def get_all_thread_daemon():
        return True


for more in ("set_all_thread_daemon", "enable_proto_encrypt", "set_init_rsa_file", "set_client_info", "set_proto_fmt", "set_proto_encrypt", "set_openssl"):
    setattr(SysConfig, more, staticmethod(lambda *a, **k: None))


class Filled:
    """a filter or a request: what is set on it"""

    def __init__(self, *a, **k):
        self.__dict__.update(k)

    def __getitem__(self, asked):
        return getattr(self, str(getattr(asked, "stock_field", asked)).lower())


# ---------------------------------------------------------------- the account behind both contexts
class No(Exception):
    """what the client answers with RET_ERROR"""


def answers(call):
    @functools.wraps(call)
    def run(self, *a, **k):
        try:
            return RET_OK, call(self, *a, **k)
        except No as e:
            return RET_ERROR, str(e)
        except ex.Refused as e:
            return RET_ERROR, str(e.args[-1])
    return run


class Core:
    account, ask = None, staticmethod(lambda question=None: 0.0)

    @property
    def far(self) -> bool:
        """[HONG-KONG-DAY]"""
        return self.account.make is SessionMarket

    def m(self, code) -> ex.Market:
        s = str(code or "")
        if not re.fullmatch(r"[A-Za-z]{2}\.[\w.^-]+", s) or re.search(r"\d{6}[CP]\d+$", s):
            raise No(f"Unknown stock. {s}")
        m = self.account.market(s)
        if m.i < 0:
            raise No(f"No right to get quotes of {s}")
        if m.share and not self.far:
            m.anchor = 1800         # hours are counted from the opening on
        return m

    def count(self, m, seconds) -> None:
        self.account.asked[(m.name, seconds)] = self.account.asked.get((m.name, seconds), 0) + 1

    def wall(self, t) -> np.ndarray:
        """moments -> seconds of the market's own clock"""
        t = np.asarray(t, float).astype(np.int64)
        return t + 28800 if self.far else ex.new_york(t)

    def text(self, t=None, form="%Y-%m-%d %H:%M:%S") -> str:
        return dt.datetime.fromtimestamp(int(self.wall([self.account.now if t is None else t])[0]), dt.timezone.utc).strftime(form)

    def moment(self, value, end=False) -> float | None:
        """2020-04-01 or 2020-04-01 09:30:00 of the market's clock -> epoch seconds"""
        if value in (None, ""):
            return None
        if isinstance(value, str):
            value = re.sub(r"^(\d{4})(\d\d)(\d\d)$", r"\1-\2-\3", value.strip())
        alone = isinstance(value, str) and len(value) <= 10 or type(value) is dt.date
        t = pd.Timestamp(value)
        if t.tzinfo is None:
            t = t.tz_localize(HOME if self.far else "America/New_York", ambiguous=False, nonexistent="shift_forward")
        return t.timestamp() + (86399 if end and alone else 0)

    def session(self, moment=None) -> tuple:
        """(open, close) of the session under way or the next one"""
        now = self.account.now if moment is None else moment
        if not self.far:
            return ex.sessions(now)[0][1:]
        day = int(now // 86400)
        while ex.session(dt.date(1970, 1, 1) + dt.timedelta(day)) is None or day * 86400 + CLOSE <= now:
            day += 1
        return day * 86400 + OPEN, day * 86400 + CLOSE

    def state(self) -> str:
        now = self.account.now
        first, last = self.session()
        wall = int(self.wall([now])[0]) % 86400
        if first <= now < last:
            return "AFTERNOON" if not self.far or now % 86400 >= AGAIN else "MORNING" if now % 86400 < SHUT else "REST"
        if int(self.wall([first])[0]) // 86400 != int(self.wall([now])[0]) // 86400:
            return "AFTER_HOURS_BEGIN" if not self.far and 57600 <= wall < 72000 and ex.session(dt.datetime.fromtimestamp(now, ex.NEW_YORK).date()) else "CLOSED"
        return "WAITING_OPEN" if self.far and wall >= 32400 else "PRE_MARKET_BEGIN" if not self.far and wall >= 14400 else "CLOSED"

    def label(self, stamps, seconds) -> list:
        """[END-OF-BAR]"""
        t = np.asarray(stamps, float).astype(np.int64)
        if seconds < 86400:
            if self.far:
                s = t % 86400
                t = np.minimum(t + seconds, t - s + np.where(s < SHUT, SHUT, CLOSE)) + 28800
            else:
                w = ex.new_york(t)
                t = np.minimum(w + seconds, w - w % 86400 + 57600)
        return [str(x).replace("T", " ") for x in np.datetime_as_string(t.astype("datetime64[s]"))]

    def name(self, code) -> str:
        return str(code).split(".")[-1]

    def bars(self, code, kind, count=None, since=None, until=None) -> pd.DataFrame:
        seconds = KLINES.get(str(kind), None)
        if seconds is None:
            raise No(f"the type of ktype param is wrong: {kind}")
        m = self.m(code)
        self.count(m, seconds)
        self.ask((code, seconds, str(since), count))
        if seconds >= 86400:        # a day is known by its date
            since, until = (None if x is None else int(self.wall([x])[0]) // 86400 * 86400 for x in (since, until))
        rows = m.candles(min(seconds, 2592000), None if count is None else count + 1, since, until)
        before = np.r_[rows[:1, 1], rows[:-1, 4]]
        if count is not None:
            rows, before = rows[-count:], before[-count:]
        volume = np.round(rows[:, 5]).astype(np.int64)
        return pd.DataFrame({"code": code, "name": self.name(code), "time_key": self.label(rows[:, 0], seconds), "open": rows[:, 1], "close": rows[:, 4], "high": rows[:, 2], "low": rows[:, 3], "volume": volume, "turnover": volume * rows[:, 4],
                             "pe_ratio": 0.0, "turnover_rate": 0.0, "change_rate": (rows[:, 4] / before - 1) * 100 if len(rows) else [], "last_close": before})

    def day(self, code) -> dict:
        m = self.m(code)
        self.count(m, 60)
        self.ask(("quote", code))
        rows = m.candles(86400, 2)
        r, p, step = rows[-1], m.price, m.tick
        last = float(rows[-2][4]) if len(rows) > 1 else float(r[1])
        return {"last": p, "open": float(r[1]), "high": float(r[2]), "low": float(r[3]), "volume": int(r[5]), "before": last, "bid": round(p - step / 2, 6), "ask": round(p + step / 2, 6), "tick": step}


def many(codes) -> list:
    return [codes] if isinstance(codes, str) else list(codes or [])


class Push:
    """what a handler's on_recv_rsp gets: its parent class opens it"""

    def __init__(self, data):
        self.data = data


class Context(Core):
    def __init__(self, *a, **k):
        self.handlers, self.on, self.subs, self.status = [], False, [], "READY"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def set_handler(self, handler):
        self.handlers.append(handler)
        self._listen()
        return RET_OK

    def _listen(self) -> None:
        if self.handlers and not self.on and self._due():
            self.on = True
            threading.Thread(target=self._loop, daemon=True).start()

    def _due(self) -> bool:
        return True

    def _loop(self) -> None:
        while self.on:
            time.sleep(max(60.0 - self.account.now % 60.0, 0.01))
            if self.on:
                self._say()

    def _tell(self, kind, data) -> None:
        for h in list(self.handlers):
            if isinstance(h, kind):
                try:
                    h.on_recv_rsp(Push(data))
                except Exception:       # noqa: BLE001 - the client writes it down and goes on
                    threading.excepthook(threading.ExceptHookArgs((*sys.exc_info(), threading.current_thread())))

    def start(self):
        self._listen()

    def stop(self):
        pass

    def close(self):
        self.on = False

    def is_encrypt(self):
        return False

    def get_login_user_id(self):
        return "1000000001"

    def __getattr__(self, name):
        if name.startswith("_") or name in ("account", "ask"):
            raise AttributeError(name)

        def call(*a, **k):
            self.ask()
            return RET_ERROR, f"{name} is not to be had here"
        return call


# ---------------------------------------------------------------- prices
class OpenQuoteContext(Context):
    def __init__(self, *a, **k):
        super().__init__()
        self.last = {}

    def _due(self) -> bool:
        return bool(self.subs)

    @answers
    def subscribe(self, code_list, subtype_list=None, is_first_push=True, subscribe_push=True, *a, **k):
        for c in many(code_list):
            self.m(c)
            for s in many(subtype_list):
                if (c, s) not in self.subs:
                    self.subs.append((c, s))
                    self.last[(c, s)] = self.account.now
        self.ask()
        self._listen()

    @answers
    def unsubscribe(self, code_list, subtype_list=None, unsubscribe_all=False, *a, **k):
        self.subs = [] if unsubscribe_all else [s for s in self.subs if s[0] not in many(code_list) or s[1] not in many(subtype_list)]

    @answers
    def unsubscribe_all(self):
        self.subs = []

    @answers
    def query_subscription(self, is_all_conn=True):
        out: dict = {}
        for c, s in self.subs:
            out.setdefault(s, []).append(c)
        return {"total_used": len(self.subs), "remain": 1000 - len(self.subs), "own_used": len(self.subs), "sub_list": out}

    @answers
    def get_market_snapshot(self, code_list):
        rows = []
        for c in many(code_list):
            d = self.day(c)
            rows.append({"code": c, "name": self.name(c), "update_time": self.text(), "last_price": d["last"], "open_price": d["open"], "high_price": d["high"], "low_price": d["low"], "prev_close_price": d["before"], "volume": d["volume"],
                         "turnover": d["volume"] * d["last"], "turnover_rate": 0.5, "suspension": False, "listing_date": "2000-01-03", "equity_valid": True, "issued_shares": 10 ** 9, "total_market_val": d["last"] * 1e9, "circular_market_val": d["last"] * 1e9,
                         "outstanding_shares": 10 ** 9, "pe_ratio": 20.0, "pe_ttm_ratio": 20.0, "pb_ratio": 3.0, "ey_ratio": 0.0, "earning_per_share": d["last"] / 20, "dividend_ratio_ttm": 0.0, "stock_owner": "", "wrt_valid": False, "option_valid": False,
                         "index_valid": False, "plate_valid": False, "future_valid": False, "trust_valid": False, "lot_size": self.lot(c), "price_spread": d["tick"], "ask_price": d["ask"], "bid_price": d["bid"], "ask_vol": 1000, "bid_vol": 1000,
                         "amplitude": (d["high"] - d["low"]) / d["before"] * 100, "avg_price": (d["high"] + d["low"]) / 2, "bid_ask_ratio": 0.0, "volume_ratio": 1.0, "highest52weeks_price": d["high"], "lowest52weeks_price": d["low"], "sec_status": "NORMAL",
                         "pre_price": d["last"], "after_price": d["last"], "enable_margin": True, "enable_short_sell": True, "type": "STOCK"})
        return pd.DataFrame(rows)

    def lot(self, code) -> int:
        """[LOTS]"""
        return 1 if str(code)[:2].upper() == "US" else 100

    @answers
    def get_stock_quote(self, code_list):
        rows = []
        for c in many(code_list):
            d, now = self.day(c), self.text()
            rows.append({"code": c, "name": self.name(c), "data_date": now[:10], "data_time": now[11:], "last_price": d["last"], "open_price": d["open"], "high_price": d["high"], "low_price": d["low"], "prev_close_price": d["before"], "volume": d["volume"],
                         "turnover": d["volume"] * d["last"], "turnover_rate": 0.5, "amplitude": (d["high"] - d["low"]) / d["before"] * 100, "suspension": False, "listing_date": "2000-01-03", "price_spread": d["tick"], "dark_status": "N/A", "sec_status": "NORMAL"})
        return pd.DataFrame(rows)

    @answers
    def get_cur_kline(self, code, num, ktype="K_DAY", autype="qfq", *a, **k):
        return self.bars(code, ktype, min(int(num), 1000)).drop(columns="change_rate")

    def _history(self, code, start, end, ktype) -> pd.DataFrame:
        until = self.moment(end, True) if end else self.account.now
        since = self.moment(start) if start else until - 365 * 86400
        return self.bars(code, ktype, None, since, until)

    def request_history_kline(self, code, start=None, end=None, ktype="K_DAY", autype="qfq", fields=None, max_count=1000, page_req_key=None, extended_time=False, *a, **k):
        try:
            rows = self._history(code, start, end, ktype)
        except No as e:
            return RET_ERROR, str(e), None
        first = int(page_req_key or b"0")
        last = len(rows) if max_count is None else first + int(max_count)
        return RET_OK, self._fields(rows.iloc[first:last].reset_index(drop=True), fields), str(last).encode() if last < len(rows) else None

    @staticmethod
    def _fields(rows, fields):
        have = [f for f in many(fields) if isinstance(f, str) and f in rows.columns]
        return rows[["code", "name", "time_key"] + [f for f in have if f != "time_key"]] if have else rows

    @answers
    def get_history_kline(self, code, start=None, end=None, ktype="K_DAY", autype="qfq", fields=None, *a, **k):
        return self._fields(self._history(code, start, end, ktype), fields)

    @answers
    def get_multiple_history_kline(self, codelist, start=None, end=None, ktype="K_DAY", autype="qfq"):
        return [self._history(c, start, end, ktype) for c in many(codelist)]

    @answers
    def get_order_book(self, code, num=10):
        d, n, old = self.day(code), min(int(num or 10), 10), "futuquant" in self.account.text        # that version"s rows end with the number of orders
        side = lambda way: [(round(d["bid" if way < 0 else "ask"] + way * i * d["tick"], 6), 1000 * (i + 1), i + 1, {})[:3 if old else 4] for i in range(n)]      # noqa: E731
        return {"code": code, "name": self.name(code), "svr_recv_time_bid": self.text(), "svr_recv_time_ask": self.text(), "Bid": side(-1), "Ask": side(1)}

    @answers
    def get_rt_ticker(self, code, num=500):
        rows = self.bars(code, "K_1M", min(int(num), 1000))
        up = rows["close"] >= rows["open"]
        return pd.DataFrame({"code": code, "name": self.name(code), "sequence": np.arange(len(rows)) + int(self.account.now) * 1000, "time": rows["time_key"], "price": rows["close"], "volume": rows["volume"], "turnover": rows["turnover"],
                             "ticker_direction": np.where(up, "BUY", "SELL"), "type": "AUTO_MATCH"})

    @answers
    def get_rt_data(self, code):
        rows = self.bars(code, "K_1M", 400)
        rows = rows[rows["time_key"].str[:10] == self.text(form="%Y-%m-%d")].reset_index(drop=True)
        paid, volume = (rows["close"] * rows["volume"]).cumsum(), rows["volume"].cumsum().clip(lower=1)
        return pd.DataFrame({"code": code, "name": self.name(code), "time": rows["time_key"], "is_blank": False, "opened_mins": [int(t[11:13]) * 60 + int(t[14:16]) for t in rows["time_key"]], "cur_price": rows["close"], "last_close": self.day(code)["before"],
                             "avg_price": paid / volume, "volume": rows["volume"], "turnover": rows["turnover"]})

    @answers
    def get_market_state(self, code_list):
        self.ask("state")
        return pd.DataFrame([{"code": c, "stock_name": self.name(c), "market_state": self.state()} for c in many(code_list)])

    @answers
    def get_global_state(self):
        self.ask("state")
        s = self.state()
        return {"market_sz": s, "market_sh": s, "market_hk": s, "market_us": s, "market_hkfuture": s, "market_usfuture": s, "server_ver": "900", "trd_logined": "1", "qot_logined": "1", "timestamp": str(int(self.account.now)), "local_timestamp": self.account.now,
                "program_status_type": "READY", "program_status_desc": ""}

    def _days(self, start, end) -> list:
        self.ask("days")
        last = self.moment(end, True) if end else (self.moment(start) if start else self.account.now) + (365 * 86400 if start else 0)
        first = self.moment(start) if start else last - 365 * 86400
        a, b = (dt.date.fromisoformat(self.text(t, "%Y-%m-%d")) for t in (first, last))
        return [str(a + dt.timedelta(k)) for k in range(min((b - a).days + 1, 4000)) if ex.session(a + dt.timedelta(k))]

    @answers
    def request_trading_days(self, market=None, start=None, end=None, code=None):
        return [{"time": d, "trade_date_type": "WHOLE"} for d in self._days(start, end)]

    @answers
    def get_trading_days(self, market=None, start=None, end=None):
        return self._days(start, end)

    def _known(self) -> list:
        """the codes the program names"""
        return list(dict.fromkeys(re.findall(r"\b(?:US|HK|SH|SZ)\.[A-Z0-9]{1,8}\b", self.account.text or "")))[:60] or (["HK.00700", "HK.00005"] if self.far else ["US.AAPL", "US.MSFT"])

    def _basics(self, codes) -> pd.DataFrame:
        self.ask("list")
        return pd.DataFrame([{"code": c, "name": self.name(c), "stock_name": self.name(c), "lot_size": self.lot(c), "stock_type": "STOCK", "stock_child_type": "N/A", "stock_owner": "", "option_type": "N/A", "strike_time": "", "strike_price": 0.0, "suspension": False,
                              "listing_date": "2000-01-03", "stock_id": k + 1, "delisting": False, "index_option_type": "N/A", "main_contract": False, "last_trade_time": ""} for k, c in enumerate(codes)])

    @answers
    def get_stock_basicinfo(self, market=None, stock_type="STOCK", code_list=None):
        return self._basics(many(code_list) or [c for c in self._known() if not market or c[:2] == str(market)[:2]])

    @answers
    def get_plate_stock(self, plate_code=None, *a, **k):
        return self._basics([c for c in self._known() if not re.search(r"\.BK|\.LIST", c)])

    @answers
    def get_user_security(self, group_name=None):
        return self._basics(self._known())

    def get_broker_queue(self, code):
        return RET_ERROR, "no broker is to be seen here", "no broker is to be seen here"

    @answers
    def get_plate_list(self, market=None, plate_class=None):
        self.ask("list")
        return pd.DataFrame([{"code": f"{str(market or 'HK')[:2]}.LIST1910", "plate_name": "Main", "plate_id": "LIST1910"}])

    @answers
    def get_stock_filter(self, market=None, filter_list=None, plate_code=None, begin=0, num=200):
        """the largest shares here whose price the filters let through; what else they ask is taken as given"""
        self.ask("filter")
        here, out = str(market or "")[:2].upper(), []
        for c in FAR if self.far and here != "US" else ["US." + m for m in self.account.others]:
            m = self.account.look(c)
            if m is None or m.i < 0:
                continue
            row = Filled(stock_code=c, stock_name=self.name(c))
            for f in filter_list or ():
                field = str(getattr(f, "stock_field", "")).upper()
                value = m.price if field == "CUR_PRICE" else next((float(x) for x in (getattr(f, "filter_min", None), getattr(f, "filter_max", None)) if x is not None), 0.0)
                low, high = getattr(f, "filter_min", None), getattr(f, "filter_max", None)
                if low is not None and value < low or high is not None and value > high:
                    break
                setattr(row, field.lower(), value)
            else:
                out.append(row)
        return True, len(out), out[int(begin):int(begin) + int(num)]

    @answers
    def get_history_kl_quota(self, get_detail=False):
        return 0, 1000, []

    @answers
    def get_rehab(self, code):
        return pd.DataFrame(columns=["ex_div_date", "forward_adj_factorA", "forward_adj_factorB", "backward_adj_factorA", "backward_adj_factorB"])

    def _say(self) -> None:
        for c, s in list(self.subs):
            if not self.on:
                return
            m = self.account.market(c)
            before, self.last[(c, s)] = self.last.get((c, s), self.account.now), self.account.now
            if m.t[m.i] <= before - 60:         # nothing new since the last minute that was told
                continue
            if s in KLINES:
                rows = self.bars(c, s, 2).assign(k_type=s)
                changed = len(rows) == 2 and m.candles(min(KLINES[s], 2592000), 1)[0, 0] > before - 1
                for k in range(0 if changed else len(rows) - 1, len(rows)):
                    self._tell(CurKlineHandlerBase, rows.iloc[k:k + 1].reset_index(drop=True))
            elif s == "QUOTE":
                self._tell(StockQuoteHandlerBase, self.get_stock_quote([c])[1])
            elif s == "TICKER":
                self._tell(TickerHandlerBase, self.get_rt_ticker(c, 1)[1])
            elif s == "ORDER_BOOK":
                self._tell(OrderBookHandlerBase, self.get_order_book(c)[1])
            elif s == "RT_DATA":
                self._tell(RTDataHandlerBase, self.get_rt_data(c)[1].tail(1).reset_index(drop=True))


# ---------------------------------------------------------------- orders
STATES = {"new": "SUBMITTED", "held": "WAITING_SUBMIT", "filled": "FILLED_ALL", "canceled": "CANCELLED_ALL", "expired": "CANCELLED_ALL", "rejected": "SUBMIT_FAILED"}
ORDERS = ("code stock_name trd_side order_type order_status order_id qty price create_time updated_time dealt_qty dealt_avg_price last_err_msg remark time_in_force fill_outside_rth aux_price trail_type trail_value trail_spread currency trd_market").split()
DEALS = "code stock_name deal_id order_id trd_side qty price create_time counter_broker_id counter_broker_name status".split()
HELD = ("position_side code stock_name qty can_sell_qty currency nominal_price cost_price cost_price_valid average_cost market_val pl_ratio pl_ratio_valid pl_val pl_val_valid unrealized_pl realized_pl today_pl_val today_trd_val today_buy_qty today_buy_val "
        "today_sell_qty today_sell_val").split()


class OpenSecTradeContext(Context):
    def __init__(self, *a, **k):
        super().__init__()
        self.told, self.deals = {}, len(self.account.fills)

    @property
    def money(self) -> str:
        return "HKD" if self.far else "USD"

    @answers
    def get_acc_list(self, *a, **k):
        self.ask()
        rows = [{"acc_id": n, "trd_env": e, "acc_type": "MARGIN", "uni_card_num": "", "card_num": "", "security_firm": "FUTUSECURITIES", "sim_acc_type": "STOCK" if e == "SIMULATE" else "N/A", "trdmarket_auth": ["HK", "US"], "acc_status": "ACTIVE"}
                for n, e in ((281756455982434220, "REAL"), (1000001, "SIMULATE"))]
        return pd.DataFrame(rows)

    @answers
    def unlock_trade(self, password=None, password_md5=None, is_unlock=True):
        return None

    @answers
    def accinfo_query(self, *a, **k):
        self.ask("balance")
        a_, c = self.account, self.money
        free, held = max(a_.free(), 0.0), [p for p in a_.positions.values() if p.quantity]
        up, down = (sum(p.quantity * p.market.price for p in held if p.quantity * w > 0) for w in (1, -1))
        equity = a_.equity()
        cash = equity - up - down
        row = {"power": free * a_.leverage, "max_power_short": free * a_.leverage, "net_cash_power": max(cash, 0.0), "total_assets": equity, "securities_assets": equity, "fund_assets": 0.0, "bond_assets": 0.0, "cash": cash, "market_val": up + down, "long_mv": up,
               "short_mv": down, "pending_asset": 0.0, "interest_charged_amount": 0.0, "frozen_cash": a_.reserved(), "avl_withdrawal_cash": max(min(cash, free), 0.0), "max_withdrawal": max(min(cash, free), 0.0), "currency": c, "available_funds": free,
               "unrealized_pl": sum(a_.profit(p) for p in held), "realized_pl": a_.cash - a_.first, "risk_level": "LEVEL3", "risk_status": "LEVEL1", "initial_margin": a_.bound(), "margin_call_margin": a_.bound(), "maintenance_margin": a_.bound() / 2}
        for k_, on in (("hk", c == "HKD"), ("us", c == "USD"), ("cn", False), ("jp", False), ("sg", False)):
            row |= {f"{k_}_cash": cash if on else 0.0, f"{k_}_avl_withdrawal_cash": max(min(cash, free), 0.0) if on else 0.0, f"{k_}d_net_cash_power": max(cash, 0.0) if on else 0.0, f"{k_}d_assets": equity if on else 0.0}
        return pd.DataFrame([row])

    def asked_as(self, m) -> str:
        """the code a program knows a market by"""
        return next((o.name for o in reversed(self.account.orders.values()) if o.market is m), "US." + m.name)

    @answers
    def position_list_query(self, code="", pl_ratio_min=None, pl_ratio_max=None, *a, **k):
        self.ask("positions")
        rows, today = [], self.moment(self.text(form="%Y-%m-%d"))
        for p in self.account.positions.values():
            if not p.quantity or code and self.account.market(code) is not p.market:
                continue
            c, px, gain = self.asked_as(p.market), p.market.price, self.account.profit(p)
            done = [(q, x) for o, t, q, x, _ in self.account.fills if o.market is p.market and t >= today]
            bought, sold = ([sum(abs(q) for q, x in done if q * w > 0), sum(abs(q) * x for q, x in done if q * w > 0)] for w in (1, -1))
            free = abs(p.quantity) - sum(o.quantity for o in self.account.waiting.values() if o.market is p.market and o.side * p.quantity < 0 and o.status == "new")
            rows.append({"position_side": "LONG" if p.quantity > 0 else "SHORT", "code": c, "stock_name": self.name(c), "qty": p.quantity, "can_sell_qty": max(free, 0.0), "currency": self.money, "nominal_price": px, "cost_price": p.average, "cost_price_valid": True,
                         "average_cost": p.average, "market_val": p.quantity * px, "pl_ratio": (px / p.average - 1) * (100 if p.quantity > 0 else -100), "pl_ratio_valid": True, "pl_val": gain, "pl_val_valid": True, "unrealized_pl": gain, "realized_pl": 0.0,
                         "today_pl_val": gain, "today_trd_val": bought[1] + sold[1], "today_buy_qty": bought[0], "today_buy_val": bought[1], "today_sell_qty": sold[0], "today_sell_val": sold[1]})
        rows = [r for r in rows if (pl_ratio_min is None or r["pl_ratio"] >= pl_ratio_min) and (pl_ratio_max is None or r["pl_ratio"] <= pl_ratio_max)]
        return pd.DataFrame(rows, columns=HELD)

    def row(self, o, fresh=False) -> dict:
        n = o.note
        return {"code": o.name, "stock_name": self.name(o.name), "trd_side": "BUY" if o.side > 0 else "SELL", "order_type": n.get("type", "NORMAL"), "order_status": "SUBMITTING" if fresh else STATES[o.status], "order_id": o.id, "qty": o.quantity,
                "price": o.price or n.get("price") or 0.0, "create_time": self.text(o.created), "updated_time": self.text(o.updated), "dealt_qty": 0.0 if fresh else o.filled, "dealt_avg_price": 0.0 if fresh else o.average, "last_err_msg": "", "remark": o.tag,
                "time_in_force": n.get("tif", "DAY"), "fill_outside_rth": False, "aux_price": o.stop, "trail_type": n.get("trail_type", "N/A"), "trail_value": o.trail or o.trail_percent, "trail_spread": None, "currency": self.money, "trd_market": o.name[:2]}

    @answers
    def place_order(self, price=None, qty=None, code=None, trd_side=None, order_type="NORMAL", adjust_limit=0, trd_env="REAL", acc_id=0, acc_index=0, remark=None, time_in_force="DAY", fill_outside_rth=False, aux_price=None, trail_type=None, trail_value=None, trail_spread=None,
                    *a, **k):
        way = {"BUY": 1, "BUY_BACK": 1, "SELL": -1, "SELL_SHORT": -1}.get(str(trd_side))
        if way is None:
            raise No(f"the type of trd_side param is wrong: {trd_side}")
        m, kind = self.m(code), str(order_type)
        shape = {"MARKET": "market", "AUCTION": "market", "STOP": "stop", "STOP_LIMIT": "stop_limit", "MARKET_IF_TOUCHED": "target", "LIMIT_IF_TOUCHED": "target_limit", "TRAILING_STOP": "trail", "TRAILING_STOP_LIMIT": "trail"}.get(kind, "limit")
        more = {"price": float(price) if shape.endswith("limit") else None, "stop": float(aux_price or 0) if shape.startswith(("stop", "target")) else None}
        if shape == "trail":
            more = {"trail_percent" if str(trail_type) == "RATIO" else "trail": float(trail_value or 0)}
        if str(time_in_force) != "GTC":       # [DAY-ORDERS]
            more["expires"] = self.session()[1]
        o = self.account.order(str(code), way, float(qty or 0), shape, tag=str(remark or ""), tif="ioc" if kind.startswith("SPECIAL_LIMIT") else "gtc",
                               note={"type": kind, "tif": str(time_in_force), "price": float(price or 0), "trail_type": str(trail_type or "N/A")}, **more)
        self.count(m, 60)
        self.ask()
        self._listen()
        return pd.DataFrame([self.row(o, True)], columns=ORDERS)

    @answers
    def modify_order(self, modify_order_op=None, order_id=None, qty=None, price=None, adjust_limit=0, trd_env="REAL", acc_id=0, acc_index=0, aux_price=None, trail_type=None, trail_value=None, trail_spread=None, *a, **k):
        self.ask()
        o = self.account.orders.get(str(order_id))
        if o is None:
            raise No("order not found")
        if not o.open:
            raise No("the order can no longer be changed")
        if str(modify_order_op) == "NORMAL":
            if qty:
                o.quantity = float(qty)
            if price and o.price is not None:
                o.price = float(price)
            if aux_price and o.stop is not None:
                o.stop = float(aux_price)
        elif str(modify_order_op) in ("CANCEL", "DELETE", "DISABLE"):
            self.account.cancel(o.id)
        return pd.DataFrame([{"trd_env": trd_env, "order_id": o.id}])

    @answers
    def cancel_all_order(self, *a, **k):
        self.ask()
        for o in list(self.account.waiting.values()):
            self.account.cancel(o.id)
        return "success"

    def _orders(self, states, code, start, end, order_id="") -> pd.DataFrame:
        since, until, want = self.moment(start), self.moment(end, True), {str(s) for s in many(states)}
        rows = [self.row(o) for o in reversed(self.account.orders.values()) if (not order_id or o.id == str(order_id)) and (not code or o.name == code) and (since is None or o.created >= since) and (until is None or o.created <= until)]
        return pd.DataFrame([r for r in rows if not want or r["order_status"] in want], columns=ORDERS)

    @answers
    def order_list_query(self, order_id="", status_filter_list=(), code="", start="", end="", *a, **k):
        self.ask("orders")
        rows = self._orders(status_filter_list, code, start, end, order_id)
        if start or order_id:
            return rows
        today = self.text(form="%Y-%m-%d")
        return rows[(rows["create_time"].str[:10] == today) | rows["order_status"].isin(["SUBMITTED", "WAITING_SUBMIT"])].reset_index(drop=True) if len(rows) else rows

    @answers
    def history_order_list_query(self, status_filter_list=(), code="", start="", end="", *a, **k):
        self.ask("orders")
        return self._orders(status_filter_list, code, start or self.text(self.account.now - 90 * 86400, "%Y-%m-%d"), end)

    def _deals(self, code, since) -> pd.DataFrame:
        self.ask("deals")
        rows = [{"code": o.name, "stock_name": self.name(o.name), "deal_id": f"{o.id}1", "order_id": o.id, "trd_side": "BUY" if q > 0 else "SELL", "qty": abs(q), "price": px, "create_time": self.text(t), "counter_broker_id": 0, "counter_broker_name": "", "status": "OK"}
                for o, t, q, px, _ in reversed(self.account.fills) if t >= since and (not code or o.name == code)]
        return pd.DataFrame(rows, columns=DEALS)

    @answers
    def deal_list_query(self, code="", *a, **k):
        return self._deals(code, self.moment(self.text(form="%Y-%m-%d")))

    @answers
    def history_deal_list_query(self, code="", deal_market=None, start="", end="", *a, **k):
        return self._deals(code, self.moment(start) or self.account.now - 90 * 86400)

    @answers
    def acctradinginfo_query(self, order_type=None, code=None, price=None, *a, **k):
        m, a_ = self.m(code), self.account
        self.ask("power")
        px, have, free = float(price or 0) or m.price, a_.held(m), max(a_.free(), 0.0)
        return pd.DataFrame([{"max_cash_buy": math.floor(free / px), "max_cash_and_margin_buy": math.floor(free * a_.leverage / px), "max_position_sell": max(have, 0.0), "max_sell_short": math.floor(free * a_.leverage / px), "max_buy_back": max(-have, 0.0),
                              "long_required_im": px / a_.leverage, "short_required_im": px / a_.leverage}])

    @answers
    def order_fee_query(self, order_id_list=None, *a, **k):
        return pd.DataFrame([{"order_id": str(i), "fee_amount": 0.0, "fee_details": []} for i in many(order_id_list)])

    def _say(self) -> None:
        for o in list(self.account.orders.values()):
            if self.told.get(o.id) != o.status:
                self.told[o.id] = o.status
                self._tell(TradeOrderHandlerBase, pd.DataFrame([self.row(o)], columns=ORDERS))
        news, self.deals = self.account.fills[self.deals:], len(self.account.fills)
        for o, t, q, px, _ in news:
            self._tell(TradeDealHandlerBase, self._deals(o.name, t).head(1))


class Handler:
    """a program's class says super().on_recv_rsp(what) and gets (RET_OK, data)"""

    def __init__(self, *a, **k):
        pass

    def on_recv_rsp(self, rsp_pb):
        return RET_OK, getattr(rsp_pb, "data", rsp_pb)


CurKlineHandlerBase, StockQuoteHandlerBase, TickerHandlerBase, OrderBookHandlerBase, RTDataHandlerBase, BrokerHandlerBase, SysNotifyHandlerBase, TradeOrderHandlerBase, TradeDealHandlerBase, PriceReminderHandlerBase, KeepAliveHandlerBase = (
    type(n, (Handler,), {}) for n in "CurKlineHandlerBase StockQuoteHandlerBase TickerHandlerBase OrderBookHandlerBase RTDataHandlerBase BrokerHandlerBase SysNotifyHandlerBase TradeOrderHandlerBase TradeDealHandlerBase PriceReminderHandlerBase KeepAliveHandlerBase".split())


def modules(account: ex.Account, ask) -> dict:
    Core.account, Core.ask = account, staticmethod(ask)
    names = {n: x for n, x in globals().items() if n.endswith("HandlerBase")} | WORDS | {n: type(n, (Filled,), {}) for n in "SimpleFilter FinancialFilter CustomIndicatorFilter PatternFilter OptionDataFilter ComboLeg".split()}
    names |= {n: OpenSecTradeContext for n in "OpenSecTradeContext OpenHKTradeContext OpenUSTradeContext OpenCNTradeContext OpenHKCCTradeContext OpenFutureTradeContext OpenTradeContextBase OpenCryptoTradeContext".split()}
    names |= {"RET_OK": RET_OK, "RET_ERROR": RET_ERROR, "OpenQuoteContext": OpenQuoteContext, "SysConfig": SysConfig, "set_futu_debug_model": lambda *a, **k: None, "logger": logging.getLogger("futu"), "is_acc_type_valid": lambda *a: True}
    star = {"time": time, "timedelta": dt.timedelta, "pd": pd, "np": np, "os": os, "sys": sys, "logging": logging, "List": typing.List, "Dict": typing.Dict, "Optional": typing.Optional, "Tuple": typing.Tuple}       # what a star brings along in the client's own modules

    def moment(name):
        """the clock puts its own class there after these modules are made"""
        if name != "datetime":
            raise AttributeError(name)
        own = sys._getframe(1).f_globals.get("datetime")
        return own if isinstance(own, types.ModuleType) else dt.datetime        # import datetime above the star stays what it is
    out: dict = {}
    for top in ("futu", "moomoo", "futuquant"):
        for path in ("", ".open_context", ".common", ".common.constant", ".common.utils", ".common.ft_logger", ".common.handler_context", ".quote", ".quote.open_quote_context", ".quote.quote_response_handler", ".quote.quote_get_warrant", ".trade", ".trade.open_trade_context",
                     ".trade.trade_response_handler"):
            m = out[top + path] = types.ModuleType(top + path)
            m.__path__ = []
            m.__dict__.update(names | star, __version__="9.0.5008", __all__=[*names, *star, "datetime"], __getattr__=moment)
            above, _, last = (top + path).rpartition(".")
            if above in out:
                setattr(out[above], last, m)
    return out

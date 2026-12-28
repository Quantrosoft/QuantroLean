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
"""xt_names.py: xtquant, the client of the broker terminals QMT and MiniQMT, on the account of exchange.py: xtdata (candles, ticks, lists), XtQuantTrader
with its callback, StockAccount and the numbers of xtconstant.

[SHANGHAI-DAY] No price of China is here. A program trades US shares whose session is laid over 9:30 to 11:30 and 13:00 to 15:00 of Shanghai's day, its first
four hours; the clock is Shanghai's.
[STAND-INS] A code has one US share or fund behind it, as in china.py; what stands for what is in the result.
[T+1] What was bought today can be sold tomorrow, funds on foreign markets, gold and bonds at once. Shares are bought by the hundred, and nothing is sold short.
[DAY-ORDERS] An order ends with its session."""
from __future__ import annotations

import datetime as dt
import re
import sys
import threading
import time
import types

import numpy as np
import pandas as pd

from . import china, futu_names
from . import exchange as ex
from .india_names import POOL

OPEN, SHUT, AGAIN, CLOSE = 5400, 12600, 18000, 25200      # 9:30, 11:30, 13:00 and 15:00 of Shanghai in seconds of the UTC day
HOME = "Asia/Shanghai"
PERIODS = {"tick": 60, "1m": 60, "3m": 180, "5m": 300, "10m": 600, "15m": 900, "30m": 1800, "60m": 3600, "1h": 3600, "1d": 86400, "1w": 604800, "1mon": 2592000, "1q": 7776000, "1y": 31536000}
WORDS = dict(FUTURE_ACCOUNT=1, SECURITY_ACCOUNT=2, CREDIT_ACCOUNT=3, FUTURE_OPTION_ACCOUNT=5, STOCK_OPTION_ACCOUNT=6, HUGANGTONG_ACCOUNT=7, SHENGANGTONG_ACCOUNT=11, STOCK_BUY=23, STOCK_SELL=24, CREDIT_BUY=23, CREDIT_SELL=24, CREDIT_FIN_BUY=27,
             CREDIT_SLO_SELL=28, CREDIT_BUY_SECU_REPAY=29, CREDIT_DIRECT_SECU_REPAY=30, CREDIT_SELL_SECU_REPAY=31, CREDIT_DIRECT_CASH_REPAY=32, ETF_PURCHASE=134, ETF_REDEMPTION=135, LATEST_PRICE=5, FIX_PRICE=11, MARKET_SH_CONVERT_5_CANCEL=42,
             MARKET_SH_CONVERT_5_LIMIT=43, MARKET_PEER_PRICE_FIRST=44, MARKET_MINE_PRICE_FIRST=45, MARKET_SZ_INSTBUSI_RESTCANCEL=46, MARKET_SZ_CONVERT_5_CANCEL=47, MARKET_SZ_FULL_OR_CANCEL=48, ORDER_UNREPORTED=48, ORDER_WAIT_REPORTING=49,
             ORDER_REPORTED=50, ORDER_REPORTED_CANCEL=51, ORDER_PARTSUCC_CANCEL=52, ORDER_PART_CANCEL=53, ORDER_CANCELED=54, ORDER_PART_SUCC=55, ORDER_SUCCEEDED=56, ORDER_JUNK=57, ORDER_UNKNOWN=255, ACCOUNT_STATUS_OK=0, DIRECTION_FLAG_LONG=48,
             DIRECTION_FLAG_SHORT=49, OFFSET_FLAG_OPEN=48, OFFSET_FLAG_CLOSE=49, SH_MARKET=0, SZ_MARKET=1)
BUYS, SELLS = {23, 27, 29}, {24, 28, 31}
STATES = {"new": 50, "held": 50, "filled": 56, "canceled": 54, "expired": 54, "rejected": 57}


class SessionMarket(futu_names.SessionMarket):
    """[SHANGHAI-DAY]; an hour's candles end at 10:30, 11:30, 14:00 and 15:00"""
    hours = (OPEN, SHUT, AGAIN, CLOSE)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.anchor, self.paused = OPEN, np.where(self.t % 86400 >= AGAIN, AGAIN - SHUT, 0)


def digits_of(name) -> tuple:
    """(six digits, SH or SZ) of 600000.SH, sh600000 or 600000; None of anything else"""
    s = str(name or "").strip().upper()
    m = re.fullmatch(r"(\d{6})\.?(SH|SZ|BJ|XSHG|XSHE|SS)?|(SH|SZ|BJ)\.?(\d{6})", s)
    if not m:
        return None, None
    d, place = m[1] or m[4], m[2] or m[3] or ""
    return d, "SH" if place in ("SH", "XSHG", "SS") or not place and d[0] in "569" else "SZ"


def kind_of(d, place) -> str:
    return "index" if place == "SH" and d[:3] == "000" or d[:3] == "399" else "fund" if d[0] == "5" or d[:2] in ("15", "16", "18") else "bond" if d[:2] in ("11", "12", "13", "20") else "stock"


class Names(dict):
    """[STAND-INS] as `Account.aliases`"""

    def __init__(self, account):
        super().__init__()
        self.account = account

    def get(self, name, default=None):
        d, place = digits_of(name)
        if d is None:
            return default
        base = f"{d}.{place}"
        if base not in self:
            here, kind = self.account.available, kind_of(d, place)
            wanted = china.INDEXES.get(d, "SPY") if kind == "index" else china.FUNDS.get(d) or china.SECTORS[int(d) % len(china.SECTORS)] if kind == "fund" else "HYG" if kind == "bond" else None
            wanted = {"US500": "SPY", "US30": "DIA", "NAS100": "QQQ", "US2000": "IWM"}.get(wanted, wanted)
            if wanted not in here:
                pool = [m for m in POOL if m in here]
                taken = set(self.values())
                at = int(d) % len(pool) if pool else 0
                wanted = next((m for m in pool[at:] + pool[:at] if m not in taken), pool[at] if pool else "SPY")
            self[base] = self.account.substituted[base] = wanted
        return dict.get(self, base, default)


class Row:
    """an answer of the client: its fields, also as m_ names of the terminal"""

    def __init__(self, **fields):
        self.__dict__.update(fields)

    def __repr__(self):
        return f"{type(self).__name__}({', '.join(f'{k}={v!r}' for k, v in self.__dict__.items())})"


class XtAsset(Row):
    pass


class XtPosition(Row):
    pass


class XtOrder(Row):
    pass


class XtTrade(Row):
    pass


class XtOrderResponse(Row):
    pass


class Core(futu_names.Core):
    far = True

    def m(self, code) -> ex.Market:
        if digits_of(code)[0] is None:
            raise ValueError(f"{code!r} is no code of Shanghai or Shenzhen")
        return self.account.market(str(code))

    def day_open(self, now=None) -> tuple:
        """(open, close) of the session under way or the next one"""
        now = self.account.now if now is None else now
        day = int(now // 86400)
        while ex.session(dt.date(1970, 1, 1) + dt.timedelta(day)) is None or day * 86400 + CLOSE <= now:
            day += 1
        return day * 86400 + OPEN, day * 86400 + CLOSE

    def ms(self, t) -> int:
        return int(t) * 1000

    def stamps(self, rows, seconds) -> np.ndarray:
        """the epoch second a candle is known by: its end within the day, else midnight of Shanghai"""
        t = rows[:, 0].astype(np.int64)
        if seconds >= 86400:
            return t // 86400 * 86400 - 28800
        s = t % 86400
        return np.minimum(t + seconds, t - s + np.where(s < SHUT, SHUT, CLOSE))

    def table(self, code, period, start="", end="", count=-1) -> tuple:
        seconds = PERIODS.get(str(period))
        if seconds is None:
            raise ValueError(f"period {period!r}")
        m = self.m(code)
        self.count(m, seconds)
        self.ask((code, seconds, str(start), count))
        since, until = self.moment(str(start)[:8] or None), self.moment(str(end)[:8] or None, True)
        if len(str(start)) >= 12:
            since = self.moment(pd.Timestamp(str(start)[:14].ljust(14, "0")))
        many = None if int(count) <= 0 else int(count)
        if seconds >= 86400:
            since, until = (None if x is None else int(self.wall([x])[0]) // 86400 * 86400 for x in (since, until))
        rows = m.candles(min(seconds, 2592000), None if many is None else many + 1, since, until)
        before = np.r_[rows[:1, 1], rows[:-1, 4]]
        if many is not None:
            rows, before = rows[-many:], before[-many:]
        return rows, before, seconds

    def frame(self, code, fields, period, start, end, count) -> pd.DataFrame:
        rows, before, seconds = self.table(code, period, start, end, count)
        at = self.stamps(rows, seconds)
        cols = {"time": at * 1000, "open": rows[:, 1], "high": rows[:, 2], "low": rows[:, 3], "close": rows[:, 4], "volume": np.round(rows[:, 5] / 100).astype(np.int64), "amount": rows[:, 5] * rows[:, 1:5].mean(1), "settelementPrice": 0.0, "openInterest": 0,
                "preClose": before, "suspendFlag": 0, "lastPrice": rows[:, 4], "lastClose": before}
        names = [f for f in (fields or ["time", "open", "high", "low", "close", "volume", "amount", "settelementPrice", "openInterest", "preClose", "suspendFlag"])]
        lost = [n for n in names if n not in cols]
        if lost:
            raise KeyError(lost[0])
        form = "%Y%m%d" if seconds >= 86400 else "%Y%m%d%H%M%S"
        index = pd.Index(pd.to_datetime(at + 28800, unit="s").strftime(form)) if len(at) else pd.Index([], dtype=object)
        return pd.DataFrame({n: cols[n] for n in names}, index=index, columns=names)

    def tick(self, code) -> dict:
        d = self.day(code)
        px = d["last"]
        now = int(self.account.now)
        return {"time": now * 1000, "timetag": self.text(form="%Y%m%d %H:%M:%S"), "lastPrice": px, "open": d["open"], "high": d["high"], "low": d["low"], "lastClose": d["before"], "amount": d["volume"] * px, "volume": d["volume"] // 100, "pvolume": d["volume"],
                "stockStatus": 3, "openInt": 13, "transactionNum": 100, "lastSettlementPrice": 0.0, "settlementPrice": 0.0, "pe": 0.0, "askPrice": [round(d["ask"] + i * d["tick"], 4) for i in range(5)],
                "bidPrice": [round(d["bid"] - i * d["tick"], 4) for i in range(5)], "askVol": [1000] * 5, "bidVol": [1000] * 5}


class Data(Core, types.ModuleType):
    """xtdata"""
    enable_hello = False

    def __init__(self, name):
        types.ModuleType.__init__(self, name)
        self.__dict__.update(calls=[], on=False, number=0)

    def get_market_data(self, field_list=(), stock_list=(), period="1d", start_time="", end_time="", count=-1, dividend_type="none", fill_data=True, *a, **k):
        some = {c: self.frame(c, list(field_list), period, start_time, end_time, count) for c in futu_names.many(stock_list)}
        names = list(field_list) or (list(next(iter(some.values())).columns) if some else [])
        return {n: pd.DataFrame({c: t[n] for c, t in some.items()}).T for n in names}

    def get_market_data_ex(self, field_list=(), stock_list=(), period="1d", start_time="", end_time="", count=-1, dividend_type="none", fill_data=True, *a, **k):
        return {c: self.frame(c, list(field_list), period, start_time, end_time, count) for c in futu_names.many(stock_list)}
    get_local_data = get_market_data_ex_ori = get_market_data_ex

    def get_full_tick(self, code_list=()):
        codes = futu_names.many(code_list)
        if codes and all(c in ("SH", "SZ", "BJ") for c in codes):
            codes = [c for c in self.shares() if c[-2:] in codes]
        return {c: self.tick(c) for c in codes}

    def get_full_kline(self, field_list=(), stock_list=(), period="1m", start_time="", end_time="", count=1, *a, **k):
        return self.get_market_data(field_list, stock_list, period, start_time, end_time, count)

    def subscribe_quote(self, stock_code, period="1d", start_time="", end_time="", count=0, callback=None, *a, **k):
        return self._hear(callback, [stock_code], period)

    def subscribe_whole_quote(self, code_list, callback=None):
        return self._hear(callback, futu_names.many(code_list), None)

    def _hear(self, callback, codes, period) -> int:
        self.number += 1
        if callback is not None:
            self.calls.append((self.number, callback, codes, period))
            if not self.on:
                self.on = True
                threading.Thread(target=self._loop, daemon=True).start()
        return self.number

    def unsubscribe_quote(self, seq):
        self.calls[:] = [c for c in self.calls if c[0] != seq]

    def _loop(self) -> None:
        while self.on:
            time.sleep(max(60.0 - self.account.now % 60.0, 0.01))
            s = self.account.now % 86400
            if not (OPEN < s <= SHUT or AGAIN < s <= CLOSE) or ex.session(dt.datetime.fromtimestamp(self.account.now, dt.timezone.utc).date()) is None:
                continue
            for _, call, codes, period in list(self.calls):
                try:
                    call(self.get_full_tick(codes) if period is None else {c: [self.tick(c)] if period == "tick" else self.frame(c, [], period, "", "", 1).to_dict("records") for c in codes})
                except Exception:       # noqa: BLE001 - the client writes it down and goes on
                    threading.excepthook(threading.ExceptHookArgs((*sys.exc_info(), threading.current_thread())))

    def run(self):
        while True:
            time.sleep(3600)

    # lists
    def shares(self) -> list:
        return [f"{600000 + i:06d}.SH" for i in range(len([m for m in POOL if m in self.account.available]))]

    def get_stock_list_in_sector(self, sector_name="", *a, **k):
        word = str(sector_name)
        if re.search("ETF|etf|" + chr(0x57FA) + chr(0x91D1), word):
            seen = {}
            for d, m in china.FUNDS.items():
                seen.setdefault(m, d + (".SH" if d[0] == "5" else ".SZ"))
            return list(seen.values())
        some = self.shares()
        return some[:50] if re.search(r"(?<!\d)50(?!\d)", word) else some

    def get_sector_list(self):
        return [chr(0x6CAA) + chr(0x6DF1) + "A" + chr(0x80A1), chr(0x6CAA) + chr(0x6DF1) + "300", chr(0x4E0A) + chr(0x8BC1) + "50"]

    def get_index_weight(self, index_code):
        some = self.shares()
        return {c: 100.0 / len(some) for c in some}

    def get_instrument_detail(self, stock_code, iscomplete=False):
        if digits_of(stock_code)[0] is None:
            return None
        d = self.day(stock_code)
        code, place = digits_of(stock_code)
        return {"ExchangeID": place, "InstrumentID": code, "InstrumentName": self.m(stock_code).name.lower(), "ProductID": "", "ProductName": "", "ExchangeCode": code, "CreateDate": "0", "OpenDate": "20050104", "ExpireDate": 99999999, "PreClose": d["before"],
                "SettlementPrice": d["before"], "UpStopPrice": round(d["before"] * 1.1, 2), "DownStopPrice": round(d["before"] * 0.9, 2), "FloatVolume": 1e9, "TotalVolume": 1e9, "LongMarginRatio": 1.0, "ShortMarginRatio": 1.0, "PriceTick": 0.01,
                "VolumeMultiple": 1, "MainContract": 0, "LastVolume": 0, "InstrumentStatus": 0, "IsTrading": True, "IsRecent": False}
    get_instrumentdetail = get_instrument_detail

    def get_instrument_type(self, stock_code, *a):
        kind = kind_of(*digits_of(stock_code))
        return {"index": kind == "index", "stock": kind == "stock", "fund": kind == "fund", "etf": kind == "fund"}

    def _days(self, start, end, count) -> list:
        now = self.account.now
        last = min(self.moment(str(end)[:8] or None, True) or now, now)
        first = self.moment(str(start)[:8] or None) or last - 86400 * (max(int(count), 0) * 2 + 20 if int(count) > 0 else 400)
        days = [d for d in (dt.date(1970, 1, 1) + dt.timedelta(n) for n in range(int((first + 28800) // 86400), int((last + 28800) // 86400) + 1)) if ex.session(d)]
        return days[-int(count):] if int(count) > 0 else days

    def get_trading_dates(self, market="SH", start_time="", end_time="", count=-1):
        return [((d - dt.date(1970, 1, 1)).days * 86400 - 28800) * 1000 for d in self._days(start_time, end_time, count)]

    def get_trading_calendar(self, market="SH", start_time="", end_time=""):
        return [f"{d:%Y%m%d}" for d in self._days(start_time, end_time, -1)]

    def get_divid_factors(self, *a, **k):
        return pd.DataFrame()

    def get_financial_data(self, *a, **k):
        raise NotImplementedError("company figures")

    def download_history_data2(self, stock_list=(), period="1d", start_time="", end_time="", callback=None, *a, **k):
        if callback is not None:
            n = len(futu_names.many(stock_list))
            callback({"finished": n, "total": n, "stockcode": "", "message": ""})

    def timetag_to_datetime(self, timetag, format="%Y%m%d%H%M%S", *a):  # noqa: A002 - its name there
        return (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=int(timetag) + 28_800_000)).strftime(format)

    def connect(self, *a, **k):
        return self
    get_client = reconnect = connect

    def is_connected(self):
        return True

    def _nothing(self, *a, **k):
        return None
    download_history_data = download_sector_data = download_index_weight = download_financial_data = download_financial_data2 = download_holiday_data = download_cb_data = download_etf_info = disconnect = watch_quote_server_status = set_data_dir = _nothing


class XtQuantTraderCallback:
    """a program's class overrides what it wants to hear"""

    def on_connected(self):
        pass

    def on_disconnected(self):
        pass

    def on_account_status(self, status):
        pass

    def on_stock_asset(self, asset):
        pass

    def on_stock_position(self, position):
        pass

    def on_stock_order(self, order):
        pass

    def on_stock_trade(self, trade):
        pass

    def on_order_error(self, order_error):
        pass

    def on_cancel_error(self, cancel_error):
        pass

    def on_order_stock_async_response(self, response):
        pass

    def on_cancel_order_stock_async_response(self, response):
        pass

    def on_smt_appointment_async_response(self, response):
        pass


class StockAccount:
    def __init__(self, account_id="", account_type="STOCK", *a):
        self.account_id, self.account_type = str(account_id), 3 if str(account_type).upper() == "CREDIT" else 2


class XtQuantTrader(Core):
    def __init__(self, path="", session=1, callback=None, *a, **k):
        self.callback, self.on, self.told, self.deals, self.number, self.junk = callback, False, {}, len(self.account.fills), 0, []

    def register_callback(self, callback):
        self.callback = callback

    def start(self):
        if not self.on:
            self.on = True
            threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self.on = False

    def connect(self):
        return 0

    def subscribe(self, account, *a):
        return 0

    def unsubscribe(self, account, *a):
        return 0

    def run_forever(self):
        while self.on or not self.told:
            time.sleep(3600)

    def set_relaxed_response_order_enabled(self, enabled=True):
        pass

    def sleep(self, seconds):
        time.sleep(seconds)

    def _loop(self) -> None:
        while self.on:
            time.sleep(max(60.0 - self.account.now % 60.0, 0.01))
            if self.callback is not None:
                self._say()

    def _tell(self, name, what) -> None:
        call = getattr(self.callback, name, None)
        if call is not None:
            try:
                call(what)
            except Exception:       # noqa: BLE001
                threading.excepthook(threading.ExceptHookArgs((*sys.exc_info(), threading.current_thread())))

    def _say(self) -> None:
        for o in list(self.account.orders.values()):
            if self.told.get(o.id) != o.status:
                self.told[o.id] = o.status
                self._tell("on_stock_order", self.order_row(o))
        news, self.deals = self.account.fills[self.deals:], len(self.account.fills)
        for o, t, q, px, _ in news:
            self._tell("on_stock_trade", self.trade_row(o, t, q, px))

    # what is held
    def bought_today(self, m) -> float:
        if m.name in china.AT_ONCE:
            return 0.0
        today = int(self.account.now // 86400)
        return sum(q for o, t, q, px, _ in self.account.fills if o.market is m and q > 0 and int(t // 86400) == today)

    def free(self, m) -> float:
        """[T+1]"""
        going = sum(o.quantity - o.filled for o in self.account.waiting.values() if o.market is m and o.side < 0)
        return max(self.account.held(m) - self.bought_today(m) - going, 0.0)

    def asked_as(self, m) -> str:
        return next((o.name for o in reversed(self.account.orders.values()) if o.market is m), m.name)

    def query_stock_asset(self, account=None, *a):
        self.ask("balance")
        a_ = self.account
        value = sum(p.quantity * p.market.price for p in a_.positions.values() if p.quantity)
        total, frozen = a_.equity(), a_.reserved()
        return XtAsset(account_type=2, account_id=getattr(account, "account_id", ""), cash=max(total - value - frozen, 0.0), frozen_cash=frozen, market_value=value, total_asset=total, fetch_balance=max(total - value - frozen, 0.0))

    def query_stock_positions(self, account=None, *a):
        self.ask("positions")
        out = []
        for p in self.account.positions.values():
            if not p.quantity:
                continue
            m, px, can = p.market, p.market.price, self.free(p.market)
            out.append(XtPosition(account_type=2, account_id=getattr(account, "account_id", ""), stock_code=self.asked_as(m), instrument_name=m.name.lower(), volume=int(p.quantity), can_use_volume=int(can), open_price=p.average, avg_price=p.average, last_price=px,
                                  market_value=p.quantity * px, frozen_volume=0, on_road_volume=0, yesterday_volume=int(max(p.quantity - self.bought_today(m), 0)), direction=48, profit_rate=px / p.average - 1 if p.average else 0.0, float_profit=self.account.profit(p),
                                  position_profit=self.account.profit(p), secu_account=""))
        return out

    def query_stock_position(self, account, stock_code, *a):
        m = self.m(stock_code)
        return next((p for p in self.query_stock_positions(account) if self.account.market(p.stock_code) is m), None)

    # orders
    def order_stock(self, account, stock_code, order_type, order_volume, price_type=5, price=0.0, strategy_name="", order_remark="", *a, **k):
        m, n = self.m(stock_code), float(order_volume or 0)
        self.count(m, 60)
        self.ask()
        side = 1 if int(order_type) in BUYS else -1 if int(order_type) in SELLS else 0
        why = "unknown direction" if not side else "no volume" if n <= 0 else "not a multiple of 100" if side > 0 and n % 100 else "nothing that can be sold" if side < 0 and n > self.free(m) else ""
        if why:
            self.account.refusals[why] = self.account.refusals.get(why, 0) + 1
            return self._refused(stock_code, order_type, n, price_type, price, strategy_name, order_remark, why)
        fixed = int(price_type) == 11 and float(price or 0) > 0
        try:
            o = self.account.order(str(stock_code), side, n, "limit" if fixed else "market", tag=str(order_remark or ""), expires=self.day_open()[1], note={"kind": int(order_type), "price_type": int(price_type), "price": float(price or 0), "name": str(strategy_name)},
                                   **({"price": float(price)} if fixed else {}))
        except ex.Refused as e:
            return self._refused(stock_code, order_type, n, price_type, price, strategy_name, order_remark, str(e.args[-1]))
        return self.id_of(o)

    def _refused(self, code, kind, n, price_type, price, name, remark, why) -> int:
        self.junk.append(XtOrder(account_type=2, account_id="", stock_code=str(code), order_id=-len(self.junk) - 1, order_sysid="", order_time=int(self.account.now), order_type=int(kind), order_volume=int(n), price_type=int(price_type), price=float(price or 0),
                                 traded_volume=0, traded_price=0.0, order_status=57, status_msg=why, strategy_name=str(name), order_remark=str(remark), direction=48, offset_flag=48))
        self._tell("on_order_error", Row(account_type=2, account_id="", order_id=-1, error_id=1, error_msg=why, strategy_name=str(name), order_remark=str(remark)))
        return -1

    @staticmethod
    def id_of(o) -> int:
        return int(re.sub(r"\D", "", str(o.id))[-9:] or 1)

    def order_stock_async(self, account, *a, **k):
        self.number += 1
        number = self.order_stock(account, *a, **k)
        if number > 0:
            self._tell("on_order_stock_async_response", XtOrderResponse(account_type=2, account_id=getattr(account, "account_id", ""), order_id=number, strategy_name="", order_remark="", seq=self.number, error_msg=""))
        return self.number if number > 0 else -1

    def order_row(self, o) -> XtOrder:
        n = o.note or {}
        return XtOrder(account_type=2, account_id="", stock_code=o.name, order_id=self.id_of(o), order_sysid=str(self.id_of(o)), order_time=int(o.created), order_type=n.get("kind", 23 if o.side > 0 else 24), order_volume=int(o.quantity), price_type=n.get("price_type", 5),
                       price=float(o.price or n.get("price") or 0.0), traded_volume=int(o.filled), traded_price=float(o.average or 0.0), order_status=STATES.get(o.status, 255), status_msg="", strategy_name=n.get("name", ""), order_remark=o.tag or "", direction=48,
                       offset_flag=48 if o.side > 0 else 49, secu_account="", instrument_name="")

    def trade_row(self, o, t, q, px) -> XtTrade:
        n = o.note or {}
        return XtTrade(account_type=2, account_id="", stock_code=o.name, order_type=n.get("kind", 23 if q > 0 else 24), traded_id=f"{self.id_of(o)}1", traded_time=int(t), traded_price=float(px), traded_volume=int(abs(q)), traded_amount=float(abs(q) * px),
                       order_id=self.id_of(o), order_sysid=str(self.id_of(o)), strategy_name=n.get("name", ""), order_remark=o.tag or "", direction=48, offset_flag=48 if q > 0 else 49, commission=0.0)

    def _today(self) -> list:
        first = self.account.now // 86400 * 86400 - 28800
        return [o for o in self.account.orders.values() if o.created >= first]

    def query_stock_orders(self, account=None, cancelable_only=False, *a):
        self.ask("orders")
        return [self.order_row(o) for o in self._today() if not cancelable_only or o.open] + ([] if cancelable_only else [j for j in self.junk if j.order_time >= self.account.now // 86400 * 86400 - 28800])

    def query_stock_order(self, account, order_id, *a):
        self.ask("orders")
        return next((self.order_row(o) for o in self.account.orders.values() if self.id_of(o) == int(order_id)), None)

    def query_stock_trades(self, account=None, *a):
        self.ask("deals")
        first = self.account.now // 86400 * 86400 - 28800
        return [self.trade_row(o, t, q, px) for o, t, q, px, _ in self.account.fills if t >= first]

    def cancel_order_stock(self, account, order_id, *a):
        self.ask()
        o = next((o for o in self.account.waiting.values() if self.id_of(o) == int(order_id)), None)
        if o is None:
            return -1
        self.account.cancel(o.id)
        return 0

    def cancel_order_stock_async(self, account, order_id, *a):
        self.number += 1
        return self.number if self.cancel_order_stock(account, order_id) == 0 else -1

    def cancel_order_stock_sysid(self, account, market, order_sysid, *a):
        return self.cancel_order_stock(account, order_sysid)

    def query_account_infos(self, *a):
        return [Row(account_id="1000001", account_type=2, login_status=0)]

    def query_account_status(self, *a):
        return [Row(account_id="1000001", account_type=2, status=0)]

    def query_ipo_data(self, *a):
        return {}

    def query_new_purchase_limit(self, *a):
        return {}


def modules(account: ex.Account, ask) -> dict:
    Core.account, Core.ask = account, staticmethod(ask)
    out: dict = {}
    top = out["xtquant"] = types.ModuleType("xtquant")
    top.__path__ = []

    def put(name, m, **some):
        m.__dict__.update(some)
        m.__path__ = []
        out["xtquant." + name] = m
        setattr(top, name, m)
    put("xtdata", Data("xtquant.xtdata"))
    put("xtconstant", types.ModuleType("xtquant.xtconstant"), **WORDS)
    types_ = {c.__name__: c for c in (XtAsset, XtPosition, XtOrder, XtTrade, XtOrderResponse, StockAccount)}
    put("xttype", types.ModuleType("xtquant.xttype"), **types_, XtOrderError=Row, XtCancelError=Row, XtCreditDetail=Row, XtAccountStatus=Row, XtCancelOrderResponse=XtOrderResponse)
    put("xttrader", types.ModuleType("xtquant.xttrader"), XtQuantTrader=XtQuantTrader, XtQuantTraderCallback=XtQuantTraderCallback, StockAccount=StockAccount, xtconstant=out["xtquant.xtconstant"], **{k: v for k, v in types_.items() if k != "StockAccount"})
    return out

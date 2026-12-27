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
"""The `MetaTrader5` package without a terminal: prices, orders and positions of a simulated hedging account.

module(terminal, ask) builds the module a program imports as MetaTrader5, after the package's public documentation
(mql5.com/en/docs/python_metatrader5): the functions, their result tuples (with _asdict) and the constants.

Prices: bid and ask minutes, one folder with <MARKET>_t.npy (epoch seconds, UTC, the minute's start), <MARKET>_x.npy (n x 8:
bid open high low close, ask open high low close) and <MARKET>_v.npy (ticks). The terminal's clock is ahead of UTC (`ahead`,
New York + 7 hours: a day ends at 17:00 New York), and every stamp is in it, as a server gives it.

What a program sees at a moment: the opening bid and ask of the minute the moment lies in. Bars are built from whole minutes
before it; the bar of the moment holds the minutes since its start and that opening price, never a later one. Between two
moments the terminal walks the minutes: a pending order fills at its price or at the opening beyond it, a stop loss at its
price or at the opening beyond it, a take profit likewise; where one minute reaches both, the stop loss counts. A take
profit never counts in the minute its pending order filled. A market order fills at the opening ask or bid of its minute.
Below half of the margin the position with the largest loss is closed.

[BIG-ACCOUNT] An account that has not traded yet and is too small for the volume a program names becomes one of ten million
(`first_balance`): the author's own account was larger, and the volume is his choice.

Not in the results: commission and swaps (the fields are 0.0); the spread is, prices have two sides."""
from __future__ import annotations

import datetime as dt
import functools
import math
import os
import re
import types
from collections import namedtuple

import numpy as np

from quantrolean_shims import machine
from quantrolean_shims.bars import market_name

H = 3600
FRAMES = {**{f"M{n}": (n, n * 60) for n in (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30)},
          **{f"H{n}": (16384 + n, n * H) for n in (1, 2, 3, 4, 6, 8, 12)}, "D1": (16408, 24 * H), "W1": (32769, 7 * 24 * H), "MN1": (49153, 0)}
FOLDER = "C:\\Program Files\\MetaTrader 5"
SECONDS = {code: s for code, s in FRAMES.values()}
RATES = [("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("tick_volume", "<u8"), ("spread", "<i4"),
         ("real_volume", "<u8")]
TICKS = [("time", "<i8"), ("bid", "<f8"), ("ask", "<f8"), ("last", "<f8"), ("volume", "<u8"), ("time_msc", "<i8"), ("flags", "<u4"), ("volume_real", "<f8")]
# market -> (units in one lot, digits); a currency pair: 100000 units, 5 digits (3 with yen)
KINDS = {"XAUUSD": (100, 2), "XAUEUR": (100, 2), "XAGUSD": (5000, 3), "XAGEUR": (5000, 3), "NAS100": (1, 1), "US500": (1, 1), "US30": (1, 1), "GER40": (1, 1),
         "UK100": (1, 1), "BTCUSD": (1, 2), "ETHUSD": (1, 2)}
QUOTED = {"GER40": "EUR", "UK100": "GBP", "NAS100": "USD", "US500": "USD", "US30": "USD"}
ALIAS = {"GOLD": "XAUUSD", "SILVER": "XAGUSD", "BITCOIN": "BTCUSD", "ETHEREUM": "ETHUSD", "USTEC": "NAS100", "US100": "NAS100", "NAS": "NAS100", "NDX": "NAS100",
         "NASDAQ": "NAS100", "USTECH": "NAS100", "SPX500": "US500", "SP500": "US500", "SPX": "US500", "DJ30": "US30", "WS30": "US30", "DJI": "US30", "DOW": "US30", "DE40": "GER40",
         "DE30": "GER40", "GER30": "GER40", "DAX": "GER40", "DAX40": "GER40", "UKX": "UK100", "FTSE": "UK100", "BTCUSDT": "BTCUSD", "ETHUSDT": "ETHUSD"}
LEVERAGE = 500
BIG = 10_000_000.0

POSITION = ("ticket time time_msc time_update time_update_msc type magic identifier reason volume price_open sl tp price_current swap profit symbol comment "
            "external_id")
ORDER = ("ticket time_setup time_setup_msc time_done time_done_msc time_expiration type type_time type_filling state magic position_id position_by_id reason "
         "volume_initial volume_current price_open sl tp price_current price_stoplimit symbol comment external_id")
DEAL = "ticket order time time_msc type entry magic position_id reason volume price commission swap profit fee symbol comment external_id"
ACCOUNT = ("login trade_mode leverage limit_orders margin_so_mode trade_allowed trade_expert margin_mode currency_digits fifo_close balance credit profit equity "
           "margin margin_free margin_level margin_so_call margin_so_so margin_initial margin_maintenance assets liabilities commission_blocked name server "
           "currency company")
TERMINAL = ("community_account community_connection connected dlls_allowed trade_allowed tradeapi_disabled email_enabled ftp_enabled notifications_enabled mqid "
            "build maxbars codepage ping_last community_balance retransmission company name language path data_path commondata_path")
SYMBOL = ("custom chart_mode select visible session_deals session_buy_orders session_sell_orders volume volumehigh volumelow time digits spread spread_float "
          "ticks_bookdepth trade_calc_mode trade_mode start_time expiration_time trade_stops_level trade_freeze_level trade_exemode swap_mode swap_rollover3days "
          "margin_hedged_use_leg expiration_mode filling_mode order_mode order_gtc_mode option_mode option_right bid bidhigh bidlow ask askhigh asklow last "
          "lasthigh lastlow volume_real volumehigh_real volumelow_real option_strike point trade_tick_value trade_tick_value_profit trade_tick_value_loss "
          "trade_tick_size trade_contract_size trade_accrued_interest trade_face_value trade_liquidity_rate volume_min volume_max volume_step volume_limit "
          "swap_long swap_short margin_initial margin_maintenance session_volume session_turnover session_interest session_buy_orders_volume "
          "session_sell_orders_volume session_open session_close session_aw session_price_settlement session_price_limit_min session_price_limit_max "
          "margin_hedged price_change price_volatility price_theoretical price_greeks_delta price_greeks_theta price_greeks_gamma price_greeks_vega "
          "price_greeks_rho price_greeks_omega price_sensitivity basis category currency_base currency_profit currency_margin bank description exchange formula "
          "isin name page path")
TradePosition, TradeOrder, TradeDeal = namedtuple("TradePosition", POSITION), namedtuple("TradeOrder", ORDER), namedtuple("TradeDeal", DEAL)
AccountInfo, TerminalInfo, SymbolInfo = namedtuple("AccountInfo", ACCOUNT), namedtuple("TerminalInfo", TERMINAL), namedtuple("SymbolInfo", SYMBOL)
Tick = namedtuple("Tick", "time bid ask last volume time_msc flags volume_real")
TradeRequest = namedtuple("TradeRequest", "action magic order symbol volume price stoplimit sl tp deviation type type_filling type_time expiration comment "
                                          "position position_by")
OrderSendResult = namedtuple("OrderSendResult", "retcode deal order volume price bid ask comment request_id retcode_external request")
OrderCheckResult = namedtuple("OrderCheckResult", "retcode balance equity profit margin margin_free margin_level comment request")

RETCODES = dict(REQUOTE=10004, REJECT=10006, CANCEL=10007, PLACED=10008, DONE=10009, DONE_PARTIAL=10010, ERROR=10011, TIMEOUT=10012, INVALID=10013,
                INVALID_VOLUME=10014, INVALID_PRICE=10015, INVALID_STOPS=10016, TRADE_DISABLED=10017, MARKET_CLOSED=10018, NO_MONEY=10019,
                PRICE_CHANGED=10020, PRICE_OFF=10021, INVALID_EXPIRATION=10022, ORDER_CHANGED=10023, TOO_MANY_REQUESTS=10024, NO_CHANGES=10025,
                SERVER_DISABLES_AT=10026, CLIENT_DISABLES_AT=10027, LOCKED=10028, FROZEN=10029, INVALID_FILL=10030, CONNECTION=10031, ONLY_REAL=10032,
                LIMIT_ORDERS=10033, LIMIT_VOLUME=10034, INVALID_ORDER=10035, POSITION_CLOSED=10036, INVALID_CLOSE_VOLUME=10038, CLOSE_ORDER_EXIST=10039,
                LIMIT_POSITIONS=10040, REJECT_CANCEL=10041, LONG_ONLY=10042, SHORT_ONLY=10043, CLOSE_ONLY=10044, FIFO_CLOSE=10045)


def _numbers(prefix, names, start=0):
    return {prefix + n: i for i, n in enumerate(names.split(), start)}


CONSTANTS = {
    **{f"TIMEFRAME_{k}": code for k, (code, _) in FRAMES.items()}, **{f"TRADE_RETCODE_{k}": v for k, v in RETCODES.items()},
    "TRADE_ACTION_DEAL": 1, "TRADE_ACTION_PENDING": 5, "TRADE_ACTION_SLTP": 6, "TRADE_ACTION_MODIFY": 7, "TRADE_ACTION_REMOVE": 8, "TRADE_ACTION_CLOSE_BY": 10,
    **_numbers("ORDER_TYPE_", "BUY SELL BUY_LIMIT SELL_LIMIT BUY_STOP SELL_STOP BUY_STOP_LIMIT SELL_STOP_LIMIT CLOSE_BY"),
    **_numbers("ORDER_STATE_", "STARTED PLACED CANCELED PARTIAL FILLED REJECTED EXPIRED REQUEST_ADD REQUEST_MODIFY REQUEST_CANCEL"),
    **_numbers("ORDER_FILLING_", "FOK IOC RETURN BOC"), **_numbers("ORDER_TIME_", "GTC DAY SPECIFIED SPECIFIED_DAY"),
    **_numbers("ORDER_REASON_", "CLIENT MOBILE WEB EXPERT SL TP SO"),
    **_numbers("DEAL_TYPE_", "BUY SELL BALANCE CREDIT CHARGE CORRECTION BONUS COMMISSION COMMISSION_DAILY COMMISSION_MONTHLY COMMISSION_AGENT_DAILY "
                             "COMMISSION_AGENT_MONTHLY INTEREST BUY_CANCELED SELL_CANCELED"),
    **_numbers("DEAL_ENTRY_", "IN OUT INOUT OUT_BY"), **_numbers("DEAL_REASON_", "CLIENT MOBILE WEB EXPERT SL TP SO ROLLOVER VMARGIN SPLIT"),
    **_numbers("POSITION_TYPE_", "BUY SELL"), **_numbers("POSITION_REASON_", "CLIENT MOBILE WEB EXPERT"),
    **_numbers("ACCOUNT_TRADE_MODE_", "DEMO CONTEST REAL"), **_numbers("ACCOUNT_STOPOUT_MODE_", "PERCENT MONEY"),
    **_numbers("ACCOUNT_MARGIN_MODE_", "RETAIL_NETTING EXCHANGE RETAIL_HEDGING"),
    **_numbers("SYMBOL_TRADE_MODE_", "DISABLED LONGONLY SHORTONLY CLOSEONLY FULL"), **_numbers("SYMBOL_TRADE_EXECUTION_", "REQUEST INSTANT MARKET EXCHANGE"),
    **_numbers("SYMBOL_SWAP_MODE_", "DISABLED POINTS CURRENCY_SYMBOL CURRENCY_MARGIN CURRENCY_DEPOSIT INTEREST_CURRENT INTEREST_OPEN REOPEN_CURRENT REOPEN_BID"),
    **_numbers("SYMBOL_CALC_MODE_", "FOREX FUTURES CFD CFDINDEX CFDLEVERAGE FOREX_NO_LEVERAGE"), "SYMBOL_FILLING_FOK": 1, "SYMBOL_FILLING_IOC": 2,
    **_numbers("DAY_OF_WEEK_", "SUNDAY MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY"),
    "COPY_TICKS_ALL": -1, "COPY_TICKS_INFO": 1, "COPY_TICKS_TRADE": 2, "TICK_FLAG_BID": 2, "TICK_FLAG_ASK": 4, "TICK_FLAG_LAST": 8, "TICK_FLAG_VOLUME": 16,
    "TICK_FLAG_BUY": 32, "TICK_FLAG_SELL": 64, **_numbers("BOOK_TYPE_", "SELL BUY SELL_MARKET BUY_MARKET", 1),
    "RES_S_OK": 1, "RES_E_FAIL": -1, "RES_E_INVALID_PARAMS": -2, "RES_E_NO_MEMORY": -3, "RES_E_NOT_FOUND": -4, "RES_E_INVALID_VERSION": -5,
    "RES_E_AUTH_FAILED": -6, "RES_E_UNSUPPORTED": -7, "RES_E_AUTO_TRADING_DISABLED": -8, "RES_E_INTERNAL_FAIL": -10000, "RES_E_INTERNAL_FAIL_SEND": -10001,
    "RES_E_INTERNAL_FAIL_RECEIVE": -10002, "RES_E_INTERNAL_FAIL_INIT": -10003, "RES_E_INTERNAL_FAIL_CONNECT": -10004, "RES_E_INTERNAL_FAIL_TIMEOUT": -10005}


def ahead(t):
    """seconds a server clock of New York + 7 hours is ahead of UTC at the epoch seconds t (a number or an array)"""
    days = np.asarray(t, dtype="float64").astype("datetime64[s]")
    first = days.astype("datetime64[Y]").astype("datetime64[D]")

    def sunday(month, n):       # the n-th Sunday of a month of the same year
        d = (first.astype("datetime64[M]") + (month - 1)).astype("datetime64[D]")
        return d + (3 - d.astype("int64")) % 7 + 7 * (n - 1)       # day 0 (1970-01-01) was a Thursday, day 3 a Sunday

    summer = (days >= sunday(3, 2) + np.timedelta64(7 * H, "s")) & (days < sunday(11, 1) + np.timedelta64(6 * H, "s"))
    out = np.where(summer, 3 * H, 2 * H)
    return out if out.ndim else int(out)


class Market:
    """bid and ask minutes of one market in the terminal's time"""

    def __init__(self, folder: str, name: str):
        self.name = name
        t = np.load(os.path.join(folder, name + "_t.npy"))
        stamps = t + ahead(t)
        keep = np.concatenate(([True], stamps[1:] > np.maximum.accumulate(stamps)[:-1]))    # the hour the server's clock goes back
        self.whole = bool(keep.all())
        self.rows = None if self.whole else np.flatnonzero(keep)
        self.t = stamps[keep]
        self.x = np.load(os.path.join(folder, name + "_x.npy"), mmap_mode="r")
        self.v = np.load(os.path.join(folder, name + "_v.npy"), mmap_mode="r")
        base, quote = (name[:3], name[3:]) if len(name) == 6 and name not in QUOTED else (name, QUOTED.get(name, "USD"))
        self.base, self.quote = base, quote
        self.lot, self.digits = KINDS.get(name, (100_000, 3 if quote == "JPY" else 5))
        self.point = 10.0 ** -self.digits
        self.pair = name not in KINDS
        self.frames: dict = {}
        self.whole_bars: dict = {}
        self.i = -1
        self.done = -1      # minutes before this one are walked

    def part(self, a: int, b: int) -> np.ndarray:
        """the prices of the minutes a to b - 1"""
        return np.asarray(self.x[a:b]) if self.whole else np.asarray(self.x[self.rows[a:b]])

    def ticks(self, a: int, b: int) -> np.ndarray:
        return np.asarray(self.v[a:b]) if self.whole else np.asarray(self.v[self.rows[a:b]])

    def to(self, moment: float) -> None:
        self.i = int(np.searchsorted(self.t, int(moment), side="right")) - 1     # a whole number: a float would turn all stamps into floats

    def quote_now(self) -> tuple:
        x = self.part(self.i, self.i + 1)[0]
        return float(x[0]), float(x[4])

    def starts(self, code: int) -> tuple:
        """(first minute of every bar, its time)"""
        if code not in self.frames:
            s = SECONDS[code]
            if s == 0:
                bar = self.t.astype("datetime64[s]").astype("datetime64[M]").astype("datetime64[s]").astype("int64")
            elif s == 7 * 24 * H:
                bar = (self.t - 3 * 24 * H) // s * s + 3 * 24 * H       # a week begins on Sunday
            else:
                bar = self.t // s * s
            first = np.flatnonzero(np.concatenate(([True], bar[1:] != bar[:-1])))
            self.frames[code] = (first, bar[first])
            self.whole_bars[code] = self._build(first, bar[first], 0, len(self.t))
        return self.frames[code]

    def _build(self, first, times, a: int, b: int) -> np.ndarray:
        """the bars that start at the minutes `first`, from the minutes a to b - 1"""
        x, v, at = self.part(a, b), self.ticks(a, b), first - a
        out = np.zeros(len(first), dtype=RATES)
        out["time"], out["open"], out["close"] = times, x[at, 0], x[np.concatenate((at[1:], [len(x)])) - 1, 3]
        out["high"], out["low"] = np.maximum.reduceat(x[:, 1], at), np.minimum.reduceat(x[:, 2], at)
        out["tick_volume"] = np.maximum(np.add.reduceat(v, at), 1)
        out["spread"] = np.rint((x[at, 4] - x[at, 0]) / self.point)
        return out

    def rates(self, code: int, lo: int, hi: int) -> np.ndarray:
        """bars lo to hi - 1 as they stand at the present minute"""
        first, _ = self.starts(code)
        now = int(np.searchsorted(first, self.i, side="right")) - 1
        lo, hi = max(lo, 0), min(hi, now + 1)
        if hi <= lo:
            return np.zeros(0, dtype=RATES)
        out = self.whole_bars[code][lo:hi].copy()
        if hi == now + 1:       # the bar of the moment: its whole minutes and the opening of the present one
            a = int(first[now])
            x, bar = self.part(a, self.i + 1), out[-1]
            bid = x[-1, 0]
            bar["high"], bar["low"], bar["close"] = max(bid, x[:-1, 1].max(initial=bid)), min(bid, x[:-1, 2].min(initial=bid)), bid
            bar["tick_volume"] = int(self.ticks(a, self.i).sum()) + 1
        return out


class Terminal:
    def __init__(self, folder: str, balance: float = 10_000.0, stand_in: str = "XAUUSD"):
        self.folder = folder
        self.available = {n[:-6] for n in os.listdir(folder) if n.endswith("_t.npy")}
        self.stand_in, self.substituted = stand_in, {}
        self.markets: dict = {}
        self.names: dict = {}       # name a program uses -> market
        self.now = 0.0
        self.balance = self.peak = self.low_equity = float(balance)
        self.first_balance = float(balance)
        self.drawdown = 0.0
        self.positions: dict = {}
        self.orders: dict = {}
        self.deals: list = []
        self.history: list = []
        self.trades: list = []      # closed, one row per exit
        self.number = 1_000_000
        self.error = (1, "Success")
        self.asked: dict = {}       # (market, bar) -> how often its bars were asked for
        self.sent = {"ok": 0}
        self.days: list = []        # (moment, equity) at the last step of each day
        self.stopped = False

    # ---- markets
    def market(self, name) -> Market | None:
        if not isinstance(name, str) or not name:
            return None
        if name not in self.names:
            self.names[name] = self._find(name)
        key = self.names[name]
        if key not in self.markets:
            m = self.markets[key] = Market(self.folder, key)
            m.to(self.now)
            m.done = m.i
        return self.markets[key]

    def _find(self, name: str) -> str:
        up = re.sub(r"[^A-Z0-9]", "", name.upper())
        for n in (up, ALIAS.get(up)):
            if n in self.available:
                return n
        for n in sorted(self.available | set(ALIAS), key=len, reverse=True):       # XAUUSDm, EURUSD.pro, #GOLD, US30cash
            if (up.startswith(n) and len(up) - len(n) <= 5) and len(n) >= 4:
                return ALIAS.get(n, n)
        known = market_name(name, self.available)
        if known in self.available:
            return known
        self.substituted[name] = self.stand_in
        return self.stand_in

    def rate(self, currency: str) -> float:
        """dollars for one unit"""
        if currency == "USD":
            return 1.0
        for pair, turn in ((currency + "USD", False), ("USD" + currency, True)):
            if pair in self.available:
                bid, ask = self.market(pair).quote_now()
                return 2.0 / (bid + ask) if turn else (bid + ask) / 2.0
        return 1.0

    # ---- time
    def forward(self, wake: float) -> float:
        """the first moment from `wake` on at which one of the markets in use has a new price"""
        best = None
        for m in self.markets.values():
            k = max(int(np.searchsorted(m.t, math.ceil(wake), side="left")), m.i + 1)
            if k < len(m.t):
                best = float(m.t[k]) if best is None else min(best, float(m.t[k]))
        return wake if best is None else max(best, wake)

    def advance(self, moment: float) -> None:
        before, self.now = self.now, float(moment)
        for m in list(self.markets.values()):
            m.to(moment)
            if m.i > m.done:
                self._walk(m, m.done, m.i)
                m.done = m.i
        if self.positions:
            self._mark()
        if int(before // 86400) != int(self.now // 86400):
            self.days.append((before, self.equity()))

    def _walk(self, m: Market, a: int, b: int) -> None:
        """what the prices of the minutes a to b - 1 reach"""
        mine = [p for p in self.positions.values() if p["market"] is m]
        waiting = [o for o in self.orders.values() if o["market"] is m]
        if not mine and not waiting:
            return
        x = m.part(max(a, 0), b)
        if waiting or any(p["sl"] or p["tp"] for p in mine):
            low, high, ask_high, ask_low = x[:, 2].min(), x[:, 1].max(), x[:, 5].max(), x[:, 6].min()
            if waiting or any(low <= p["sl"] or 0 < p["tp"] <= high if p["type"] == 0 else 0 < p["sl"] <= ask_high or ask_low <= p["tp"] for p in mine):
                for k in range(len(x)):
                    self._minute(m, x[k], float(m.t[max(a, 0) + k]))
        if any(p["market"] is m for p in self.positions.values()):
            worst = 0.0
            for p in self.positions.values():
                if p["market"] is m:
                    price = float(x[:, 2].min()) if p["type"] == 0 else float(x[:, 5].max())
                    worst += self._profit(p, price) - self._profit(p, self._exit_price(p))
            self._water(self.equity() + min(worst, 0.0))

    def _minute(self, m: Market, x, t: float) -> None:
        for o in [o for o in self.orders.values() if o["market"] is m]:
            if o["expiration"] and t >= o["expiration"]:
                self._drop(o, 6, t)
                continue
            price, kind = o["price"], o["type"]
            if kind == 2:
                hit, at = x[6] <= price, min(price, x[4])
            elif kind == 3:
                hit, at = x[1] >= price, max(price, x[0])
            elif kind == 4:
                hit, at = x[5] >= price, max(price, x[4])
            else:
                hit, at = x[2] <= price, min(price, x[0])
            if hit:
                self._drop(o, 4, t)
                p = self._open(o["name"], m, kind % 2, o["volume"], float(at), o["sl"], o["tp"], o["magic"], o["comment"], t, o["ticket"])
                p["fresh"] = t
        for p in [p for p in self.positions.values() if p["market"] is m]:
            sl, tp = p["sl"], p["tp"]
            if p["type"] == 0:
                if sl and x[2] <= sl:
                    self._close(p, p["volume"], float(min(sl, x[0]) if p.get("fresh") != t else sl), t, 4)
                elif tp and x[1] >= tp and p.get("fresh") != t:
                    self._close(p, p["volume"], float(max(tp, x[0])), t, 5)
            else:
                if sl and x[5] >= sl:
                    self._close(p, p["volume"], float(max(sl, x[4]) if p.get("fresh") != t else sl), t, 4)
                elif tp and x[6] <= tp and p.get("fresh") != t:
                    self._close(p, p["volume"], float(min(tp, x[4])), t, 5)

    def _water(self, equity: float) -> None:
        self.low_equity = min(self.low_equity, equity)
        self.drawdown = max(self.drawdown, self.peak - equity)

    def _mark(self) -> None:
        equity = self.equity()
        self.peak = max(self.peak, equity)
        self._water(equity)
        while self.positions and equity <= 0.5 * self.margin():
            p = min(self.positions.values(), key=lambda q: self._profit(q, self._exit_price(q)))
            self._close(p, p["volume"], self._exit_price(p), self.now, 6)
            self.stopped = True
            equity = self.equity()

    # ---- money
    def _exit_price(self, p) -> float:
        bid, ask = p["market"].quote_now()
        return bid if p["type"] == 0 else ask

    def _profit(self, p, price: float, volume: float | None = None) -> float:
        m = p["market"]
        move = price - p["price"] if p["type"] == 0 else p["price"] - price
        return move * m.lot * (p["volume"] if volume is None else volume) * self.rate(m.quote)

    def equity(self) -> float:
        return self.balance + sum(self._profit(p, self._exit_price(p)) for p in self.positions.values())

    def margin_of(self, m: Market, volume: float, price: float) -> float:
        return volume * m.lot * (self.rate(m.base) if m.pair else price * self.rate(m.quote)) / LEVERAGE

    def margin(self) -> float:
        return sum(self.margin_of(p["market"], p["volume"], p["price"]) for p in self.positions.values())

    # ---- trading
    def ticket(self) -> int:
        self.number += 1
        return self.number

    def _open(self, name, m, kind, volume, price, sl, tp, magic, comment, t, order=0) -> dict:
        ticket = order or self.ticket()
        p = {"ticket": ticket, "name": name, "market": m, "type": kind, "volume": volume, "price": price, "sl": sl, "tp": tp, "magic": magic, "comment": comment,
             "time": t, "first": volume}
        self.positions[ticket] = p
        self._deal(p, kind, 0, volume, price, 0.0, t, 3, ticket, comment)
        return p

    def _close(self, p, volume, price, t, reason, comment="") -> int:
        volume = min(volume, p["volume"])
        profit = self._profit(p, price, volume)
        self.balance += profit
        note = comment or {4: f"[sl {p['sl']}]", 5: f"[tp {p['tp']}]", 6: "[so]"}.get(reason, "")
        deal = self._deal(p, 1 - p["type"], 1, volume, price, profit, t, reason, self.ticket(), note)
        self.trades.append((p["time"], t, volume, p["price"], price, profit, p["market"].name, "long" if p["type"] == 0 else "short", p["ticket"], reason))
        p["volume"] = round(p["volume"] - volume, 8)
        if p["volume"] <= 1e-9:
            self.positions.pop(p["ticket"], None)
        return deal

    def _deal(self, p, kind, entry, volume, price, profit, t, reason, order, comment) -> int:
        n = self.ticket()
        self.deals.append(TradeDeal(n, order, int(t), int(t * 1000), kind, entry, p["magic"], p["ticket"], reason, volume, price, 0.0, 0.0, round(profit, 2), 0.0, p["name"],
                                    comment, ""))
        self.history.append(TradeOrder(order, int(t), int(t * 1000), int(t), int(t * 1000), 0, kind, 0, 1, 4, p["magic"], p["ticket"], 0, reason, volume, 0.0, price, p["sl"],
                                       p["tp"], price, 0.0, p["name"], comment, ""))
        return n

    def _drop(self, o, state, t) -> None:
        self.orders.pop(o["ticket"], None)
        if state != 4:
            self.history.append(self.order_tuple(o)._replace(state=state, time_done=int(t), time_done_msc=int(t * 1000)))

    def order_tuple(self, o) -> TradeOrder:
        bid, ask = o["market"].quote_now()
        return TradeOrder(o["ticket"], int(o["time"]), int(o["time"] * 1000), 0, 0, int(o["expiration"]), o["type"], o["type_time"], 2, 1, o["magic"], 0, 0, 3, o["volume"],
                          o["volume"], o["price"], o["sl"], o["tp"], ask if o["type"] % 2 == 0 else bid, 0.0, o["name"], o["comment"], "")

    def position_tuple(self, p) -> TradePosition:
        price = self._exit_price(p)
        return TradePosition(p["ticket"], int(p["time"]), int(p["time"] * 1000), int(p["time"]), int(p["time"] * 1000), p["type"], p["magic"], p["ticket"], 3, p["volume"],
                             p["price"], p["sl"], p["tp"], price, 0.0, round(self._profit(p, price), 2), p["name"], p["comment"], "")

    def send(self, request: dict, only_check: bool = False) -> tuple:
        """(retcode, deal, order, volume, price, comment)"""
        R = RETCODES
        action = int(request.get("action", 0) or 0)
        number = lambda k: float(request.get(k) or 0.0)     # noqa: E731
        name = request.get("symbol")
        ticket = int(request.get("position") or 0)
        kind = int(request.get("type") or 0)
        p = self.positions.get(ticket)
        if not name and p is not None:
            name = p["name"]
        if action == 8:
            o = self.orders.get(int(request.get("order") or 0))
            if o is None:
                return R["INVALID"], 0, 0, 0.0, 0.0, "Invalid request"
            if not only_check:
                self._drop(o, 2, self.now)
            return R["DONE"], 0, o["ticket"], o["volume"], o["price"], "Request executed"
        if action == 7:
            o = self.orders.get(int(request.get("order") or 0))
            if o is None:
                return R["INVALID"], 0, 0, 0.0, 0.0, "Invalid request"
            if not only_check:
                o.update(price=number("price") or o["price"], sl=number("sl"), tp=number("tp"))
            return R["DONE"], 0, o["ticket"], o["volume"], o["price"], "Request executed"
        m = self.market(name)
        if m is None or m.i < 0:
            return R["INVALID"], 0, 0, 0.0, 0.0, "Invalid request"
        bid, ask = m.quote_now()
        sl, tp = number("sl"), number("tp")
        if action == 6:
            if p is None:       # on a hedging account the ticket is needed; programs written for a netting one name the symbol
                p = next((q for q in self.positions.values() if q["name"] == name), None) if not ticket else None
            if p is None:
                return R["POSITION_CLOSED"], 0, 0, 0.0, 0.0, "Position doesn't exist"
            if sl == p["sl"] and tp == p["tp"]:
                return R["NO_CHANGES"], 0, 0, 0.0, 0.0, "No changes"
            low, high = (sl, tp) if p["type"] == 0 else (tp, sl)
            price = bid if p["type"] == 0 else ask
            if low and low >= price or high and high <= price:
                return R["INVALID_STOPS"], 0, 0, 0.0, 0.0, "Invalid stops"
            if not only_check:
                p["sl"], p["tp"] = sl, tp
            return R["DONE"], 0, 0, 0.0, 0.0, "Request executed"
        if action == 10:
            q = self.positions.get(int(request.get("position_by") or 0))
            if p is None or q is None or p["type"] == q["type"] or p["market"] is not q["market"]:
                return R["INVALID"], 0, 0, 0.0, 0.0, "Invalid request"
            if not only_check:
                v = min(p["volume"], q["volume"])
                self._close(p, v, q["price"], self.now, 3)
                self._close(q, v, q["price"], self.now, 3)
            return R["DONE"], 0, p["ticket"], 0.0, 0.0, "Request executed"
        volume = number("volume")
        if volume < 0.01 - 1e-9 or volume > 500 or abs(volume / 0.01 - round(volume / 0.01)) > 1e-6:
            return R["INVALID_VOLUME"], 0, 0, 0.0, 0.0, "Invalid volume"
        volume = round(volume, 2)
        if self.now - m.t[m.i] > 600:
            return R["MARKET_CLOSED"], 0, 0, 0.0, 0.0, "Market closed"
        magic, comment = int(request.get("magic") or 0), str(request.get("comment") or "")[:31]
        if action == 1:
            if kind not in (0, 1):
                return R["INVALID"], 0, 0, 0.0, 0.0, "Invalid request"
            price = ask if kind == 0 else bid
            if ticket:
                if p is None:
                    return R["POSITION_CLOSED"], 0, 0, 0.0, 0.0, "Position doesn't exist"
                if p["type"] == kind:
                    return R["INVALID"], 0, 0, 0.0, 0.0, "Invalid request"
                if volume > p["volume"] + 1e-9:
                    return R["INVALID_CLOSE_VOLUME"], 0, 0, 0.0, 0.0, "Invalid close volume"
                deal = 0 if only_check else self._close(p, volume, price, self.now, 3, comment)
                return R["DONE"], deal, self.number, volume, price, "Request executed"
            side = 1 if kind == 0 else -1
            out = bid if kind == 0 else ask
            if sl and (out - sl) * side <= 0 or tp and (tp - out) * side <= 0:
                return R["INVALID_STOPS"], 0, 0, 0.0, 0.0, "Invalid stops"
            if self.margin() + self.margin_of(m, volume, price) > self.equity():
                if self.deals or self.first_balance >= BIG or self.margin_of(m, volume, price) > BIG:
                    return R["NO_MONEY"], 0, 0, 0.0, 0.0, "No money"
                self.days = [(t, BIG) for t, _ in self.days]        # [BIG-ACCOUNT]
                self.balance = self.peak = self.low_equity = self.first_balance = BIG
            if only_check:
                return 0, 0, 0, volume, price, "Done"
            p = self._open(name, m, kind, volume, price, sl, tp, magic, comment, self.now)
            m.done = max(m.done, m.i)
            return R["DONE"], self.deals[-1].ticket, p["ticket"], volume, price, "Request executed"
        if action == 5:
            price = number("price")
            if kind not in (2, 3, 4, 5):
                return R["INVALID"], 0, 0, 0.0, 0.0, "Invalid request"
            if price <= 0 or kind == 2 and price >= ask or kind == 3 and price <= bid or kind == 4 and price <= ask or kind == 5 and price >= bid:
                return R["INVALID_PRICE"], 0, 0, 0.0, 0.0, "Invalid price"
            side = 1 if kind % 2 == 0 else -1
            if sl and (price - sl) * side <= 0 or tp and (tp - price) * side <= 0:
                return R["INVALID_STOPS"], 0, 0, 0.0, 0.0, "Invalid stops"
            if only_check:
                return 0, 0, 0, volume, price, "Done"
            until = request.get("expiration") or 0
            until = until.timestamp() if isinstance(until, dt.datetime) else float(until)
            when = int(request.get("type_time") or 0)
            if when == 1:
                until = (self.now // 86400 + 1) * 86400
            o = {"ticket": self.ticket(), "name": name, "market": m, "type": kind, "volume": volume, "price": price, "sl": sl, "tp": tp, "magic": magic, "comment": comment,
                 "time": self.now, "expiration": until if when else 0, "type_time": when}
            self.orders[o["ticket"]] = o
            return R["DONE"], 0, o["ticket"], volume, price, "Request executed"
        return R["INVALID"], 0, 0, 0.0, 0.0, "Invalid request"


def _moment(value) -> float:
    if isinstance(value, dt.datetime):
        return value.timestamp()
    if isinstance(value, dt.date):
        return dt.datetime(value.year, value.month, value.day).timestamp()
    if isinstance(value, np.datetime64):
        return float(value.astype("datetime64[s]").astype("int64"))
    return float(value)


def _group(name: str, group: str) -> bool:
    """the package's filter: parts with *, separated by commas, ! leaves out"""
    keep = False
    for part in str(group).split(","):
        part = part.strip()
        out, part = part.startswith("!"), part.lstrip("!")
        if re.fullmatch(".*".join(re.escape(q) for q in part.split("*")), name, re.I):
            keep = not out
    return keep


def module(term: Terminal, ask=lambda question: None) -> types.ModuleType:
    mt5 = types.ModuleType("MetaTrader5")
    mt5.__version__, mt5.__author__ = "5.0.5200", "MetaQuotes Ltd."
    mt5.__path__ = []
    ok, wrong, missing = (1, "Success"), (-2, "Terminal: Invalid params"), (-4, "Terminal: Not found")
    state = {"login": 12345678, "server": "MetaQuotes-Demo", "request": 0}

    def said(error, value):
        term.error = error
        return value

    def api(f):
        @functools.wraps(f)
        def called(*args, **kwargs):
            ask((f.__name__, args, tuple(kwargs.values())))     # a program may wait by asking again and again
            return f(*args, **kwargs)

        called.__module__ = "MetaTrader5"
        setattr(mt5, f.__name__, called)
        return f

    @api
    def initialize(path=None, login=None, password=None, server=None, timeout=None, portable=False, **more):
        state.update({k: v for k, v in (("login", login), ("server", server)) if v})
        for other in machine.OTHERS:        # it starts the terminal if it does not run
            other.gone = False
        return said(ok, True)

    @api
    def login(login=None, password=None, server=None, timeout=None, **more):
        return initialize(login=login, server=server)

    @api
    def shutdown():
        return None

    @api
    def version():
        return 500, 5200, "28 Aug 2026"

    @api
    def last_error():
        return term.error

    @api
    def terminal_info():
        return TerminalInfo(False, False, True, True, True, False, False, False, False, False, 5200, 100000, 1252, 20000, 0.0, 0.0, "MetaQuotes Ltd.", "MetaTrader 5",
                            "English", FOLDER, "", "")

    @api
    def account_info():
        try:
            account = int(state["login"])
        except (TypeError, ValueError):
            account = 12345678
        equity, margin = term.equity(), term.margin()
        return AccountInfo(account, 0, LEVERAGE, 200, 0, True, True, 2, 2, False, round(term.balance, 2), 0.0, round(equity - term.balance, 2), round(equity, 2), round(margin, 2),
                           round(equity - margin, 2), round(equity / margin * 100, 2) if margin else 0.0, 100.0, 50.0, 0.0, 0.0, 0.0, 0.0, 0.0, "Trader",
                           str(state["server"]), "USD", "MetaQuotes Ltd.")

    def info(name):
        m = term.market(name)
        if m is None or m.i < 0:
            return None
        bid, ask = m.quote_now()
        value = m.point * m.lot * term.rate(m.quote)
        have = dict.fromkeys(SymbolInfo._fields, 0)
        have.update(dict.fromkeys(("currency_base", "currency_profit", "currency_margin", "bank", "basis", "category", "description", "exchange", "formula", "isin", "page"), ""))
        have.update(custom=False, select=True, visible=True, time=int(m.t[m.i]), digits=m.digits, spread=int(round((ask - bid) / m.point)), spread_float=True,
                    trade_calc_mode=0 if m.pair else 2, trade_mode=4, trade_exemode=2, swap_mode=1, swap_rollover3days=3, expiration_mode=15, filling_mode=3,
                    order_mode=127, bid=bid, ask=ask, last=0.0, bidhigh=bid, bidlow=bid, askhigh=ask, asklow=ask, point=m.point, trade_tick_value=value,
                    trade_tick_value_profit=value, trade_tick_value_loss=value, trade_tick_size=m.point, trade_contract_size=float(m.lot), volume_min=0.01,
                    volume_max=500.0, volume_step=0.01, margin_hedged=float(m.lot), currency_base=m.base if len(m.base) == 3 else m.quote, currency_profit=m.quote,
                    currency_margin=m.base if m.pair else m.quote, description=m.name, name=name, path="Markets\\" + name)
        return SymbolInfo(**have)

    @api
    def symbol_info(symbol):
        r = info(symbol)
        return said(ok if r else missing, r)

    @api
    def symbol_info_tick(symbol):
        m = term.market(symbol)
        if m is None or m.i < 0:
            return said(missing, None)
        bid, ask = m.quote_now()
        t = float(m.t[m.i])
        return said(ok, Tick(int(t), bid, ask, 0.0, 0, int(t * 1000), 6, 0.0))

    @api
    def symbol_select(symbol, enable=True):
        return said(ok, term.market(symbol) is not None)

    @api
    def symbols_total():
        return len(term.available)

    @api
    def symbols_get(group=None, **more):
        return said(ok, tuple(x for x in (info(n) for n in sorted(term.available) if group is None or _group(n, group)) if x))

    @api
    def market_book_add(symbol):
        return said(ok, True)

    @api
    def market_book_get(symbol):
        return said(ok, ())

    @api
    def market_book_release(symbol):
        return said(ok, True)

    def bars_of(symbol, timeframe):
        m = term.market(symbol)
        code = int(timeframe)
        if m is None or code not in SECONDS or m.i < 0:
            return None, code
        key = (m.name, code)
        term.asked[key] = term.asked.get(key, 0) + 1
        return m, code

    def given(a):
        return said(ok, a) if len(a) else said((-1, "Terminal: Call failed"), None)

    def last_bar(m, code, moment):
        """the bar a moment lies in; one within a few hours of now is now [ASKED-NOW]: the zone of the author's own clock is not known"""
        first, times = m.starts(code)
        now = int(np.searchsorted(first, m.i, side="right")) - 1
        return now if abs(moment - term.now) <= 14 * H and moment >= term.now - 4 * H else min(int(np.searchsorted(times, int(moment), side="right")) - 1, now)

    @api
    def copy_rates_from_pos(symbol, timeframe, start_pos=0, count=1):
        m, code = bars_of(symbol, timeframe)
        if m is None:
            return said(wrong, None)
        now = last_bar(m, code, term.now)
        return given(m.rates(code, now - int(start_pos) - int(count) + 1, now - int(start_pos) + 1))

    @api
    def copy_rates_from(symbol, timeframe, date_from, count=1):
        m, code = bars_of(symbol, timeframe)
        if m is None:
            return said(wrong, None)
        at = last_bar(m, code, _moment(date_from))
        return given(m.rates(code, at - int(count) + 1, at + 1))

    @api
    def copy_rates_range(symbol, timeframe, date_from, date_to):
        m, code = bars_of(symbol, timeframe)
        if m is None:
            return said(wrong, None)
        lo = int(np.searchsorted(m.starts(code)[1], math.ceil(_moment(date_from)), side="left"))
        return given(m.rates(code, lo, last_bar(m, code, _moment(date_to)) + 1))

    def ticks(m, a, b):
        """two prices of every minute, its opening and its close; of the present one the opening"""
        a, b = max(a, 0), min(b, m.i + 1)
        if b <= a:
            return np.zeros(0, dtype=TICKS)
        x, t = m.part(a, b), m.t[a:b]
        out = np.zeros(2 * (b - a), dtype=TICKS)
        for k, (col, add) in enumerate(((0, 0), (3, 59))):
            out["time"][k::2], out["bid"][k::2], out["ask"][k::2] = t + add, x[:, col], x[:, col + 4]
        out["time_msc"], out["flags"] = out["time"] * 1000, 6
        return out[:-1] if b == m.i + 1 else out

    @api
    def copy_ticks_from(symbol, date_from, count=1000, flags=-1):
        m = term.market(symbol)
        if m is None:
            return said(wrong, None)
        a = int(np.searchsorted(m.t, math.ceil(_moment(date_from)), side="left"))
        return given(ticks(m, a, a + int(count) // 2 + 1)[:int(count)])

    @api
    def copy_ticks_range(symbol, date_from, date_to, flags=-1):
        m = term.market(symbol)
        if m is None:
            return said(wrong, None)
        return given(ticks(m, int(np.searchsorted(m.t, math.ceil(_moment(date_from)), side="left")), int(np.searchsorted(m.t, int(_moment(date_to)), side="right"))))

    def chosen(rows, symbol, group, ticket, magic=None):
        return tuple(r for r in rows if (symbol is None or r.symbol == symbol) and (group is None or _group(r.symbol, group)) and (ticket is None or r.ticket == ticket)
                     and (magic is None or r.magic == magic))

    @api
    def positions_total():
        return len(term.positions)

    @api
    def positions_get(symbol=None, group=None, ticket=None, magic=None):
        return said(ok, chosen([term.position_tuple(p) for p in term.positions.values()], symbol, group, ticket, magic))

    @api
    def orders_total():
        return len(term.orders)

    @api
    def orders_get(symbol=None, group=None, ticket=None, magic=None):
        return said(ok, chosen([term.order_tuple(o) for o in term.orders.values()], symbol, group, ticket, magic))

    def past(rows, moment, date_from, date_to, group, ticket, position):
        if ticket is not None or position is not None:
            return tuple(r for r in rows if (ticket is None or (r.order if hasattr(r, "order") else r.ticket) == ticket) and (position is None or r.position_id == position))
        a, b = _moment(date_from or 0), _moment(date_to) if date_to is not None else term.now
        b = b + 14 * H if abs(b - term.now) <= 14 * H else b
        return tuple(r for r in rows if a <= moment(r) <= b and (group is None or _group(r.symbol, group)))

    @api
    def history_deals_get(date_from=None, date_to=None, group=None, ticket=None, position=None):
        return said(ok, past(term.deals, lambda r: r.time, date_from, date_to, group, ticket, position))

    @api
    def history_orders_get(date_from=None, date_to=None, group=None, ticket=None, position=None):
        return said(ok, past(term.history, lambda r: r.time_done, date_from, date_to, group, ticket, position))

    @api
    def history_deals_total(date_from=None, date_to=None):
        return len(history_deals_get(date_from, date_to))

    @api
    def history_orders_total(date_from=None, date_to=None):
        return len(history_orders_get(date_from, date_to))

    @api
    def order_calc_margin(action, symbol, volume, price):
        m = term.market(symbol)
        return said(ok, round(term.margin_of(m, float(volume), float(price)), 2)) if m is not None else said(wrong, None)

    @api
    def order_calc_profit(action, symbol, volume, price_open, price_close):
        m = term.market(symbol)
        if m is None:
            return said(wrong, None)
        side = 1 if int(action) % 2 == 0 else -1
        return said(ok, round((float(price_close) - float(price_open)) * side * m.lot * float(volume) * term.rate(m.quote), 2))

    def asked(request, more):
        if hasattr(request, "_asdict"):
            request = request._asdict()
        return dict(request or {}, **more)

    def as_tuple(r):
        whole = dict.fromkeys(TradeRequest._fields, 0)
        whole.update(symbol="", comment="", **{k: 0.0 for k in ("volume", "price", "stoplimit", "sl", "tp")})
        whole.update({k: v for k, v in r.items() if k in whole and v is not None})
        return TradeRequest(**whole)

    @api
    def order_check(request=None, **more):
        r = asked(request, more)
        code, _, _, volume, price, comment = term.send(r, only_check=True)
        code = 0 if code == RETCODES["DONE"] else code
        equity, margin = term.equity(), term.margin()
        m = term.market(r.get("symbol")) if r.get("symbol") else None
        if m is not None and volume:
            margin += term.margin_of(m, volume, price)
        return said(ok, OrderCheckResult(code, round(term.balance, 2), round(equity, 2), round(equity - term.balance, 2), round(margin, 2), round(equity - margin, 2),
                                         round(equity / margin * 100, 2) if margin else 0.0, "Done" if code == 0 else comment, as_tuple(r)))

    @api
    def order_send(request=None, **more):
        r = asked(request, more)
        if not r:
            return said(wrong, None)
        try:
            code, deal, order, volume, price, comment = term.send(r)
        except (TypeError, ValueError):
            return said((-2, "Invalid \"request\" argument"), None)
        term.sent["ok" if code == RETCODES["DONE"] else str(code)] = term.sent.get("ok" if code == RETCODES["DONE"] else str(code), 0) + 1
        m = term.market(r.get("symbol")) if r.get("symbol") else None
        bid, ask = m.quote_now() if m is not None and m.i >= 0 else (0.0, 0.0)
        state["request"] += 1
        return said(ok, OrderSendResult(code, deal, order, volume, price, bid, ask, comment, state["request"], 0, as_tuple(r)))

    # names of the package's later releases and of its public wrapper for closing
    @api
    def Buy(symbol, volume, price=None, *, comment=None, ticket=None):      # noqa: N802
        return order_send(action=1, symbol=symbol, volume=volume, type=0, comment=comment or "", position=ticket or 0)

    @api
    def Sell(symbol, volume, price=None, *, comment=None, ticket=None):     # noqa: N802
        return order_send(action=1, symbol=symbol, volume=volume, type=1, comment=comment or "", position=ticket or 0)

    @api
    def Close(symbol, *, comment=None, ticket=None):        # noqa: N802
        found = [p for p in term.positions.values() if p["name"] == symbol and (ticket is None or p["ticket"] == ticket)]
        for p in found:
            order_send(action=1, symbol=symbol, volume=p["volume"], type=1 - p["type"], position=p["ticket"], comment=comment or "")
        return bool(found)

    mt5.__dict__.update(CONSTANTS)
    for kind in (TradePosition, TradeOrder, TradeDeal, AccountInfo, TerminalInfo, SymbolInfo, Tick, TradeRequest, OrderSendResult, OrderCheckResult):
        setattr(mt5, kind.__name__, kind)
    return mt5

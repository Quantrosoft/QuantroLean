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
"""The market, the day and the account that a strategy of a Chinese platform sees (JoinQuant, RiceQuant, MyQuant, QMT, PTrade): the part
their dialects share.

[CHINESE-DAY] Its clock shows Shanghai's session, 9:30-11:30 and 13:00-15:00; the prices are those of a New York session: the morning is
9:30-11:30, the afternoon 14:00-16:00, so "ten minutes before the close" is that. The hours between are in the day's bar and in no minute.
On a day New York shuts at 13:00 the afternoon is 11:30-13:00, stretched.
[CODES] A code stands for one market of the bar folder. An index code is a stock index or the fund that comes nearest, a fund code the
American fund of the same subject (FUNDS: 518880 gold -> GLD, 511880 money -> BIL, 513100 Nasdaq -> QQQ), a future the market of its
product, a share code one of the folder's shares: its number counts through them, so the shares of an index are all different.
[SHARE-PRICES] Shares are bought in lots of 100 of a price of 5 to 100: a price above that is divided by a power of ten (funds: above 10).
Fills are given back at the market's own price and size.
[T+1] A share bought today can be sold tomorrow; funds on foreign markets, gold, bonds and money can be sold at once. An order is filled at the
price of its minute, whole, without slippage; one before the open waits for the open, one after the close is refused. A limit order waits
for its price until the close. A sale needs the shares, a purchase the money (it is cut to what the money buys where the platform does so).
[INDEX-BOUGHT] An order for an index, which no exchange takes, buys it as if it were a fund, one unit at a time.
[NO-LOOK-AHEAD] A question for today's bar gives it as far as the day has come.
[MINUTES] prepare_minutes() writes the minutes of all markets on the Chinese clock into one file that every run maps into its memory.
[COMPANY-FIGURES] No balance sheets: the market value is estimated as 140 times the mean turnover of 63 sessions, as in quantopian_names.py. Any
other figure stops the run with its name; only "greater than 0" is taken to be true of these large companies (noted as assumed)."""
from __future__ import annotations

import datetime as dt
import json
import re
import zlib
from pathlib import Path

import numpy as np

from quantrolean_shims.exchange import session

MORNING, DAY = 120, 240
OPEN, HIGH, LOW, CLOSE, VOLUME = range(5)
TURNOVER_DAYS, CAP_OF_TURNOVER = 63, 140.0
SECTORS = ("XLK XLF XLV XLI XLY XLP XLU XLB XLE XLRE XLC IBB SOXX IYR XBI IYW IYF IYE VGT ARKK SKYY OIH").split()
FUNDS = {}
for fund, numbers in {
        "SPY": "510300 159919 510310 510330 510360 159925 510350 515330 163407 160706 159673 563360 563800 159338",
        "DIA": "510050 510100 510710 510800 513400 510680 159601 563080", "MDY": "510500 159922 512500 159982 510510 510580 512510",
        "IJR": "512100 159845 560010 159629 516300 159633", "IWM": "159915 159952 159949 159977 159948 159967 159783 159781 563300 159531 562310",
        "VGT": "588000 588080 588050 588090 588060 588180 588190 588220", "QQQ": "513100 159941 159632 513300 159501 159696 159660 159509 159659 513110 513870 159513 159655",
        "VOO": "513500 159612 513650 161125", "FXI": "513050 159605 159607 513220 164906 513360", "EWH": "159920 510900 513660 513600 159954 513690 513550 160717 513900 513950 513990 159691",
        "XLC": "513130 513180 159740 513010 513330 512980 159805 159869 516010 159742 513380 513770 513980 159792", "EWG": "513030 159561", "EWQ": "513080", "EWJ": "513520 513880 513000 159866 513800",
        "EWY": "513310", "EPP": "513730 159687 159822", "EEM": "164824 159329 520830", "GLD": "518880 518800 159934 159937 518660 518680 518850 518890 518860 164701 160719 161116",
        "SLV": "161226", "DBA": "159985 159825 159865 516670 516810 516760", "DBC": "159980 161715 165513 160216", "USO": "501018 161129 160723 159981", "XOP": "162411 162719 513350 159518",
        "XLE": "163208 515220 561360 561570 159697 159930", "IEI": "511010 511020 511100", "IEF": "511260 511270 511310 511130", "TLT": "511090", "AGG": "511220 159816 511060",
        "HYG": "511380 511180", "LQD": "511030 511360 511520 159651 159649", "BIL": "511880 511990 511660 511690 511850 511810 511800 511820 511830 511860 511900 511700 159001 159003 159005 511600 511620 511650 511960 511970 511980",
        "IYF": "512880 512000 512900 512070 515010 515020 512570 159841 159842 512640 159993", "XLF": "512800 512820 515290 159887 512700 161723", "XLV": "512010 159929 159938 510660 159837 512120 159828 159883",
        "XBI": "512290 159992 515120 159748 513120 159839 516500 513280 516080 159859", "IBB": "512170 513060 159873 513290 513700 159506", "SOXX": "512480 512760 159995 159801 588200 159813 516640 562590 159560",
        "XLK": "515000 159807 515050 159994 515880 159998 512720 515230 159852 159939 512930 159819 515070 515980 515400 516510", "ICLN": "515790 159857 516160 515030 159806 515700 159875 159863 159790 516090 159864",
        "XLI": "512660 512710 512670 512810 512680 159638 516970 159745 516950 562500 159770 159886 516960", "XLP": "512690 159928 510150 515170 159736 512600 515650 510630 159843", "XLY": "159996 159766 562510 516110 159843 515250 560880",
        "IYR": "512200 159707 159768 515060", "XLB": "512400 515210 516020 516150 159755 159840 516880 159870 159713 516780 159652 512340 561160 159871 516480", "GDX": "517520 159562 517400",
        "XLU": "510880 159611 561560 512890 515180 515080 563020 515100 515300 159905 512580 560150 512530 515890 510810", "GSG": "160416 162211", "IVV": "515800 512990 515090", "VTI": "510210 159903 510090 510010"}.items():
    FUNDS.update(dict.fromkeys(numbers.split(), fund))
AT_ONCE = {"QQQ", "VOO", "FXI", "EWH", "EWG", "EWQ", "EWJ", "EWY", "EPP", "EEM", "GLD", "SLV", "DBA", "DBC", "USO", "XOP", "IEI", "IEF", "TLT", "AGG", "HYG", "LQD", "BIL", "GSG", "DIA"}
INDEXES = {"000300": "US500", "000016": "US30", "000905": "MDY", "000852": "US2000", "399006": "NAS100", "399673": "NAS100", "000688": "VGT", "000001": "VTI", "399001": "VTI", "000985": "VTI", "399106": "VTI", "000906": "US500",
           "399005": "IJR", "399101": "IJR", "399102": "NAS100", "000903": "OEF", "000922": "XLU", "000015": "XLU", "399330": "OEF", "000010": "OEF", "000009": "MDY", "000012": "IEF", "932000": "IJR", "399303": "IJR", "000002": "VTI", "000510": "US500"}
PRODUCTS = {"IF": "US500", "IH": "US30", "IC": "US2000", "IM": "NAS100", "T": "IEF", "TF": "IEI", "TS": "SHY", "TL": "TLT", "AU": "XAUUSD", "AG": "XAGUSD", "SC": "USO", "FU": "USO", "BU": "USO", "LU": "USO", "PG": "UNG",
            "CU": "DBC", "AL": "DBC", "ZN": "DBC", "NI": "DBC", "SN": "DBC", "PB": "DBC", "M": "DBA", "Y": "DBA", "P": "DBA", "C": "DBA", "A": "DBA", "SR": "DBA", "CF": "DBA", "RM": "DBA", "OI": "DBA", "JD": "DBA", "AP": "DBA"}
GOODS = ("XAUUSD", "XAGUSD", "USO", "DBC", "DBA", "UNG", "GSG", "SLV", "GLD", "BNO")
UNITS = {"IF": 300, "IH": 300, "IC": 200, "IM": 200, "T": 10000, "TF": 10000, "TS": 20000, "TL": 10000, "AU": 1000, "AG": 15, "CU": 5, "AL": 5, "ZN": 5, "NI": 1, "SC": 1000, "I": 100, "J": 100, "JM": 60}
SHANGHAI, SHENZHEN = {"XSHG", "SH", "SHSE", "SS", "SSE"}, {"XSHE", "SZ", "SZSE", "SZE"}


class Halt(BaseException):
    """the time of the run is up"""


class NoFigures(NotImplementedError):
    """a question that prices and volumes cannot answer"""


def minute_of(hour: int, minute: int) -> int:
    """the minute of the session: 0 = 9:30, 120 = 11:30 to 13:00, 240 = 15:00; before the open negative, after the close above 240"""
    t = hour * 60 + minute
    return t - 570 if t <= 690 else MORNING if t < 780 else MORNING + t - 780


def clock_of(k: int, afternoon: bool = False) -> tuple:
    t = 570 + k if k < MORNING or k == MORNING and not afternoon else 780 + k - MORNING
    return t // 60, t % 60


CLOCK = np.array([60 * h + m for h, m in map(clock_of, range(DAY + 1))], "timedelta64[m]").astype("timedelta64[ns]")


class Code:
    """a code of the platform and the market that stands for it"""
    __slots__ = ("text", "digits", "place", "kind", "market", "scale", "at_once", "units", "product", "paper")

    def __repr__(self):
        return self.text


class Paper:
    """one market: its days and, once somebody asks, its minutes on the Chinese clock"""

    def __init__(self, board, name):
        self.board, self.name, self.day = board, name, board.file[name]
        self._minutes = None
        closes = self.day[:, CLOSE]
        known = np.flatnonzero((closes > 0) & (self.day[:, VOLUME] > 0))
        self.first = int(known[0]) if len(known) and known[0] > 20 else 0       # listed later than the first day of the file

    def minutes(self) -> np.ndarray:
        """(sessions, 240, 5): a minute without a trade repeats the last price with volume 0"""
        if self._minutes is None:
            row = self.board.table_rows.get(self.name)
            self._minutes = self.board.read_minutes(self) if row is None else self.board.table[row]
        return self._minutes


class Position:
    def __init__(self, code, side, at):
        self.code, self.side, self.total, self.today, self.cost, self.began, self.last, self.paid = code, side, 0.0, 0.0, 0.0, at, at, 0.0

    @property
    def free(self) -> float:
        return self.total if self.code.at_once else self.total - self.today


class Order:
    """what became of an order: status new, held, filled, canceled, rejected"""
    count = 0

    def __init__(self, code, amount, side, limit, at):
        Order.count += 1
        self.number, self.code, self.amount, self.side, self.limit, self.at, self.status = Order.count, code, amount, side, limit, at, "new"
        self.filled, self.price, self.fee, self.reason, self.sent = 0.0, 0.0, 0.0, "", (0, 0)

    @property
    def buys(self) -> bool:
        return (self.amount > 0) == (self.side == "long")


class Board:
    """the exchange, the clock and the account of one run"""
    HELD_TABLES = 90

    def __init__(self, bars: Path, daily: Path, cash: float = 1_000_000.0, lead: int = 252, last=None):
        self.bars, self.file = Path(bars), {}
        with np.load(daily) as z:
            stamps = z["_sessions"].astype("datetime64[ns]").astype("datetime64[D]")
            self.names = [n for n in z.files if n != "_sessions"]
            self.file = {n: z[n] for n in self.names}
        self.dates = [d.astype(object) for d in stamps]
        self.sessions = [session(d) or (dt.datetime(d.year, d.month, d.day, 14, 30, tzinfo=dt.timezone.utc).timestamp(),) * 2 for d in self.dates]
        self.stamps = np.array([np.datetime64(d, "ns") for d in self.dates])
        lists = (self.bars / "funds.txt", self.bars.parent / self.bars.name.removesuffix("_hist") / "funds.txt")
        funds = set(next((p.read_text() for p in lists if p.exists()), "").split())
        self.shares = [n for n in self.names if n not in funds and re.fullmatch("[A-Z]{1,5}", n) and n != "VIX"]
        self.share_at = {n: i for i, n in enumerate(self.shares)}
        self.table, self.table_rows = None, {}
        self.codes, self.papers, self._recent = {}, {}, []
        self.last, self.first_cash, self.stop_at = len(self.dates) if last is None else last, float(cash), lambda: False
        self._dollars = self._caps = None
        self._places()
        self.begin(lead)

    def begin(self, lead: int) -> None:
        """the account and the clock of a run that starts after lead sessions"""
        self.lead, self.lacking = min(lead, len(self.dates) - 1), 0
        self.s, self.k, self.now = self.lead, -30, dt.datetime.combine(self.dates[self.lead], dt.time(9, 0))
        self.cash = self.first_cash
        self.positions, self.pending, self.orders, self.fills = {}, [], [], {}
        self.fees = {"stock": (0.0003, 0.0003, 0.001, 5.0), "fund": (0.0003, 0.0003, 0.0, 5.0), "index": (0.0, 0.0, 0.0, 0.0), "future": (0.000023, 0.000023, 0.0, 0.0)}
        self.margin, self.cut_to_money = 0.15, True
        self.values, self.worst, self.assumed, self.refused = [], [], {}, {}

    # the calendar
    def _places(self):
        """each session's place in its month, quarter and week, from the front and from the back"""
        self.place = {}
        for name, key in (("month", lambda d: (d.year, d.month)), ("quarter", lambda d: (d.year, (d.month - 1) // 3)), ("week", lambda d: d.isocalendar()[:2])):
            groups: dict = {}
            for i, d in enumerate(self.dates):
                groups.setdefault(key(d), []).append(i)
            self.place[name] = {i: (n + 1, n - len(g)) for g in groups.values() for n, i in enumerate(g)}

    def at(self, day) -> int:
        """the last session on or before a day, -1 without one"""
        return int(np.searchsorted(self.stamps, np.datetime64(day, "ns"), "right")) - 1

    def move(self, s: int, hour: int, minute: int) -> None:
        if self.stop_at():
            raise Halt()
        if s != self.s:
            for p in self.positions.values():
                p.today = 0.0
        before, self.s, self.k = (self.s, self.k), s, minute_of(hour, minute)
        self.now = dt.datetime.combine(self.dates[s], dt.time(hour, minute))
        if self.pending and before != (self.s, self.k):
            self.look_at_pending(before)

    # codes
    def find(self, text) -> Code:
        """[CODES]"""
        c = self.codes.get(text)
        if c is None:
            c = self.codes[text] = self._code(str(text))
        return c

    def _code(self, text: str) -> Code:
        c, words = Code(), [w for w in re.split("[^A-Z0-9]+", text.upper()) if w]
        c.text, c.units, c.product, c.at_once = text, 1.0, "", True
        number = next((m[0] for w in words for m in [re.search(r"(?<!\d)\d{6}(?!\d)", w)] if m), None)
        places = [w for w in words if w in SHANGHAI | SHENZHEN | {"OF", "BJ", "BSE"}] or [w[:2] for w in words if re.match(r"(SH|SZ)\d{6}$", w)]
        if number and not re.match(r"[A-Z]{1,2}\d", next(w for w in words if number in w)) or number and places:
            c.digits, c.place = number, "SH" if places and places[0] in SHANGHAI else "SZ" if places and places[0] in SHENZHEN else "BJ" if places and places[0] in ("BJ", "BSE") else "SH" if number[0] in "569" else "SZ"
            if c.place == "SH" and number[:3] == "000" or number[:3] == "399" or number[:2] in ("93", "95", "98", "88") and c.place == "SH" or number[:3] in ("801", "850", "851", "899"):
                c.kind, c.market = "index", INDEXES.get(number) or self._one(SECTORS, number)
            elif number[0] == "5" or number[:2] in ("15", "16", "18") or "OF" in places:
                c.kind, c.market = "fund", FUNDS.get(number) or self._one(SECTORS, number)
                c.at_once = c.market in AT_ONCE
            elif number[:2] in ("11", "12", "13", "20", "10", "01"):
                c.kind, c.market = "fund", "HYG" if number[:2] in ("11", "12") else "BIL"
            else:
                c.kind, c.market, c.at_once = "stock", self.shares[int(number) % len(self.shares)], False
        else:
            word = next((w for w in words if re.fullmatch(r"[A-Z]{1,2}\d{2,4}", w)), None) or next((w for w in words if re.fullmatch("[A-Z]{1,2}", w)), None)
            if word is None and re.fullmatch(r"\W*[A-Z_]*(?:SYMBOL|CODE|STOCK)[A-Z_]*\W*", text.upper()):
                return self._code("510300.SH")     # a template: its user writes the code there
            if word is None:
                raise ValueError(f"{text!r} is no code of a Chinese exchange")
            c.digits, c.place, c.kind, c.product = word, "FUT", "future", re.match("[A-Z]+", word)[0]
            c.market, c.units = PRODUCTS.get(c.product) or self._one(GOODS, c.product), float(UNITS.get(c.product, 10))
        if c.market not in self.file:
            c.market = "SPY" if "SPY" in self.file else self.names[0]
        if c.market not in self.papers:
            self.papers[c.market] = Paper(self, c.market)
        c.paper = self.papers[c.market]
        top, first, c.scale = 10.0 if c.kind == "fund" else 100.0, float(c.paper.day[max(c.paper.first, 0), CLOSE]), 1.0
        while c.kind in ("stock", "fund") and first / c.scale >= top:
            c.scale *= 10.0
        return c

    @staticmethod
    def _one(some, word):
        return some[zlib.crc32(word.encode()) % len(some)]

    def number_of(self, share: str, base: int) -> str:
        """the code of a share among the numbers from base on"""
        n = len(self.shares)
        return f"{base + (self.shares.index(share) - base) % n:06d}"

    def ranked(self, s=None) -> list:
        """the shares by their turnover of the last 63 sessions before a session, largest first; those not listed yet are left out"""
        s = self.s if s is None else s
        d = self.dollars()[s]
        return [self.shares[i] for i in np.argsort(-d, kind="stable") if d[i] > 0]

    def dollars(self) -> np.ndarray:
        """mean turnover of the sessions before each session (sessions, shares)"""
        if self._dollars is None:
            d = np.array([self.file[n][:, CLOSE] * self.file[n][:, VOLUME] for n in self.shares]).T
            run = np.vstack([np.zeros((1, d.shape[1])), np.cumsum(np.nan_to_num(d), axis=0)])
            i = np.arange(len(d))
            a = np.maximum(i - TURNOVER_DAYS, 0)
            self._dollars = (run[i] - run[a]) / np.maximum(i - a, 1)[:, None]
            self._dollars[0] = self._dollars[1]
            for j, n in enumerate(self.shares):
                self._dollars[: Paper(self, n).first + 1, j] = 0.0
        return self._dollars

    def market_value(self, code: Code, s=None) -> float:
        """[COMPANY-FIGURES]"""
        return float(self.market_values(code, self.s if s is None else s))

    def market_values(self, code: Code, sessions):
        i = self.share_at.get(code.market)
        return self.dollars()[sessions, i] * CAP_OF_TURNOVER if i is not None else np.full(np.shape(sessions), np.nan)

    # prices, in the program's own scale
    def read_minutes(self, paper) -> np.ndarray:
        self._recent.append(paper)
        if len(self._recent) > self.HELD_TABLES:
            self._recent.pop(0)._minutes = None
        return self.minutes_from(self.bars / f"{paper.name}_1m.npz")

    def minutes_from(self, file) -> np.ndarray:
        with np.load(file) as z:
            t = z["time"]
            t = t.astype("datetime64[s]").astype("int64") if t.dtype.kind == "M" else t if len(t) and t[-1] < 10 ** 11 else t // 10 ** 9
            opens = np.array([a for a, _ in self.sessions], "int64")
            shuts = np.array([b for _, b in self.sessions], "int64")
            day = np.searchsorted(opens, t, "right") - 1
            good = (day >= 0) & (t < shuts[np.maximum(day, 0)])
            t, day = t[good], day[good]
            i = (t - opens[day]) // 60
            short = shuts[day] - opens[day] < 20000
            k = np.where(i < MORNING, i, np.where(short, MORNING + ((i - MORNING) * 4) // 3, np.where(i >= 270, i - 150, -1)))
            keep = (k >= 0) & (k < DAY)
            out = np.full((len(opens) * DAY, 5), np.nan, "float32")
            place = (day * DAY + k)[keep]
            for j, n in enumerate("ohlcv"):
                out[place, j] = z[n][good][keep]
        have = np.isfinite(out[:, CLOSE])
        before = np.maximum.accumulate(np.where(have, np.arange(len(out)), 0))
        close = out[before, CLOSE]
        for j in (OPEN, HIGH, LOW, CLOSE):
            out[~have, j] = close[~have]
        out[~have, VOLUME] = 0.0
        return out.reshape(len(opens), DAY, 5)

    def listed(self, code: Code, s=None) -> bool:
        return (self.s if s is None else s) >= code.paper.first and self.price(code, s, 0) > 0

    def price(self, code: Code, s=None, k=None) -> float:
        """the last price known at a minute; before the open yesterday's close"""
        s, k = self.s if s is None else s, self.k if k is None else k
        day = code.paper.day
        px = day[max(s - 1, 0), CLOSE] if k < 0 else day[s, OPEN] if k == 0 else day[s, CLOSE] if k >= DAY else code.paper.minutes()[s, k - 1, CLOSE]
        return round(float(px), 5) / code.scale

    def today(self, code: Code) -> np.ndarray:
        """[NO-LOOK-AHEAD] today's bar so far: open, high, low, last, volume"""
        s, k = self.s, self.k
        if k >= DAY:
            row = code.paper.day[s].astype(float)
        elif k <= 0:        # before the open yesterday's close, at the open its price
            row = np.array([self.price(code) * code.scale] * 4 + [0.0])
        else:
            m = code.paper.minutes()[s, :k]
            row = np.array([code.paper.day[s, OPEN], m[:, HIGH].max(), m[:, LOW].min(), m[-1, CLOSE], m[:, VOLUME].sum()], float)
        return row * np.array([1 / code.scale] * 4 + [code.scale])

    def days(self, code: Code, first: int, last: int, now: bool = False) -> tuple:
        """(session numbers, bars) of the sessions first..last - 1, of today only as much as has happened (now), none before its first day"""
        last = min(last, self.s + (1 if self.k >= DAY else 0))
        first = max(first, code.paper.first)
        rows = code.paper.day[first:last] * np.array([1 / code.scale] * 4 + [code.scale])
        at = np.arange(first, max(first, last))
        if now and self.k < DAY and self.s >= code.paper.first:
            rows, at = np.vstack([rows, self.today(code)]), np.append(at, self.s)
        return at, rows

    def minutes(self, code: Code, count: int, size: int = 1, now: bool = False, until=None) -> tuple:
        """(session, minute of the end) and bars of the last count bars of size minutes up to now"""
        end = self.s * DAY + min(max(self.k, 0), DAY) if until is None else until
        flat = code.paper.minutes().reshape(-1, 5)
        whole = end // size * size
        first = max(whole - count * size, code.paper.first * DAY)
        m = flat[first:whole].reshape(-1, size, 5).astype(float)
        out = np.column_stack([m[:, 0, OPEN], m[:, :, HIGH].max(1), m[:, :, LOW].min(1), m[:, -1, CLOSE], m[:, :, VOLUME].sum(1)]) if len(m) else np.empty((0, 5))
        at = np.arange(first + size, whole + 1, size)
        if now and end > whole:
            r = flat[whole:end].astype(float)
            out, at = np.vstack([out, [r[0, OPEN], r[:, HIGH].max(), r[:, LOW].min(), r[-1, CLOSE], r[:, VOLUME].sum()]])[-count:], np.append(at, end)[-count:]
        return at, out * np.array([1 / code.scale] * 4 + [code.scale])

    def moment(self, at: int) -> dt.datetime:
        """the Chinese time of the end of a minute counted from the first session"""
        s, k = divmod(at - 1, DAY)
        return dt.datetime.combine(self.dates[s], dt.time(*clock_of(k + 1)))

    def moments(self, at) -> np.ndarray:
        """moment() of many"""
        s, k = np.divmod(np.asarray(at, "int64") - 1, DAY)
        return self.stamps[s] + CLOCK[k + 1]

    def epoch(self, s=None, k=None) -> int:
        """the real time of a minute"""
        s, k = self.s if s is None else s, min(max(self.k if k is None else k, 0), DAY)
        a, b = self.sessions[s]
        return int(a + 60 * k if k <= MORNING else b - (DAY - k) * (60 if b - a > 20000 else 45))

    def map_minutes(self, file) -> None:
        """[MINUTES]"""
        names = json.loads(Path(str(file) + ".json").read_text(encoding="utf-8"))
        if names["sessions"] != [str(self.dates[0]), str(self.dates[-1]), len(self.dates)]:
            raise ValueError(f"{file} holds other sessions than the file of days")
        self.table, self.table_rows = np.load(file, mmap_mode="r"), {n: i for i, n in enumerate(names["markets"])}

    # the account
    def value_of(self, p: Position, px=None) -> float:
        px = self.price(p.code) if px is None else px
        if p.code.kind == "future":
            return (px - p.cost) * p.total * p.code.units * (1 if p.side == "long" else -1)
        return px * p.total

    @property
    def locked(self) -> float:
        return sum(self.price(p.code) * p.total * p.code.units * self.margin for p in self.positions.values() if p.code.kind == "future")

    @property
    def total(self) -> float:
        return self.cash + sum(self.value_of(p) for p in self.positions.values())

    @property
    def available(self) -> float:
        futures = sum(self.value_of(p) for p in self.positions.values() if p.code.kind == "future")
        waiting = sum((o.limit or self.price(o.code)) * o.amount for o in self.pending if o.buys and o.code.kind != "future")
        return max(0.0, self.cash + futures - self.locked - waiting)

    def held(self, code, side="long") -> Position | None:
        return self.positions.get((code.text, side))

    @staticmethod
    def lot(code: Code) -> int:
        return 1 if code.kind in ("future", "index") else 10 if code.digits[:2] in ("11", "12") else 100

    def refuse(self, why: str) -> None:
        self.refused[why] = self.refused.get(why, 0) + 1

    def send(self, code: Code, amount: float, side: str = "long", limit=None) -> Order | None:
        """an order for more (amount > 0) or less of a side; None where the platform takes none"""
        why = None
        if side != "long" and code.kind != "future":
            why = "a share cannot be sold short"
        elif self.k > DAY:
            why = "after the close"
        elif not self.listed(code):
            why = "not listed yet"
        else:
            lot, p = self.lot(code), self.held(code, side)
            if amount > 0:
                amount = int(amount + 1e-6) // lot * lot
            else:
                free = p.free if p else 0.0
                amount = -min(-amount, free)
                if -amount < free - 1e-9:
                    amount = -(int(-amount + 1e-6) // lot * lot)
            if not amount:
                why = "less than a lot, or nothing that can be sold"
        if why:
            self.refuse(why)
            return None
        o = Order(code, float(amount), side, float(limit) if limit else None, self.now)
        o.sent = self.s, max(self.k, 0)
        self.orders.append(o)
        if self.k < 0 or limit and not self._reached(o, self.price(code)):
            o.status = "held"
            self.pending.append(o)
        else:
            self._fill(o, self.price(code), self.s, self.k)
        return o

    @staticmethod
    def _reached(o: Order, px: float) -> bool:
        return px <= o.limit + 1e-9 if o.buys else px >= o.limit - 1e-9

    def look_at_pending(self, before) -> None:
        """the held orders after the clock moved from before to now"""
        for o in list(self.pending):
            s, k0 = o.sent
            end = DAY if self.s > s else min(self.k, DAY)
            if end < 0 or o.status != "held":
                continue
            if o.limit is None:
                self._fill(o, self.price(o.code, s, 0), s, 0)
            else:
                px, a, b = self.price(o.code, s, k0), k0, end
                if self._reached(o, px):
                    self._fill(o, px, s, k0)
                elif b > a:
                    m = o.code.paper.minutes()[s, a:b] / o.code.scale
                    hit = np.flatnonzero(m[:, LOW] < o.limit if o.buys else m[:, HIGH] > o.limit)
                    if len(hit):
                        first = float(m[hit[0], OPEN])
                        self._fill(o, first if self._reached(o, first) else o.limit, s, a + int(hit[0]))
                    else:
                        o.sent = s, b
            if o.status == "held" and (self.s > s or self.k >= DAY):
                o.status, o.reason = "canceled", "the day is over"
            if o.status != "held" and o in self.pending:
                self.pending.remove(o)

    def cancel(self, o: Order) -> bool:
        if o not in self.pending:
            return False
        self.pending.remove(o)
        o.status = "canceled"
        return True

    def _fill(self, o: Order, px: float, s: int, k: int) -> None:
        c, (buy, sell, tax, least) = o.code, self.fees["stock" if o.code.kind == "stock" else "future" if o.code.kind == "future" else "fund"]
        opens, amount = o.amount > 0, abs(o.amount)
        if not px > 0:
            o.status, o.reason = "rejected", "no price"
            return
        rate = buy if opens else sell + tax
        if opens:
            if o in self.pending:
                self.pending.remove(o)
            each = px * (c.units * self.margin if c.kind == "future" else 1.0 + rate)
            if each * amount > self.available + 1e-6:
                can = int((self.available - least) / each) // self.lot(c) * self.lot(c)
                if can <= 0 or not self.cut_to_money:
                    o.status, o.reason = "rejected", "not enough money"
                    self.refuse(o.reason)
                    return
                amount = float(can)
        fee = max(least, px * amount * c.units * rate) if rate or least else 0.0
        key = (c.text, o.side)
        p = self.positions.get(key)
        if p is None:
            p = self.positions[key] = Position(c, o.side, self.now)
        if opens:
            p.cost = (p.cost * p.total + px * amount) / (p.total + amount)
            p.total, p.today = p.total + amount, p.today + amount
            self.cash -= fee + (0.0 if c.kind == "future" else px * amount)
        else:
            self.cash += (px - p.cost) * amount * c.units * (1 if o.side == "long" else -1) - fee if c.kind == "future" else px * amount - fee
            p.total -= amount
            p.today = min(p.today, p.total)
            if p.total < 1e-9:
                del self.positions[key]
        p.last = self.now
        o.status, o.filled, o.price, o.fee = "filled", amount, px, fee
        signed = amount * c.units / c.scale * (1 if o.buys else -1)
        self.fills.setdefault((c.text, o.side), []).append((self.epoch(s, k), signed, px * c.scale, fee))

    def end_of_day(self) -> None:
        """the account at the close, and at the day's worst prices of what was held over night"""
        now = self.total
        low = self.cash
        for p in self.positions.values():
            row = p.code.paper.day[self.s] / p.code.scale
            worst = row[LOW] if p.side == "long" else row[HIGH]
            px = float(worst) if p.today == 0 else self.price(p.code)
            low += self.value_of(p, px)
        self.values.append((self.s, now))
        self.worst.append(min(low, now))


def prepare_minutes(bars, daily, out) -> int:
    """[MINUTES] the file of the minutes and beside it, as .json, whose they are"""
    b = Board(Path(bars), Path(daily))
    names = [n for n in b.names if (b.bars / f"{n}_1m.npz").exists()]
    part = str(out) + ".part.npy"
    table = np.lib.format.open_memmap(part, "w+", "float32", (len(names), len(b.dates), DAY, 5))
    for i, n in enumerate(names):
        table[i] = b.minutes_from(b.bars / f"{n}_1m.npz")
    table.flush()
    del table
    Path(part).replace(out)
    Path(str(out) + ".json").write_text(json.dumps({"sessions": [str(b.dates[0]), str(b.dates[-1]), len(b.dates)], "markets": names}), encoding="utf-8")
    return len(names)

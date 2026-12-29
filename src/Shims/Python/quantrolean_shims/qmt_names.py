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
"""The names of QMT's built-in Python (init and handlebar with ContextInfo, passorder, get_trade_detail_data) on china.py. What it shares with
JoinQuant is joinquant_names.py's.

[MAIN-CHART] A strategy sits on a chart; its code is MAIN, the CSI 300 index, and its bars are days unless the strategy asks for shorter ones or
looks at the time of day, then minutes; a date written out with its hour is no such look.
[BAR-OF-THE-DAY] handlebar of a day is called one minute before the close with the day as far as it has come; its orders are filled then.
[LAST-BAR] Every bar is the last one when it is called, as it is live: is_last_bar() is true."""
from __future__ import annotations

import datetime as dt
import functools
import re
import sys
import types

import numpy as np
import pandas as pd

from quantrolean_shims import china
from quantrolean_shims import joinquant_names as jq
from quantrolean_shims.china import CLOSE, DAY, HIGH, LOW, MORNING, OPEN, VOLUME
from quantrolean_shims.old_zipline import Panel

BAR = DAY - 1
MAIN = ("000300", "SH")
SECTORS = {"300": "000300", "50": "000016", "500": "000905", "1000": "000852"}
STATES = {"new": 50, "held": 50, "filled": 56, "canceled": 54, "rejected": 57}


def own(code: str) -> str:
    return code.replace(".XSHG", ".SH").replace(".XSHE", ".SZ")


def codes_of(x) -> list:
    return [x] if isinstance(x, str) else [str(c) for c in x]


def unit_of(period) -> str:
    low = str(period or "follow").lower()
    if low == "follow":
        return "1m" if jq.RUN[0].frequency == "minute" else "1d"
    return "1m" if low == "tick" else low


def bars_of(code, period, count, start="", end="") -> tuple:
    b, unit = jq.RUN[0].board, unit_of(period)
    first, last = (jq.day_of(str(x)[:8]) if str(x or "").strip() else None for x in (start, end))
    many = None if count is None or int(count) <= 0 else int(count)
    if many is None and first is None:
        many = 1
    if last is not None and last.date() >= b.now.date():
        last = None
    return jq.bars_of(code, unit, count=many, start=first if many is None else None, end=last, now=b.k > 0)


FIELDS = {"preclose": "pre_close", "quoter": "close", "lastprice": "close", "lastclose": "pre_close", "settle": "close", "settelementprice": "close", "openinterest": "open_interest", "openint": "open_interest", "suspendflag": "paused", "price": "close"}


@functools.lru_cache(4096)
def written(stamps: bytes, words: str) -> pd.Index:
    return pd.Index([t.strftime(words) for t in np.frombuffer(stamps, "datetime64[s]").astype(object)], dtype=object)


def values_of(code, fields, period, count, start="", end="") -> tuple:
    """(moments, the values of each field)"""
    stamps, rows, prev = bars_of(code, period, count, start, end)
    return stamps.astype("datetime64[s]"), jq.columns(rows, prev, [FIELDS.get(f.lower(), f) if f not in ("time", "stime") else "close" for f in fields])


def frame(code, fields, period, count, start="", end="", words="%Y%m%d%H%M%S") -> pd.DataFrame:
    """a list of shares asks for the same moments again and again: `written` keeps their words"""
    names = list(fields) or ["open", "high", "low", "close", "volume", "amount"]
    stamps, values = values_of(code, names, period, count, start, end)
    index = written(stamps.tobytes(), "%Y%m%d" if jq.unit_of(unit_of(period))[1] != "m" else words)
    own_ = {"time": stamps.astype(np.int64) * 1000 - 28_800_000, "stime": index}
    return pd.DataFrame({n: own_.get(n, v) for n, v in zip(names, values)}, index=index, columns=names)


class Info:
    """ContextInfo, and whatever the strategy keeps in it"""

    def __init__(self, run):
        self._run_board, self._universe = run.board, []
        self.stockcode, self.market, self.stockcode_in_rzrk = MAIN[0], MAIN[1], MAIN[0]
        self.capital, self.do_back_test, self.benchmark, self.dividend_type, self.refresh_rate = run.board.first_cash, True, "000300.SH", "front", 5000
        self.start, self.end = f"{run.board.dates[run.board.lead]} 00:00:00", f"{run.board.dates[run.board.last - 1]} 00:00:00"
        self.accID = self.accid = self.accountid = self.accountID = "demo"
        self.request_id, self.time_tick_size, self.data_info_level = "1", 10 ** 6, 1

    period = property(lambda s: unit_of("follow"))

    @property
    def barpos(self):
        b, run = self._run_board, jq.RUN[0]
        return b.s if run.frequency == "day" else b.s * DAY + max(min(b.k, DAY), 1) - 1

    def is_last_bar(self):
        return True
    is_new_bar = is_last_bar

    def is_suspended_stock(self, code, *args):
        return not self._run_board.listed(self._run_board.find(code))

    def get_bar_timetag(self, index):
        b, run = self._run_board, jq.RUN[0]
        index = int(index)
        t = dt.datetime.combine(b.dates[max(min(index, len(b.dates) - 1), 0)], dt.time()) if run.frequency == "day" else b.moment(max(index, 0) + 1)
        return int(t.replace(tzinfo=dt.timezone.utc).timestamp() * 1000) - 28_800_000

    def get_tick_timetag(self):
        return int(self._run_board.now.replace(tzinfo=dt.timezone.utc).timestamp() * 1000) - 28_800_000

    def get_net_value(self, index=-1):
        b = self._run_board
        some = b.values[:max(int(index) - b.lead + 1, 0)] if int(index) >= 0 and jq.RUN[0].frequency == "day" else b.values
        return some[-1][1] / b.first_cash if some else 1.0

    def get_date_location(self, date):
        return max(self._run_board.at(jq.day_of(date).date()), 0)

    # codes
    def set_universe(self, codes):
        self._universe = codes_of(codes)

    def get_sector_list(self, *args):
        return ["A", "ETF"]

    def get_universe(self):
        return list(self._universe)

    def get_stock_list_in_sector(self, sectorname, *args):
        word = str(sectorname)
        digits = next((v for k, v in sorted(SECTORS.items(), key=lambda x: -len(x[0])) if re.search(rf"(?<!\d){k}(?!\d)", word)), None)
        if digits:
            return [own(c) for c in jq.get_index_stocks(digits)]
        if re.search("ETF|etf|" + chr(0x57FA) + chr(0x91D1), word):
            return [own(c) for c in jq.get_all_securities(["etf"]).index]
        whole = chr(0x5168) not in word and re.search("|".join((chr(0x521B) + chr(0x4E1A), chr(0x79D1) + chr(0x521B))), word)       # the growth board, the science board
        if whole:
            return [own(c) for c in jq.get_index_stocks("399102" if chr(0x521B) + chr(0x4E1A) in word else "000688")]
        if re.search("A" + chr(0x80A1) + "|" + chr(0x4E0A) + "|" + chr(0x6DF1) + "|" + chr(0x6CAA), word):
            return [own(c) for c in jq.get_all_securities(["stock"]).index]
        return [own(c) for c in jq.grouped(word)]

    def get_sector(self, sector, *args):
        return [own(c) for c in jq.get_index_stocks(sector)]

    def get_industry(self, industry, *args):
        return [own(c) for c in jq.grouped(industry)]

    def get_weight_in_index(self, indexcode, stockcode):
        some = self.get_sector(indexcode)
        return 100.0 / len(some) if stockcode in some else 0.0

    def get_stock_name(self, code):
        return jq.name_of(self._run_board.find(code))

    def get_open_date(self, code):
        return int(f"{jq.info_of(code).start_date:%Y%m%d}")

    def get_stock_type(self, code):
        return {"stock": "stock", "fund": "etf", "index": "index", "future": "future"}[self._run_board.find(code).kind]

    def get_contract_multiplier(self, code):
        return self._run_board.find(code).units

    def get_main_contract(self, codemarket, *args):
        return codemarket

    def get_instrumentdetail(self, code, *args):
        b = self._run_board
        c = b.find(code)
        before, shares = jq.before(b, c), b.market_value(c) / max(jq.before(b, c), 0.01) if c.kind == "stock" else 1e10
        return jq_row(ExchangeID=code.rpartition(".")[2], InstrumentID=c.digits, InstrumentName=jq.name_of(c), ProductID=c.product, OpenDate=self.get_open_date(code), ExpireDate=99999999, PreClose=before, SettlementPrice=before, UpStopPrice=round(before * 1.1, 2),
                      DownStopPrice=round(before * 0.9, 2), FloatVolumn=shares, TotalVolumn=shares, FloatVolume=shares, TotalVolume=shares, PriceTick=0.01, VolumeMultiple=c.units, InstrumentStatus=0, IsTrading=True, LongMarginRatio=b.margin, ShortMarginRatio=b.margin)
    get_instrument_detail = get_instrumentdetail

    # prices
    def get_market_data(self, fields, stock_code=(), start_time="", end_time="", skip_paused=True, period="follow", dividend_type="follow", count=-1, *args):
        fields, codes = codes_of(fields), codes_of(stock_code) if stock_code else [f"{self.stockcode}.{self.market}"]
        daily = jq.unit_of(unit_of(period))[1] != "m"
        parts = {c: frame(c, fields, period, count, start_time, end_time) for c in codes}
        single = not start_time and not end_time and int(count) in (-1, 1) or all(len(p) == 1 for p in parts.values()) and int(count) == 1
        if len(codes) == 1:
            t = parts[codes[0]]
            if single:
                return (float(t[fields[0]].iloc[-1]) if len(t) else -1) if len(fields) == 1 else t.iloc[-1] if len(t) else pd.Series(dtype=float)
            t.index = pd.Index(t.index) if daily else t.index
            return t
        if single:
            return pd.DataFrame({c: p.iloc[-1] for c, p in parts.items() if len(p)}).T.reindex(codes)
        return Panel(parts)

    def get_market_data_ex(self, fields=(), stock_code=(), period="follow", start_time="", end_time="", count=-1, dividend_type="follow", fill_data=True, subscribe=True, *args, **kwargs):
        codes = codes_of(kwargs.get("stock_list", stock_code)) or [f"{self.stockcode}.{self.market}"]
        if int(count) < 0 and not start_time:
            start_time = "20180102"
        return {c: frame(c, codes_of(fields) if fields else [], period, count, start_time, end_time) for c in codes}
    get_market_data_ex_ori = get_local_data = get_market_data_ex

    def get_history_data(self, len, period, field, dividend_type=0, skip_paused=True, *args):  # noqa: A002 - its name there
        return {c: np.asarray(values_of(c, [field], period, len)[1][0]).tolist() for c in self._universe or [f"{self.stockcode}.{self.market}"]}

    def get_close_price(self, market, code, timetag=None, *args):
        return frame(f"{code}.{market}" if market else code, ["close"], "1d", 1)["close"].iloc[-1]

    def get_full_tick(self, stock_code=(), *args):
        b = self._run_board
        out = {}
        for code in codes_of(stock_code) if stock_code else [f"{self.stockcode}.{self.market}"]:
            c = b.find(code)
            row, px = b.today(c), b.price(c)
            out[code] = jq_row(timetag=b.now.strftime("%Y%m%d %H:%M:%S"), lastPrice=px, open=float(row[OPEN]), high=float(row[HIGH]), low=float(row[LOW]), lastClose=jq.before(b, c), amount=float(row[VOLUME] * px), volume=float(row[VOLUME]), pvolume=float(row[VOLUME]),
                               stockStatus=3, openInt=13, settlementPrice=0.0, lastSettlementPrice=0.0, askPrice=[px] * 5, bidPrice=[px] * 5, askVol=[10 ** 5] * 5, bidVol=[10 ** 5] * 5)
        return out

    def get_last_volume(self, code):
        return self.get_instrumentdetail(code)["FloatVolumn"]
    get_total_share = get_last_volume

    def get_trading_dates(self, stockcode="", start_date="", end_date="", count=-1, period="1d", *args):
        b = self._run_board
        end = jq.day_of(end_date) if end_date else None
        some = jq.get_trade_days(end_date=end, count=int(count)) if int(count) > 0 else jq.get_trade_days(jq.day_of(start_date) if start_date else b.dates[0], end)
        return [f"{d:%Y%m%d}" for d in some]

    def get_divid_factors(self, *args):
        return {}

    # settings
    def set_commission(self, commission_type=0, commissions=0, *args):
        some = commissions if isinstance(commissions, (list, tuple)) else commission_type if isinstance(commission_type, (list, tuple)) else [0, 0.001, commissions or 0.0003, commissions or 0.0003, 0, 5]
        if len(some) >= 6 and all(isinstance(x, (int, float)) for x in some):
            self._run_board.fees.update(stock=(some[0] + some[2], some[3], some[1], some[5]), fund=(some[2], some[3], 0.0, some[5]))

    def run_time(self, funcName, period, startTime="", market="SH", *args):  # noqa: N803
        run = jq.RUN[0]
        m = re.match(r"(\d*)\s*n?\s*([A-Za-z]+)", str(period).replace("n", "", 1) if re.match(r"\d*n[A-Z]", str(period)) else str(period))
        n, word = int(m[1] or 1), m[2].lower()
        at = re.search(r"(\d{1,2}):(\d{2})", str(startTime))
        first = china.minute_of(int(at[1]), int(at[2])) if at else 0
        run.tasks.append(types.SimpleNamespace(call=funcName, first=first, every=0 if "day" in word else n * 60 if "hour" in word else n if "min" in word else 1))

    def schedule_run(self, func, time_point="", repeat_times=0, interval=None, name="", *args):
        run, digits = jq.RUN[0], re.sub(r"\D", "", str(time_point))
        first = china.minute_of(int(digits[8:10]), int(digits[10:12])) if len(digits) >= 12 else 0
        run.tasks.append(types.SimpleNamespace(call=func, first=max(first, 0), every=max(round(interval.total_seconds() / 60), 1) if interval else 0, name=name or f"task {len(run.tasks)}"))
        return run.tasks[-1].name

    def cancel_schedule_run(self, name, *args):
        run = jq.RUN[0]
        run.tasks[:] = [t for t in run.tasks if getattr(t, "name", None) != name]

    def __getattr__(self, name):
        if name.startswith("_") or name not in SILENT | UNKNOWN:
            raise AttributeError(f"'ContextInfo' object has no attribute '{name}'")
        return jq.nothing if name in SILENT else jq.no_figures("ContextInfo." + name)


OWN_ACCOUNT = re.compile(r"(?i)(?<![a-z])(?:allowed_)?account\w*\s*=\s*[(\[{]?\s*['\"](\w{4,})['\"]")      # some trade on the author's account only
SILENT = {"paint", "draw_text", "draw_number", "draw_vertline", "draw_icon", "set_slippage", "set_account", "subscribe_quote", "subscribe_whole_quote", "unsubscribe_quote", "set_output_index_property", "set_auto_trade_callback", "insert_order", "create_sector",
          "load_stk_list", "load_stk_vol_list", "stop", "set_option"}
UNKNOWN = {"get_financial_data", "get_raw_financial_data", "get_factor_data", "get_longhubang", "get_top10_share_holder", "get_holder_num", "get_turnover_rate", "get_north_finance_change", "get_hkt_details", "get_option_detail_data", "get_option_list", "get_his_st_data",
           "get_ETF_info", "bsm_price", "bsm_iv", "get_product_asset_value", "get_risk_free_rate", "get_float_caps", "get_scale_and_rank", "get_scale_and_stock", "get_his_contract_list"}


class jq_row(dict):  # noqa: N801 - a dict whose keys are attributes too
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None


# orders
def bare(args) -> tuple:
    """the arguments before ContextInfo"""
    out = []
    for a in args:
        if isinstance(a, Info):
            break
        out.append(a)
    return tuple(out)


def sent(code, amount, side="long", price=None):
    run = jq.RUN[0]
    o = run.board.send(run.board.find(code), amount, side, price)
    if o is not None:
        run.events.append(o)
    return o


WAYS = {0: ("long", 1), 1: ("long", -1), 2: ("long", -1), 3: ("short", 1), 4: ("short", -1), 5: ("short", -1), 6: ("long", -1), 7: ("long", -1), 8: ("short", -1), 9: ("short", -1), 23: ("long", 1), 24: ("long", -1), 27: ("long", 1), 31: ("long", -1), 33: ("long", 1),
        34: ("long", -1), 35: ("long", 1), 36: ("long", -1), 60: ("long", 1), 61: ("long", -1), 18: ("long", 1), 19: ("long", -1)}


def passorder(*args, **kwargs):
    """opType, orderType, account, code, prType, price, volume [, name, quickTrade, id], ContextInfo"""
    kind, way, account, code, pr, price, volume = bare(args)[:7]
    b = jq.RUN[0].board
    if int(kind) not in WAYS:
        raise jq.unknown(f"passorder {kind}")
    if not isinstance(code, str):
        raise jq.unknown("passorder of a basket")
    side, sign = WAYS[int(kind)]
    c = b.find(code if "." in code or c_is_future(code) else code + (".SH" if code[:1] in "569" else ".SZ"))
    fixed = float(price) if int(pr) == 11 and float(price or 0) > 0 else None
    each, tail = jq._price(c, fixed), int(way) % 100
    amount = float(volume)
    if tail in (2, 13, 23) and not each > 0:
        return None
    if tail == 2:
        amount /= each
    elif tail == 13:
        amount = amount * b.total / each
    elif tail == 23:
        amount = amount * (b.available / each if sign > 0 else jq._has(c, side))
    return sent(c.text, sign * abs(amount), side, fixed)


def c_is_future(code) -> bool:
    return bool(re.match(r"[A-Za-z]{1,2}\d", code))


def _asked(args) -> tuple:
    """(code, number, price) of order_...(code, number [, style, price], ContextInfo [, account])"""
    some = bare(args)
    price = float(some[3]) if len(some) > 3 and str(some[2]).upper() == "FIX" and some[3] else None
    return some[0], float(some[1]), price


def order_shares(*args, **kwargs):
    code, n, price = _asked(args)
    return sent(code, n, "long", price)


def order_lots(*args, **kwargs):
    code, n, price = _asked(args)
    return sent(code, n * jq.RUN[0].board.lot(jq.RUN[0].board.find(code)), "long", price)


def order_value(*args, **kwargs):
    code, n, price = _asked(args)
    each = jq._price(jq.RUN[0].board.find(code), price)
    return sent(code, n / each, "long", price) if each > 0 else None


def order_percent(*args, **kwargs):
    code, n, price = _asked(args)
    return order_value(code, n * jq.RUN[0].board.total, *(("FIX", price) if price else ()))


def order_target_value(*args, **kwargs):
    code, n, price = _asked(args)
    c = jq.RUN[0].board.find(code)
    each = jq._price(c, price)
    return sent(code, (n / each if n > 0 else 0.0) - jq._has(c, "long"), "long", price) if each > 0 else None


def order_target_percent(*args, **kwargs):
    code, n, price = _asked(args)
    return order_target_value(code, n * jq.RUN[0].board.total, *(("FIX", price) if price else ()))


def dealt(sign, side):
    def send(*args, **kwargs):
        code, n, price = _asked(args)
        return sent(code, sign * abs(n), side, price)
    return send


FUTURES = {"buy_open": dealt(1, "long"), "sell_close_tdayfirst": dealt(-1, "long"), "sell_close_ydayfirst": dealt(-1, "long"), "sell_open": dealt(1, "short"), "buy_close_tdayfirst": dealt(-1, "short"), "buy_close_ydayfirst": dealt(-1, "short")}


def detail_position(p):
    b = jq.RUN[0].board
    px = b.price(p.code)
    value = px * p.total * p.code.units
    gain = (px - p.cost) * p.total * p.code.units * (1 if p.side == "long" else -1)
    return types.SimpleNamespace(m_strInstrumentID=p.code.digits, m_strExchangeID=p.code.place, m_strInstrumentName=jq.name_of(p.code), m_nVolume=int(p.total + 1e-6), m_nCanUseVolume=int(p.free + 1e-6), m_nYesterdayVolume=int(p.total - p.today + 1e-6), m_dOpenPrice=p.cost,
                                 m_dAvgPrice=p.cost, m_dOpenCost=p.cost * p.total, m_dPositionCost=p.cost * p.total, m_dInstrumentValue=value, m_dMarketValue=value, m_dPositionProfit=gain, m_dFloatProfit=gain, m_dProfitRate=px / p.cost - 1 if p.cost else 0.0,
                                 m_dSettlementPrice=px, m_dLastPrice=px, m_nDirection=48 if p.side == "long" else 49, m_nOnRoadVolume=0, m_nFrozenVolume=0, m_dMargin=value * b.margin, m_strProductID=p.code.product, m_bIsToday=p.today > 0, m_strOpenDate=f"{p.began:%Y%m%d}")


def detail_order(o):
    return types.SimpleNamespace(m_strInstrumentID=o.code.digits, m_strExchangeID=o.code.place, m_strInstrumentName=jq.name_of(o.code), m_strOrderSysID=str(o.number), m_strOrderRef=str(o.number), m_nOrderStatus=STATES[o.status], m_nVolumeTotalOriginal=int(abs(o.amount)),
                                 m_nVolumeTraded=int(o.filled), m_nVolumeTotal=int(abs(o.amount) - o.filled), m_dLimitPrice=o.limit or o.price or 0.0, m_dTradedPrice=o.price or 0.0, m_dTradeAmount=(o.price or 0.0) * o.filled, m_nOffsetFlag=48 if o.buys else 49,
                                 m_nDirection=48 if o.buys else 49, m_strInsertDate=f"{o.at:%Y%m%d}", m_strInsertTime=f"{o.at:%H%M%S}", m_strRemark="", m_strOptName="", m_strErrorMsg=getattr(o, "reason", "") or "", m_dPrice=o.price or 0.0, m_nVolume=int(o.filled),
                                 m_strTradeDate=f"{o.at:%Y%m%d}", m_strTradeTime=f"{o.at:%H%M%S}", m_strTradeID=str(o.number), m_dComssion=o.fee, m_dCommission=o.fee, m_strStrategyName="", m_strSource="")


def get_trade_detail_data(account="", kind="stock", what="position", *args, **kwargs):
    b, word = jq.RUN[0].board, str(what).lower()
    if word == "position":
        future = "future" in str(kind).lower()
        return [detail_position(p) for p in b.positions.values() if (p.code.kind == "future") == future]
    if word == "account":
        gain = b.total - b.first_cash
        return [types.SimpleNamespace(m_strAccountID="demo", m_dBalance=b.total, m_dAvailable=b.available, m_dAssureAsset=b.total, m_dInstrumentValue=b.total - b.cash, m_dStockValue=b.total - b.cash, m_dTotalDebit=0.0, m_dPositionProfit=gain, m_dCloseProfit=0.0,
                                      m_dCurrMargin=b.locked, m_dFrozenCash=0.0, m_dFrozenMargin=0.0, m_dCommission=0.0, m_dInitBalance=b.first_cash, m_dPreBalance=b.first_cash, m_dNav=b.total / b.first_cash, m_dFetchBalance=b.available, m_strStatus="")]
    some = [o for o in b.orders if o.at.date() == b.now.date() and (word == "order" or o.filled)]
    return [detail_order(o) for o in some]


def get_value_by_order_id(orderId, *args, **kwargs):  # noqa: N803
    return next((detail_order(o) for o in jq.RUN[0].board.orders if str(o.number) == str(orderId)), None)


def get_last_order_id(*args, **kwargs):
    b = jq.RUN[0].board
    return str(b.orders[-1].number) if b.orders else "-1"


def cancel(orderId, *args, **kwargs):  # noqa: N803
    b = jq.RUN[0].board
    o = next((o for o in b.pending if str(o.number) == str(orderId)), None)
    return b.cancel(o) if o is not None else False


def timetag_to_datetime(timetag, format="%Y%m%d%H%M%S", *args):  # noqa: A002 - its name there
    return (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=int(timetag) + 28_800_000)).strftime(format)


class Run(jq.Run):
    def __init__(self, board, text):
        super().__init__(board, text)
        short = re.search(r"['\"](?:1|3|5|15|30|60)m['\"]|['\"]1h['\"]|['\"]tick['\"]|['\"]%H|\[(?:-[46]|8|-[46]:-2|8:12|8:14):?\]|\.\s*(?:hour|minute)\b|['\"](?:09|1[0-5]):?[0-5]\d(?::?\d\d)?['\"]", text)
        self.frequency = "minute" if short else "day"     # [MAIN-CHART]
        self.events, self.context = [], Info(self)
        self.context.universe = []
        if re.search(r"\.\s*stockcode\b", text):     # [MAIN-CHART] an index cannot be bought: a script that names its chart's symbol gets the fund on it
            self.context.stockcode = self.context.stockcode_in_rzrk = "510300"

    def call(self, own, function, *args):
        if isinstance(function, str):
            function = own.get(function)
        if function is None:
            return
        jq.given(function, *args)
        for _ in range(20):
            if not self.events:
                break
            some, self.events = self.events, []
            for o in some:
                if own.get("order_callback"):
                    jq.given(own["order_callback"], self.context, detail_order(o))
                if own.get("deal_callback") and o.filled:
                    jq.given(own["deal_callback"], self.context, detail_order(o))

    def go(self, own):
        b, c = self.board, self.context
        b.move(b.lead, 9, 0)
        self.call(own, own.get("init"), c)
        self.call(own, own.get("after_init"), c)
        for s in range(b.lead, b.last):
            b.move(s, 9, 0)
            plan = [(k, 1, own["handlebar"]) for k in ([BAR] if self.frequency == "day" else range(1, DAY))] if own.get("handlebar") else []
            for t in self.tasks:
                plan += [(k, 0, t.call) for k in ([max(t.first, 0)] if not t.every else range(max(t.first, 1), DAY, t.every))]
            for k, _, call in sorted(plan, key=lambda x: x[:2]):
                if k != b.k:
                    b.move(s, *china.clock_of(min(k, DAY), k > MORNING))
                self.call(own, call, c)
            b.move(s, 15, 0)
            b.end_of_day()
            self.in_vain()


def ready(own, module):
    return own if "handlebar" in own or "init" in own else None


def is_typed_stock(kind, market, code=None, *args):
    c = jq.RUN[0].board.find(f"{code}.{market}" if code and "." not in str(code) else str(code or market))
    return int(c.kind == ("fund" if int(kind) == 100013 else "index" if int(kind) in (0, 1, 2, 3) else "stock"))


NAMES = {n: v for n, v in list(globals().items()) if n in (
    "passorder order_shares order_lots order_value order_percent order_target_value order_target_percent get_trade_detail_data get_value_by_order_id get_last_order_id cancel timetag_to_datetime").split()}
NAMES.update(FUTURES, is_typed_stock=is_typed_stock, can_cancel_order=lambda number, *a: any(str(o.number) == str(number) for o in jq.RUN[0].board.pending), cancel_task=jq.nothing, pause_task=jq.nothing, resume_task=jq.nothing, do_order=jq.nothing, download_history_data=jq.nothing,
             get_new_purchase_limit=lambda *a: {}, get_ipo_data=lambda *a: {}, get_assure_contract=lambda *a: [], get_enable_short_contract=lambda *a: [], get_debt_contract=lambda *a: [], set_account=jq.nothing,
             **{n: jq.no_figures(n) for n in ("get_factor_value get_factor_rank call_vba ext_data ext_data_rank call_formula get_etf_info get_etf_iopv").split()})


def install(text: str, board) -> Run:
    import builtins
    run = Run(board, text)
    for n, v in {**NAMES, "np": np, "pd": pd, "datetime": dt, "ContextInfo": run.context, "account": (OWN_ACCOUNT.search(text) or [0, "test"])[1], "accountType": "STOCK"}.items():
        if not hasattr(builtins, n):
            setattr(builtins, n, v)
    m = types.ModuleType("qmt_builtins")
    m.__dict__.update(NAMES)
    sys.modules["qmt_builtins"] = m
    return run

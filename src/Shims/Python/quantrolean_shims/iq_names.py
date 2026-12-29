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
"""iq_names.py: `iqoptionapi` (stable_api.IQ_Option) for programs that bet on the way of a price up to a full minute, over the simulated account of exchange.py.

An option is a bet of fixed length: "call" wins when the price at its expiry is above the price at which it was bought, "put" when it is below, the same
price gives the stake back.
[AS-POSITION] Each one is a position of the market from its purchase to its expiry (a bucket of its own, STAKE times the stake), so that the list of
trades shows what the price did; the program's balance counts the bets: the stake is gone with the purchase and comes back with PAYOUT when it is won.
[EXPIRY] The purchase ends 30 seconds before the expiry. Up to five minutes: the full minute, else the quarter of an hour that is nearest to the length asked
for; a digital option ends on the next multiple of its length.
[OTC] The house's own week-end prices ("EURUSD-OTC") are nobody's market: such a name is the pair itself, at its hours."""
from __future__ import annotations

import datetime as dt
import math
import time
import types

from . import exchange as ex

PAYOUT, STAKE, LAST_CALL, FIRST_ID = 0.85, 100.0, 30.0, 9_000_000_000
PAIRS = ("EURUSD", "GBPUSD", "USDJPY", "EURJPY", "GBPJPY", "AUDUSD", "USDCAD", "EURGBP", "AUDCAD", "USDCHF", "NZDUSD", "AUDJPY")
OTHERS = {"forex": PAIRS, "crypto": ("BTCUSD", "ETHUSD"), "cfd": ("XAUUSD",)}
NUMBERS = {"EURUSD": 1, "EURGBP": 2, "GBPJPY": 3, "EURJPY": 4, "GBPUSD": 5, "USDJPY": 6, "AUDCAD": 7, "NZDUSD": 8, "USDCHF": 72, "XAUUSD": 74, "AUDUSD": 99, "USDCAD": 100, "AUDJPY": 101}
KINDS = {"turbo": "turbo-option", "binary": "binary-option", "digital": "digital-option"}


class Won(float):
    """what a bet brought; two values for those who take the word along: `word, value = check_win_v3(number)`"""

    word = "win"

    def __iter__(self):
        return iter((self.word, float(self)))


class ByName(dict):
    """the markets of a list; one that is not listed answers like the listed ones ([OTC], pairs the list leaves out)"""

    def __init__(self, names, make):
        super().__init__({n: make(n) for n in names})
        self.make = make

    def __missing__(self, name):
        return self.make(name)

    def get(self, name, default=None):
        return self[name] if isinstance(name, str) else default

    def __contains__(self, name):
        return isinstance(name, str)


class Bet:
    def __init__(self, number, kind, name, side, stake, bought, due, opened, closing):
        self.number, self.kind, self.name, self.side, self.stake = number, kind, name, side, float(stake)
        self.bought, self.due, self.opened, self.closing = bought, due, opened, closing

    @property
    def over(self) -> bool:
        return not self.closing.open

    @property
    def word(self) -> str:
        way = ((self.closing.average or self.opened.average) - self.opened.average) * self.side
        return "win" if way > 0 else "loose" if way < 0 else "equal"

    @property
    def gain(self) -> float:
        return {"win": self.stake * PAYOUT, "loose": -self.stake, "equal": 0.0}[self.word]

    def result(self) -> Won:
        w = Won(round(self.gain, 2))
        w.word = self.word
        return w


def expiry(now: float, minutes: float, digital: bool = False) -> float:
    """[EXPIRY]"""
    minutes = max(float(minutes), 1.0)
    if digital:
        size = minutes * 60.0
        at = (now // size + 1) * size
        return at if at - now > LAST_CALL else at + size
    if minutes <= 5:
        at = (now // 60 + 1) * 60.0
        return (at if at - now > LAST_CALL else at + 60.0) + (int(minutes) - 1) * 60.0
    at = max(round((now + minutes * 60.0) / 900.0) * 900.0, (now // 900 + 1) * 900.0)
    return at if at - now > 300.0 else at + 900.0


def score(account) -> dict:
    """the bets of a run"""
    bets = [b for b in getattr(account, "bets", {}).values() if b.over]
    words = [b.word for b in bets]
    return {"count": len(bets), "won": words.count("win"), "lost": words.count("loose"), "equal": words.count("equal"), "net": round(sum(b.gain for b in bets), 2)}


class IQ_Option:
    __version__ = "7.1.1"
    account, ask = None, staticmethod(lambda question=None: 0.0)

    def __init__(self, email="", password="", active_account_type="PRACTICE", *a, **k):
        self.email, self.password, self.mode, self.streams, self.api = email, password, str(active_account_type or "PRACTICE"), {}, self
        if not hasattr(self.account, "bets"):
            self.account.bets, self.account.purse = {}, self.account.first / self.account.unit
        self.bets, self.balance_id = self.account.bets, 1

    # ---- the connection
    def connect(self, sms_code=None):
        return True, None

    connect_2fa = connect

    def check_connect(self):
        self.ask("connected")
        return True

    is_connected = check_connect

    def close(self):
        return True

    logout = disconnect = reconnect = close

    def set_session(self, *a, **k):
        return None

    set_max_reconnect = update_ACTIVES_OPCODE = set_session

    def get_server_timestamp(self):
        self.ask("time")
        return self.account.now

    # ---- the purse
    def balance(self) -> float:
        return self.account.purse + sum(b.gain if b.over else -b.stake for b in self.bets.values())

    def get_balance(self):
        self.ask("balance")
        return round(self.balance(), 2)

    def change_balance(self, Balance_MODE="PRACTICE", *a):
        self.mode = str(Balance_MODE).upper()

    def reset_practice_balance(self):
        self.account.purse += self.account.first / self.account.unit - self.balance()
        return {"isSuccessful": True}

    def get_balance_mode(self):
        return self.mode

    def get_balance_id(self):
        return self.balance_id

    def get_currency(self):
        return "USD"

    def get_balances(self):
        return {"msg": [{"id": 1, "type": 4, "amount": self.get_balance(), "currency": "USD"}]}

    def get_profile_ansyc(self):
        return {"name": "Trader Test", "first_name": "Trader", "last_name": "Test", "email": self.email, "nickname": "trader", "currency": "USD", "currency_char": "$", "balance": self.get_balance(), "balance_id": 1, "balance_type": 4,
                "user_id": 1, "id": 1, "city": "", "address": "", "gender": "", "birthdate": 0, "created": int(self.account.now) - 86400 * 365, "tz": "UTC", "country_id": 1, "locale": "en_US",
                "balances": [{"id": 1, "type": 4, "amount": self.get_balance(), "currency": "USD"}]}

    get_profile = get_profile_ansyc

    # ---- markets
    @staticmethod
    def plain(name) -> str:
        return str(name).upper().replace("/", "").replace("FRONT.", "").split("-")[0]

    def m(self, name) -> ex.Market:
        m = self.account.market(self.plain(name))
        if m is None:
            raise KeyError(name)
        return m

    def is_open(self, name) -> bool:
        return self.account.trades(self.m(name))

    def get_all_open_time(self, type_to_get=None, *a):
        self.ask("open")
        kinds = {"binary": PAIRS, "turbo": PAIRS, "digital": PAIRS} | OTHERS
        return {k: ByName(names, lambda n: {"open": self.is_open(n)}) for k, names in kinds.items()}

    def get_all_profit(self, type_to_get=None, *a):
        self.ask("profit")
        return ByName(PAIRS, lambda n: {"turbo": PAYOUT, "binary": PAYOUT})

    def _actives(self) -> dict:
        percent = {"profit": {"commission": round(100 - PAYOUT * 100)}}
        return {str(NUMBERS[n]): {"id": NUMBERS[n], "name": "front." + n, "ticker": n, "enabled": True, "is_suspended": not self.is_open(n), "is_open": self.is_open(n), "deadtime": 30, "option": percent} for n in PAIRS}

    def get_all_init_v2(self):
        self.ask("actives")
        return {k: {"actives": self._actives()} for k in ("turbo", "binary")}

    def get_all_init(self):
        return {"isSuccessful": True, "message": [], "result": self.get_all_init_v2()}

    def get_binary_option_detail(self):
        return ByName(PAIRS, lambda n: {"turbo": self._actives().get(str(NUMBERS.get(self.plain(n), 1))), "binary": self._actives().get(str(NUMBERS.get(self.plain(n), 1)))})

    def get_all_ACTIVES_OPCODE(self):
        return ACTIVES

    def opcode_to_name(self, opcode):
        return next((n for n, k in NUMBERS.items() if k == opcode), "EURUSD")

    get_name_by_activeId = opcode_to_name

    def get_instruments(self, type="forex"):
        return {"instruments": [{"id": n, "ticker": n, "name": n, "is_suspended": False, "active_id": NUMBERS.get(n, 1), "schedule": []} for n in OTHERS.get(type, PAIRS)]}

    def get_digital_underlying_list_data(self):
        now = int(self.account.now)
        return {"underlying": [{"underlying": n, "name": n, "active_id": NUMBERS[n], "schedule": [{"open": now - 3600, "close": now + 3600}] if self.is_open(n) else []} for n in PAIRS]}

    def get_digital_payout(self, active=None, seconds=0):
        self.ask("payout")
        return int(PAYOUT * 100)

    get_binary_payout = get_digital_payout

    def get_digital_current_profit(self, active=None, duration=1):
        self.ask("payout")
        return PAYOUT * 100.0

    def subscribe_strike_list(self, *a, **k):
        return True

    unsubscribe_strike_list = start_mood_stream = stop_mood_stream = subscribe_live_deal = unscribe_live_deal = subscribe_strike_list

    def get_traders_mood(self, active=None, *a):
        self.ask("mood")
        return 0.5

    def get_live_deal(self, *a, **k):
        self.ask("deals")
        return []

    get_option_open_by_other_pc = lambda self: {}

    def __getattr__(self, name):
        """a stream that is begun or ended brings nothing here"""
        if name.startswith(("subscribe_", "unsubscribe_", "start_", "stop_")):
            return self.subscribe_strike_list
        raise AttributeError(name)

    # ---- candles
    def _candles(self, name, interval, count, until=None) -> list:
        m, seconds = self.m(name), max(int(interval), 60)
        self.account.asked[m.name, seconds] = self.account.asked.get((m.name, seconds), 0) + 1
        rows = m.candles(seconds, min(max(int(count), 1), 1000), until=until)
        return [{"id": int(t // seconds), "from": int(t), "at": int((t + seconds) * 1_000_000_000), "to": int(t) + seconds, "open": float(o), "close": float(c), "min": float(lo), "max": float(h), "volume": int(v)} for t, o, h, lo, c, v in rows]

    def get_candles(self, ACTIVES, interval, count, endtime=None):
        self.ask(("candles", ACTIVES, interval))
        return self._candles(ACTIVES, interval, count, None if endtime is None else float(endtime))

    def start_candles_stream(self, ACTIVE, size=60, maxdict=100):
        self.streams[ACTIVE, size] = int(maxdict or 100)
        return True

    def stop_candles_stream(self, ACTIVE, size=60):
        self.streams.pop((ACTIVE, size), None)
        return True

    def get_realtime_candles(self, ACTIVE, size=60):
        self.ask(("candles", ACTIVE, size))
        if (ACTIVE, size) not in self.streams:
            return False
        one = lambda s: {c["from"]: c | {"size": s, "active_id": NUMBERS.get(self.plain(ACTIVE), 1), "ask": c["close"], "bid": c["close"], "phase": "T"} for c in self._candles(ACTIVE, s, self.streams[ACTIVE, size])}      # noqa: E731
        return {s: one(s) for s in (60, 300, 900, 3600)} if size == "all" else one(size)

    # ---- bets
    def _bet(self, kind, name, stake, action, due):
        word = action.lower()
        a, stake, m = self.account, float(stake), self.m(name)
        if word not in ("call", "put"):
            return False, "invalid direction"
        if not self.is_open(name):
            return False, "Cannot purchase an option (active is suspended)"
        if stake < 1 or stake > self.balance():
            return False, "Cannot purchase an option (the amount is invalid)" if stake < 1 else "Your funds are not enough"
        side, number = 1 if word == "call" else -1, FIRST_ID + len(self.bets) + 1
        try:
            opened = a.order(self.plain(name), side, money=stake * STAKE * a.unit, bucket=str(number))
        except ex.Refused as e:
            return False, str(e)
        closing = a.order(self.plain(name), -side, None, "market", whole=True, at_open=True, due=due, bucket=str(number))
        self.bets[number] = Bet(number, kind, name, side, stake, a.now, due, opened, closing)
        a.asked.setdefault((m.name, 60), 0)
        return True, number

    def buy(self, price, ACTIVES, ACTION, expirations=1):
        self.ask("buy")
        return self._bet("binary" if float(expirations) > 5 else "turbo", ACTIVES, price, ACTION, expiry(self.account.now, expirations))

    def buyv3(self, price, ACTIVES, ACTION, expirations=1, *a):
        return self.buy(price, ACTIVES, ACTION, expirations)

    def buy_multi(self, price, ACTIVES, ACTION, expirations):
        return [self.buy(*one)[1] for one in zip(price, ACTIVES, ACTION, expirations)]

    def buy_by_raw_expirations(self, price, active, direction, option, expired):
        self.ask("buy")
        if float(expired) - self.account.now <= LAST_CALL:
            return False, "Time for purchasing options is over, please try again later."
        return self._bet(str(option), active, price, direction, float(expired))

    def buy_digital_spot(self, active, amount, action, duration=1):
        self.ask("buy")
        return self._bet("digital", active, amount, action, expiry(self.account.now, duration, True))

    buy_digital_spot_v2 = buy_digital_spot

    def get_remaning(self, duration=1):
        self.ask("time")
        return int(expiry(self.account.now, duration) - self.account.now - LAST_CALL)

    def bet(self, number) -> Bet | None:
        try:
            return self.bets.get(int(number))
        except (TypeError, ValueError):
            return None

    def _until(self, number) -> Bet:
        b = self.bet(number)
        while b is None or not b.over:          # one that never was is waited for without end, as there
            time.sleep(max(b.due - self.account.now, 1.0) if b else 60.0)
        return b

    def check_win_v3(self, id_number, *a):
        return self._until(id_number).result()

    check_win_v2 = check_win_v3

    def check_win_v4(self, id_number, *a):
        return tuple(self._until(id_number).result())

    def check_win(self, id_number, *a):
        return self._until(id_number).word

    def check_win_digital(self, buy_order_id, *a):
        return float(self._until(buy_order_id).result())

    def check_win_digital_v2(self, buy_order_id):
        self.ask("win")
        b = self.bet(buy_order_id)
        return (True, float(b.result())) if b is not None and b.over else (False, None)

    def get_digital_spot_profit_after_sale(self, position_id):
        self.ask("win")
        b = self.bet(position_id)
        if b is None:
            return None
        way = (self.m(b.name).price - b.opened.average) * b.side
        return b.gain if b.over else b.stake * PAYOUT / 2 if way > 0 else -b.stake / 2 if way < 0 else 0.0

    def sell_option(self, options_ids):
        """sold before its end: the position closes at the market"""
        for n in options_ids if isinstance(options_ids, (list, tuple)) else [options_ids]:
            b = self.bet(n)
            if b is not None and not b.over:
                self.account.cancel(b.closing.id)
                b.closing = self.account.order(self.plain(b.name), -b.side, abs(self.account.held(b.opened.market, str(b.number))), "market", bucket=str(b.number), reduce=True)
        return {"status": 2000}

    close_digital_option = sell_option

    # ---- what was
    def _closed(self, limit) -> list:
        self.ask("history")
        return [b for b in reversed(self.bets.values()) if b.over][:max(int(limit or 10), 1)]

    def get_optioninfo_v2(self, limit=10):
        rows = [{"id": [b.number], "active": self.plain(b.name), "active_id": NUMBERS.get(self.plain(b.name), 1), "dir": "call" if b.side > 0 else "put", "amount": b.stake, "win": b.word, "win_amount": round(b.stake + b.gain, 2) if b.gain >= 0 else 0.0,
                 "status": b.word, "created": int(b.bought), "expired": int(b.due), "value": b.opened.average, "exp_value": b.closing.average} for b in self._closed(limit)]
        waits = [{"id": [b.number], "active": self.plain(b.name), "dir": "call" if b.side > 0 else "put", "amount": b.stake, "expired": int(b.due)} for b in self.bets.values() if not b.over]
        return {"name": "options", "msg": {"open_options": waits, "closed_options": rows}}

    get_optioninfo = get_optioninfo_v2

    def get_position_history_v2(self, instrument_type="turbo-option", limit=10, offset=0, start=0, end=0):
        rows = [{"id": str(b.number), "external_id": b.number, "instrument_type": KINDS.get(b.kind, "turbo-option"), "invest": b.stake, "close_profit": round(b.stake + b.gain, 2) if b.gain >= 0 else 0.0, "pnl": round(b.gain, 2),
                 "pnl_realized": round(b.gain, 2), "open_time": int(b.bought * 1000), "close_time": int(b.closing.updated * 1000), "open_quote": b.opened.average, "close_quote": b.closing.average, "close_reason": b.word, "status": "closed",
                 "raw_event": {"active_id": NUMBERS.get(self.plain(b.name), 1), "active": self.plain(b.name), "direction": "call" if b.side > 0 else "put", "instrument_underlying": self.plain(b.name), "instrument_dir": "call" if b.side > 0 else "put",
                               "amount": b.stake, "win": b.word, "result": b.word, "option_id": b.number, "open_time_millisecond": int(b.bought * 1000), "expiration_time": int(b.due)}}
                for b in self._closed(int(limit or 10) + int(offset or 0))[int(offset or 0):]]
        return True, {"positions": rows, "total": len(rows)}

    def get_position_history(self, instrument_type="turbo-option", *a):
        return self.get_position_history_v2(instrument_type, 100)

    def get_betinfo(self, id_number):
        b = self.bet(id_number)
        if b is None:
            return False, None
        return True, {"result": {"data": {str(b.number): {"win": b.word if b.over else "", "profit": round(b.stake + b.gain, 2) if b.over else 0.0, "deposit": b.stake, "game_state": int(b.over)}}}}

    def get_async_order(self, order_id):
        b = self.bet(order_id)
        shut = b is not None and b.over
        return {"option-closed": {"msg": {"id": b.number, "win": b.word, "amount": b.stake, "win_amount": round(b.stake + b.gain, 2)}} if shut else {}, "option-opened": {"msg": {"id": b.number}} if b else {}, "position-changed": {}}


ACTIVES = NUMBERS | {n + "-OTC": 75 + i for i, n in enumerate(PAIRS)}


def get_expiration_time(timestamp, duration):
    return int(expiry(float(timestamp), duration)), 0


def date_to_timestamp(day):
    return time.mktime(day.timetuple()) if isinstance(day, dt.datetime) else math.nan


def modules(account: ex.Account, ask) -> dict:
    IQ_Option.account, IQ_Option.ask = account, staticmethod(ask)
    out = {}
    for name, given in (("iqoptionapi", {}), ("iqoptionapi.constants", {"ACTIVES": ACTIVES}), ("iqoptionapi.expiration", {"get_expiration_time": get_expiration_time, "date_to_timestamp": date_to_timestamp}),
                        ("iqoptionapi.global_value", {"balance_id": 1, "check_websocket_if_connect": 1, "SSID": "x"}), ("iqoptionapi.stable_api", {"IQ_Option": IQ_Option})):
        out[name] = m = types.ModuleType(name)
        m.__dict__.update(given)
    out["iqoptionapi"].__path__ = []
    for name in ("constants", "expiration", "global_value", "stable_api"):
        setattr(out["iqoptionapi"], name, out["iqoptionapi." + name])
    out["iqoptionapi.constants"].OP_code = out["iqoptionapi.stable_api"].OP_code = out["iqoptionapi.constants"]
    return out

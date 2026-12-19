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
"""nautilus_trader.model.events.account: AccountState, the balances and margins of an account at one time"""
from nautilus_trader.core.message import Event
from nautilus_trader.model.enums import AccountType


def _amount(money) -> str:
    """the amount with the currency's decimals and no currency code ('10000.00')"""
    return str(money).split(" ")[0]


class AccountState(Event):
    def __init__(self, account_id, account_type, base_currency, reported, balances, margins, info, event_id,
                 ts_event, ts_init):
        if not balances:
            raise ValueError("Condition failed: the 'balances' list was empty")
        self.account_id = account_id
        self.account_type = AccountType(int(account_type))
        self.base_currency = base_currency
        self.is_reported = bool(reported)
        self.balances = list(balances)
        self.margins = list(margins)
        self.info = info
        self._event_id = event_id
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    @property
    def id(self):
        return self._event_id

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def __eq__(self, other):
        if not isinstance(other, Event):
            return False
        return int(self._event_id == other.id)

    def __hash__(self) -> int:
        return hash(self._event_id)

    def __repr__(self) -> str:
        return (f"AccountState(account_id={self.account_id}, account_type={self.account_type.name}, "
                f"base_currency={self.base_currency}, is_reported={self.is_reported}, "
                f"balances=[{', '.join(repr(b) for b in self.balances)}], "
                f"margins=[{', '.join(repr(m) for m in self.margins)}], event_id={self._event_id})")

    __str__ = __repr__

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "AccountState", "account_id": str(obj.account_id), "account_type": obj.account_type.name,
                "base_currency": str(obj.base_currency) if obj.base_currency is not None else None,
                "balances": [{"type": "AccountBalance", "total": _amount(b.total), "locked": _amount(b.locked),
                              "free": _amount(b.free), "currency": str(b.currency)} for b in obj.balances],
                "margins": [{"type": "MarginBalance", "initial": _amount(m.initial),
                             "maintenance": _amount(m.maintenance), "currency": str(m.currency),
                             "instrument_id": str(m.instrument_id) if m.instrument_id is not None else None}
                            for m in obj.margins],
                "reported": obj.is_reported, "info": obj.info, "event_id": str(obj.id), "ts_event": obj.ts_event,
                "ts_init": obj.ts_init}


__all__ = ["AccountState"]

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
"""nautilus_trader.portfolio.portfolio: the trader's view over accounts and positions.

[PORTFOLIO] Measured on nautilus_trader 1.231.0 (spec26): net_position is a Decimal (signed); unrealized pnl marks a
long at the last bid and a short at the last ask (a trade tick's price when there is no quote); realized pnl sums the
realized pnl of every position of the instrument (open and closed, commissions included); net_exposure is the
notional of the open positions at that mark; equity = balance total + unrealized pnl per currency; margins_init /
margins_maint are the account's per instrument, balances_locked its locked balances per currency."""
from decimal import Decimal

from nautilus_trader.model.enums import PositionSide
from nautilus_trader.model.objects import Money


class PortfolioAnalyzer:
    """the statistics a finished run reports (returns and pnls of the closed positions)"""

    def __init__(self):
        self._positions = []
        self._account_balances = {}
        self._starting = {}

    def reset(self) -> None:
        self.__init__()

    def add_positions(self, positions) -> None:
        self._positions.extend(positions)

    def calculate_statistics(self, account, positions) -> None:
        self._starting = {c: m.as_double() for c, m in account.starting_balances().items()}
        self._account_balances = {c: m.as_double() for c, m in account.balances_total().items()}
        self._positions = list(positions)

    def currencies(self) -> list:
        return list(self._account_balances)

    def total_pnl(self, currency=None, unrealized_pnl=None) -> float:
        cur = currency or next(iter(self._account_balances), None)
        if cur is None:
            return 0.0
        return self._account_balances.get(cur, 0.0) - self._starting.get(cur, 0.0) + \
            (unrealized_pnl.as_double() if unrealized_pnl is not None else 0.0)

    def total_pnl_percentage(self, currency=None, unrealized_pnl=None) -> float:
        cur = currency or next(iter(self._account_balances), None)
        start = self._starting.get(cur, 0.0)
        return (self.total_pnl(cur, unrealized_pnl) / start * 100.0) if start else 0.0

    def realized_pnls(self, currency=None):
        import pandas as pd
        vals = [p.realized_pnl.as_double() for p in self._positions
                if currency is None or p.realized_pnl.currency == currency]
        return pd.Series(vals, dtype=float)

    def get_performance_stats_pnls(self, currency=None, unrealized_pnl=None) -> dict:
        pnls = self.realized_pnls(currency)
        wins, losses = pnls[pnls > 0], pnls[pnls <= 0]
        return {"PnL (total)": self.total_pnl(currency, unrealized_pnl),
                "PnL% (total)": self.total_pnl_percentage(currency, unrealized_pnl),
                "Max Winner": float(wins.max()) if len(wins) else 0.0,
                "Avg Winner": float(wins.mean()) if len(wins) else 0.0,
                "Min Winner": float(wins.min()) if len(wins) else 0.0,
                "Min Loser": float(losses.max()) if len(losses) else 0.0,
                "Avg Loser": float(losses.mean()) if len(losses) else 0.0,
                "Max Loser": float(losses.min()) if len(losses) else 0.0,
                "Expectancy": float(pnls.mean()) if len(pnls) else 0.0,
                "Win Rate": float(len(wins) / len(pnls)) if len(pnls) else 0.0}

    def get_performance_stats_returns(self) -> dict:
        return {}

    def get_performance_stats_general(self) -> dict:
        return {}

    def returns(self):
        import pandas as pd
        return pd.Series(dtype=float)


class Portfolio:
    def __init__(self, msgbus=None, cache=None, clock=None, config=None):
        self._msgbus = msgbus
        self._cache = cache
        self._clock = clock
        self.analyzer = PortfolioAnalyzer()
        self.initialized = False
        self._use_mark_prices = False
        self._use_mark_xrates = False

    # -- setup
    def set_use_mark_prices(self, value) -> None:
        self._use_mark_prices = bool(value)

    def set_use_mark_xrates(self, value) -> None:
        self._use_mark_xrates = bool(value)

    def initialize_orders(self) -> None:
        self.initialized = True

    def initialize_positions(self) -> None:
        self.initialized = True

    def reset(self) -> None:
        self.analyzer.reset()
        self.initialized = False

    def dispose(self) -> None:
        self.reset()

    # updates come straight from the engine (no state of their own here)
    def update_quote_tick(self, tick) -> None:
        pass

    def update_bar(self, bar) -> None:
        pass

    def update_mark_price(self, mark_price) -> None:
        pass

    def update_account(self, event) -> None:
        account = self._cache.account(event.account_id)
        if account is not None and account.last_event is not event:
            account.apply(event)

    def update_order(self, event) -> None:
        pass

    def update_position(self, event) -> None:
        pass

    def on_order_event(self, event) -> None:
        pass

    def on_position_event(self, event) -> None:
        pass

    # -- accounts
    def account(self, venue=None, account_id=None):
        return self._cache.account_for_venue(venue, account_id)

    def _account_or_none(self, venue, account_id):
        return self._cache.account_for_venue(venue, account_id)

    def balances_locked(self, venue=None, account_id=None):
        a = self._account_or_none(venue, account_id)
        return a.balances_locked() if a is not None else None

    def margins_init(self, venue=None, account_id=None):
        a = self._account_or_none(venue, account_id)
        return a.margins_init() if a is not None and a.is_margin_account else ({} if a is not None else None)

    def margins_maint(self, venue=None, account_id=None):
        a = self._account_or_none(venue, account_id)
        return a.margins_maint() if a is not None and a.is_margin_account else ({} if a is not None else None)

    # -- positions
    def _open(self, instrument_id, account_id=None) -> list:
        return [p for p in self._cache.positions_open(instrument_id=instrument_id)
                if account_id is None or p.account_id == account_id]

    def net_position(self, instrument_id, account_id=None) -> Decimal:
        total = Decimal(0)
        for p in self._open(instrument_id, account_id):
            total += p.signed_decimal_qty()
        return total

    def is_net_long(self, instrument_id, account_id=None) -> bool:
        return self.net_position(instrument_id, account_id) > 0

    def is_net_short(self, instrument_id, account_id=None) -> bool:
        return self.net_position(instrument_id, account_id) < 0

    def is_flat(self, instrument_id, account_id=None) -> bool:
        return self.net_position(instrument_id, account_id) == 0

    def is_completely_flat(self, account_id=None) -> bool:
        return not [p for p in self._cache.positions_open() if account_id is None or p.account_id == account_id]

    # -- prices
    def _mark(self, position, price=None):
        """the price an open position is marked at: given, else bid (long) / ask (short), else the last trade"""
        if price is not None:
            return price
        q = self._cache.quote_tick(position.instrument_id)
        if q is not None:
            return q.bid_price if position.side == PositionSide.LONG else q.ask_price
        t = self._cache.trade_tick(position.instrument_id)
        if t is not None:
            return t.price
        for bt in self._cache.bar_types(instrument_id=position.instrument_id):
            b = self._cache.bar(bt)
            if b is not None:
                return b.close
        return None

    def _sum(self, moneys, currency):
        raw = sum(m.raw for m in moneys)
        return Money.from_raw(raw, currency)

    def unrealized_pnl(self, instrument_id, price=None, account_id=None, target_currency=None):
        positions = self._open(instrument_id, account_id)
        inst = self._cache.instrument(instrument_id)
        if inst is None:
            return None
        cur = inst.get_settlement_currency()
        pnls = []
        for p in positions:
            px = self._mark(p, price)
            if px is None:
                return None
            pnls.append(p.unrealized_pnl(px))
        return self._sum(pnls, cur)

    def realized_pnl(self, instrument_id, account_id=None, target_currency=None):
        inst = self._cache.instrument(instrument_id)
        if inst is None:
            return None
        cur = inst.get_settlement_currency()
        pnls = [p.realized_pnl for p in self._cache.positions(instrument_id=instrument_id)
                if (account_id is None or p.account_id == account_id) and p.realized_pnl is not None]
        return self._sum(pnls, cur)

    def total_pnl(self, instrument_id, price=None, account_id=None, target_currency=None):
        u = self.unrealized_pnl(instrument_id, price, account_id, target_currency)
        r = self.realized_pnl(instrument_id, account_id, target_currency)
        if u is None or r is None:
            return None
        return Money.from_raw(u.raw + r.raw, u.currency)

    def _per_currency(self, venue, account_id, fn) -> dict:
        out = {}
        for inst in self._cache.instruments(venue):
            m = fn(inst.id)
            if m is None or (m.raw == 0 and not self._open(inst.id)):
                continue
            out[m.currency] = Money.from_raw(out[m.currency].raw + m.raw, m.currency) if m.currency in out else m
        return out

    def unrealized_pnls(self, venue=None, account_id=None, target_currency=None) -> dict:
        return self._per_currency(venue, account_id, lambda i: self.unrealized_pnl(i, None, account_id))

    def realized_pnls(self, venue=None, account_id=None, target_currency=None) -> dict:
        out = {}
        for inst in self._cache.instruments(venue):
            if not self._cache.positions(instrument_id=inst.id):
                continue
            m = self.realized_pnl(inst.id, account_id)
            if m is not None:
                out[m.currency] = Money.from_raw(out[m.currency].raw + m.raw, m.currency) if m.currency in out else m
        return out

    def total_pnls(self, venue=None, account_id=None, target_currency=None) -> dict:
        out = dict(self.realized_pnls(venue, account_id))
        for cur, m in self.unrealized_pnls(venue, account_id).items():
            out[cur] = Money.from_raw(out[cur].raw + m.raw, cur) if cur in out else m
        return out

    def net_exposure(self, instrument_id, price=None, account_id=None, target_currency=None):
        inst = self._cache.instrument(instrument_id)
        if inst is None:
            return None
        cur = inst.get_settlement_currency()
        total = 0
        for p in self._open(instrument_id, account_id):
            px = self._mark(p, price)
            if px is None:
                return None
            total += inst.notional_value(p.quantity, px).raw
        return Money.from_raw(total, cur)

    def net_exposures(self, venue=None, account_id=None, target_currency=None) -> dict:
        out = {}
        for inst in self._cache.instruments(venue):
            if not self._open(inst.id, account_id):
                continue
            m = self.net_exposure(inst.id, None, account_id)
            if m is not None:
                out[m.currency] = Money.from_raw(out[m.currency].raw + m.raw, m.currency) if m.currency in out else m
        return out

    def mark_values(self, venue=None, account_id=None) -> dict:
        return self.net_exposures(venue, account_id)

    def equity(self, venue=None, account_id=None) -> dict:
        a = self._account_or_none(venue, account_id)
        if a is None:
            return {}
        out = {c: m for c, m in a.balances_total().items()}
        vid = venue if venue is not None else None
        for cur, m in self.unrealized_pnls(vid, account_id).items():
            out[cur] = Money.from_raw(out[cur].raw + m.raw, cur) if cur in out else m
        return out

    def missing_price_instruments(self, venue) -> list:
        out = []
        for inst in self._cache.instruments(venue):
            for p in self._open(inst.id):
                if self._mark(p) is None:
                    out.append(inst.id)
                    break
        return out


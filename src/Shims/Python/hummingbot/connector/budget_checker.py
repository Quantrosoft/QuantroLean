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
"""BudgetChecker: sizes order candidates to what the exchange's balances can pay. Each adjusted candidate's
collateral is locked for the following candidates of the same round; reset_locked_collateral frees it."""
import typing
from collections import defaultdict
from copy import copy
from decimal import Decimal
from typing import Dict, List

from hummingbot.core.data_type.order_candidate import OrderCandidate

if typing.TYPE_CHECKING:
    from hummingbot.connector.exchange_base import ExchangeBase


class BudgetChecker:
    def __init__(self, exchange: "ExchangeBase"):
        self._exchange = exchange
        self._locked_collateral: Dict[str, Decimal] = defaultdict(lambda: Decimal("0"))

    def reset_locked_collateral(self):
        self._locked_collateral.clear()

    def adjust_candidates(self, order_candidates: List[OrderCandidate],
                          all_or_none: bool = True) -> List[OrderCandidate]:
        self.reset_locked_collateral()
        adjusted = [self.adjust_candidate_and_lock_available_collateral(c, all_or_none) for c in order_candidates]
        self.reset_locked_collateral()
        return adjusted

    def adjust_candidate_and_lock_available_collateral(self, order_candidate: OrderCandidate,
                                                       all_or_none: bool = True) -> OrderCandidate:
        adjusted = self.adjust_candidate(order_candidate, all_or_none)
        self._lock_available_collateral(adjusted)
        return adjusted

    def adjust_candidate(self, order_candidate: OrderCandidate, all_or_none: bool = True) -> OrderCandidate:
        """a filled-in copy, scaled to the balances; when it had to shrink: zero (all_or_none) or the largest
        quantized amount"""
        order_candidate = self.populate_collateral_entries(order_candidate)
        order_candidate.adjust_from_balances(self._get_available_balances(order_candidate))
        if order_candidate.resized:
            if all_or_none:
                order_candidate.set_to_zero()
            else:
                order_candidate = self._quantize_adjusted_order(order_candidate)
        return order_candidate

    def populate_collateral_entries(self, order_candidate: OrderCandidate) -> OrderCandidate:
        """a shallow copy with the collateral and returns filled in"""
        order_candidate = copy(order_candidate)
        order_candidate.populate_collateral_entries(self._exchange)
        return order_candidate

    def _get_available_balances(self, order_candidate: OrderCandidate) -> Dict[str, Decimal]:
        """the balance (available, or total when the candidate says so) minus what is locked, per token it needs"""
        balance_of = (self._exchange.get_balance if order_candidate.from_total_balances
                      else self._exchange.get_available_balance)
        balances = {}
        tokens = []
        if order_candidate.order_collateral is not None:
            tokens.append(order_candidate.order_collateral.token)
        if order_candidate.percent_fee_collateral is not None:
            tokens.append(order_candidate.percent_fee_collateral.token)
        tokens.extend(entry.token for entry in order_candidate.fixed_fee_collaterals)
        for token in tokens:
            balances[token] = balance_of(token) - self._locked_collateral[token]
        return balances

    def _quantize_adjusted_order(self, order_candidate: OrderCandidate) -> OrderCandidate:
        amount = order_candidate.amount
        quantized = self._exchange.quantize_order_amount(order_candidate.trading_pair, amount)
        if amount != quantized:
            order_candidate.amount = quantized
            order_candidate = self.populate_collateral_entries(order_candidate)
        return order_candidate

    def _lock_available_collateral(self, order_candidate: OrderCandidate):
        for token, amount in order_candidate.collateral_dict.items():
            self._locked_collateral[token] += amount

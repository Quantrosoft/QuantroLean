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
"""Distributions: level series (spreads, amounts) for grid and market-making configs, as Decimals."""
from decimal import Decimal
from math import exp, log
from typing import List


class Distributions:
    @classmethod
    def linear(cls, n_levels: int, start: float = 0.0, end: float = 1.0) -> List[Decimal]:
        """n_levels evenly spaced from start to end"""
        if n_levels == 1:
            return [Decimal(start)]
        first, span = Decimal(start), Decimal(end) - Decimal(start)
        return [first + span * Decimal(i) / (Decimal(n_levels) - 1) for i in range(n_levels)]

    @classmethod
    def fibonacci(cls, n_levels: int, start: float = 0.01) -> List[Decimal]:
        """start, 2*start, then each level the sum of the two before"""
        if n_levels == 1:
            return [Decimal(start)]
        seq = [Decimal(start), Decimal(start) * 2]
        while len(seq) < n_levels:
            seq.append(seq[-1] + seq[-2])
        return seq[:n_levels]

    @classmethod
    def logarithmic(cls, n_levels: int, base: float = exp(1), scaling_factor: float = 1.0,
                    start: float = 0.4) -> List[Decimal]:
        """scaling_factor * log_base(i + 2), shifted so the first level is start"""
        shift = Decimal(start) - Decimal(scaling_factor) * Decimal(log(2, base))
        return [Decimal(scaling_factor) * Decimal(log(i + 2, base)) + shift for i in range(n_levels)]

    @classmethod
    def arithmetic(cls, n_levels: int, start: float, step: float) -> List[Decimal]:
        return [Decimal(start) + i * Decimal(step) for i in range(n_levels)]

    @classmethod
    def geometric(cls, n_levels: int, start: float, ratio: float) -> List[Decimal]:
        if ratio <= 1:
            raise ValueError(
                "Ratio for modified geometric distribution should be greater than 1 for increasing spreads.")
        return [Decimal(start) * Decimal(ratio) ** Decimal(i) for i in range(n_levels)]

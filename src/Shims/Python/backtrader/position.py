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
"""A position: signed size and average price; update() says how much of a fill opened and how much closed."""
from __future__ import annotations

import copy


class Position:
    def __init__(self, size=0, price=0.0):
        self.size = size
        self.price = price if size else 0.0
        self.price_orig = self.price
        self.adjbase = None
        self.upopened = size
        self.upclosed = 0
        self.updt = None       # (no datetime until update() sets one, as in backtrader)

    def __str__(self):
        return (f"--- Position Begin\n- Size: {self.size}\n- Price: {self.price}\n- Price orig: {self.price_orig}\n"
                f"- Closed: {self.upclosed}\n- Opened: {self.upopened}\n- Adjbase: {self.adjbase}\n"
                f"--- Position End")

    def fix(self, size, price):
        oldsize = self.size
        self.size = size
        self.price = price
        return self.size == oldsize

    def set(self, size, price):
        if self.size > 0:
            if size > self.size:
                self.upopened, self.upclosed = size - self.size, 0
            else:
                self.upopened = max(0, size)
                self.upclosed = min(self.size, self.size - size)
        elif self.size < 0:
            if size < self.size:
                self.upopened, self.upclosed = size - self.size, 0
            else:
                self.upopened = min(0, size)
                self.upclosed = max(self.size, self.size - size)
        else:
            self.upopened, self.upclosed = size, 0
        self.size, self.price_orig, self.price = size, self.price, price
        return self.size, self.price, self.upopened, self.upclosed

    def __len__(self):
        return abs(self.size)

    def __bool__(self):
        return bool(self.size != 0)

    __nonzero__ = __bool__

    def clone(self):
        p = Position(size=self.size, price=self.price)
        p.adjbase = self.adjbase
        return p

    def pseudoupdate(self, size, price):
        return Position(self.size, self.price).update(size, price)

    def update(self, size, price, dt=None):
        self.datetime = dt
        self.price_orig = self.price
        before = self.size
        after = before + size
        same_side = before == 0 or (before > 0) == (size > 0)
        if after == 0:                       # flat afterwards: the whole fill closes
            opened, closed, avg = 0, size, 0.0
        elif same_side:                      # adds to the position (or opens it)
            opened, closed = size, 0
            avg = price if before == 0 else (self.price * before + size * price) / after
        elif (after > 0) == (before > 0):    # reduces it, same side remains
            opened, closed, avg = 0, size, self.price
        else:                                # flips: the old size closes, the rest opens at the fill price
            opened, closed, avg = after, -before, price
        self.size, self.price = after, avg
        self.upopened, self.upclosed = opened, closed
        return self.size, self.price, opened, closed

    def __copy__(self):
        return copy.deepcopy(self) if False else self.clone()

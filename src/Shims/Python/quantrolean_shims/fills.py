# MIT License
#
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
"""fills.py: the closed trades of a list of fills"""


def round_trips(market: str, fills) -> tuple:
    """(trades, units left): fills (epoch, signed units, price, fee) of one market in their order; each fill against the position closes
    its oldest part first. A trade: [entry, exit, units, entry price, exit price, gross, market, side, fees, number]"""
    out, lots = [], []
    for at, q, px, *fee in fills:
        whole, fee = abs(q), fee[0] if fee else 0.0
        while q and lots and (lots[0][1] > 0) != (q > 0):
            t0, have, entry, paid = lots[0]
            part = min(abs(q), abs(have))
            side = 1 if have > 0 else -1
            cost = paid * part / abs(have) + fee * part / whole
            out.append([int(t0), int(at), round(part, 8), round(entry, 8), round(px, 8), round(side * part * (px - entry), 8), market, "long" if side > 0 else "short", round(cost, 8), len(out) + 1])
            lots[0][1], lots[0][3] = have - side * part, paid * (1 - part / abs(have))
            q += side * part
            if abs(lots[0][1]) < 1e-9:
                lots.pop(0)
        if abs(q) > 1e-9:
            lots.append([at, q, px, fee * abs(q) / whole])
    return out, sum(x[1] for x in lots)

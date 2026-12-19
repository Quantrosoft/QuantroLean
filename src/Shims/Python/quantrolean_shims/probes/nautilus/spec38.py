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
"""spec38: order book details beyond spec37 - L1 deletes and zero sizes, L2 fractional and large sizes in
pprint, L2 / L3 replace and move rules, apply() of deltas / depth / another instrument, BookLevel, delta
dict forms, batch(), null orders, depth padding to ten levels, the cross check, worst / average prices and
the argument errors. Left out on purpose: the id the original gives an L2 level's order (a hash of the
price) and comparing two BookLevel objects (the original fails in its Price there; argv[1] = site path)."""
import sys
import warnings

sys.path.insert(0, sys.argv[1])
warnings.filterwarnings("ignore")

from nautilus_trader.model.book import BookLevel, OrderBook  # noqa: E402
from nautilus_trader.model.data import BookOrder, OrderBookDelta, OrderBookDeltas, OrderBookDepth10  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import BookAction, BookType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId  # noqa: E402
from nautilus_trader.model.objects import Price, Quantity  # noqa: E402

IID = InstrumentId.from_str("EUR/USD.SIM")
SITE = sys.argv[1]


def tryit(label, f):
    try:
        print(label, "->", f())
    except Exception as e:  # noqa: BLE001
        print(label, "raised", type(e).__name__, str(e).replace(SITE, "<site>")[:200])


def bo(side, p, s, oid=0, prec=5, sprec=0):
    return BookOrder(side, Price(p, prec), Quantity(s, sprec), oid)


def state(b):
    return ([(str(x.price), x.size(), len(x.orders())) for x in b.bids()],
            [(str(x.price), x.size(), len(x.orders())) for x in b.asks()], b.sequence, b.ts_last, b.update_count)


B, S = OrderSide.BUY, OrderSide.SELL
print("== L1 delete")
b = OrderBook(IID, BookType.L1_MBP)
b.update(bo(B, 1.1, 5), 1, sequence=1)
b.update(bo(S, 1.2, 6), 2, sequence=2)
tryit("delete other price", lambda: (b.delete(bo(B, 1.0, 5), 3), state(b)))
tryit("delete same price", lambda: (b.delete(bo(B, 1.1, 2), 4), state(b)))
tryit("delete ask same", lambda: (b.delete(bo(S, 1.2, 6, 9), 5), state(b)))
tryit("update size 0", lambda: (b.update(bo(B, 1.1, 0), 6), state(b)))
tryit("delta delete", lambda: (b.apply_delta(OrderBookDelta(IID, BookAction.DELETE, bo(B, 1.3, 1), 0, 0, 7, 7)),
                               state(b)))
tryit("delta update", lambda: (b.apply_delta(OrderBookDelta(IID, BookAction.UPDATE, bo(B, 1.05, 2), 0, 0, 8, 8)),
                               state(b)))
tryit("quote zero size", lambda: (b.update_quote_tick(QuoteTick(IID, Price(1.1, 5), Price(1.2, 5),
                                                               Quantity(0, 0), Quantity(1, 0), 9, 9)), state(b)))
print("== L2 sizes and zero")
b = OrderBook(IID, BookType.L2_MBP)
tryit("add 0", lambda: (b.add(bo(B, 1.1, 0), 1), state(b)))
tryit("add frac", lambda: (b.add(bo(B, 1.1, 2.5, 0, 5, 2), 2), state(b)))
tryit("add big", lambda: (b.add(bo(S, 1.2, 1500000), 3), state(b)))
tryit("add frac ask", lambda: (b.add(bo(S, 1.3, 0.125, 0, 5, 3), 4), state(b)))
tryit("pprint", lambda: b.pprint())
tryit("update 0", lambda: (b.update(bo(B, 1.1, 0), 5), state(b)))
tryit("update to 0 L2 then pprint", lambda: b.pprint(5))
tryit("add same price other id", lambda: (b.add(bo(S, 1.2, 7, 55), 6), state(b)))
tryit("level orders", lambda: [(str(o.price), str(o.size)) for o in b.asks()[0].orders()])
tryit("delete by price", lambda: (b.delete(bo(S, 1.2, 1, 77), 7), state(b)))
tryit("delete ts lower", lambda: (b.delete(bo(S, 1.3, 1), 2), state(b)))
print("== L3")
b = OrderBook(IID, BookType.L3_MBO)
tryit("add", lambda: (b.add(bo(B, 1.1, 5, 1), 1), b.add(bo(B, 1.1, 3, 2), 2), state(b)))
tryit("add dup id", lambda: (b.add(bo(B, 1.1, 4, 1), 3), state(b)))
tryit("add dup id other price", lambda: (b.add(bo(B, 1.0, 4, 2), 4), state(b)))
tryit("update id other price", lambda: (b.update(bo(B, 1.05, 9, 1), 5), state(b)))
tryit("level orders", lambda: [[repr(o) for o in x.orders()] for x in b.bids()])
tryit("update size 0", lambda: (b.update(bo(B, 1.05, 0, 1), 6), state(b)))
tryit("delete id other price", lambda: (b.delete(bo(B, 1.3, 1, 2), 7), state(b)))
tryit("pprint", lambda: b.pprint())
tryit("best sizes", lambda: (str(b.best_bid_size()), str(b.best_ask_size())))
print("== apply")
b = OrderBook(IID, BookType.L2_MBP)
d = OrderBookDelta(IID, BookAction.ADD, bo(B, 1.1, 5, 1), 0, 3, 10, 11)
tryit("apply delta", lambda: (b.apply(d), state(b)))
tryit("apply deltas", lambda: (b.apply(OrderBookDeltas(IID, [d])), state(b)))
dep = OrderBookDepth10(IID, [bo(B, 1.0, 1)] * 10, [bo(S, 1.2, 1)] * 10, [1] * 10, [1] * 10, 0, 4, 20, 21)
tryit("apply depth", lambda: (b.apply(dep), state(b)))
tryit("depth to_quote_tick", lambda: repr(dep.to_quote_tick()))
other = OrderBookDelta(InstrumentId.from_str("GBP/USD.SIM"), BookAction.ADD, bo(B, 1.3, 5, 1), 0, 3, 30, 31)
tryit("apply other instrument", lambda: (b.apply_delta(other), state(b)))
tryit("delta seq ts", lambda: (b.apply_delta(OrderBookDelta(IID, BookAction.ADD, bo(B, 0.9, 5, 1), 0, 50, 5, 6)),
                               state(b)))
print("== BookLevel")
lvl = b.bids()[0]
tryit("attrs", lambda: sorted(n for n in dir(lvl) if not n.startswith("_")))
tryit("repr", lambda: repr(lvl).split(', order_id=')[0])
tryit("price/side", lambda: (repr(lvl.price), repr(lvl.side)))
print("== deltas misc")
tryit("delta from_dict", lambda: repr(OrderBookDelta.from_dict(OrderBookDelta.to_dict(d))))
tryit("deltas to_dict", lambda: OrderBookDeltas.to_dict(OrderBookDeltas(IID, [d])))
tryit("batch", lambda: [repr(x)[:60] for x in OrderBookDeltas.batch([d, d])])
tryit("order from_dict", lambda: repr(BookOrder.from_dict({"side": "BUY", "price": "1.1", "size": "5",
                                                           "order_id": 3})))
tryit("delta None order delete", lambda: repr(OrderBookDelta(IID, BookAction.DELETE, None, 0, 0, 1, 1)))
tryit("delta None order clear", lambda: repr(OrderBookDelta(IID, BookAction.CLEAR, None, 0, 0, 1, 1)))
tryit("delta kw", lambda: repr(OrderBookDelta(instrument_id=IID, action=BookAction.ADD, order=bo(B, 1.1, 5, 1),
                                              flags=0, sequence=1, ts_event=2, ts_init=3)))
tryit("delta defaults", lambda: repr(OrderBookDelta(IID, BookAction.ADD, bo(B, 1.1, 5, 1))))
tryit("deltas flags", lambda: OrderBookDeltas(IID, [OrderBookDelta(IID, BookAction.ADD, bo(B, 1.1, 5, 1), 128, 1,
                                                                   2, 3)]).flags)
tryit("order hash eq", lambda: hash(bo(B, 1.1, 5, 1)) == hash(bo(B, 1.1, 5, 1)))
tryit("delta hash", lambda: type(hash(d)).__name__)
dep = OrderBookDepth10(IID, [bo(B, 1.0, 1)] * 2, [bo(S, 1.2, 1)] * 2, [1] * 2, [2] * 2, 0, 4, 20, 21)
r = repr(dep)
tryit("depth repr tail", lambda: r[r.index("asks="):])
tryit("depth eq", lambda: dep == OrderBookDepth10(IID, [bo(B, 1.0, 1)] * 2, [bo(S, 1.2, 1)] * 2, [1] * 2, [2] * 2,
                                                  0, 4, 20, 21))
tryit("depth empty", lambda: repr(OrderBookDepth10(IID, [], [], [], [], 0, 4, 20, 21)))
tryit("depth 11", lambda: repr(OrderBookDepth10(IID, [bo(B, 1.0, 1)] * 11, [bo(S, 1.2, 1)] * 11, [1] * 11,
                                                [1] * 11, 0, 4, 20, 21))[:60])
d = OrderBookDelta(IID, BookAction.ADD, bo(B, 1.1, 5, 1), 0, 3, 10, 11)
dl = OrderBookDelta(IID, BookAction.ADD, bo(B, 1.1, 5, 1), 128, 4, 12, 13)
tryit("batch dd", lambda: [len(x.deltas) for x in OrderBookDeltas.batch([d, d])])
tryit("batch d last d", lambda: [len(x.deltas) for x in OrderBookDeltas.batch([d, dl, d])])
tryit("batch last last", lambda: [len(x.deltas) for x in OrderBookDeltas.batch([dl, dl])])
tryit("batch empty", lambda: OrderBookDeltas.batch([]))
tryit("delta add size0", lambda: repr(OrderBookDelta(IID, BookAction.ADD, bo(B, 1.1, 0, 1), 0, 3, 10, 11)))
tryit("delta update None", lambda: repr(OrderBookDelta(IID, BookAction.UPDATE, None, 0, 3, 10, 11)))
tryit("bookorder 3 args", lambda: repr(BookOrder(B, Price(1.1, 5), Quantity(1, 0))))
for bt in (BookType.L1_MBP, BookType.L2_MBP, BookType.L3_MBO):
    b = OrderBook(IID, bt)
    tryit(f"{bt} to_quote_tick empty", lambda: repr(b.to_quote_tick()))
    b.update(bo(B, 1.1, 5, 1), 1)
    b.update(bo(S, 1.1, 6, 2), 2)
    tryit(f"{bt} integrity locked", lambda: b.check_integrity())
    b.update(bo(S, 1.05, 6, 2), 3)
    tryit(f"{bt} integrity crossed", lambda: b.check_integrity())
    tryit(f"{bt} to_quote_tick one side", lambda: (b.clear_asks(4), repr(b.to_quote_tick())))
    tryit(f"{bt} best one side", lambda: (str(b.best_ask_price()), b.spread(), b.midpoint()))
b = OrderBook(IID, BookType.L2_MBP)
b.add(bo(S, 1.2, 5), 1)
b.add(bo(S, 1.3, 5), 1)
tryit("worst over", lambda: str(b.get_worst_px_for_quantity(Quantity(100, 0), B)))
tryit("worst exact", lambda: str(b.get_worst_px_for_quantity(Quantity(5, 0), B)))
tryit("worst sell empty", lambda: str(b.get_worst_px_for_quantity(Quantity(5, 0), S)))
tryit("avg exact", lambda: b.get_avg_px_for_quantity(Quantity(5, 0), B))
tryit("qty for price below", lambda: b.get_quantity_for_price(Price(1.1, 5), B))
tryit("qty at level ask", lambda: repr(b.get_quantity_at_level(Price(1.2, 5), B, 2)))
tryit("qty at level ask sell", lambda: repr(b.get_quantity_at_level(Price(1.2, 5), S, 2)))
tryit("crossed sell", lambda: b.get_all_crossed_levels(S, Price(1.0, 5), 0))
tryit("crossed buy all", lambda: [str(x) for x in b.get_all_crossed_levels(B, Price(2.0, 5), 1)])
tryit("pprint 0", lambda: b.pprint(0))
tryit("pprint 1 ask only", lambda: b.pprint(1))
tryit("str", lambda: str(b) == repr(b))
tryit("ts props", lambda: (b.ts_event, b.ts_init))
b3 = OrderBook(IID, BookType.L3_MBO)
for i in range(4):
    b3.add(bo(B, 1.1, i + 1, 10 + i), 1)
tryit("L3 pprint", lambda: b3.pprint())
tryit("L3 best size", lambda: str(b3.best_bid_size()))
tryit("L3 update keep place", lambda: (b3.update(bo(B, 1.1, 9, 10), 2), [str(o.size) for o in b3.bids()[0].orders()]))
tryit("L3 add dup keep place", lambda: (b3.add(bo(B, 1.1, 7, 11), 2), [str(o.size) for o in b3.bids()[0].orders()]))
tryit("L3 update missing", lambda: (b3.update(bo(B, 1.1, 2, 99), 2),
                                    [(o.order_id, str(o.size)) for o in b3.bids()[0].orders()]))

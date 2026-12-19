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
"""spec37: the order book object on its own - BookOrder, OrderBookDelta, OrderBookDeltas, OrderBookDepth10 and
OrderBook (L1_MBP, L2_MBP, L3_MBO): add / update / delete / clear, deltas and depth, best prices and sizes, spread,
midpoint, levels, average and worst prices for a quantity, quantities for a price, quote and trade ticks, pprint,
counters, integrity (argv[1] = site path)"""
import sys
import warnings

sys.path.insert(0, sys.argv[1])
warnings.filterwarnings("ignore")

from nautilus_trader.model.book import OrderBook  # noqa: E402
from nautilus_trader.model.data import BookOrder, OrderBookDelta, OrderBookDeltas, OrderBookDepth10  # noqa: E402
from nautilus_trader.model.data import QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AggressorSide, BookAction, BookType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId, TradeId  # noqa: E402
from nautilus_trader.model.objects import Price, Quantity  # noqa: E402

SITE = sys.argv[1]
IID = InstrumentId.from_str("EUR/USD.SIM")


def tryit(label, f):
    try:
        r = f()
        print(label, "->", r)
    except Exception as e:  # noqa: BLE001 - the probe prints what each side raises
        print(label, "raised", type(e).__name__, str(e).replace(SITE, "<site>")[:200])


def px(v):
    return Price(v, 5)


def qty(v):
    return Quantity.from_int(v)


def lv(levels):
    return [(str(x.price), str(x.size()), round(x.exposure(), 6), len(x.orders()), str(x.side)) for x in levels]


def show(book, tag):
    tryit(tag + " best", lambda: (str(book.best_bid_price()), str(book.best_ask_price()), str(book.best_bid_size()),
                                  str(book.best_ask_size())))
    tryit(tag + " spread/mid", lambda: (book.spread(), book.midpoint()))
    tryit(tag + " bids", lambda: lv(book.bids()))
    tryit(tag + " asks", lambda: lv(book.asks()))
    tryit(tag + " counters", lambda: (book.sequence, book.ts_last, book.update_count, book.ts_event, book.ts_init))


print("===== BookOrder")
o = BookOrder(OrderSide.BUY, px(1.1), qty(5), 7)
tryit("repr", lambda: repr(o))
tryit("str", lambda: str(o))
tryit("fields", lambda: (str(o.side), str(o.price), str(o.size), o.order_id))
tryit("exposure", lambda: o.exposure())
tryit("signed_size", lambda: (o.signed_size(), BookOrder(OrderSide.SELL, px(1.1), qty(5), 1).signed_size()))
tryit("eq", lambda: o == BookOrder(OrderSide.BUY, px(1.1), qty(5), 7))
tryit("to_dict", lambda: BookOrder.to_dict(o))
tryit("no side", lambda: repr(BookOrder(OrderSide.NO_ORDER_SIDE, px(1.1), qty(5), 0)))
tryit("hash", lambda: type(hash(o)).__name__)

print("===== OrderBookDelta")
d = OrderBookDelta(IID, BookAction.ADD, o, 0, 3, 10, 11)
tryit("repr", lambda: repr(d))
tryit("fields", lambda: (str(d.instrument_id), str(d.action), repr(d.order), d.flags, d.sequence, d.ts_event,
                         d.ts_init))
tryit("clear", lambda: repr(OrderBookDelta.clear(IID, 5, 20, 21)))
tryit("to_dict", lambda: OrderBookDelta.to_dict(d))
tryit("eq", lambda: d == OrderBookDelta(IID, BookAction.ADD, o, 0, 3, 10, 11))
tryit("no order", lambda: repr(OrderBookDelta(IID, BookAction.ADD, None, 0, 3, 10, 11)))

print("===== OrderBookDeltas")
d2 = OrderBookDelta(IID, BookAction.ADD, BookOrder(OrderSide.SELL, px(1.1002), qty(4), 8), 0, 4, 12, 13)
ds = OrderBookDeltas(IID, [d, d2])
tryit("repr", lambda: repr(ds))
tryit("fields", lambda: (str(ds.instrument_id), len(ds.deltas), ds.is_snapshot, ds.flags, ds.sequence, ds.ts_event,
                         ds.ts_init))
tryit("empty", lambda: repr(OrderBookDeltas(IID, [])))
tryit("snapshot", lambda: OrderBookDeltas(IID, [OrderBookDelta.clear(IID, 1, 1, 1), d]).is_snapshot)

print("===== OrderBookDepth10")
bids = [BookOrder(OrderSide.BUY, px(1.1 - i * 0.0001), qty(10 + i), 0) for i in range(10)]
asks = [BookOrder(OrderSide.SELL, px(1.1001 + i * 0.0001), qty(20 + i), 0) for i in range(10)]
dep = None
try:
    dep = OrderBookDepth10(IID, bids, asks, [1] * 10, [2] * 10, 0, 9, 30, 31)
    print("depth ok")
except Exception as e:  # noqa: BLE001
    print("depth raised", type(e).__name__, e)
if dep is not None:
    tryit("depth repr", lambda: repr(dep)[:300])
    tryit("depth fields", lambda: (len(dep.bids), len(dep.asks), dep.bid_counts[:2], dep.ask_counts[:2], dep.flags,
                                   dep.sequence, dep.ts_event, dep.ts_init))
tryit("depth short", lambda: repr(OrderBookDepth10(IID, bids[:3], asks[:3], [1] * 3, [2] * 3, 0, 9, 30, 31))[:80])

for bt in (BookType.L2_MBP, BookType.L3_MBO, BookType.L1_MBP):
    print("=====", bt)
    book = OrderBook(IID, bt)
    tryit("repr empty", lambda: repr(book))
    show(book, "empty")
    tryit("pprint empty", lambda: book.pprint())
    tryit("add b1", lambda: book.add(BookOrder(OrderSide.BUY, px(1.10000), qty(5), 1), 0, 1, 100))
    tryit("add b2", lambda: book.add(BookOrder(OrderSide.BUY, px(1.10000), qty(3), 2), 0, 2, 101))
    tryit("add b3", lambda: book.add(BookOrder(OrderSide.BUY, px(1.09990), qty(7), 3), 0, 3, 102))
    tryit("add a1", lambda: book.add(BookOrder(OrderSide.SELL, px(1.10020), qty(4), 4), 0, 4, 103))
    tryit("add a2", lambda: book.add(BookOrder(OrderSide.SELL, px(1.10030), qty(9), 5), 0, 5, 104))
    show(book, "after add")
    tryit("pprint", lambda: book.pprint())
    tryit("pprint 1", lambda: book.pprint(1))
    tryit("avg buy 6", lambda: book.get_avg_px_for_quantity(qty(6), OrderSide.BUY))
    tryit("avg sell 6", lambda: book.get_avg_px_for_quantity(qty(6), OrderSide.SELL))
    tryit("avg buy 100", lambda: book.get_avg_px_for_quantity(qty(100), OrderSide.BUY))
    tryit("worst buy 6", lambda: str(book.get_worst_px_for_quantity(qty(6), OrderSide.BUY)))
    tryit("worst sell 9", lambda: str(book.get_worst_px_for_quantity(qty(9), OrderSide.SELL)))
    tryit("qty for buy 1.1003", lambda: book.get_quantity_for_price(px(1.1003), OrderSide.BUY))
    tryit("qty for sell 1.0999", lambda: book.get_quantity_for_price(px(1.0999), OrderSide.SELL))
    tryit("qty at level", lambda: book.get_quantity_at_level(px(1.1), OrderSide.BUY, 5))
    tryit("update b1", lambda: book.update(BookOrder(OrderSide.BUY, px(1.10000), qty(1), 1), 0, 6, 105))
    show(book, "after update")
    tryit("delete a1", lambda: book.delete(BookOrder(OrderSide.SELL, px(1.10020), qty(4), 4), 0, 7, 106))
    show(book, "after delete")
    tryit("delete missing", lambda: book.delete(BookOrder(OrderSide.SELL, px(1.20000), qty(4), 99), 0, 8, 107))
    tryit("update missing", lambda: book.update(BookOrder(OrderSide.SELL, px(1.20000), qty(4), 98), 0, 9, 108))
    show(book, "after missing")
    tryit("apply_delta add", lambda: book.apply_delta(OrderBookDelta(
        IID, BookAction.ADD, BookOrder(OrderSide.SELL, px(1.10010), qty(2), 11), 0, 10, 109, 110)))
    tryit("apply_deltas", lambda: book.apply_deltas(OrderBookDeltas(IID, [
        OrderBookDelta(IID, BookAction.UPDATE, BookOrder(OrderSide.SELL, px(1.10010), qty(6), 11), 0, 11, 111, 112),
        OrderBookDelta(IID, BookAction.ADD, BookOrder(OrderSide.BUY, px(1.09980), qty(8), 12), 0, 12, 113, 114)])))
    show(book, "after deltas")
    tryit("crossed add", lambda: book.add(BookOrder(OrderSide.BUY, px(1.10050), qty(1), 13), 0, 13, 115))
    show(book, "after crossed")
    tryit("integrity", lambda: book.check_integrity())
    tryit("crossed levels", lambda: [str(x) for x in book.get_all_crossed_levels(OrderSide.BUY, px(1.10010), 5)])
    tryit("to_quote_tick", lambda: repr(book.to_quote_tick()))
    tryit("clear_bids", lambda: book.clear_bids(116, 14))
    show(book, "after clear_bids")
    tryit("clear", lambda: book.clear(117, sequence=15))
    show(book, "after clear")
    tryit("delta clear", lambda: book.apply_delta(OrderBookDelta.clear(IID, 16, 118, 119)))
    if dep is not None:
        tryit("apply_depth", lambda: book.apply_depth(dep))
        show(book, "after depth")
    q = QuoteTick(IID, px(1.20000), px(1.20010), qty(11), qty(12), 200, 201)
    tryit("update_quote_tick", lambda: book.update_quote_tick(q))
    show(book, "after quote")
    t = TradeTick(IID, px(1.20005), qty(3), AggressorSide.BUYER, TradeId("T1"), 202, 203)
    tryit("update_trade_tick", lambda: book.update_trade_tick(t))
    show(book, "after trade")
    tryit("apply quote", lambda: book.apply(q))
    tryit("reset", lambda: book.reset())
    show(book, "after reset")
    tryit("repr end", lambda: repr(book))
    tryit("fields", lambda: (str(book.instrument_id), str(book.book_type)))
tryit("kw ctor", lambda: repr(OrderBook(instrument_id=IID, book_type=BookType.L2_MBP)))
tryit("no type", lambda: repr(OrderBook(IID)))
import nautilus_trader.model as model  # noqa: E402
import nautilus_trader.model.book as mbook  # noqa: E402
import nautilus_trader.model.data as mdata  # noqa: E402
tryit("model.BookLevel", lambda: getattr(model, "BookLevel", None) is mbook.BookLevel)
tryit("data.BookLevel", lambda: hasattr(mdata, "BookLevel"))
tryit("book names", lambda: sorted(n for n in dir(mbook) if not n.startswith("_")
                                   and n not in ("pd", "pickle", "itemgetter")))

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
"""spec39: order books in a backtest - subscribe_order_book_deltas / _at_interval / _depth with only quotes fed, with
deltas fed and with depth fed; what on_order_book_deltas / on_order_book / on_order_book_depth receive, the cache's
book (order_book, has_order_book, book_update_count) and market orders against a venue with an L2 book
(argv[1] = site path)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import BookOrder, OrderBookDelta, OrderBookDepth10, QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, BookAction, BookType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
IID = INST.id
SEC = 1_000_000_000
T0 = 1_700_000_000_000_000_000
LAST = 128


def say(*a):
    print(*a, flush=True)


def t(ts):
    return (ts - T0) / SEC


def book_text(book):
    if book is None:
        return "None"
    return (f"{type(book).__name__} {book.book_type.name} bid {book.best_bid_price()} x {book.best_bid_size()} "
            f"ask {book.best_ask_price()} x {book.best_ask_size()} levels {len(book.bids())}/{len(book.asks())} "
            f"updates {book.update_count} seq {book.sequence} ts {t(book.ts_last)}")


def bo(side, px, size, oid):
    return BookOrder(side, Price(px, 5), Quantity.from_int(size), oid)


def quotes(n=12, start=1):
    out = []
    for i in range(n):
        px = 1.1 + i * 0.0001
        ts = T0 + (start + i) * SEC
        out.append(QuoteTick(IID, Price(px, 5), Price(px + 0.0002, 5), Quantity.from_int(5), Quantity.from_int(6),
                             ts, ts))
    return out


def deltas(n=6, first=1):
    out = []
    ts = T0 + first * SEC
    out.append(OrderBookDelta.clear(IID, 1, ts, ts))
    seq = 1
    snap = [bo(OrderSide.BUY, 1.1, 5, 1), bo(OrderSide.BUY, 1.0999, 3, 2), bo(OrderSide.SELL, 1.1002, 4, 3),
            bo(OrderSide.SELL, 1.1003, 9, 4)]
    for k, o in enumerate(snap):
        seq += 1
        out.append(OrderBookDelta(IID, BookAction.ADD, o, LAST if k == len(snap) - 1 else 0, seq, ts, ts))
    for i in range(n):
        ts = T0 + (first + 1 + i) * SEC
        seq += 1
        out.append(OrderBookDelta(IID, BookAction.UPDATE, bo(OrderSide.SELL, 1.1002, 4 + i, 3), 0, seq, ts, ts))
        seq += 1
        out.append(OrderBookDelta(IID, BookAction.UPDATE, bo(OrderSide.BUY, 1.1, 5 + i, 1), LAST, seq, ts, ts))
    return out


def depths(n=4):
    out = []
    for i in range(n):
        ts = T0 + (1 + i) * SEC
        bids = [bo(OrderSide.BUY, 1.1 - k * 0.0001 + i * 0.0001, 1 + k, 0) for k in range(10)]
        asks = [bo(OrderSide.SELL, 1.1002 + k * 0.0001 + i * 0.0001, 2 + k, 0) for k in range(10)]
        out.append(OrderBookDepth10(IID, bids, asks, [1] * 10, [1] * 10, 0, i + 1, ts, ts))
    return out


class Probe(Strategy):
    def __init__(self, subs, trade=False):
        super().__init__()
        self.subs = subs
        self.trade = trade
        self.sent = False

    def on_start(self):
        for kind, kw in self.subs:
            say("subscribe", kind, sorted((k, str(v)) for k, v in kw.items()))
            if kind == "quote_ticks":
                self.subscribe_quote_ticks(IID)
            else:
                getattr(self, "subscribe_" + kind)(IID, **kw)
        say("start cache book", book_text(self.cache.order_book(IID)), "has", self.cache.has_order_book(IID))

    def on_quote_tick(self, tick):
        say("quote", t(tick.ts_event), "cache book", book_text(self.cache.order_book(IID)))
        self._maybe_trade()

    def on_order_book_deltas(self, d):
        say("deltas", t(d.ts_event), type(d).__name__, len(d.deltas), "snapshot", d.is_snapshot, "seq", d.sequence,
            "flags", d.flags)
        say("  cache book", book_text(self.cache.order_book(IID)))
        if d.flags & LAST:
            self._maybe_trade()

    def on_order_book(self, book):
        same = book is self.cache.order_book(IID)
        say("book", t(self.clock.timestamp_ns()), book_text(book), "is cache book", same)

    def on_order_book_depth(self, depth):
        say("depth", t(depth.ts_event), type(depth).__name__, "seq", depth.sequence, "bid0", depth.bids[0].price,
            "ask0", depth.asks[0].price)
        say("  cache book", book_text(self.cache.order_book(IID)))
        self._maybe_trade()

    def _maybe_trade(self):
        book = self.cache.order_book(IID)
        ready = book is None or (book.best_bid_price() is not None and book.best_ask_price() is not None)
        if self.trade and not self.sent and ready:
            self.sent = True
            say("submit market buy 10000")
            self.submit_order(self.order_factory.market(IID, OrderSide.BUY, Quantity.from_int(10000)))

    def on_order_event(self, e):
        name = type(e).__name__
        if name == "OrderFilled":
            say("event", name, t(e.ts_event), e.order_side.name, e.last_qty, "@", e.last_px)
        elif name in ("OrderRejected", "OrderDenied", "OrderCanceled", "OrderExpired"):
            say("event", name, t(e.ts_event), getattr(e, "reason", ""))
        else:
            say("event", name, t(e.ts_event))

    def on_stop(self):
        say("stop cache book", book_text(self.cache.order_book(IID)), "has", self.cache.has_order_book(IID),
            "update count", self.cache.book_update_count(IID))
        for o in self.cache.orders():
            say("  order", o.status.name, "filled", o.filled_qty, "leaves", o.leaves_qty, "avg", o.avg_px)


def run(label, subs, data, venue_book=None, trade=False):
    say("=====", label)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    kw = {} if venue_book is None else {"book_type": venue_book}
    try:
        engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                         starting_balances=[Money(1_000_000, USD)], base_currency=USD, **kw)
        engine.add_instrument(INST)
        engine.add_data(data)
        engine.add_strategy(Probe(subs, trade))
        engine.run()
    except Exception as exc:  # noqa: BLE001
        say("run raised", type(exc).__name__, str(exc)[:200])
    engine.dispose()


DELTAS = ("order_book_deltas", {})
L1D = ("order_book_deltas", {"book_type": BookType.L1_MBP})
IVL = ("order_book_at_interval", {"interval_ms": 2000})
IVL1 = ("order_book_at_interval", {"book_type": BookType.L1_MBP, "interval_ms": 2000})
DEPTH = ("order_book_depth", {})

run("quotes, deltas subscribed", [DELTAS], quotes())
run("quotes, L1 deltas subscribed", [L1D], quotes())
run("quotes, interval subscribed", [IVL], quotes())
run("quotes, L1 interval subscribed", [IVL1], quotes())
run("quotes, nothing subscribed", [], quotes(4))
run("deltas fed, deltas subscribed", [DELTAS], deltas(), BookType.L2_MBP)
run("deltas fed, interval subscribed", [IVL], deltas(), BookType.L2_MBP)
run("deltas fed, nothing subscribed", [], deltas(3), BookType.L2_MBP)
run("deltas fed, L1 venue", [DELTAS], deltas(3), BookType.L1_MBP)
run("depth fed, depth subscribed", [DEPTH], depths(), BookType.L2_MBP)
run("depth fed, deltas subscribed", [DELTAS], depths(), BookType.L2_MBP)
run("quotes then deltas from 6, interval subscribed", [IVL], sorted(quotes() + deltas(4, 6), key=lambda x: x.ts_init),
    BookType.L2_MBP)
run("depth fed, interval subscribed", [IVL], depths(6), BookType.L2_MBP)
run("quotes, L2 venue, buy 10000", [], quotes(4), BookType.L2_MBP, True)
run("deltas fed, buy 10000", [DELTAS], deltas(3), BookType.L2_MBP, True)
run("quotes, L1 venue, buy 10000 on quote", [("quote_ticks", {})], quotes(4), None, True)
run("quotes, deltas subscribed, buy 10000 on quote", [("quote_ticks", {}), DELTAS], quotes(4), None, True)

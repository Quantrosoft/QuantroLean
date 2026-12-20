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
"""black-box probe, part 87: nautilus_trader.persistence.catalog.ParquetDataCatalog - a new catalog on a missing
folder, the empty reads, write_data of an instrument, quote ticks, trade ticks and bars (also an empty list, unsorted
data, mixed types, the same range twice), the reads back with and without instrument / bar type and start / end
filters, query, list_data_types, a second catalog on the same folder. 96 corpus files use the catalog. Prints only
return values and the folder names below data/, never the file contents. (argv[1] = site)"""
import os
import shutil
import sys
import tempfile
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.model.data import Bar, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AggressorSide  # noqa: E402
from nautilus_trader.model.identifiers import TradeId  # noqa: E402
from nautilus_trader.persistence.catalog import ParquetDataCatalog  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402

INST = TestInstrumentProvider.btcusdt_binance()
EUR = TestInstrumentProvider.default_fx_ccy("EUR/USD")
P, Q = INST.make_price, INST.make_qty
S = 1_000_000_000


def show(label, f):
    try:
        v = f()
    except Exception as e:  # noqa: BLE001
        print(label, "->", type(e).__name__, mask(str(e)))
        return None
    if isinstance(v, list):
        print(label, "-> list", len(v), [mask(repr(x))[:110] for x in v])
    elif isinstance(v, ParquetDataCatalog):
        print(label, "-> ParquetDataCatalog")
    else:
        print(label, "->", type(v).__name__, mask(repr(v)))
    return v


def mask(text):
    for t in (tmp, tmp.replace(os.sep, "/")):
        text = text.replace(t, "<tmp>")
    return text


def tree(root):
    out = []
    data = os.path.join(root, "data")
    if not os.path.isdir(data):
        return "no data folder"
    for d, _, files in sorted(os.walk(data)):
        rel = os.path.relpath(d, data).replace(os.sep, "/")
        if files:
            out.append(f"{rel}: {len(files)} file(s)")
    return out


def quote(i, bid, ask, inst=INST):
    return QuoteTick(inst.id, inst.make_price(bid), inst.make_price(ask), inst.make_qty(1), inst.make_qty(1), i * S,
                     i * S)


tmp = os.path.join(tempfile.gettempdir(), "spec87_probe")   # fixed: "already exists" prints the full path
shutil.rmtree(tmp, ignore_errors=True)
os.makedirs(tmp)
try:
    root = os.path.join(tmp, "cat")
    cat = show("new on missing folder", lambda: ParquetDataCatalog(root))
    print("folder made", os.path.isdir(root))
    show("path", lambda: cat.path.replace(tmp.replace(os.sep, "/"), "<tmp>").replace(tmp, "<tmp>"))
    for name in ("instruments", "quote_ticks", "trade_ticks", "bars", "list_data_types"):
        show(f"empty {name}", lambda name=name: getattr(cat, name)())
    show("write []", lambda: cat.write_data([]))
    print("tree", tree(root))
    show("write instrument", lambda: cat.write_data([INST]))
    print("tree", tree(root))
    got = show("instruments", lambda: cat.instruments())
    print("same object", got[0] is INST if got else None, "equal", got[0] == INST if got else None)
    show("instruments by id str", lambda: cat.instruments(instrument_ids=[str(INST.id)]))
    show("instruments by other id", lambda: cat.instruments(instrument_ids=["EUR/USD.SIM"]))
    show("instruments by class", lambda: cat.instruments(instrument_type=type(INST)))
    show("write instrument again", lambda: cat.write_data([INST]))
    show("instruments after twice", lambda: cat.instruments())
    print("tree", tree(root))

    qs = [quote(i, 100 + i, 101 + i) for i in (3, 1, 2)]
    show("write unsorted quotes", lambda: cat.write_data(qs))
    qs2 = [quote(i, 100 + i, 101 + i) for i in (1, 2, 3)]
    show("write sorted quotes", lambda: cat.write_data(qs2))
    print("tree", tree(root))
    show("write overlapping quotes", lambda: cat.write_data([quote(2, 1, 2), quote(5, 3, 4)]))
    print("tree", tree(root))
    show("write later quotes", lambda: cat.write_data([quote(7, 107, 108), quote(8, 108, 109)]))
    print("tree", tree(root))
    show("quote_ticks", lambda: [(x.ts_init // S, str(x.bid_price)) for x in cat.quote_ticks()])
    show("quote_ticks by id", lambda: len(cat.quote_ticks(instrument_ids=[str(INST.id)])))
    show("quote_ticks by other id", lambda: len(cat.quote_ticks(instrument_ids=["EUR/USD.SIM"])))
    show("quote_ticks start 2 end 7", lambda: [x.ts_init // S for x in cat.quote_ticks(start=2 * S, end=7 * S)])
    show("quote_ticks start str", lambda: len(cat.quote_ticks(start="1970-01-01T00:00:02Z")))
    show("query QuoteTick", lambda: [x.ts_init // S for x in cat.query(QuoteTick)])
    show("query QuoteTick ids", lambda: len(cat.query(QuoteTick, identifiers=[str(INST.id)])))
    show("write EUR quotes", lambda: cat.write_data([quote(1, 1.1, 1.2, EUR), quote(2, 1.1, 1.2, EUR)]))
    show("quote_ticks all", lambda: [(str(x.instrument_id), x.ts_init // S) for x in cat.quote_ticks()])
    print("tree", tree(root))

    trades = [TradeTick(INST.id, P(100 + i), Q(1), AggressorSide.BUYER, TradeId(str(i)), i * S, i * S)
              for i in (1, 2)]
    show("write trades", lambda: cat.write_data(trades))
    show("trade_ticks", lambda: [(x.ts_init // S, str(x.price), str(x.trade_id)) for x in cat.trade_ticks()])

    bt = BarType.from_str("BTCUSDT.BINANCE-1-MINUTE-LAST-EXTERNAL")
    bt2 = BarType.from_str("BTCUSDT.BINANCE-5-MINUTE-LAST-EXTERNAL")
    bars = [Bar(bt, P(100), P(102), P(99), P(101), Q(5), i * 60 * S, i * 60 * S) for i in (1, 2, 3)]
    show("write bars", lambda: cat.write_data(bars))
    show("write bars 5m", lambda: cat.write_data([Bar(bt2, P(1), P(2), P(1), P(2), Q(1), 300 * S, 300 * S)]))
    show("bars", lambda: [(str(x.bar_type), x.ts_init // S) for x in cat.bars()])
    show("bars by type", lambda: len(cat.bars(bar_types=[str(bt)])))
    show("bars by type obj", lambda: len(cat.bars(bar_types=[bt])))
    show("bars by id", lambda: len(cat.bars(instrument_ids=[str(INST.id)])))
    show("bars start", lambda: len(cat.bars(start=120 * S)))
    show("write mixed", lambda: cat.write_data([quote(20, 1, 2), trades[0]]))
    show("list_data_types", lambda: cat.list_data_types())
    print("tree", tree(root))

    cat2 = show("second catalog", lambda: ParquetDataCatalog(root))
    show("second instruments", lambda: len(cat2.instruments()))
    show("second quote_ticks", lambda: len(cat2.quote_ticks()))
    show("second bars", lambda: len(cat2.bars()))
    show("write touching end", lambda: cat.write_data([quote(3, 1, 2)]))
    show("write touching start", lambda: cat.write_data([quote(6, 1, 2), quote(7, 1, 2)]))
    show("write between", lambda: cat.write_data([quote(4, 1, 2), quote(5, 1, 2)]))
    show("get_intervals", lambda: cat.get_intervals(QuoteTick, str(INST.id)))
    show("get_intervals EUR", lambda: cat.get_intervals(QuoteTick, "EUR/USD.SIM"))
    show("get_intervals bar", lambda: cat.get_intervals(Bar, str(bt)))
    print("tree", tree(root))

    # order across instruments with equal ts_init (one stream per instrument folder, merged)
    root3 = os.path.join(tmp, "three")
    cat3 = ParquetDataCatalog(root3)
    fx = {c: TestInstrumentProvider.default_fx_ccy(c) for c in ("EUR/USD", "GBP/USD", "AUD/USD", "USD/JPY")}
    for c in ("GBP/USD", "USD/JPY", "AUD/USD", "EUR/USD"):
        cat3.write_data([fx[c]])
    show("four instruments", lambda: [str(x.id) for x in cat3.instruments()])
    plan = [("AUD/USD", [1, 2, 3]), ("EUR/USD", [1]), ("EUR/USD", [2]), ("GBP/USD", [1, 2, 3]),
            ("USD/JPY", [2, 3])]
    for c, ts in plan:
        cat3.write_data([quote(t, 1, 2, fx[c]) for t in ts])
    show("merged quotes", lambda: [f"{x.instrument_id}@{x.ts_init // S}" for x in cat3.quote_ticks()])
    show("merged quotes ids", lambda: [f"{x.instrument_id}@{x.ts_init // S}"
                                       for x in cat3.quote_ticks(instrument_ids=["USD/JPY.SIM", "GBP/USD.SIM"])])
    show("merged quotes start 2", lambda: [f"{x.instrument_id}@{x.ts_init // S}"
                                           for x in cat3.quote_ticks(start=2 * S)])
    cwd = os.getcwd()
    os.chdir(tmp)
    try:
        show("relative path", lambda: ParquetDataCatalog("./rel/cat").path.endswith("rel/cat"))
        show("relative path abs", lambda: os.path.isabs(ParquetDataCatalog("./rel/cat").path))
    finally:
        os.chdir(cwd)
    show("write not data", lambda: cat.write_data([1]))
    show("write None", lambda: cat.write_data(None))
    show("new on a file", lambda: ParquetDataCatalog(os.path.join(root, "data", "quote_tick")))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

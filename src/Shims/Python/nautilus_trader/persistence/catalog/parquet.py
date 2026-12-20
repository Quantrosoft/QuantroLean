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
"""nautilus_trader.persistence.catalog.parquet: ParquetDataCatalog [CATALOG], measured on nautilus_trader 1.231
(spec87):
- ParquetDataCatalog(path): path becomes absolute with '/' separators; the folder is made on the first write.
- write_data(data): len(data) first (None -> TypeError); each item needs ts_init. Items are grouped by type and
  identifier, in order of first appearance; each group goes to data/<type>/<identifier>/<start>_<end>.parquet -
  <type> the class name in snake case (quote_tick, bar, currency_pair ...), <identifier> the instrument id without
  '/' (bars: the bar type), <start>/<end> the first and last ts_init as 1970-01-01T00-00-02-000000000Z. A group
  whose ts_init falls raises ValueError ("Data should be monotonically increasing ..."); a file name that exists
  prints "File <path> already exists, skipping write" and writes nothing; an interval that meets an existing one
  (closed intervals, touching counts) raises ValueError ("... would create non-disjoint intervals ..."). Groups
  before the failing one stay written. An empty list writes nothing.
- reads (quote_ticks, trade_ticks, bars, order_book_deltas, query): start / end inclusive, int ns or anything
  pandas.Timestamp takes (naive = UTC). One stream per identifier folder (its files in name order), the folders in
  name order, merged by ts_init like a k-way merge over Rust's std BinaryHeap [KMERGE-HEAP] - on equal ts_init the
  order follows that heap, not the folder order (measured with 2 to 4 instruments). instrument_ids match the
  folder of the instrument, for bars every bar type of the instrument; bar_types match their folder exactly.
- instruments(): every instrument folder, sorted by folder; the objects come back equal, not the same.
- get_intervals(cls, identifier): the (start, end) of its files, sorted; list_data_types(): the type folders.
The shim writes real parquet files, but in its own schema (ts_init plus the pickled object), marked in the file
metadata; nautilus_trader cannot read them, and the shim reads only its own files (others raise
NotImplementedError)."""
import os
import pickle
import re

import pandas as pd

from nautilus_trader.persistence.catalog.base import BaseDataCatalog

_MARK = b"quantrolean-shim-catalog-1"


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def _ident(value) -> str:
    return str(value).replace("/", "")


def _stamp(ts: int) -> str:
    t = pd.Timestamp(ts, unit="ns", tz="UTC")
    return f"{t:%Y-%m-%dT%H-%M-%S}-{ts % 1_000_000_000:09d}Z"


def _parse_stamp(text: str) -> int:
    date, clock = text.rstrip("Z").split("T")
    h, m, s, ns = clock.split("-")
    return pd.Timestamp(f"{date}T{h}:{m}:{s}", tz="UTC").value + int(ns)


def _ns(value):
    if value is None:
        return None
    if isinstance(value, int):
        return value
    t = pd.Timestamp(value)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return t.value


def _interval(name: str):
    start, end = name[:-len(".parquet")].split("_")
    return _parse_stamp(start), _parse_stamp(end)


def _instrument_types() -> set:
    from nautilus_trader.model import instruments as m
    return {_snake(c.__name__) for c in vars(m).values()
            if isinstance(c, type) and issubclass(c, m.Instrument) and c is not m.Instrument}


def _kmerge(streams):
    """[KMERGE-HEAP] k-way merge by ts_init over a max-heap with the semantics of Rust's std BinaryHeap (smaller
    ts_init = greater): the streams are pushed in order (sift-up stops at an equal parent); the top yields its item,
    takes the next item of its stream and sifts down (the right child on a tie between children, stop when not
    smaller than the greater child); an exhausted top is popped (the last element to the root, sift down to the
    bottom, then sift up)."""
    heap = []

    def key(h):
        return h[0].ts_init

    def sift_up(start, pos):
        elem = heap[pos]
        while pos > start:
            parent = (pos - 1) // 2
            if key(elem) >= key(heap[parent]):
                break
            heap[pos] = heap[parent]
            pos = parent
        heap[pos] = elem

    def sift_down(pos, end):
        elem = heap[pos]
        child = 2 * pos + 1
        while child + 1 < end:
            if key(heap[child]) >= key(heap[child + 1]):
                child += 1
            if key(elem) <= key(heap[child]):
                heap[pos] = elem
                return
            heap[pos] = heap[child]
            pos = child
            child = 2 * pos + 1
        if child == end - 1 and key(elem) > key(heap[child]):
            heap[pos] = heap[child]
            pos = child
        heap[pos] = elem

    def sift_down_to_bottom(pos):
        end = len(heap)
        start = pos
        elem = heap[pos]
        child = 2 * pos + 1
        while child + 1 < end:
            if key(heap[child]) >= key(heap[child + 1]):
                child += 1
            heap[pos] = heap[child]
            pos = child
            child = 2 * pos + 1
        if child == end - 1:
            heap[pos] = heap[child]
            pos = child
        heap[pos] = elem
        sift_up(start, pos)

    for s in streams:
        it = iter(s)
        first = next(it, None)
        if first is not None:
            heap.append([first, it])
            sift_up(0, len(heap) - 1)
    out = []
    while heap:
        top = heap[0]
        nxt = next(top[1], None)
        if nxt is not None:
            out.append(top[0])
            top[0] = nxt
            sift_down(0, len(heap))
        else:
            last = heap.pop()
            if heap:
                item, heap[0] = heap[0], last
                sift_down_to_bottom(0)
            else:
                item = last
            out.append(item[0])
    return out


class ParquetDataCatalog(BaseDataCatalog):
    """A catalog of data files below a folder (see the module docstring)."""

    def __init__(self, path, fs_protocol=None, fs_storage_options=None, **kwargs):
        if fs_protocol not in (None, "file", "local"):
            raise NotImplementedError(f"[CATALOG] the shim's catalog keeps local files only (fs_protocol "
                                      f"{fs_protocol!r})")
        self.path = os.path.abspath(os.fspath(path)).replace("\\", "/")
        self.fs_protocol = "file"

    @classmethod
    def from_uri(cls, uri, **kwargs):
        text = str(uri)
        if text.startswith("file://"):
            text = text[len("file://"):]
        return cls(text, **kwargs)

    # -- writing
    def write_data(self, data, start=None, end=None, mode=None, **kwargs) -> None:
        len(data)
        from nautilus_trader.model.instruments import Instrument
        groups = {}
        for item in data:
            item.ts_init  # noqa: B018 - the original's AttributeError for items without ts_init
            if isinstance(item, Instrument):
                ident = item.id
            elif getattr(item, "bar_type", None) is not None:
                ident = item.bar_type
            else:
                ident = getattr(item, "instrument_id", None)
            if ident is None:
                raise NotImplementedError(f"[CATALOG] the shim's catalog does not store {type(item).__name__}")
            groups.setdefault((_snake(type(item).__name__), _ident(ident)), []).append(item)
        for (kind, ident), items in groups.items():
            self._write_group(kind, ident, items)

    def _write_group(self, kind: str, ident: str, items: list) -> None:
        prev = None
        for item in items:
            if prev is not None and item.ts_init < prev:
                raise ValueError(f"Data should be monotonically increasing (or non-decreasing) based on `ts_init`: "
                                 f"found {prev} followed by {item.ts_init}. Consider sorting your data with something "
                                 f"like `data.sort(key=lambda x: x.ts_init)` prior to writing to the catalog")
            prev = item.ts_init
        start, end = items[0].ts_init, items[-1].ts_init
        folder = f"{self.path}/data/{kind}/{ident}"
        name = f"{_stamp(start)}_{_stamp(end)}.parquet"
        if os.path.exists(f"{folder}/{name}"):
            print(f"File {folder}/{name} already exists, skipping write")
            return
        existing = self._intervals(folder)
        if any(s <= end and start <= e for s, e in existing):
            raise ValueError(f"Writing file {name} with interval ({start}, {end}) would create non-disjoint intervals. "
                             f"Existing intervals: {existing}")
        import pyarrow as pa
        import pyarrow.parquet as pq
        table = pa.table({"ts_init": pa.array([i.ts_init for i in items], type=pa.uint64()),
                          "object": pa.array([pickle.dumps(i) for i in items], type=pa.binary())})
        table = table.replace_schema_metadata({b"writer": _MARK})
        os.makedirs(folder, exist_ok=True)
        tmp = f"{folder}/{name}.tmp"
        pq.write_table(table, tmp)
        os.replace(tmp, f"{folder}/{name}")

    # -- reading
    @staticmethod
    def _intervals(folder: str) -> list:
        if not os.path.isdir(folder):
            return []
        return sorted(_interval(n) for n in os.listdir(folder) if n.endswith(".parquet"))

    @staticmethod
    def _read_file(file: str) -> list:
        import pyarrow.parquet as pq
        table = pq.read_table(file)
        if (table.schema.metadata or {}).get(b"writer") != _MARK:
            raise NotImplementedError(f"[CATALOG] {file} was not written by the shim's catalog; the shim reads only "
                                      "its own files")
        return [pickle.loads(b) for b in table.column("object").to_pylist()]

    def _stream(self, folder: str, start, end) -> list:
        out = []
        for name in sorted(n for n in os.listdir(folder) if n.endswith(".parquet")):
            s, e = _interval(name)
            if (start is not None and e < start) or (end is not None and s > end):
                continue
            out.extend(i for i in self._read_file(f"{folder}/{name}")
                       if (start is None or i.ts_init >= start) and (end is None or i.ts_init <= end))
        return out

    def _folders(self, kind: str, identifiers=None, prefix: bool = False) -> list:
        base = f"{self.path}/data/{kind}"
        if not os.path.isdir(base):
            return []
        names = sorted(n for n in os.listdir(base) if os.path.isdir(f"{base}/{n}"))
        if identifiers is not None:
            wanted = [_ident(i) for i in identifiers]
            names = [n for n in names if (any(n.startswith(f"{w}-") for w in wanted) if prefix else n in wanted)]
        return [f"{base}/{n}" for n in names]

    def query(self, data_cls, identifiers=None, start=None, end=None, where=None, **kwargs) -> list:
        if where is not None:
            raise NotImplementedError("[CATALOG] the shim's catalog has no where filter")
        prefix = bool(kwargs.pop("_instrument_prefix", False))
        kind = _snake(data_cls.__name__)
        start, end = _ns(start), _ns(end)
        return _kmerge(self._stream(f, start, end) for f in self._folders(kind, identifiers, prefix))

    def quote_ticks(self, instrument_ids=None, start=None, end=None, **kwargs) -> list:
        from nautilus_trader.model.data import QuoteTick
        return self.query(QuoteTick, instrument_ids, start, end, **kwargs)

    def trade_ticks(self, instrument_ids=None, start=None, end=None, **kwargs) -> list:
        from nautilus_trader.model.data import TradeTick
        return self.query(TradeTick, instrument_ids, start, end, **kwargs)

    def order_book_deltas(self, instrument_ids=None, start=None, end=None, **kwargs) -> list:
        from nautilus_trader.model.data import OrderBookDelta
        return self.query(OrderBookDelta, instrument_ids, start, end, **kwargs)

    def bars(self, bar_types=None, instrument_ids=None, start=None, end=None, **kwargs) -> list:
        from nautilus_trader.model.data import Bar
        if bar_types is not None:
            return self.query(Bar, bar_types, start, end, **kwargs)
        return self.query(Bar, instrument_ids, start, end, _instrument_prefix=instrument_ids is not None, **kwargs)

    def instruments(self, instrument_type=None, instrument_ids=None, **kwargs) -> list:
        base = f"{self.path}/data"
        if not os.path.isdir(base):
            return []
        kinds = sorted(_instrument_types() & set(os.listdir(base)))
        if instrument_type is not None:
            kinds = [k for k in kinds if k == _snake(instrument_type.__name__)]
        out = []
        for kind in kinds:
            for folder in self._folders(kind, instrument_ids):
                out.extend(self._stream(folder, None, None))
        return out

    def get_intervals(self, data_cls, identifier=None) -> list:
        kind = _snake(data_cls.__name__)
        if identifier is None:
            return sorted(iv for f in self._folders(kind) for iv in self._intervals(f))
        return self._intervals(f"{self.path}/data/{kind}/{_ident(identifier)}")

    def list_data_types(self) -> list:
        base = f"{self.path}/data"
        return sorted(n for n in os.listdir(base) if os.path.isdir(f"{base}/{n}")) if os.path.isdir(base) else []

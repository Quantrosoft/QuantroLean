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
"""nautilus_trader.model.custom: customdataclass [CUSTOM-DATA] - measured on the original (19.12.2026, spec36):
- the decorated class becomes a dataclass (eq, no hash) whose __init__ is (ts_event=0, ts_init=0, *args, **kwargs):
  the first two positional arguments are the timestamps, the rest fill the fields; ts_event / ts_init are read-only
- repr = the fields' repr with ", ts_event=<iso8601>, ts_init=<iso8601>)" appended; equality ignores the timestamps
- fields_init(*args, **kwargs) re-runs the fields' initialisation (defaults for what is not given), fields_repr() is
  the fields' repr alone
- to_dict(): the fields (an InstrumentId as its text), then "type" (the class name), "ts_event", "ts_init";
  from_dict() reads it back (missing timestamps are 0, "type" is ignored)
- to_bytes() is MessagePack of to_dict(), from_bytes() reads it; to_arrow() a one-row pyarrow RecordBatch with
  schema _schema, from_arrow() a list of instances
- a class that does not derive from Data is decorated the same way"""

import dataclasses
import struct

from ..core.datetime import unix_nanos_to_iso8601
from .identifiers import InstrumentId

__all__ = ["customdataclass"]


def _arrow_type(pa, tp):
    if tp is float:
        return pa.float64()
    if tp is int:
        return pa.int64()
    if tp is bool:
        return pa.bool_()
    if tp is bytes:
        return pa.binary()
    if tp is str or tp is InstrumentId:
        return pa.string()
    raise TypeError(f"customdataclass: no arrow type for {tp!r} [CUSTOM-DATA]")


def customdataclass(*args, **kwargs):
    def wrapper(cls):
        cls = dataclasses.dataclass(cls, eq=True)
        fields = [f.name for f in dataclasses.fields(cls)]
        kinds = {f.name: f.type for f in dataclasses.fields(cls)}
        fields_init = cls.__init__
        fields_repr = cls.__repr__

        def __init__(self, ts_event: int = 0, ts_init: int = 0, *args2, **kwargs2):
            fields_init(self, *args2, **kwargs2)
            self._cdc_ts_event = int(ts_event)
            self._cdc_ts_init = int(ts_init)

        def __repr__(self):
            text = fields_repr(self)
            return (f"{text[:-1]}, ts_event={unix_nanos_to_iso8601(self._cdc_ts_event)}, "
                    f"ts_init={unix_nanos_to_iso8601(self._cdc_ts_init)})")

        def to_dict(self):
            out = {}
            for name in fields:
                v = getattr(self, name)
                out[name] = v.value if isinstance(v, InstrumentId) else v
            out["type"] = type(self).__name__
            out["ts_event"] = self._cdc_ts_event
            out["ts_init"] = self._cdc_ts_init
            return out

        def from_dict(klass, data):
            vals = {}
            for name in fields:
                if name in data:
                    v = data[name]
                    vals[name] = InstrumentId.from_str(v) if kinds[name] is InstrumentId and isinstance(v, str) else v
            return klass(data.get("ts_event", 0), data.get("ts_init", 0), **vals)

        def to_bytes(self):
            return _msgpack_encode(self.to_dict())

        def from_bytes(klass, data):
            return klass.from_dict(_msgpack_decode(data))

        def schema(klass):
            import pyarrow as pa
            cols = [pa.field(name, _arrow_type(pa, kinds[name])) for name in fields]
            cols += [pa.field("type", pa.string()), pa.field("ts_event", pa.int64()), pa.field("ts_init", pa.int64())]
            return pa.schema(cols)

        def to_arrow(self):
            import pyarrow as pa
            return pa.RecordBatch.from_pylist([self.to_dict()], schema=type(self)._schema)

        def from_arrow(klass, table):
            return [klass.from_dict(row) for row in table.to_pylist()]

        cls.__init__ = __init__
        cls.__repr__ = __repr__
        cls.__hash__ = None
        def ts_event(self) -> int:
            return self._cdc_ts_event

        def ts_init(self) -> int:
            return self._cdc_ts_init

        cls.ts_event = property(ts_event)
        cls.ts_init = property(ts_init)
        cls.fields_init = fields_init
        cls.fields_repr = fields_repr
        cls.to_dict = to_dict
        cls.from_dict = classmethod(from_dict)
        cls.to_bytes = to_bytes
        cls.from_bytes = classmethod(from_bytes)
        cls.to_arrow = to_arrow
        cls.from_arrow = classmethod(from_arrow)
        if not hasattr(cls, "fully_qualified_name"):
            cls.fully_qualified_name = classmethod(lambda klass: f"{klass.__module__}:{klass.__qualname__}")
        if not hasattr(cls, "is_signal"):
            cls.is_signal = classmethod(lambda klass, name="": False)
        try:
            cls._schema = schema(cls)
        except ImportError:
            pass   # no pyarrow: to_arrow / from_arrow fail when called, the rest works
        return cls

    if len(args) == 1 and isinstance(args[0], type) and not kwargs:
        return wrapper(args[0])
    return wrapper


def _msgpack_encode(obj) -> bytes:
    """MessagePack for the values to_dict() makes: dict, str, int, float, bool, None, bytes"""
    if obj is None:
        return b"\xc0"
    if obj is True:
        return b"\xc3"
    if obj is False:
        return b"\xc2"
    if isinstance(obj, int):
        if 0 <= obj < 0x80:
            return bytes([obj])
        if -32 <= obj < 0:
            return struct.pack("b", obj)
        if obj >= 0:
            for code, fmt, top in ((0xcc, ">B", 1 << 8), (0xcd, ">H", 1 << 16), (0xce, ">I", 1 << 32),
                                   (0xcf, ">Q", 1 << 64)):
                if obj < top:
                    return bytes([code]) + struct.pack(fmt, obj)
            raise OverflowError(obj)
        for code, fmt, low in ((0xd0, ">b", -(1 << 7)), (0xd1, ">h", -(1 << 15)), (0xd2, ">i", -(1 << 31)),
                               (0xd3, ">q", -(1 << 63))):
            if obj >= low:
                return bytes([code]) + struct.pack(fmt, obj)
        raise OverflowError(obj)
    if isinstance(obj, float):
        return b"\xcb" + struct.pack(">d", obj)
    if isinstance(obj, str):
        raw = obj.encode("utf-8")
        n = len(raw)
        if n < 32:
            return bytes([0xa0 | n]) + raw
        if n < 1 << 8:
            return b"\xd9" + struct.pack(">B", n) + raw
        if n < 1 << 16:
            return b"\xda" + struct.pack(">H", n) + raw
        return b"\xdb" + struct.pack(">I", n) + raw
    if isinstance(obj, (bytes, bytearray)):
        n = len(obj)
        if n < 1 << 8:
            return b"\xc4" + struct.pack(">B", n) + bytes(obj)
        if n < 1 << 16:
            return b"\xc5" + struct.pack(">H", n) + bytes(obj)
        return b"\xc6" + struct.pack(">I", n) + bytes(obj)
    if isinstance(obj, dict):
        n = len(obj)
        if n < 16:
            head = bytes([0x80 | n])
        elif n < 1 << 16:
            head = b"\xde" + struct.pack(">H", n)
        else:
            head = b"\xdf" + struct.pack(">I", n)
        return head + b"".join(_msgpack_encode(k) + _msgpack_encode(v) for k, v in obj.items())
    raise TypeError(f"customdataclass: cannot encode {type(obj).__name__} [CUSTOM-DATA]")


def _msgpack_decode(data: bytes):
    value, pos = _msgpack_read(bytes(data), 0)
    if pos != len(data):
        raise ValueError("customdataclass: trailing bytes [CUSTOM-DATA]")
    return value


_FIXED = {0xcc: ">B", 0xcd: ">H", 0xce: ">I", 0xcf: ">Q", 0xd0: ">b", 0xd1: ">h", 0xd2: ">i", 0xd3: ">q",
          0xca: ">f", 0xcb: ">d"}
_SIZED = {0xd9: (">B", "s"), 0xda: (">H", "s"), 0xdb: (">I", "s"), 0xc4: (">B", "b"), 0xc5: (">H", "b"),
          0xc6: (">I", "b"), 0xde: (">H", "m"), 0xdf: (">I", "m")}


def _msgpack_read(b: bytes, i: int):
    c = b[i]
    i += 1
    if c < 0x80:
        return c, i
    if c >= 0xe0:
        return c - 0x100, i
    if 0xa0 <= c <= 0xbf:
        n = c & 0x1f
        return b[i:i + n].decode("utf-8"), i + n
    if 0x80 <= c <= 0x8f:
        return _msgpack_map(b, i, c & 0x0f)
    if c == 0xc0:
        return None, i
    if c == 0xc2:
        return False, i
    if c == 0xc3:
        return True, i
    if c in _FIXED:
        size = struct.calcsize(_FIXED[c])
        return struct.unpack(_FIXED[c], b[i:i + size])[0], i + size
    if c in _SIZED:
        fmt, kind = _SIZED[c]
        size = struct.calcsize(fmt)
        n = struct.unpack(fmt, b[i:i + size])[0]
        i += size
        if kind == "m":
            return _msgpack_map(b, i, n)
        raw = b[i:i + n]
        return (raw.decode("utf-8") if kind == "s" else raw), i + n
    raise ValueError(f"customdataclass: MessagePack code 0x{c:02x} not read [CUSTOM-DATA]")


def _msgpack_map(b: bytes, i: int, n: int):
    out = {}
    for _ in range(n):
        k, i = _msgpack_read(b, i)
        v, i = _msgpack_read(b, i)
        out[k] = v
    return out, i

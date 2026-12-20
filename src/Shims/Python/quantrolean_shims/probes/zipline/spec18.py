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
"""zipline probe 18: what two corpus files of the second full run (zip_shim2 against zip_ref1, 20.12.2026) call -
data.current(asset, <a pipeline factor>) - and, around it, which kinds of field and asset arguments data.current,
data.history, data.can_trade and data.is_stale take as one value or as several: a factor, a column's latest, a bound
column, a generator, a tuple, a set, a dict, a numpy array, a pandas Index / Series, a number, None, an object with
__iter__ only, an object with __len__ and __getitem__ only, an empty list, bytes.

The original ends its process on some of these calls (the first run of this probe: exit code 3221225477 at
data.current(asset, USEquityPricing.close)), so the cases run in child processes of this script: a child runs the
cases from a given one on and marks each before and after it; when a child ends inside a case, that case is printed
as "process ended" with the exit code and the next child goes on with the case after it."""
import os
import subprocess
import sys

CASE_FROM = int(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else None

FIELD_KINDS = ["factor", "latest", "bound column", "generator", "tuple", "set one", "dict", "numpy str array",
               "pandas Index", "pandas Series", "int", "None", "iter only", "seq only", "empty list", "bytes"]
ASSET_KINDS = ["generator", "tuple", "set one", "dict", "numpy object array", "pandas Index", "iter only", "seq only",
               "empty list", "int", "None"]
CASES = ([("current asset, fields", k) for k in FIELD_KINDS] + [("current [a, b], fields", k) for k in FIELD_KINDS]
         + [("history asset, fields", k) for k in FIELD_KINDS] + [("current price, assets", k) for k in ASSET_KINDS]
         + [("current [price, volume], assets", k) for k in ASSET_KINDS]
         + [("history price, assets", k) for k in ASSET_KINDS] + [("can_trade, assets", k) for k in ASSET_KINDS]
         + [("is_stale, assets", k) for k in ASSET_KINDS])


def parent():
    k = 0
    while k < len(CASES):
        work = os.path.join(sys.argv[2], "c%03d" % k)
        os.makedirs(work, exist_ok=True)
        p = subprocess.run([sys.executable, "-I", "-X", "utf8", "-u", os.path.abspath(__file__), sys.argv[1], work,
                            "--from", str(k)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=os.environ.copy())
        begun, inside = None, False
        for line in p.stdout.replace("\r\n", "\n").split("\n"):
            if line.startswith("@case "):
                begun, inside = int(line.split()[1]), True
                continue
            if line.startswith("@done "):
                begun, inside = None, False
                continue
            if inside:
                print(line)
        if begun is None:
            if "@all" not in p.stdout:
                print("! child from case %d ended without all cases, exit code %d" % (k, p.returncode))
            return
        print("%s %s -> process ended, exit code %d" % (CASES[begun][0], CASES[begun][1], p.returncode))
        k = begun + 1


def child():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _zh

    import numpy as np
    import pandas as pd
    from zipline.api import symbol
    from zipline.pipeline.data import USEquityPricing
    from zipline.pipeline.factors import SimpleMovingAverage

    class IterOnly:
        """__iter__ only"""

        def __init__(self, items):
            self.items = list(items)

        def __iter__(self):
            return iter(self.items)

    class SeqOnly:
        """__len__ and __getitem__ only"""

        def __init__(self, items):
            self.items = list(items)

        def __len__(self):
            return len(self.items)

        def __getitem__(self, i):
            return self.items[i]

    def field_value(kind):
        return {"factor": lambda: SimpleMovingAverage(inputs=[USEquityPricing.close], window_length=3),
                "latest": lambda: USEquityPricing.close.latest,
                "bound column": lambda: USEquityPricing.close,
                "generator": lambda: (f for f in ("price", "volume")),
                "tuple": lambda: ("price", "volume"),
                "set one": lambda: {"price"},
                "dict": lambda: {"price": 1, "volume": 2},
                "numpy str array": lambda: np.array(["price", "volume"]),
                "pandas Index": lambda: pd.Index(["price", "volume"]),
                "pandas Series": lambda: pd.Series(["price", "volume"]),
                "int": lambda: 5,
                "None": lambda: None,
                "iter only": lambda: IterOnly(["price", "volume"]),
                "seq only": lambda: SeqOnly(["price", "volume"]),
                "empty list": lambda: [],
                "bytes": lambda: b"price"}[kind]()

    def asset_value(kind, a, b):
        return {"generator": lambda: (x for x in (a, b)),
                "tuple": lambda: (a, b),
                "set one": lambda: {a},
                "dict": lambda: {a: 1, b: 2},
                "numpy object array": lambda: np.array([a, b], dtype=object),
                "pandas Index": lambda: pd.Index([a, b]),
                "iter only": lambda: IterOnly([a, b]),
                "seq only": lambda: SeqOnly([a, b]),
                "empty list": lambda: [],
                "int": lambda: 1,
                "None": lambda: None}[kind]()

    def call(data, a, b, what, kind):
        if what == "current asset, fields":
            return data.current(a, field_value(kind))
        if what == "current [a, b], fields":
            return data.current([a, b], field_value(kind))
        if what == "history asset, fields":
            return data.history(a, field_value(kind), 2, "1d")
        if what == "current price, assets":
            return data.current(asset_value(kind, a, b), "price")
        if what == "current [price, volume], assets":
            return data.current(asset_value(kind, a, b), ["price", "volume"])
        if what == "history price, assets":
            return data.history(asset_value(kind, a, b), "price", 2, "1d")
        if what == "can_trade, assets":
            return data.can_trade(asset_value(kind, a, b))
        return data.is_stale(asset_value(kind, a, b))

    S = _zh.setup({1: "AAA", 2: "BBB"}, start="2024-01-02", end="2024-01-31", minute_sessions=1)

    def initialize(context):
        context.a = symbol("AAA")
        context.b = symbol("BBB")

    def handle_data(context, data):
        if handle_data.done:
            return
        handle_data.done = True
        for i in range(CASE_FROM, len(CASES)):
            what, kind = CASES[i]
            print("@case %d" % i, flush=True)
            _zh.show("%s %s" % (what, kind), lambda: call(data, context.a, context.b, what, kind))
            print("@done %d" % i, flush=True)
        print("@all", flush=True)

    handle_data.done = False
    _zh.guarded(lambda: _zh.run(initialize, handle_data, start=S[5]))


if CASE_FROM is None:
    parent()
else:
    child()

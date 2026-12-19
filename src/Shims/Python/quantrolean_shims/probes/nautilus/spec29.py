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
"""spec29: every indicator, fed bars / quotes / trades / update_raw, every public attribute after each step
(argv[1] = site path)"""
import datetime as dt
import math
import random
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])

import nautilus_trader.indicators as I  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AggressorSide, PriceType  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId, TradeId  # noqa: E402
from nautilus_trader.model.objects import Price, Quantity  # noqa: E402

IID = InstrumentId.from_str("EUR/USD.SIM")
BT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
MA = I.MovingAverageType


def fmt(v):
    if isinstance(v, float):
        if math.isnan(v):
            return "nan"
        return repr(round(v, 10))
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(fmt(x) for x in v) + "]"
    if hasattr(v, "__len__") and hasattr(v, "dtype"):
        return "[" + ",".join(fmt(float(x)) for x in v) + "]"
    return str(v)


def attrs(ind):
    out = []
    for n in sorted(dir(ind)):
        if n.startswith("_"):
            continue
        try:
            v = getattr(ind, n)
        except Exception as e:  # noqa: BLE001
            out.append(f"{n}=!{type(e).__name__}")
            continue
        if callable(v):
            continue
        out.append(f"{n}={fmt(v)}")
    return " ".join(out)


rnd = random.Random(7)
BARS = []
px = 1.10000
for i in range(45):
    o = px
    c = round(o + rnd.uniform(-0.0012, 0.0012), 5)
    if i in (20, 21):
        c = o   # flat bars
    h = round(max(o, c) + rnd.uniform(0, 0.0008), 5)
    lo = round(min(o, c) - rnd.uniform(0, 0.0008), 5)
    vol = rnd.randint(1, 50) * 1000
    BARS.append((o, h, lo, c, vol))
    px = c


def mkbar(i, b):
    o, h, lo, c, v = b
    ts = T0 + (i + 1) * MIN
    return Bar(BT, Price(o, 5), Price(h, 5), Price(lo, 5), Price(c, 5), Quantity(v, 0), ts, ts)


def mkquote(i, b):
    ts = T0 + (i + 1) * MIN
    return QuoteTick(IID, Price(b[3], 5), Price(round(b[3] + 0.0001 * (1 + i % 3), 5), 5), Quantity(1000 + i, 0),
                     Quantity(2000 + i, 0), ts, ts)


def mktrade(i, b):
    ts = T0 + (i + 1) * MIN
    return TradeTick(IID, Price(b[3], 5), Quantity(b[4], 0), AggressorSide.BUYER, TradeId(str(i + 1)), ts, ts)


SPECS = [
    ("ExponentialMovingAverage", (10,), {}), ("ExponentialMovingAverage", (3,), {"price_type": PriceType.ASK}),
    ("SimpleMovingAverage", (10,), {}), ("SimpleMovingAverage", (4,), {"price_type": PriceType.MID}),
    ("WeightedMovingAverage", (5,), {}), ("WeightedMovingAverage", (3,), {"weights": [1.0, 2.0, 5.0]}),
    ("WilderMovingAverage", (6,), {}), ("DoubleExponentialMovingAverage", (5,), {}),
    ("HullMovingAverage", (9,), {}), ("AdaptiveMovingAverage", (10, 2, 30), {}),
    ("VariableIndexDynamicAverage", (9,), {}),
    ("AverageTrueRange", (14,), {}), ("AverageTrueRange", (5,), {"ma_type": MA.EXPONENTIAL}),
    ("AverageTrueRange", (5,), {"ma_type": MA.WILDER, "use_previous": False}),
    ("AverageTrueRange", (5,), {"value_floor": 0.001}),
    ("RelativeStrengthIndex", (14,), {}), ("RelativeStrengthIndex", (6,), {"ma_type": MA.SIMPLE}),
    ("MovingAverageConvergenceDivergence", (12, 26), {}),
    ("MovingAverageConvergenceDivergence", (3, 7), {"ma_type": MA.SIMPLE, "price_type": PriceType.MID}),
    ("BollingerBands", (20, 2.0), {}), ("BollingerBands", (5, 1.5), {"ma_type": MA.EXPONENTIAL}),
    ("DonchianChannel", (10,), {}), ("KeltnerChannel", (10, 2.0), {}), ("KeltnerPosition", (10, 2.0), {}),
    ("VerticalHorizontalFilter", (10,), {}), ("VolatilityRatio", (3, 10), {}),
    ("Stochastics", (14, 3), {}), ("Stochastics", (5, 3), {"slowing": 3, "d_method": "moving_average"}),
    ("CommodityChannelIndex", (10,), {}), ("ChandeMomentumOscillator", (9,), {}), ("RateOfChange", (5,), {}),
    ("RateOfChange", (5,), {"use_log": True}), ("EfficiencyRatio", (10,), {}), ("PsychologicalLine", (8,), {}),
    ("RelativeVolatilityIndex", (10,), {}),
    ("DirectionalMovement", (14,), {}), ("DirectionalMovement", (5,), {"ma_type": MA.SIMPLE}),
    ("LinearRegression", (10,), {}), ("Bias", (10,), {}), ("AroonOscillator", (10,), {}),
    ("ArcherMovingAveragesTrends", (3, 8, 4), {}), ("IchimokuCloud", (3, 5, 8, 4), {}),
    ("Swings", (3,), {}),
    ("OnBalanceVolume", (), {}), ("OnBalanceVolume", (5,), {}), ("VolumeWeightedAveragePrice", (), {}),
    ("KlingerVolumeOscillator", (3, 8, 4), {}), ("Pressure", (5,), {}),
    ("FuzzyCandlesticks", (10,), {}),
]


def feed(ind, how, n):
    for i, b in enumerate(BARS[:n]):
        try:
            if how == "bar":
                ind.handle_bar(mkbar(i, b))
            elif how == "quote":
                ind.handle_quote_tick(mkquote(i, b))
            elif how == "trade":
                ind.handle_trade_tick(mktrade(i, b))
        except Exception as e:  # noqa: BLE001
            print(f"  {how} {i}: !{type(e).__name__}: {str(e)[:160]}")
            return
        print(f"  {how} {i}: {attrs(ind)}")


for cname, args, kw in SPECS:
    cls = getattr(I, cname)
    print("=====", cname, args, {k: str(v) for k, v in kw.items()})
    try:
        ind = cls(*args, **kw)
    except Exception as e:  # noqa: BLE001
        print("  ctor !", type(e).__name__, e)
        continue
    print("  str", str(ind), "| repr", repr(ind).split(" at 0x")[0], "| name", ind.name)
    print("  init:", attrs(ind))
    feed(ind, "bar", len(BARS))
    ind.reset()
    print("  reset:", attrs(ind))
    feed(cls(*args, **kw), "quote", 12)
    feed(cls(*args, **kw), "trade", 12)

print("===== factory")
for t in MA:
    try:
        m = I.MovingAverageFactory.create(5, t)
        print(t, type(m).__name__, m.name, str(m))
    except Exception as e:  # noqa: BLE001
        print(t, "!", type(e).__name__, e)
print("enum", [(t.name, int(t)) for t in MA])
print("===== bad args")
for cname, args in [("ExponentialMovingAverage", (0,)), ("SimpleMovingAverage", (-1,)), ("BollingerBands", (5, 0.0)),
                    ("MovingAverageConvergenceDivergence", (5, 5)), ("EfficiencyRatio", (1,)),
                    ("WeightedMovingAverage", (3,)), ("AverageTrueRange", (0,))]:
    try:
        getattr(I, cname)(*args)
        print(cname, args, "ok")
    except Exception as e:  # noqa: BLE001
        print(cname, args, "!", type(e).__name__, str(e)[:200])
try:
    I.WeightedMovingAverage(3, weights=[1.0, 2.0])
except Exception as e:  # noqa: BLE001
    print("wma weights len", "!", type(e).__name__, str(e)[:200])
_ = dt

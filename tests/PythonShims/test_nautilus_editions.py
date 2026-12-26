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
"""One crossing written for both editions of NautilusTrader (run_nautilus.py, nautilus_trader/_second.py): the second edition's names at
the top of the packages, configs with an __init__ of their own, the short handler names. Both have the same trades, and the ones of an
independent reckoning."""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fmz as J  # noqa: E402

sys.path.insert(0, str(J.ROOT))

FAILS = J.FAILS
check = J.check

FIRST = """from nautilus_trader.config import StrategyConfig
from nautilus_trader.indicators import SimpleMovingAverage
from nautilus_trader.model.data import Bar, BarType
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.trading.strategy import Strategy


class CrossConfig(StrategyConfig, frozen=True):
    bar_type: BarType
    fast: int = 5
    slow: int = 20
"""
SECOND = """from nautilus_trader.common import DataActor, DataActorConfig, LoggerConfig, LogLevel
from nautilus_trader.core import UUID4
from nautilus_trader.execution import MakerTakerFeeModel
from nautilus_trader.indicators import SimpleMovingAverage
from nautilus_trader.model import Bar, BarType, LimitOrder, OrderSide, TimeInForce, Venue
from nautilus_trader.persistence import ParquetDataCatalog
from nautilus_trader.trading import Strategy, StrategyConfig


class CrossConfig(StrategyConfig):
    def __init__(self, bar_type: BarType, fast: int = 5, slow: int = 20, **more) -> None:
        if fast >= slow:
            raise ValueError("fast must be below slow")
        self.bar_type = bar_type
        self.fast = fast
        self.slow = slow
        self.order_id_tag = "007"
"""
RULE = """
BAR = "EUR/USD.SIM-1-HOUR-BID-EXTERNAL"

class Cross(Strategy):
    def __init__(self, config: CrossConfig) -> None:
        super().__init__(config)
        self.a = SimpleMovingAverage(config.fast)
        self.b = SimpleMovingAverage(config.slow)
        self.seen = 0

    def on_start(self) -> None:
        self.instrument = self.cache.instrument(self.config.bar_type.instrument_id)
        self.register_indicator_for_bars(self.config.bar_type, self.a)
        self.register_indicator_for_bars(self.config.bar_type, self.b)
        self.subscribe_bars(self.config.bar_type)
%s
    def on_bar(self, bar: Bar) -> None:
        if not self.b.initialized:
            return
        side = OrderSide.BUY if self.a.value > self.b.value else OrderSide.SELL
        long = self.portfolio.is_net_long(self.instrument.id)
        if side == OrderSide.BUY and not long or side == OrderSide.SELL and not self.portfolio.is_net_short(self.instrument.id):
            self.close_all_positions(self.instrument.id)
            self.submit_order(self.order_factory.market(instrument_id=self.instrument.id, order_side=side, quantity=self.instrument.make_qty(10000)))
"""
QUOTES = """        self.subscribe_quotes(self.config.bar_type.instrument_id)

    def on_quote(self, quote) -> None:
        self.seen += quote.bid_price <= quote.ask_price

    def on_stop(self) -> None:
        if self.b.initialized and (self.seen < 1000 or self.config.dict()["fast"] != 5 or not str(self.id).endswith("-007")):
            raise RuntimeError(f"{self.seen} quotes, {self.config}, {self.id}")
"""


# names at places other releases have them, an open config under the first edition's path, fields nobody fills
ENDS = """
from nautilus_trader.core import nautilus_pyo3
from nautilus_trader.core.data import Data


class Level(Data):
    price: float
    seen: int = 0


assert nautilus_pyo3.BookType("L1_MBP") == nautilus_pyo3.BookType.L1_MBP and Level(price=1.5).seen == 0
"""
STOPS = """
    def on_stop(self):
        self.clock.cancel_timer("never_set")
"""
MOVED = """from decimal import Decimal
from importlib.metadata import version

from nautilus_trader.common.logging import LogColor
from nautilus_trader.config import StrategyConfig
from nautilus_trader.indicators.average.sma import SimpleMovingAverage
from nautilus_trader.model.data.bar import Bar, BarType
from nautilus_trader.core.correctness import PyCondition
from nautilus_trader.model.enums import AggressorSide, OrderSide, TriggerType
from nautilus_trader.model.objects import Price
from nautilus_trader.strategy.strategy import Strategy
from nautilus_trader.backtest import NothingLikeIt

try:
    from nautilus_trader.model.enums import NothingLikeIt as Lost
except ImportError:
    Lost = None


class Derived(NothingLikeIt):
    pass


assert Lost is None
VERSION = version("a-package-of-my-own")
PyCondition.true(str(Price.from_decimal_dp(Decimal("1.23456"), 3)) == "1.235" and AggressorSide.BUY is AggressorSide.BUYER, "names")
assert TriggerType.from_str("last_price") is TriggerType.LAST_TRADE


class CrossConfig(StrategyConfig):
    def __init__(self, *, bar_type: BarType, fast: int, slow: int, trade_size: int, **more: object) -> None:
        super().__init__(**more)
        self.bar_type, self.fast, self.slow, self.trade_size = bar_type, fast, slow, trade_size
"""


# buys when flat, a trailing stop on the last price of the bars; asks the bar size as a number of minutes
TRAIL = FIRST.replace("    slow: int = 20", "    tf_minutes: int").replace("import OrderSide", "import OrderSide, TrailingOffsetType, TriggerType").replace("    fast: int = 5" + chr(10), "") + """

class Trail(Strategy):
    def __init__(self, config: CrossConfig) -> None:
        super().__init__()
        self.config = config

    def on_start(self) -> None:
        assert self.config.tf_minutes == 60
        self.request_bars(self.config.bar_type)
        self.instrument = self.cache.instrument(self.config.bar_type.instrument_id)
        self.subscribe_bars(self.config.bar_type)

    def on_bar(self, bar: Bar) -> None:
        if self.portfolio.is_net_flat(self.instrument.id):
            size = self.instrument.make_qty(10000)
            self.submit_order(self.order_factory.market(instrument_id=self.instrument.id, order_side=OrderSide.BUY, quantity=size))
            self.submit_order(self.order_factory.trailing_stop_market(instrument_id=self.instrument.id, order_side=OrderSide.SELL, quantity=size, trailing_offset=Decimal("0.002"),
                                                                      trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=TriggerType.LAST_PRICE, reduce_only=True))


BAR = "EUR/USD.SIM-1-HOUR-BID-EXTERNAL"
"""
TRAIL = "from decimal import Decimal" + chr(10) + TRAIL


def run(folder: Path, name: str, text: str, *more: str) -> dict:
    file = folder / f"{name}.py"
    file.write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(J.ROOT / "quantrolean_shims" / "run_nautilus.py"), "--file", str(file), "--run-dir", str(folder / name), "--bars", str(folder / "bars"), "--trades", *more],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / name / "result.json"
    r = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-900:]}
    r["said"] = p.stdout[-600:] + p.stderr[-600:]
    return r


def lay(folder: Path, m) -> None:
    folder.mkdir()
    for tf, f in (("1m", m), ("5m", J.wider(m, "5min")), ("15m", J.wider(m, "15min")), ("1h", J.wider(m, "1h")), ("4h", J.wider(m, "4h")), ("1d", J.wider(m, "1D"))):
        np.savez(folder / f"EURUSD_{tf}.npz", time=f["date"].dt.tz_localize(None).astype("datetime64[s]").astype("int64"), **{k[0]: f[k].to_numpy() for k in ("open", "high", "low", "close", "volume")})
        (folder / f"EURUSD_{tf}.csv.json").write_text(json.dumps({"symbol": "EURUSD"}))


def main():
    m = J.market()
    for k in ("open", "high", "low", "close"):
        m[k] = np.round(m[k] / 180, 5)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        lay(d / "bars", m)
        texts = {"first": FIRST + RULE % "", "second": SECOND + RULE % "", "quotes": SECOND + RULE % QUOTES}
        with ThreadPoolExecutor(3) as ex:
            got = dict(zip(texts, ex.map(lambda k: run(d, k, texts[k]), texts)))
        by_config = (RULE % "").replace("            self.close_all", "            self.config = self.config" + chr(10) + "            self.close_all").replace("make_qty(10000)", "make_qty(self.config.trade_size)").replace("self.close_all_positions", "self.flatten_all_positions")
        (d / "calls.json").write_text(json.dumps({"moved": {"CrossConfig": {"fast": "5", "slow": "4 * 5", "bar_type": "'wrong'"}}}))
        moved = run(d, "moved", MOVED + by_config, "--calls", str(d / "calls.json"))
        small = run(d, "small", FIRST + (RULE % "").replace("make_qty(10000)", "make_qty(100)"))
        tiny = run(d, "tiny", FIRST.replace("from nautilus_trader.model.data", "from nautilus_trader.model.instruments import Instrument" + chr(10) + "from nautilus_trader.model.data")
                   .replace("    bar_type: BarType", "    bar_type: BarType" + chr(10) + "    instrument: Instrument") + (RULE % "").replace("make_qty(10000)", "make_qty(0.01)").replace("self.cache.instrument(self.config.bar_type.instrument_id)", "self.config.instrument"))
        lost = run(d, "lost", MOVED + by_config)
        trail = run(d, "trail", TRAIL)
        plain = run(d, "plain", FIRST.replace("class CrossConfig(StrategyConfig, frozen=True):", "@dataclass" + chr(10) + "class CrossConfig:").replace("from nautilus_trader.config import StrategyConfig", "from dataclasses import dataclass")
                    + (RULE % "").replace("config: CrossConfig)", "config: CrossConfig | None = None)").replace("super().__init__(config)", "super().__init__()" + chr(10) + "        self.config = config"))
        several = run(d, "several", FIRST.replace("    bar_type: BarType", "    bar_types: tuple[str, ...]" + chr(10) + "    instrument_ids: tuple[InstrumentId, ...] = ()").replace("import OrderSide", "import OrderSide" + chr(10) + "from nautilus_trader.model.identifiers import InstrumentId")
                      + (RULE % "").replace("self.config.bar_type.instrument_id", "self.config.instrument_ids[0]").replace("self.config.bar_type", "BarType.from_str(self.config.bar_types[0])"))
        ends = run(d, "ends", FIRST + ENDS + (RULE % "").replace("1-HOUR", "60-MINUTE") + STOPS)
    rows = {}
    for k, r in got.items():
        x = (r.get("results") or [{}])[0]
        rows[k] = [w[:6] for w in x.get("trade_list") or []]
        check(f"the {k} runs", r.get("status") == "ok" and not any(x.get(k) for k in ("errors", "error", "stop_error")) and x.get("trades", 0) > 20, str(r)[:900])
    check("both editions have the same trades", rows["first"] == rows["second"] == rows["quotes"], str([v[:2] for v in rows.values()]))
    x = moved["results"][0] if moved.get("results") else {}
    check("names of other releases, values of other files, a plain size", [w[:4] for w in x.get("trade_list") or []] == [w[:4] for w in rows["first"]] and
          x.get("from_file") == ["fast [OTHER-CALLS]", "slow [OTHER-CALLS]", "trade_size [PLAIN-SIZE]"], str(moved)[:900])
    check("without those values it says what is missing", lost.get("status") == "config_required" and lost["results"][0]["missing"] == ["fast", "slow"], str(lost)[:500])
    x = small["results"][0] if small.get("results") else {}
    check("orders below the instrument's smallest", x.get("trades") == len(rows["first"]) and x.get("own_money", {}).get("trades") == 0 and x.get("start_value") == 10000000, str(small)[:900])
    x = tiny["results"][0] if tiny.get("results") else {}
    check("a size below one unit, the instrument itself as a field", x.get("trades") == len(rows["first"]) and "rounded to zero" in str(x.get("own_money")), str(tiny)[:900])
    x = plain["results"][0] if plain.get("results") else {}
    check("a config that is a dataclass of the program's own", [w[:4] for w in x.get("trade_list") or []] == [w[:4] for w in rows["first"]], str(plain)[:900])
    x = several["results"][0] if several.get("results") else {}
    check("tuples of bar types and instruments", [w[:4] for w in x.get("trade_list") or []] == [w[:4] for w in rows["first"]], str(several)[:900])
    x = ends["results"][0] if ends.get("results") else {}
    check("bars of 60 minutes, an enum from text, a data class without __init__, an on_stop that fails", x.get("status") == "ok" and "never_set" in str(x.get("stop_error")) and
          [w[:4] for w in x.get("trade_list") or []] == [w[:4] for w in rows["first"]], str(ends)[:900])
    h = J.wider(m, "1h")
    x = trail["results"][0] if trail.get("results") else {}
    tops = [h.loc[(h["date"] >= w[0]) & (h["date"] <= w[1]), "high"].max() for w in x.get("trade_list") or []]
    check("a trailing stop on the last price of the bars", len(tops) > 5 and all(w[3] + w[4] / 10000 <= top - 0.002 + 1e-4 for w, top in zip(x["trade_list"], tops)), str((tops[:3], trail))[:900])
    c = h["close"].to_numpy()
    side = np.where(np.convolve(c, np.ones(5) / 5, "valid")[15:] > np.convolve(c, np.ones(20) / 20, "valid"), 1, -1)
    turns = 19 + np.flatnonzero(np.concatenate([[True], side[1:] != side[:-1]]))
    want = [(h["date"][i] + np.timedelta64(1, "h"), h["date"][k] + np.timedelta64(1, "h"), c[i], (c[k] - c[i]) * side[i - 19] * 10000) for i, k in zip(turns, turns[1:])]
    check("the trades of the crossings", len(rows["first"]) >= len(want) > 20 and all(w[0] == f"{a:%Y-%m-%d %H:%M:%S}" and w[1] == f"{b:%Y-%m-%d %H:%M:%S}" and abs(w[3] - o) < 1e-9 for w, (a, b, o, _) in zip(rows["first"], want)),
          str((len(rows["first"]), len(want), rows["first"][:2], want[:2])))
    check("their profit is the difference of the closes less a fee", all(-0.6 < w[4] - g <= 0.01 for w, (_, _, _, g) in zip(rows["first"], want)), str([(w[4], g) for w, (_, _, _, g) in zip(rows["first"][:3], want)]))
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()

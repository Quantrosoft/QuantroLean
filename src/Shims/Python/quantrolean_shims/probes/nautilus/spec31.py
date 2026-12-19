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
"""black-box probe, part 31: the part of a strategy_id kept by the order id tag assignment; change_order_id_tag
called directly (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402


class Probe(Strategy):
    pass


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
for sid in ("A-B-C", "AA-BB", "Q_R-1", "Z"):
    s = Probe(StrategyConfig(strategy_id=sid))
    b = str(s.id)
    engine.add_strategy(s)
    print(sid, b, "->", str(s.id), s.order_id_tag)
for sid, tag in (("M-N-O", None), ("M-N-O", "7"), (None, "x")):
    s = Probe(StrategyConfig(strategy_id=sid, order_id_tag=tag))
    b = str(s.id)
    s.change_order_id_tag("123")
    print("change", sid, tag, b, "->", str(s.id), s.order_id_tag)
s = Probe(StrategyConfig(strategy_id="K-L", order_id_tag="5"))
try:
    engine.add_strategy(s)
    print("K-L tag 5 ->", str(s.id))
except Exception as ex:
    print("K-L tag 5 !", type(ex).__name__, ex)

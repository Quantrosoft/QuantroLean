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
"""black-box probe, part 30: strategy_id in StrategyConfig: id and order id tag before and after add_strategy,
duplicate ids and order id tags (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402


class Probe(Strategy):
    pass


class Other(Strategy):
    pass


cases = [("sid Probe-001", dict(strategy_id="Probe-001")),
         ("sid X-007", dict(strategy_id="X-007")),
         ("sid Mine", dict(strategy_id="Mine")),
         ("sid + tag", dict(strategy_id="Probe-005", order_id_tag="009")),
         ("tag only", dict(order_id_tag="042")),
         ("none", dict())]
engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
for label, kw in cases:
    for cls in (Probe, Other):
        try:
            s = cls(StrategyConfig(**kw))
            before = (str(s.id), s.order_id_tag)
            engine.add_strategy(s)
            print(label, cls.__name__, before, "->", (str(s.id), s.order_id_tag))
        except Exception as ex:
            print(label, cls.__name__, "!", type(ex).__name__, ex)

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
"""zipline probe 14: the modules the corpus imports - does each import, and if not, with which error type and
message (the import surface below spec04's names: a module that exists but fails to import must fail the same way)."""
import importlib
import os
import sys

sys.path.insert(0, sys.argv[1])
if os.environ.get("QL_ZIP_SITE"):
    sys.path.insert(1, os.environ["QL_ZIP_SITE"])

MODULES = """
zipline zipline.__main__ zipline.algorithm zipline.api zipline.assets zipline.assets.continuous_futures
zipline.assets.futures zipline.assets.synthetic zipline.data zipline.data.bar_reader zipline.data.bcolz_minute_bars
zipline.data.bcolz_daily_bars zipline.data.bundles zipline.data.bundles.csvdir zipline.data.bundles.yahoo
zipline.data.bundles.quandl zipline.data.bundles.core zipline.data.data_portal zipline.data.loader
zipline.data.minute_bars zipline.data.us_equity_pricing zipline.data.benchmarks zipline.data.treasuries
zipline.errors zipline.examples zipline.examples.buyapple zipline.examples.dual_moving_average zipline.extensions
zipline.finance zipline.finance.asset_restrictions zipline.finance.blotter zipline.finance.commission
zipline.finance.constants zipline.finance.controls zipline.finance.execution zipline.finance.order
zipline.finance.performance zipline.finance.slippage zipline.finance.trading zipline.finance.transaction
zipline.finance.metrics zipline.finance.ledger zipline.finance.cancel_policy zipline.gens zipline.gens.brokers
zipline.gens.brokers.alpaca_broker zipline.gens.composites zipline.gens.sim_engine zipline.gens.tradesimulation
zipline.history zipline.history.history_container zipline.pipeline zipline.pipeline.data zipline.pipeline.engine
zipline.pipeline.factors zipline.pipeline.factors.basic zipline.pipeline.filters zipline.pipeline.loaders
zipline.pipeline.pipeline zipline.pipeline.domain zipline.pipeline.classifiers zipline.protocol zipline.reloaded
zipline.reloaded.data zipline.sources zipline.test_algorithms zipline.testing zipline.testing.fixtures
zipline.testing.predicates zipline.transforms zipline.transforms.ta zipline.transforms.utils zipline.utils
zipline.utils.api_support zipline.utils.cache zipline.utils.calendar_utils zipline.utils.calendars
zipline.utils.calendars.exchange_calendar_twentyfourhr zipline.utils.cli zipline.utils.context_tricks
zipline.utils.control_flow zipline.utils.events zipline.utils.factory zipline.utils.input_validation
zipline.utils.math_utils zipline.utils.pandas_utils zipline.utils.preprocess zipline.utils.run_algo
zipline.utils.tradingcalendar zipline.utils.memoize zipline.utils.numpy_utils zipline.utils.date_utils
zipline.utils.security_list zipline.utils.sentinel zipline.utils.paths zipline.utils.deprecate
zipline.utils.functional zipline.utils.compat zipline.utils.dummy zipline.utils.exploding_object
zipline.utils.formatting zipline.utils.range zipline.utils.sharedoc zipline.utils.sqlite_utils
zipline.utils.string_formatting zipline.utils.algo_instance zipline.lib zipline.currency zipline.country
zipline.utils.calendars.exchange_calendar_nyse
""".split()

for mod in MODULES:
    try:
        m = importlib.import_module(mod)
        print(mod, "-> ok", "package" if hasattr(m, "__path__") else "module")
    except BaseException as e:  # noqa: BLE001 - the outcome is the probe's subject
        print(mod, "-> !", type(e).__name__, str(e)[:200])

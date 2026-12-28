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
"""zipline.utils.run_algo: run_algorithm and the command line's _run.

[ZIP-RUN] run_algorithm loads the bundle (UnknownBundle for a name never registered, "no data for bundle ..."
for one never ingested), builds the data portal and the simulation parameters on the given calendar (XNYS when
none is given) and runs the algorithm; the start / end dates go through the calendar, so a timezone-aware date
raises the calendar's error (probe 12)."""
import os
import sys
import warnings
from runpy import run_path  # noqa: F401

import pandas as pd

from ..data import bundles
from ..data.data_portal import DataPortal
from ..extensions import load as load_extension  # noqa: F401
from ..finance import metrics
from ..finance.blotter import Blotter  # noqa: F401
from ..finance.trading import SimulationParameters
from .calendar_utils import get_calendar


class _RunAlgoError(Exception):
    def __init__(self, pyfunc_msg, cmdline_msg=None):
        if cmdline_msg is None:
            cmdline_msg = pyfunc_msg
        super().__init__(pyfunc_msg)
        self.pyfunc_msg = pyfunc_msg
        self.cmdline_msg = cmdline_msg

    def __str__(self):
        return self.pyfunc_msg


class BenchmarkSpec:
    """the benchmark of a run: returns, a sid, a symbol, or none"""

    def __init__(self, benchmark_returns, benchmark_file, benchmark_sid, benchmark_symbol, no_benchmark):
        self.benchmark_returns = benchmark_returns
        self.benchmark_file = benchmark_file
        self.benchmark_sid = benchmark_sid
        self.benchmark_symbol = benchmark_symbol
        self.no_benchmark = no_benchmark

    @classmethod
    def from_cli_params(cls, benchmark_sid, benchmark_symbol, benchmark_file, no_benchmark):
        return cls(benchmark_returns=None, benchmark_sid=benchmark_sid, benchmark_symbol=benchmark_symbol,
                   benchmark_file=benchmark_file, no_benchmark=no_benchmark)

    @classmethod
    def from_returns(cls, benchmark_returns):
        return cls(benchmark_returns=benchmark_returns, benchmark_file=None, benchmark_sid=None,
                   benchmark_symbol=None, no_benchmark=benchmark_returns is None)

    def resolve(self, asset_finder, start_date, end_date):
        if self.benchmark_sid is not None:
            return asset_finder.retrieve_asset(self.benchmark_sid).sid, None
        if self.benchmark_symbol is not None:
            return asset_finder.lookup_symbol(self.benchmark_symbol, as_of_date=end_date).sid, None
        return None, self.benchmark_returns


def load_extensions(default, extensions, strict, environ, reload=False):
    """the shim runs no extension files: a default extension is absent, named ones must exist"""
    environ = os.environ if environ is None else environ
    if default:
        default_extension_path = os.path.join(environ.get("ZIPLINE_ROOT", os.path.expanduser("~/.zipline")),
                                              "extension.py")
        extensions = [default_extension_path] + list(extensions)
    for ext in extensions:
        if ext.endswith(".py"):
            if not os.path.exists(ext):
                if ext == extensions[0] and default:
                    continue
                if strict:
                    raise FileNotFoundError(2, "No such file or directory", ext)
                warnings.warn("Failed to load extension: %r" % ext, stacklevel=2)


def _run(handle_data, initialize, before_trading_start, analyze, algofile, algotext, defines, data_frequency,
         capital_base, bundle, bundle_timestamp, start, end, output, trading_calendar, print_algo, metrics_set,
         local_namespace, environ, blotter, custom_loader, benchmark_spec):
    bundle_data = bundles.load(bundle, environ, bundle_timestamp)
    if trading_calendar is None:
        trading_calendar = get_calendar("XNYS")
    start_session = trading_calendar.sessions_in_range(start, end)
    if not len(start_session):
        raise _RunAlgoError("There are no trading days between %s and %s" % (start.date(), end.date()))
    first_trading_day = bundle_data.equity_minute_bar_reader.first_trading_day
    data = DataPortal(bundle_data.asset_finder, trading_calendar=trading_calendar,
                      first_trading_day=first_trading_day,
                      equity_minute_reader=bundle_data.equity_minute_bar_reader,
                      equity_daily_reader=bundle_data.equity_daily_bar_reader,
                      adjustment_reader=bundle_data.adjustment_reader)
    benchmark_sid, benchmark_returns = benchmark_spec.resolve(asset_finder=data.asset_finder, start_date=start,
                                                              end_date=end)
    if isinstance(metrics_set, str):
        try:
            metrics_set = metrics.load(metrics_set)
        except ValueError as e:
            raise _RunAlgoError(str(e)) from e
    if isinstance(blotter, str):
        if blotter != "default":
            raise _RunAlgoError("no blotter registered as %r" % blotter)
        blotter = None
    from ..algorithm import TradingAlgorithm
    sim_params = SimulationParameters(start_session=pd.Timestamp(start), end_session=pd.Timestamp(end),
                                      trading_calendar=trading_calendar, capital_base=capital_base,
                                      data_frequency=data_frequency)
    kwargs = dict(namespace=local_namespace if local_namespace is not None else {}, data_portal=data,
                  trading_calendar=trading_calendar, sim_params=sim_params, metrics_set=metrics_set,
                  blotter=blotter, benchmark_returns=benchmark_returns, benchmark_sid=benchmark_sid)
    if algotext is not None:
        kwargs.update(script=algotext, algo_filename=getattr(algofile, "name", "<algorithm>"))
    else:
        kwargs.update(initialize=initialize, handle_data=handle_data, before_trading_start=before_trading_start,
                      analyze=analyze)
    perf = TradingAlgorithm(**kwargs).run()
    if output == "-":
        print(perf)
    elif output not in (None, os.devnull):
        perf.to_pickle(output)
    return perf


def run_algorithm(start, end, initialize, capital_base, handle_data=None, before_trading_start=None,
                  analyze=None, data_frequency="daily", bundle="quantopian-quandl", bundle_timestamp=None,
                  trading_calendar=None, metrics_set="default", benchmark_returns=None, default_extension=True,
                  extensions=(), strict_extensions=True, environ=os.environ, custom_loader=None,
                  blotter="default"):
    load_extensions(default_extension, extensions, strict_extensions, environ)
    benchmark_spec = BenchmarkSpec.from_returns(benchmark_returns)
    return _run(handle_data=handle_data, initialize=initialize, before_trading_start=before_trading_start,
                analyze=analyze, algofile=None, algotext=None, defines=(), data_frequency=data_frequency,
                capital_base=capital_base, bundle=bundle, bundle_timestamp=bundle_timestamp, start=start, end=end,
                output=os.devnull, trading_calendar=trading_calendar, print_algo=False, metrics_set=metrics_set,
                local_namespace=False, environ=environ, blotter=blotter, custom_loader=custom_loader,
                benchmark_spec=benchmark_spec)


__all__ = ["run_algorithm", "BenchmarkSpec", "load_extensions", "_run"]
_ = sys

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
"""zipline.algorithm: TradingAlgorithm - the object an algorithm's context is.

[ZIP-ALGO] the context handed to initialize / handle_data / scheduled functions is the TradingAlgorithm itself;
get_datetime() before the first bar raises AssertionError 'Algorithm should have a timezone.utc datetime, None';
orders are rounded with round_if_near_integer and int(), an amount of 0 places no order; order_target* ignore open
orders; set_* setters only inside initialize; ordering in before_trading_start raises OrderInBeforeTradingStart
(probe 08, 12, 13)."""
import logging
import warnings
from collections import namedtuple
from contextlib import ExitStack
from copy import copy  # noqa: F401
from datetime import time, timezone, tzinfo  # noqa: F401
from itertools import chain, repeat

import numpy as np
import pandas as pd
import pytz  # noqa: F401

import zipline.utils.events
from .assets._assets import Asset, Equity, Future
from .errors import (AttachPipelineAfterInitialize, CannotOrderDelistedAsset, DuplicatePipelineName,
                     IncompatibleCommissionModel, IncompatibleSlippageModel, NoSuchPipeline, OrderDuringInitialize,
                     OrderInBeforeTradingStart, PipelineOutputDuringInitialize, RegisterAccountControlPostInit,
                     RegisterTradingControlPostInit, ScheduleFunctionInvalidCalendar, SetBenchmarkOutsideInitialize,
                     SetCancelPolicyPostInit, SetCommissionPostInit, SetSlippagePostInit, UnsupportedCancelPolicy,
                     UnsupportedDatetimeFormat, UnsupportedOrderParameters, ZeroCapitalError)
from .finance.asset_restrictions import (NoRestrictions, Restrictions, SecurityListRestrictions,
                                         StaticRestrictions)
from .finance.blotter import SimulationBlotter
from .finance.cancel_policy import CancelPolicy, NeverCancel
from .finance.controls import (AssetDateBounds, LongOnly, MaxLeverage, MaxOrderCount, MaxOrderSize,
                               MaxPositionSize, MinLeverage, RestrictedListOrder)
from .finance.execution import LimitOrder, MarketOrder, StopLimitOrder, StopOrder
from .finance.metrics import MetricsTracker
from .finance.metrics import load as load_metrics_set
from .finance.metrics.tracker import BenchmarkSource
from .gens.sim_engine import MinuteSimulationClock
from .gens.tradesimulation import AlgorithmSimulator
from .protocol import Order as ProtocolOrder
from ._protocol import handle_non_market_minutes
from .utils.api_support import (ZiplineAPI, api_method, disallowed_in_before_trading_start,
                                require_initialized, require_not_initialized)
from .utils.calendar_utils import get_calendar
from .utils.compat import ExitStack as _ExitStack  # noqa: F401
from .utils.events import (AfterOpen, BeforeClose, EventManager, calendars, date_rules, make_eventrule,
                           time_rules)
from .utils.math_utils import round_if_near_integer, tolerant_equals
from .utils.security_list import SecurityList  # noqa: F401

log = logging.getLogger("ZiplineLog")

AttachedPipeline = namedtuple("AttachedPipeline", "pipe chunks eager")


class NoBenchmark(ValueError):
    def __init__(self):
        super().__init__("Must specify either benchmark_sid or benchmark_returns.")


class TradingAlgorithm:
    """a trading algorithm: its functions, its book and the api it offers"""

    def __init__(self, sim_params, data_portal=None, asset_finder=None, namespace=None, script=None,
                 algo_filename=None, initialize=None, handle_data=None, before_trading_start=None, analyze=None,
                 trading_calendar=None, metrics_set=None, blotter=None, blotter_class=None, cancel_policy=None,
                 benchmark_sid=None, benchmark_returns=None, platform="zipline", capital_changes=None,
                 get_pipeline_loader=None, create_event_context=None, **initialize_kwargs):
        self.trading_controls = []
        self.account_controls = []
        self._recorded_vars = {}
        self.namespace = namespace or {}
        self._platform = platform
        self.logger = None
        self.data_portal = data_portal
        if self.data_portal is None:
            if asset_finder is None:
                raise ValueError("Must pass either data_portal or asset_finder to TradingAlgorithm()")
            self.asset_finder = asset_finder
        else:
            if asset_finder is not None and asset_finder is not data_portal.asset_finder:
                raise ValueError("Inconsistent asset_finders in TradingAlgorithm()")
            self.asset_finder = data_portal.asset_finder
        self.benchmark_returns = benchmark_returns
        self.sim_params = sim_params
        if trading_calendar is None:
            self.trading_calendar = sim_params.trading_calendar
        elif trading_calendar.name == sim_params.trading_calendar.name:
            self.trading_calendar = sim_params.trading_calendar
        else:
            raise ValueError("Conflicting calendars: trading_calendar={}, but sim_params.trading_calendar={}".format(
                trading_calendar.name, self.sim_params.trading_calendar.name))
        self.metrics_tracker = None
        self._last_sync_time = None
        self._metrics_set = metrics_set
        if self._metrics_set is None:
            self._metrics_set = load_metrics_set("default")
        self.init_engine(get_pipeline_loader)
        self._pipelines = {}
        self._pipeline_cache = {}
        if blotter is not None:
            self.blotter = blotter
        else:
            cancel_policy = cancel_policy or NeverCancel()
            blotter_class = blotter_class or SimulationBlotter
            self.blotter = blotter_class(cancel_policy=cancel_policy)
        self._symbol_lookup_date = None
        self.algoscript = script
        self._initialize = None
        self._before_trading_start = None
        self._analyze = None
        self._in_before_trading_start = False
        self.event_manager = EventManager(create_event_context)
        self._handle_data = None

        def noop(*args, **kwargs):
            pass

        if self.algoscript is not None:
            unexpected_api_methods = set()
            if initialize is not None:
                unexpected_api_methods.add("initialize")
            if handle_data is not None:
                unexpected_api_methods.add("handle_data")
            if before_trading_start is not None:
                unexpected_api_methods.add("before_trading_start")
            if analyze is not None:
                unexpected_api_methods.add("analyze")
            if unexpected_api_methods:
                raise ValueError("TradingAlgorithm received a script and the following API methods as functions:\n"
                                 "{funcs}".format(funcs=unexpected_api_methods))
            if algo_filename is None:
                algo_filename = "<string>"
            code = compile(self.algoscript, algo_filename, "exec")
            exec(code, self.namespace)
            self._initialize = self.namespace.get("initialize", noop)
            self._handle_data = self.namespace.get("handle_data", noop)
            self._before_trading_start = self.namespace.get("before_trading_start")
            self._analyze = self.namespace.get("analyze")
        else:
            self._initialize = initialize or (lambda self: None)
            self._handle_data = handle_data
            self._before_trading_start = before_trading_start
            self._analyze = analyze
        self.event_manager.add_event(zipline.utils.events.Event(zipline.utils.events.Always(),
                                                                self.handle_data.__func__), prepend=True)
        if self.sim_params.capital_base <= 0:
            raise ZeroCapitalError()
        self.initialized = False
        self.initialize_kwargs = initialize_kwargs or {}
        self.benchmark_sid = benchmark_sid
        self.capital_changes = capital_changes or {}
        self.restrictions = NoRestrictions()
        self.datetime = None
        self.trading_client = None

    def init_engine(self, get_loader):
        self.engine = None
        self._get_pipeline_loader = get_loader

    def initialize(self, *args, **kwargs):
        with ZiplineAPI(self):
            self._initialize(self, *args, **kwargs)

    def before_trading_start(self, data):
        self.compute_eager_pipelines()
        if self._before_trading_start is None:
            return
        self._in_before_trading_start = True
        with handle_non_market_minutes(data) if self.data_frequency == "minute" else ExitStack():
            self._before_trading_start(self, data)
        self._in_before_trading_start = False

    def handle_data(self, data):
        if self._handle_data:
            self._handle_data(self, data)

    def analyze(self, perf):
        if self._analyze is None:
            return
        with ZiplineAPI(self):
            self._analyze(self, perf)

    def __repr__(self):
        return ("{class_name}(\n    capital_base={capital_base}\n    sim_params={sim_params},\n"
                "    initialized={initialized},\n    slippage_models={slippage_models},\n"
                "    commission_models={commission_models},\n    blotter={blotter},\n"
                "    recorded_vars={recorded_vars})\n").format(
            class_name=self.__class__.__name__, capital_base=self.sim_params.capital_base,
            sim_params=repr(self.sim_params), initialized=self.initialized,
            slippage_models=repr(self.blotter.slippage_models), commission_models=repr(self.blotter.commission_models),
            blotter=repr(self.blotter), recorded_vars=repr(self.recorded_vars))

    # ------------------------------------------------------------------ simulation
    def _create_clock(self):
        cal = self.trading_calendar
        sessions = self.sim_params.sessions
        closes = [cal.session_close(s) for s in sessions]
        if self.sim_params.data_frequency == "minute":
            minutes = [cal.session_minutes(s) for s in sessions]
            minute_emission = self.sim_params.emission_rate == "minute"
        else:
            minutes = [pd.DatetimeIndex([c]) for c in closes]
            minute_emission = False
        bts = []
        for s in sessions:
            local = pd.Timestamp(s.year, s.month, s.day, 8, 45).tz_localize("America/New_York")
            bts.append(local.tz_convert("UTC"))
        opens = [m[0] for m in minutes]
        if getattr(cal, "BEFORE_OPEN", False):      # a calendar of a worker of QuantroLean, open around the clock
            bts = opens
        return MinuteSimulationClock(sessions, opens, closes, bts, minute_emission=minute_emission,
                                     minutes_by_session=minutes)

    def _create_benchmark_source(self):
        if self.benchmark_sid is not None:
            benchmark_asset = self.asset_finder.retrieve_asset(self.benchmark_sid) \
                if not isinstance(self.benchmark_sid, Asset) else self.benchmark_sid
            benchmark_returns = None
        else:
            benchmark_asset = None
            benchmark_returns = self.benchmark_returns
        return BenchmarkSource(benchmark_asset=benchmark_asset, trading_calendar=self.trading_calendar,
                               sessions=self.sim_params.sessions, data_portal=self.data_portal,
                               emission_rate=self.sim_params.emission_rate, benchmark_returns=benchmark_returns)

    def _create_metrics_tracker(self):
        return MetricsTracker(trading_calendar=self.trading_calendar, first_session=self.sim_params.start_session,
                              last_session=self.sim_params.end_session, capital_base=self.sim_params.capital_base,
                              emission_rate=self.sim_params.emission_rate,
                              data_frequency=self.sim_params.data_frequency, asset_finder=self.asset_finder,
                              metrics=self._metrics_set)

    def _create_generator(self, sim_params):
        if sim_params is not None:
            self.sim_params = sim_params
        self.metrics_tracker = metrics_tracker = self._create_metrics_tracker()
        self.on_dt_changed(self.sim_params.start_session)
        if not self.initialized:
            self.initialize(**self.initialize_kwargs)
            self.initialized = True
        benchmark_source = self._create_benchmark_source()
        self.trading_client = AlgorithmSimulator(self, sim_params, self.data_portal, self._create_clock(),
                                                 benchmark_source, self.restrictions, universe_func=None)
        metrics_tracker.handle_start_of_simulation(benchmark_source)
        return self.trading_client.transform()

    def get_generator(self):
        return self._create_generator(self.sim_params)

    def run(self, data_portal=None):
        if data_portal is not None:
            self.data_portal = data_portal
            self.asset_finder = data_portal.asset_finder
        elif self.data_portal is None:
            raise RuntimeError("No data portal in TradingAlgorithm.run().\nEither pass a DataPortal to "
                               "TradingAlgorithm() or to run().")
        else:
            assert self.asset_finder is not None, "Have data portal without asset_finder."
        try:
            perfs = []
            for perf in self.get_generator():
                perfs.append(perf)
            daily_stats = self._create_daily_stats(perfs)
            self.analyze(daily_stats)
        finally:
            self.data_portal = None
            self.metrics_tracker = None
        return daily_stats

    def _create_daily_stats(self, perfs):
        daily_perfs = []
        for perf in perfs:
            if "daily_perf" in perf:
                perf["daily_perf"].update(perf["daily_perf"].pop("recorded_vars"))
                perf["daily_perf"].update(perf["cumulative_risk_metrics"])
                daily_perfs.append(perf["daily_perf"])
            else:
                self.risk_report = perf
        daily_dts = pd.DatetimeIndex([p["period_close"] for p in daily_perfs])
        if daily_dts.tz is None:
            daily_dts = daily_dts.tz_localize("UTC")
        return pd.DataFrame(daily_perfs, index=daily_dts)

    def calculate_capital_changes(self, dt, emission_rate, is_interday, portfolio_value_adjustment=0.0):
        return iter(())

    # ------------------------------------------------------------------ time
    def on_dt_changed(self, dt):
        self.datetime = dt
        self.blotter.set_date(dt)

    @api_method
    def get_datetime(self, tz=None):
        dt = self.datetime
        tz_of = getattr(dt, "tzinfo", None)
        if dt is None or tz_of is None or pd.Timestamp(dt).utcoffset() != pd.Timedelta(0) or str(tz_of) != "UTC":
            raise AssertionError("Algorithm should have a timezone.utc datetime, %s" % (tz_of,))
        if tz is not None:
            dt = dt.tz_convert(tz)
        return dt

    @property
    def data_frequency(self):
        return self.sim_params.data_frequency

    @data_frequency.setter
    def data_frequency(self, value):
        assert value in ("daily", "minute")
        self.sim_params.data_frequency = value

    # ------------------------------------------------------------------ book
    def _sync_last_sale_prices(self, dt=None):
        if dt is None:
            dt = self.datetime
        if dt != self._last_sync_time:
            self.metrics_tracker.sync_last_sale_prices(dt, self.data_portal)
            self._last_sync_time = dt

    @property
    def portfolio(self):
        self._sync_last_sale_prices()
        return self.metrics_tracker.portfolio

    @property
    def account(self):
        self._sync_last_sale_prices()
        return self.metrics_tracker.account

    @property
    def recorded_vars(self):
        return copy(self._recorded_vars)

    @api_method
    def get_environment(self, field="platform"):
        env = {"arena": self.sim_params.arena, "data_frequency": self.sim_params.data_frequency,
               "start": self.sim_params.first_open, "end": self.sim_params.last_close,
               "capital_base": self.sim_params.capital_base, "platform": self._platform}
        if field == "*":
            return env
        try:
            return env[field]
        except KeyError as exc:
            raise ValueError("%r is not a valid field for get_environment" % field) from exc

    @api_method
    def fetch_csv(self, url, pre_func=None, post_func=None, date_column="date", date_format=None,
                  timezone=str(pytz.utc), symbol=None, mask=True, symbol_column=None, special_params_checker=None,
                  country_code=None, **kwargs):
        raise NotImplementedError("fetch_csv")

    def add_event(self, rule, callback):
        self.event_manager.add_event(zipline.utils.events.Event(rule, callback))

    @api_method
    def schedule_function(self, func, date_rule=None, time_rule=None, half_days=True, calendar=None):
        if isinstance(date_rule, (AfterOpen, BeforeClose)) and not time_rule:
            warnings.warn("Got a time rule for the second positional argument date_rule. You should use keyword "
                          "argument time_rule= when calling schedule_function without specifying a date_rule",
                          stacklevel=3)
        date_rule = date_rule or date_rules.every_day()
        time_rule = ((time_rule or time_rules.every_minute()) if self.sim_params.data_frequency == "minute"
                     else time_rules.every_minute())
        if calendar is None:
            cal = self.trading_calendar
        elif calendar is calendars.US_EQUITIES:
            cal = get_calendar("XNYS")
        elif calendar is calendars.US_FUTURES:
            cal = get_calendar("us_futures")
        else:
            raise ScheduleFunctionInvalidCalendar(given_calendar=calendar,
                                                  allowed_calendars="[calendars.US_EQUITIES, calendars.US_FUTURES]")
        self.add_event(make_eventrule(date_rule, time_rule, cal, half_days), func)

    @api_method
    def record(self, *args, **kwargs):
        args = [iter(args)] * 2
        positionals = zip(*args)
        for name, value in chain(positionals, kwargs.items()):
            self._recorded_vars[name] = value

    @api_method
    def set_benchmark(self, benchmark):
        if self.initialized:
            raise SetBenchmarkOutsideInitialize()
        self.benchmark_sid = benchmark

    @api_method
    def continuous_future(self, root_symbol_str, offset=0, roll="volume", adjustment="mul"):
        return self.asset_finder.create_continuous_future(root_symbol_str, offset, roll, adjustment)

    @api_method
    def symbol(self, symbol_str, country_code=None):
        _lookup_date = self._symbol_lookup_date if self._symbol_lookup_date is not None \
            else self.sim_params.end_session
        return self.asset_finder.lookup_symbol(symbol_str, as_of_date=_lookup_date, country_code=country_code)

    @api_method
    def symbols(self, *args, **kwargs):
        return [self.symbol(identifier, **kwargs) for identifier in args]

    @api_method
    def sid(self, sid):
        return self.asset_finder.retrieve_asset(sid)

    @api_method
    def future_symbol(self, symbol):
        return self.asset_finder.lookup_future_symbol(symbol)

    # ------------------------------------------------------------------ orders
    def _calculate_order_value_amount(self, asset, value):
        normalized_date = self.trading_calendar.minute_to_session(self.datetime)
        if normalized_date < asset.start_date:
            raise CannotOrderDelistedAsset(msg="Cannot order {0}, as it started trading on {1}.".format(
                asset.symbol, asset.start_date))
        elif normalized_date > asset.end_date:
            raise CannotOrderDelistedAsset(msg="Cannot order {0}, as it stopped trading on {1}.".format(
                asset.symbol, asset.end_date))
        else:
            last_price = self.trading_client.current_data.current(asset, "price")
            if np.isnan(last_price):
                raise CannotOrderDelistedAsset(msg="Cannot order {0} on {1} as there is no last price for the "
                                                   "security.".format(asset.symbol, self.datetime))
        if tolerant_equals(last_price, 0):
            zero_message = "Price of 0 for {psid}; can't infer value".format(psid=asset)
            if self.logger:
                self.logger.debug(zero_message)
            return 0
        value_multiplier = asset.price_multiplier
        return value / (last_price * value_multiplier)

    def _can_order_asset(self, asset):
        if not isinstance(asset, Asset):
            raise UnsupportedOrderParameters(msg="Passing non-Asset argument to 'order()' is not supported. Use "
                                                 "'sid()' or 'symbol()' methods to look up an Asset.")
        if asset.auto_close_date:
            day = self.trading_calendar.minute_to_session(self.get_datetime())
            if day > min(asset.end_date, asset.auto_close_date):
                log.warning("Cannot place order for %s, as it has de-listed. Any existing positions for this asset "
                            "will be liquidated on %s.", asset.symbol, asset.auto_close_date)
                return False
        return True

    @api_method
    @disallowed_in_before_trading_start(OrderInBeforeTradingStart())
    def order(self, asset, amount, limit_price=None, stop_price=None, style=None):
        if not self._can_order_asset(asset):
            return None
        amount, style = self._calculate_order(asset, amount, limit_price, stop_price, style)
        return self.blotter.order(asset, amount, style)

    def _calculate_order(self, asset, amount, limit_price=None, stop_price=None, style=None):
        amount = self.round_order(amount)
        self.validate_order_params(asset, amount, limit_price, stop_price, style)
        style = self._convert_order_params_for_blotter(asset, limit_price, stop_price, style)
        return amount, style

    @staticmethod
    def round_order(amount):
        return int(round_if_near_integer(amount))

    def validate_order_params(self, asset, amount, limit_price, stop_price, style):
        if not self.initialized:
            raise OrderDuringInitialize(msg="order() can only be called from within handle_data()")
        if style:
            if limit_price:
                raise UnsupportedOrderParameters(msg="Passing both limit_price and style is not supported.")
            if stop_price:
                raise UnsupportedOrderParameters(msg="Passing both stop_price and style is not supported.")
        for control in self.trading_controls:
            control.validate(asset, amount, self.portfolio, self.get_datetime(), self.trading_client.current_data)

    @staticmethod
    def _convert_order_params_for_blotter(asset, limit_price, stop_price, style):
        if style:
            assert (limit_price, stop_price) == (None, None)
            return style
        if limit_price and stop_price:
            return StopLimitOrder(limit_price, stop_price, asset=asset)
        if limit_price:
            return LimitOrder(limit_price, asset=asset)
        if stop_price:
            return StopOrder(stop_price, asset=asset)
        else:
            return MarketOrder()

    @api_method
    @disallowed_in_before_trading_start(OrderInBeforeTradingStart())
    def order_value(self, asset, value, limit_price=None, stop_price=None, style=None):
        if not self._can_order_asset(asset):
            return None
        amount = self._calculate_order_value_amount(asset, value)
        return self.order(asset, amount, limit_price=limit_price, stop_price=stop_price, style=style)

    @api_method
    @disallowed_in_before_trading_start(OrderInBeforeTradingStart())
    def order_percent(self, asset, percent, limit_price=None, stop_price=None, style=None):
        if not self._can_order_asset(asset):
            return None
        amount = self._calculate_order_percent_amount(asset, percent)
        return self.order(asset, amount, limit_price=limit_price, stop_price=stop_price, style=style)

    def _calculate_order_percent_amount(self, asset, percent):
        value = self.portfolio.portfolio_value * percent
        return self._calculate_order_value_amount(asset, value)

    @api_method
    @disallowed_in_before_trading_start(OrderInBeforeTradingStart())
    def order_target(self, asset, target, limit_price=None, stop_price=None, style=None):
        if not self._can_order_asset(asset):
            return None
        amount = self._calculate_order_target_amount(asset, target)
        return self.order(asset, amount, limit_price=limit_price, stop_price=stop_price, style=style)

    def _calculate_order_target_amount(self, asset, target):
        if asset in self.portfolio.positions:
            current_position = self.portfolio.positions[asset].amount
            target -= current_position
        return target

    @api_method
    @disallowed_in_before_trading_start(OrderInBeforeTradingStart())
    def order_target_value(self, asset, target, limit_price=None, stop_price=None, style=None):
        if not self._can_order_asset(asset):
            return None
        target_amount = self._calculate_order_value_amount(asset, target)
        amount = self._calculate_order_target_amount(asset, target_amount)
        return self.order(asset, amount, limit_price=limit_price, stop_price=stop_price, style=style)

    @api_method
    @disallowed_in_before_trading_start(OrderInBeforeTradingStart())
    def order_target_percent(self, asset, target, limit_price=None, stop_price=None, style=None):
        if not self._can_order_asset(asset):
            return None
        amount = self._calculate_order_target_percent_amount(asset, target)
        return self.order(asset, amount, limit_price=limit_price, stop_price=stop_price, style=style)

    def _calculate_order_target_percent_amount(self, asset, target):
        target_amount = self._calculate_order_percent_amount(asset, target)
        return self._calculate_order_target_amount(asset, target_amount)

    @api_method
    @disallowed_in_before_trading_start(OrderInBeforeTradingStart())
    def batch_market_order(self, share_counts):
        style = MarketOrder()
        order_args = [(asset, amount, style) for (asset, amount) in share_counts.items() if amount]
        return self.blotter.batch_order(order_args)

    @api_method
    def get_open_orders(self, asset=None):
        if asset is None:
            return {key: [order.to_api_obj() for order in orders]
                    for key, orders in self.blotter.open_orders.items() if orders}
        if asset in self.blotter.open_orders:
            orders = self.blotter.open_orders[asset]
            return [order.to_api_obj() for order in orders]
        return []

    @api_method
    def get_order(self, order_id):
        if order_id in self.blotter.orders:
            return self.blotter.orders[order_id].to_api_obj()

    @api_method
    def cancel_order(self, order_param):
        order_id = order_param
        if isinstance(order_param, ProtocolOrder):
            order_id = order_param.id
        self.blotter.cancel(order_id)

    # ------------------------------------------------------------------ models and controls
    @api_method
    def set_slippage(self, us_equities=None, us_futures=None):
        if self.initialized:
            raise SetSlippagePostInit()
        if us_equities is not None:
            if Equity not in us_equities.allowed_asset_types:
                raise IncompatibleSlippageModel(asset_type="equities", given_model=us_equities,
                                                supported_asset_types=us_equities.allowed_asset_types)
            self.blotter.slippage_models[Equity] = us_equities
        if us_futures is not None:
            if Future not in us_futures.allowed_asset_types:
                raise IncompatibleSlippageModel(asset_type="futures", given_model=us_futures,
                                                supported_asset_types=us_futures.allowed_asset_types)
            self.blotter.slippage_models[Future] = us_futures

    @api_method
    def set_commission(self, us_equities=None, us_futures=None):
        if self.initialized:
            raise SetCommissionPostInit()
        if us_equities is not None:
            if Equity not in us_equities.allowed_asset_types:
                raise IncompatibleCommissionModel(asset_type="equities", given_model=us_equities,
                                                  supported_asset_types=us_equities.allowed_asset_types)
            self.blotter.commission_models[Equity] = us_equities
        if us_futures is not None:
            if Future not in us_futures.allowed_asset_types:
                raise IncompatibleCommissionModel(asset_type="futures", given_model=us_futures,
                                                  supported_asset_types=us_futures.allowed_asset_types)
            self.blotter.commission_models[Future] = us_futures

    @api_method
    def set_cancel_policy(self, cancel_policy):
        if not isinstance(cancel_policy, CancelPolicy):
            raise UnsupportedCancelPolicy()
        if self.initialized:
            raise SetCancelPolicyPostInit()
        self.blotter.cancel_policy = cancel_policy

    @api_method
    def set_symbol_lookup_date(self, dt):
        try:
            self._symbol_lookup_date = pd.Timestamp(dt).tz_localize("UTC")
        except ValueError as exc:
            raise UnsupportedDatetimeFormat(input=dt, method="set_symbol_lookup_date") from exc

    def register_account_control(self, control):
        if self.initialized:
            raise RegisterAccountControlPostInit()
        self.account_controls.append(control)

    def validate_account_controls(self):
        for control in self.account_controls:
            control.validate(self.portfolio, self.account, self.get_datetime(), self.trading_client.current_data)

    @api_method
    def set_max_leverage(self, max_leverage):
        control = MaxLeverage(max_leverage)
        self.register_account_control(control)

    @api_method
    def set_min_leverage(self, min_leverage, grace_period):
        deadline = self.sim_params.start_session + grace_period
        control = MinLeverage(min_leverage, deadline)
        self.register_account_control(control)

    def register_trading_control(self, control):
        if self.initialized:
            raise RegisterTradingControlPostInit()
        self.trading_controls.append(control)

    @api_method
    def set_max_position_size(self, asset=None, max_shares=None, max_notional=None, on_error="fail"):
        control = MaxPositionSize(asset=asset, max_shares=max_shares, max_notional=max_notional, on_error=on_error)
        self.register_trading_control(control)

    @api_method
    def set_max_order_size(self, asset=None, max_shares=None, max_notional=None, on_error="fail"):
        control = MaxOrderSize(asset=asset, max_shares=max_shares, max_notional=max_notional, on_error=on_error)
        self.register_trading_control(control)

    @api_method
    def set_max_order_count(self, max_count, on_error="fail"):
        control = MaxOrderCount(on_error, max_count)
        self.register_trading_control(control)

    @api_method
    def set_do_not_order_list(self, restricted_list, on_error="fail"):
        if isinstance(restricted_list, SecurityList):
            warnings.warn("`set_do_not_order_list(security_lists.leveraged_etf_list)` is deprecated. Use "
                          "`set_asset_restrictions(security_lists.restrict_leveraged_etfs)` instead.",
                          category=DeprecationWarning, stacklevel=2)
            restrictions = SecurityListRestrictions(restricted_list)
        else:
            warnings.warn("`set_do_not_order_list(container_of_assets)` is deprecated. Create a "
                          "zipline.finance.asset_restrictions.StaticRestrictions object with a container of assets "
                          "and use `set_asset_restrictions(StaticRestrictions(container_of_assets))` instead.",
                          category=DeprecationWarning, stacklevel=2)
            restrictions = StaticRestrictions(restricted_list)
        self.set_asset_restrictions(restrictions, on_error)

    @api_method
    def set_asset_restrictions(self, restrictions, on_error="fail"):
        control = RestrictedListOrder(on_error, restrictions)
        self.register_trading_control(control)
        self.restrictions |= restrictions

    @api_method
    def set_long_only(self, on_error="fail"):
        self.register_trading_control(LongOnly(on_error))

    # ------------------------------------------------------------------ pipelines
    @api_method
    @require_not_initialized(AttachPipelineAfterInitialize())
    def attach_pipeline(self, pipeline, name, chunks=None, eager=True):
        if chunks is None:
            chunks = chain([5], repeat(126))
        elif isinstance(chunks, int):
            chunks = repeat(chunks)
        if name in self._pipelines:
            raise DuplicatePipelineName(name=name)
        self._pipelines[name] = AttachedPipeline(pipeline, iter(chunks), eager)
        return pipeline

    @api_method
    @require_initialized(PipelineOutputDuringInitialize())
    def pipeline_output(self, name):
        try:
            pipe, chunks, _ = self._pipelines[name]
        except KeyError as exc:
            raise NoSuchPipeline(name=name, valid=list(self._pipelines.keys())) from exc
        return self._pipeline_output(pipe, chunks, name)

    def _pipeline_output(self, pipeline, chunks, name):
        from .pipeline.engine import check_chunk, run_pipeline_for_day
        today = pd.Timestamp(self.get_datetime()).tz_convert(None).normalize()
        ends = self.__dict__.setdefault("_pipeline_chunk_end", {})
        if ends.get(name) is None or today > ends[name]:
            # [ZIP-CHUNK-CHECK] a new chunk of sessions starts today
            sessions = pd.DatetimeIndex(self.sim_params.sessions)
            if sessions.tz is not None:
                sessions = sessions.tz_convert(None)
            i = int(sessions.searchsorted(today))
            end = sessions[min(i + int(next(chunks)), len(sessions) - 1)]
            check_chunk(self, pipeline, today, end)
            ends[name] = end
        key = (name, today)
        data = self._pipeline_cache.get(key)
        if data is None:
            self._pipeline_cache.clear()
            data = run_pipeline_for_day(self, pipeline, today)
            self._pipeline_cache[key] = data
        return data

    def compute_eager_pipelines(self):
        for name, pipe in self._pipelines.items():
            if pipe.eager:
                self.pipeline_output(name)

    @classmethod
    def all_api_methods(cls):
        return [fn for fn in vars(cls).values() if getattr(fn, "is_api_method", False)]


__all__ = ["TradingAlgorithm", "NoBenchmark", "AttachedPipeline", "MinuteSimulationClock",
           "require_initialized", "require_not_initialized", "Restrictions"]

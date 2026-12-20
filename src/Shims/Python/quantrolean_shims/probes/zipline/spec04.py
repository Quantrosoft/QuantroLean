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
"""zipline probe 04: every zipline import the corpus writes - does it import, and what is it (class, function,
module, other)."""
import importlib
import inspect
import os
import sys

sys.path.insert(0, sys.argv[1])
if os.environ.get("QL_ZIP_SITE"):
    sys.path.insert(1, os.environ["QL_ZIP_SITE"])   # [ZIP-SITE]

IMPORTS = """
zipline.__main__:run
zipline.algorithm:*
zipline.algorithm:TradingAlgorithm
zipline.api:
zipline.api:*
zipline.api:Context
zipline.api:FixedSlippage
zipline.api:add_history
zipline.api:attach_pipeline
zipline.api:cancel_order
zipline.api:commission
zipline.api:continuous_future
zipline.api:date_rules
zipline.api:future_symbol
zipline.api:get_datetime
zipline.api:get_environment
zipline.api:get_open_orders
zipline.api:history
zipline.api:log
zipline.api:order
zipline.api:order_optimal_portfolio
zipline.api:order_percent
zipline.api:order_target
zipline.api:order_target_percent
zipline.api:order_target_value
zipline.api:order_value
zipline.api:pipeline_output
zipline.api:record
zipline.api:schedule_function
zipline.api:set_benchmark
zipline.api:set_commission
zipline.api:set_long_only
zipline.api:set_max_leverage
zipline.api:set_slippage
zipline.api:set_symbol_lookup_date
zipline.api:sid
zipline.api:symbol
zipline.api:symbols
zipline.api:time_rules
zipline.assets.continuous_futures:ContinuousFuture
zipline.assets.futures:FutureChain
zipline.assets.synthetic:make_jagged_equity_info
zipline.assets.synthetic:make_simple_equity_info
zipline.assets:Asset
zipline.assets:AssetConvertible
zipline.assets:AssetFinder
zipline.assets:Equity
zipline.assets:Future
zipline.assets:PricingDataAssociable
zipline.data.bar_reader:NoDataForSid
zipline.data.bcolz_minute_bars:BcolzMinuteBarWriter
zipline.data.bundles.csvdir:csvdir_bundle
zipline.data.bundles.csvdir:csvdir_equities
zipline.data.bundles.yahoo:yahoo_stock_data
zipline.data.bundles:bundles
zipline.data.bundles:ingest
zipline.data.bundles:load
zipline.data.bundles:register
zipline.data.bundles:unregister
zipline.data.data_portal:DataPortal
zipline.data.loader:load_bars_from_yahoo
zipline.data.loader:load_data
zipline.data.loader:load_from_yahoo
zipline.data.minute_bars:BcolzMinuteBarReader
zipline.data.minute_bars:BcolzMinuteBarWriter
zipline.data.minute_bars:US_EQUITIES_MINUTES_PER_DAY
zipline.data.us_equity_pricing:BcolzDailyBarReader
zipline.data.us_equity_pricing:BcolzDailyBarWriter
zipline.data:*
zipline.data:DataPortal
zipline.data:bundles
zipline.data:data_portal
zipline.errors:*
zipline.errors:AccountControlViolation
zipline.errors:AttachPipelineAfterInitialize
zipline.errors:CannotOrderDelistedAsset
zipline.errors:HistoryInInitialize
zipline.errors:IncompatibleSlippageModel
zipline.errors:NoSourceError
zipline.errors:NoSuchPipeline
zipline.errors:OrderDuringInitialize
zipline.errors:OrderInBeforeTradingStart
zipline.errors:OverrideCommissionPostInit
zipline.errors:OverrideSlippagePostInit
zipline.errors:PipelineDateError
zipline.errors:PipelineOutputDuringInitialize
zipline.errors:RegisterAccountControlPostInit
zipline.errors:RegisterTradingControlPostInit
zipline.errors:ScheduleFunctionInvalidCalendar
zipline.errors:SetCancelPolicyPostInit
zipline.errors:SidNotFound
zipline.errors:SymbolNotFound
zipline.errors:TradingControlViolation
zipline.errors:UnsupportedCancelPolicy
zipline.errors:UnsupportedCommissionModel
zipline.errors:UnsupportedDatetimeFormat
zipline.errors:UnsupportedOrderParameters
zipline.errors:UnsupportedSlippageModel
zipline.errors:ZeroCapitalError
zipline.examples:buyapple
zipline.extensions:load
zipline.finance.asset_restrictions:HistoricalRestrictions
zipline.finance.asset_restrictions:RESTRICTION_STATES
zipline.finance.asset_restrictions:Restriction
zipline.finance.asset_restrictions:StaticRestrictions
zipline.finance.blotter:Blotter
zipline.finance.commission:CommissionModel
zipline.finance.commission:NoCommission
zipline.finance.commission:OrderCost
zipline.finance.commission:PerDollar
zipline.finance.commission:PerShare
zipline.finance.commission:PerTrade
zipline.finance.constants:ANNUALIZER
zipline.finance.controls:AssetDateBounds
zipline.finance.controls:LongOnly
zipline.finance.controls:MaxLeverage
zipline.finance.controls:MaxOrderCount
zipline.finance.controls:MaxOrderSize
zipline.finance.controls:MaxPositionSize
zipline.finance.controls:RestrictedListOrder
zipline.finance.execution:LimitOrder
zipline.finance.execution:MarketOrder
zipline.finance.execution:StopLimitOrder
zipline.finance.execution:StopOrder
zipline.finance.order:ORDER_STATUS
zipline.finance.performance:PerformanceTracker
zipline.finance.slippage:FixedBasisPointsSlippage
zipline.finance.slippage:FixedSlippage
zipline.finance.slippage:NoSlippage
zipline.finance.slippage:SlippageModel
zipline.finance.slippage:VolumeShareSlippage
zipline.finance.slippage:transact_partial
zipline.finance.trading:SimulationParameters
zipline.finance.trading:TradingEnvironment
zipline.finance:*
zipline.finance:commission
zipline.finance:slippage
zipline.finance:trading
zipline.gens.brokers.alpaca_broker:ALPACABroker
zipline.gens.composites:date_sorted_sources
zipline.gens.composites:sequential_transforms
zipline.gens.tradesimulation:AlgorithmSimulator
zipline.gens:*
zipline.history.history_container:HistoryContainer
zipline.history:HistorySpec
zipline.pipeline.data:Column
zipline.pipeline.data:USEquityPricing
zipline.pipeline.engine:NoOpPipelineEngine
zipline.pipeline.engine:SimplePipelineEngine
zipline.pipeline.factors.basic:DailyReturns
zipline.pipeline.factors.basic:SimpleMovingAverage
zipline.pipeline.factors:AverageDollarVolume
zipline.pipeline.factors:BollingerBands
zipline.pipeline.factors:CustomFactor
zipline.pipeline.factors:DailyReturns
zipline.pipeline.factors:ExponentialWeightedMovingAverage
zipline.pipeline.factors:MACDSignal
zipline.pipeline.factors:MaxDrawdown
zipline.pipeline.factors:RSI
zipline.pipeline.factors:Returns
zipline.pipeline.factors:RollingPearson
zipline.pipeline.factors:RollingSpearman
zipline.pipeline.factors:SimpleBeta
zipline.pipeline.factors:SimpleMovingAverage
zipline.pipeline.factors:VWAP
zipline.pipeline.filters:AtLeastN
zipline.pipeline.filters:StaticAssets
zipline.pipeline.loaders:USEquityPricingLoader
zipline.pipeline.pipeline:Pipeline
zipline.pipeline:CustomFactor
zipline.pipeline:CustomFilter
zipline.pipeline:Pipeline
zipline.pipeline:SimpleMovingAverage
zipline.pipeline:factors
zipline.protocol:
zipline.protocol:*
zipline.protocol:BarData
zipline.protocol:Event
zipline.protocol:Portfolio
zipline.reloaded.data.bundles:register
zipline.reloaded.data:bundles
zipline.reloaded:TradingAlgorithm
zipline.sources:*
zipline.sources:DataFrameSource
zipline.sources:DataPanelSource
zipline.test_algorithms:
zipline.test_algorithms:AmbitiousStopLimitAlgorithm
zipline.test_algorithms:EmptyPositionsAlgorithm
zipline.test_algorithms:FutureFlipAlgo
zipline.test_algorithms:InvalidOrderAlgorithm
zipline.test_algorithms:RecordAlgorithm
zipline.test_algorithms:SetAssetDateBoundsAlgorithm
zipline.test_algorithms:SetAssetRestrictionsAlgorithm
zipline.test_algorithms:SetDoNotOrderListAlgorithm
zipline.test_algorithms:SetLongOnlyAlgorithm
zipline.test_algorithms:SetMaxLeverageAlgorithm
zipline.test_algorithms:SetMaxOrderCountAlgorithm
zipline.test_algorithms:SetMaxOrderSizeAlgorithm
zipline.test_algorithms:SetMaxPositionSizeAlgorithm
zipline.test_algorithms:SetMinLeverageAlgorithm
zipline.test_algorithms:SetMultipleAssetRestrictionsAlgorithm
zipline.test_algorithms:TestBatchTargetPercentAlgorithm
zipline.test_algorithms:TestOrderAlgorithm
zipline.test_algorithms:TestOrderPercentAlgorithm
zipline.test_algorithms:TestOrderStyleForwardingAlgorithm
zipline.test_algorithms:TestOrderValueAlgorithm
zipline.test_algorithms:TestPositionWeightsAlgorithm
zipline.test_algorithms:TestRegisterTransformAlgorithm
zipline.test_algorithms:TestTargetAlgorithm
zipline.test_algorithms:TestTargetPercentAlgorithm
zipline.test_algorithms:TestTargetValueAlgorithm
zipline.test_algorithms:access_account_in_init
zipline.test_algorithms:access_portfolio_in_init
zipline.test_algorithms:api_algo
zipline.test_algorithms:api_get_environment_algo
zipline.test_algorithms:api_symbol_algo
zipline.test_algorithms:bad_type_can_trade_assets
zipline.test_algorithms:bad_type_current_assets
zipline.test_algorithms:bad_type_current_assets_kwarg
zipline.test_algorithms:bad_type_current_fields
zipline.test_algorithms:bad_type_current_fields_kwarg
zipline.test_algorithms:bad_type_history_assets
zipline.test_algorithms:bad_type_history_assets_kwarg
zipline.test_algorithms:bad_type_history_assets_kwarg_list
zipline.test_algorithms:bad_type_history_bar_count
zipline.test_algorithms:bad_type_history_bar_count_kwarg
zipline.test_algorithms:bad_type_history_fields
zipline.test_algorithms:bad_type_history_fields_kwarg
zipline.test_algorithms:bad_type_history_frequency
zipline.test_algorithms:bad_type_history_frequency_kwarg
zipline.test_algorithms:bad_type_is_stale_assets
zipline.test_algorithms:call_all_order_methods
zipline.test_algorithms:call_order_in_init
zipline.test_algorithms:call_with_bad_kwargs_current
zipline.test_algorithms:call_with_bad_kwargs_get_open_orders
zipline.test_algorithms:call_with_bad_kwargs_history
zipline.test_algorithms:call_with_good_kwargs_get_open_orders
zipline.test_algorithms:call_with_kwargs
zipline.test_algorithms:call_with_no_kwargs_get_open_orders
zipline.test_algorithms:call_without_kwargs
zipline.test_algorithms:empty_positions
zipline.test_algorithms:handle_data_api
zipline.test_algorithms:handle_data_noop
zipline.test_algorithms:initialize_api
zipline.test_algorithms:initialize_noop
zipline.test_algorithms:no_handle_data
zipline.test_algorithms:noop_algo
zipline.test_algorithms:record_float_magic
zipline.test_algorithms:record_variables
zipline.test_algorithms:set_benchmark_algo
zipline.testing.fixtures:
zipline.testing.fixtures:WithDataPortal
zipline.testing.fixtures:WithLogger
zipline.testing.fixtures:WithSimParams
zipline.testing.fixtures:WithTmpDir
zipline.testing.fixtures:WithTradingCalendars
zipline.testing.fixtures:WithTradingEnvironment
zipline.testing.fixtures:ZiplineTestCase
zipline.testing.predicates:assert_equal
zipline.testing:FakeDataPortal
zipline.testing:RecordBatchBlotter
zipline.testing:copy_market_data
zipline.testing:create_daily_df_for_asset
zipline.testing:create_data_portal
zipline.testing:create_data_portal_from_trade_history
zipline.testing:create_minute_df_for_asset
zipline.testing:empty_trading_env
zipline.testing:make_test_handler
zipline.testing:make_trade_data_for_asset_info
zipline.testing:parameter_space
zipline.testing:str_to_seconds
zipline.testing:tmp_dir
zipline.testing:tmp_trading_env
zipline.testing:to_utc
zipline.testing:trades_by_sid_to_dfs
zipline.transforms.ta:EMA
zipline.transforms.utils:StatefulTransform
zipline.utils.api_support:ZiplineAPI
zipline.utils.api_support:api_method
zipline.utils.api_support:require_initialized
zipline.utils.api_support:require_not_initialized
zipline.utils.api_support:set_algo_instance
zipline.utils.cache:CachedObject
zipline.utils.cache:Expired
zipline.utils.calendar_utils:get_calendar
zipline.utils.calendar_utils:get_calendar_names
zipline.utils.calendar_utils:register_calendar
zipline.utils.calendars.exchange_calendar_twentyfourhr:TwentyFourHR
zipline.utils.calendars:exchange_calendar_lse
zipline.utils.calendars:exchange_calendar_nyse
zipline.utils.calendars:exchange_calendar_sh
zipline.utils.calendars:get_calendar
zipline.utils.calendars:register_calendar
zipline.utils.cli:maybe_show_progress
zipline.utils.context_tricks:CallbackManager
zipline.utils.context_tricks:nop_context
zipline.utils.control_flow:nullctx
zipline.utils.events:
zipline.utils.events:Always
zipline.utils.events:BeforeClose
zipline.utils.events:ComposedRule
zipline.utils.events:DateRuleFactory
zipline.utils.events:EventManager
zipline.utils.events:Never
zipline.utils.events:OncePerDay
zipline.utils.events:TimeRuleFactory
zipline.utils.events:date_rules
zipline.utils.events:make_eventrule
zipline.utils.events:time_rules
zipline.utils.factory:
zipline.utils.factory:create_simulation_parameters
zipline.utils.factory:load_bars_from_yahoo
zipline.utils.factory:load_from_yahoo
zipline.utils.input_validation:ensure_upper_case
zipline.utils.math_utils:tolerant_equals
zipline.utils.pandas_utils:PerformanceWarning
zipline.utils.preprocess:preprocess
zipline.utils.run_algo:BenchmarkSpec
zipline.utils.run_algo:_run
zipline.utils.run_algo:load_extensions
zipline.utils.run_algo:run_algorithm
zipline.utils:*
zipline.utils:factory
zipline:
zipline:*
zipline:TradingAlgorithm
zipline:run_algorithm
""".split()


def kind(v):
    if inspect.ismodule(v):
        return "module"
    if inspect.isclass(v):
        return "class"
    if callable(v):
        return "callable"
    return "value " + type(v).__name__


for entry in IMPORTS:
    mod, _, name = entry.partition(":")
    try:
        m = importlib.import_module(mod)
        if not name:
            print(entry, "-> module")
        elif name == "*":
            print(entry, "-> star")   # the names it binds depend on what was imported before; not compared
        else:
            try:
                v = getattr(m, name)
            except AttributeError:
                importlib.import_module(f"{mod}.{name}")   # 'from package import submodule'
                v = getattr(m, name)
            print(entry, "->", kind(v))
    except BaseException as e:  # noqa: BLE001 - the outcome is the probe's subject
        print(entry, "-> !", type(e).__name__)

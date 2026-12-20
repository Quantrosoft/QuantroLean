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
"""zipline.errors of the QuantroLean shim: the exception classes, each with its message template."""
from textwrap import dedent  # noqa: F401 - part of the module's namespace

from .utils.memoize import lazyval  # noqa: F401 - part of the module's namespace


class ZiplineError(Exception):
    msg = None

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    @lazyval
    def message(self):
        return str(self)

    def __str__(self):
        msg = self.msg.format(**self.kwargs)
        return msg

    __unicode__ = __str__
    __repr__ = __str__


def _cls(name, msg, base=ZiplineError):
    return type(name, (base,), {"msg": msg})


class NoTradeDataAvailable(ZiplineError):
    pass


class NoTradeDataAvailableTooEarly(NoTradeDataAvailable):
    msg = "{sid} does not exist on {dt}. It started trading on {start_dt}."


class NoTradeDataAvailableTooLate(NoTradeDataAvailable):
    msg = "{sid} does not exist on {dt}. It stopped trading on {end_dt}."


class BenchmarkAssetNotAvailableTooEarly(NoTradeDataAvailableTooEarly):
    pass


class BenchmarkAssetNotAvailableTooLate(NoTradeDataAvailableTooLate):
    pass


class InvalidBenchmarkAsset(ZiplineError):
    msg = "\n{sid} cannot be used as the benchmark because it has a stock dividend on {dt}.  Choose another asset to " \
          "use as the benchmark.\n".strip()


class WrongDataForTransform(ZiplineError):
    msg = "{transform} requires {fields}. Event cannot be processed."


class UnsupportedSlippageModel(ZiplineError):
    msg = "\nYou attempted to set slippage with an unsupported class. Please use VolumeShareSlippage or " \
          "FixedSlippage.\n".strip()


class IncompatibleSlippageModel(ZiplineError):
    msg = "\nYou attempted to set an incompatible slippage model for {asset_type}. The slippage model '{given_model}' " \
          "only supports {supported_asset_types}.\n".strip()


class SetSlippagePostInit(ZiplineError):
    msg = "\nYou attempted to set slippage outside of `initialize`. You may only call 'set_slippage' in your " \
          "initialize method.\n".strip()


class SetCancelPolicyPostInit(ZiplineError):
    msg = "\nYou attempted to set the cancel policy outside of `initialize`. You may only call 'set_cancel_policy' " \
          "in your initialize method.\n".strip()


class RegisterTradingControlPostInit(ZiplineError):
    msg = "\nYou attempted to set a trading control outside of `initialize`. Trading controls may only be set in " \
          "your initialize method.\n".strip()


class RegisterAccountControlPostInit(ZiplineError):
    msg = "\nYou attempted to register an account control outside of `initialize`. Account controls may only be " \
          "set in your initialize method.\n".strip()


class UnsupportedCommissionModel(ZiplineError):
    msg = "\nYou attempted to set commission with an unsupported class. Please use PerShare or PerTrade.\n".strip()


class IncompatibleCommissionModel(ZiplineError):
    msg = "\nYou attempted to set an incompatible commission model for {asset_type}. The commission model " \
          "'{given_model}' only supports {supported_asset_types}.\n".strip()


class UnsupportedCancelPolicy(ZiplineError):
    msg = "\nYou attempted to set the cancel policy with an unsupported class.  Please use an instance of " \
          "CancelPolicy.\n".strip()


class SetCommissionPostInit(ZiplineError):
    msg = "\nYou attempted to override commission outside of `initialize`. You may only call 'set_commission' in " \
          "your initialize method.\n".strip()


class TransactionWithNoVolume(ZiplineError):
    msg = "\nTransaction {txn} has a volume of zero.\n".strip()


class TransactionWithWrongDirection(ZiplineError):
    msg = "\nTransaction {txn} not in same direction as corresponding order {order}.\n".strip()


class TransactionWithNoAmount(ZiplineError):
    msg = "\nTransaction {txn} has an amount of zero.\n".strip()


class TransactionVolumeExceedsOrder(ZiplineError):
    msg = "\nTransaction volume of {txn} exceeds the order volume of {order}.\n".strip()


class UnsupportedOrderParameters(ZiplineError):
    msg = "{msg}"


class CannotOrderDelistedAsset(ZiplineError):
    msg = "{msg}"


class BadOrderParameters(ZiplineError):
    msg = "{msg}"


class OrderDuringInitialize(ZiplineError):
    msg = "{msg}"


class SetBenchmarkOutsideInitialize(ZiplineError):
    msg = "'set_benchmark' can only be called within initialize function."


class ZeroCapitalError(ZiplineError):
    msg = "initial capital base must be greater than zero"


class AccountControlViolation(ZiplineError):
    msg = "\nAccount violates account constraint {constraint}.\n".strip()


class TradingControlViolation(ZiplineError):
    msg = "\nOrder for {amount} shares of {asset} at {datetime} violates trading constraint\n{constraint}.\n".strip()


class IncompatibleHistoryFrequency(ZiplineError):
    msg = "\nRequested history at frequency '{frequency}' cannot be created with data at frequency " \
          "'{data_frequency}'.\n".strip()


class OrderInBeforeTradingStart(ZiplineError):
    msg = "Cannot place orders inside before_trading_start."


class MultipleSymbolsFound(ZiplineError):
    msg = "\nMultiple symbols with the name '{symbol}' found. Use the as_of_date' argument to specify when the " \
          "date symbol-lookup should be valid.\n\nPossible options: {options}\n".strip()


class MultipleSymbolsFoundForFuzzySymbol(MultipleSymbolsFound):
    msg = "\nMultiple symbols were found fuzzy matching the name '{symbol}'. Use the as_of_date and/or " \
          "share_class_symbol arguments to specify the correct match.\n\nPossible options: {options}\n".strip()


class SameSymbolUsedAcrossCountries(MultipleSymbolsFound):
    msg = "\nThe symbol '{symbol}' is used in more than one country. Use the country_code argument to specify the " \
          "country.\n\nPossible options by country: {options}\n".strip()


class SymbolNotFound(ZiplineError):
    msg = "\nSymbol '{symbol}' was not found.\n".strip()


class RootSymbolNotFound(ZiplineError):
    msg = "\nRoot symbol '{root_symbol}' was not found.\n".strip()


class ValueNotFoundForField(ZiplineError):
    msg = "Value '{value}' was not found for field '{field}'."


class MultipleValuesFoundForField(ZiplineError):
    msg = "\nMultiple occurrences of the value '{value}' found for field '{field}'. Use the 'as_of_date' or " \
          "'country_code' argument to specify when or where the lookup should be valid.\n\n" \
          "Possible options: {options}\n".strip()


class NoValueForSid(ZiplineError):
    msg = "No '{field}' value found for sid '{sid}'."


class MultipleValuesFoundForSid(ZiplineError):
    msg = "\nMultiple '{field}' values found for sid '{sid}'. Use the as_of_date' argument to specify when the " \
          "lookup should be valid.\n\nPossible options: {options}\n".strip()


class SidsNotFound(ZiplineError):
    @lazyval
    def plural(self):
        return len(self.sids) > 1

    @lazyval
    def sids(self):
        return self.kwargs["sids"]

    @lazyval
    def msg(self):
        if self.plural:
            return "No assets found for sids: {sids}."
        return "No asset found for sid: {sids[0]}."


class EquitiesNotFound(SidsNotFound):
    @lazyval
    def msg(self):
        if self.plural:
            return "No equities found for sids: {sids}."
        return "No equity found for sid: {sids[0]}."


class FutureContractsNotFound(SidsNotFound):
    @lazyval
    def msg(self):
        if self.plural:
            return "No future contracts found for sids: {sids}."
        return "No future contract found for sid: {sids[0]}."


class ConsumeAssetMetaDataError(ZiplineError):
    msg = "\nAssetFinder can not consume metadata of type {obj}. Metadata must be a dict, a DataFrame, or a tables." \
          "Table. If the provided metadata is a Table, the rows must contain both or one of 'sid' or 'symbol'.\n"\
        .strip()


class SidAssignmentError(ZiplineError):
    msg = "\nAssetFinder metadata is missing a SID for identifier '{identifier}'.\n".strip()


class NoSourceError(ZiplineError):
    msg = "\nNo data source given.\n".strip()


class PipelineDateError(ZiplineError):
    msg = "\nOnly one simulation date given. Please specify both the 'start' and 'end' for the simulation, or " \
          "neither. If neither is given, the start and end of the DataSource will be used. Given start = " \
          "'{start}', end = '{end}'\n".strip()


class WindowLengthTooLong(ZiplineError):
    msg = "\nCan't construct a rolling window of length {window_length} on an array of length {nrows}.\n".strip()


class WindowLengthNotPositive(ZiplineError):
    msg = "\nExpected a window_length greater than 0, got {window_length}.\n".strip()


class NonWindowSafeInput(ZiplineError):
    msg = "\nCan't compute windowed expression {parent} with windowed input {child}.\n".strip()


class TermInputsNotSpecified(ZiplineError):
    msg = "{termname} requires inputs, but no inputs list was passed."


class NonPipelineInputs(ZiplineError):
    msg = "Unexpected input types in {}. Inputs to Pipeline expressions must be Filters, Factors, Classifiers, or " \
          "BoundColumns.\nGot the following type(s) instead: {}"

    def __init__(self, term, inputs):
        self.term = term
        self.inputs = inputs

    def __str__(self):
        return self.msg.format(type(self.term).__name__, sorted(set(map(type, self.inputs)), key=lambda t: t.__name__))


class TermOutputsEmpty(ZiplineError):
    msg = "{termname} requires at least one output when passed an outputs argument."


class InvalidOutputName(ZiplineError):
    msg = "{output_name!r} cannot be used as an output name for {termname}. Output names cannot start with an " \
          "underscore or be contained in the following list: {disallowed_names}."


class WindowLengthNotSpecified(ZiplineError):
    msg = "{termname} requires a window_length, but no window_length was passed."


class InvalidTermParams(ZiplineError):
    msg = "Expected a list of strings as a class-level attribute for {termname}.params, but got {value} instead."


class DTypeNotSpecified(ZiplineError):
    msg = "{termname} requires a dtype, but no dtype was passed."


class NotDType(ZiplineError):
    msg = "{termname} expected a numpy dtype object for a dtype, but got {dtype} instead."


class UnsupportedDType(ZiplineError):
    msg = "Failed to construct {termname}.\n{termname} does not support dtype {dtype}."


class BadPercentileBounds(ZiplineError):
    msg = "Percentile bounds must fall between 0.0 and {upper_bound}, and min must be less than max.\n" \
          "Inputs were min={min_percentile}, max={max_percentile}."


class UnknownRankMethod(ZiplineError):
    msg = "Unknown ranking method: '{method}'. `method` must be one of {choices}"


class AttachPipelineAfterInitialize(ZiplineError):
    msg = "Attempted to attach a pipeline after initialize(). attach_pipeline() can only be called during " \
          "initialize."


class PipelineOutputDuringInitialize(ZiplineError):
    msg = "Attempted to call pipeline_output() during initialize. pipeline_output() can only be called once " \
          "initialize has completed."


class NoSuchPipeline(ZiplineError, KeyError):
    msg = "No pipeline named '{name}' exists. Valid pipeline names are {valid}. Did you forget to call " \
          "attach_pipeline()?"


class DuplicatePipelineName(ZiplineError):
    msg = "Attempted to attach pipeline named {name!r}, but the name already exists for another pipeline. Please " \
          "use a different name for this pipeline."


class UnsupportedDataType(ZiplineError):
    msg = "{typename} instances with dtype {dtype} are not supported.{hint}"


class NoFurtherDataError(ZiplineError):
    msg = "{msg}"

    @classmethod
    def from_lookback_window(cls, initial_message, first_date, lookback_start, lookback_length):
        return cls(msg="{}\n\nYour data starts on {}, but this lookback window would begin on {}. Choose a later "
                       "start_date, or set the lookback window to {} or fewer bars.".format(
                           initial_message, first_date, lookback_start, lookback_length))


class UnsupportedDatetimeFormat(ZiplineError):
    msg = "The input '{input}' passed to '{method}' is not coercible to a pandas.Timestamp object."


class AssetDBVersionError(ZiplineError):
    msg = "The existing Asset database has an incorrect version: {db_version}. Expected version: {expected_version}. " \
          "Try rebuilding your asset database or updating your version of Zipline."


class AssetDBImpossibleDowngrade(ZiplineError):
    msg = "The existing Asset database is version: {db_version} which is lower than the desired downgrade version: " \
          "{desired_version}."


class HistoryWindowStartsBeforeData(ZiplineError):
    msg = "History window extends before {first_trading_day}. To use this history window, start the backtest on " \
          "or after {suggested_start_day}. "


class NonExistentAssetInTimeFrame(ZiplineError):
    msg = "The target asset '{asset}' does not exist for the entire timeframe between {start_date} and {end_date}."


class InvalidCalendarName(ZiplineError):
    msg = "The requested TradingCalendar, {calendar_name}, does not exist."


class CalendarNameCollision(ZiplineError):
    msg = "A calendar with the name {calendar_name} is already registered."


class CyclicCalendarAlias(ZiplineError):
    msg = "Cycle in calendar aliases: [{cycle}]"


class ScheduleFunctionWithoutCalendar(ZiplineError):
    msg = "To use schedule_function, the TradingAlgorithm must be running on an ExchangeTradingSchedule, rather " \
          "than {schedule}."


class ScheduleFunctionInvalidCalendar(ZiplineError):
    msg = "Invalid calendar '{given_calendar}' passed to schedule_function. Allowed options are {allowed_calendars}."


class UnsupportedPipelineOutput(ZiplineError):
    msg = "Cannot add column {column_name!r} with term {term}. Adding slices or single-column-output terms as " \
          "pipeline columns is not currently supported."


class NonSliceableTerm(ZiplineError):
    msg = "Taking slices of {term} is not currently supported."


class IncompatibleTerms(ZiplineError):
    msg = "{term_1} and {term_2} must have the same mask in order to compute correlations and regressions " \
          "asset-wise."

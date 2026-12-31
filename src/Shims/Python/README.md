# Python shims

Python trading strategies written for other platforms run on QuantroLean unchanged: the packages here stand in for
the libraries such a strategy imports, with the same import paths, names, parameters, defaults and results. All code
is QuantroLean's own (MIT), written from the libraries' documented behaviour and published algorithms, and from
measuring the originals as black boxes (run them, compare the results); no code of the originals is copied. Lean's
indicators are used wherever Lean computes the same thing the same way.

| Package | Stands in for | Notes |
|---|---|---|
| `backtrader` | backtrader 1.9.78.123: Cerebro, Strategy / SignalStrategy, data feeds (pandas, CSV, Yahoo / VisualChart CSV), resample / replay, indicators incl. `bt.talib`, OLS / cointegration and `studies.Fractal`, analyzers, observers, sizers, fillers, commission schemes, the back broker (market, close, limit, stop, stop-limit, trailing, OCO, brackets, margin, futures, cheat-on-open / -close), timers, trading calendars, writers; every submodule path of the original imports | own engine in backtrader's default mode (all data preloaded, indicators computed over the whole series before the strategy runs); `plot` is a no-op |
| `backtesting` | backtesting.py 0.6: `Backtest` (run, optimize), `Strategy` (I, buy / sell with limit, stop, sl, tp, tag), `Order`, `Trade`, `Position`, the statistics Series with `_equity_curve` / `_trades`, `backtesting.lib` (crossover, cross, barssince, quantile, resample_apply, SignalStrategy, TrailingStrategy, FractionalBacktest, MultiBacktest, compute_stats), `backtesting.test` (SMA and stand-in sample frames) | own broker and run loop; `plot` / `plot_heatmaps` draw nothing; `optimize(method="sambo")` is a randomised grid search; the original's sample data is not shipped (`backtesting.test` docstring) |
| `vectorbt` | vectorbt 1.x as scripts use it: `Portfolio.from_signals` / `from_orders` / `from_holding` / `from_random_signals` (sizes, size types, fees, fixed fees, slippage, directions, stops incl. trailing and the stop exit price (`stop_exit_price`), conflict modes, accumulation, groups with cash sharing and `call_seq` default / reversed / auto, size type and direction per element, every order executed as vectorbt's `execute_order_nb`: a buy limited by the cash, with `lock_cash` by the free cash, a short sale of a given size not limited, "everything short" by the free cash plus the long part), its records (orders, trades, positions, drawdowns with `records_readable`) and ratios (`stats`, total return, Sharpe, Sortino, Calmar, Omega, max drawdown ...), the indicators MA, MSTD, BBANDS, RSI, STOCH, MACD, ATR, OBV and `IndicatorFactory` (apply / custom functions, `from_talib`, `run_combs`, the `*_crossed_above` methods, `[]` / `loc` / `iloc` / `xs` on the results as vectorbt indexes them), the `.vbt` accessor (crossings, shifts, windows, `signals`, `returns`, the rolling / range / expanding splitters with vectorbt's range choice, sets and column levels), `vbt.settings`, `vbt.utils` (`config` with `merge_dicts` / `atomic_dict`, `params` grids, `random_.set_seed` = `vbt.set_seed`, `save_animation`, which calls the plot function per window and writes no file), the random signal generators (`vbt.RAND` ... `RPROBNX`, `generate_random*`; a `seed` given to `from_signals` / `from_orders` seeds them as in the original), the `Data` classes | plain numpy event loop, no numba; plots are not drawn; `Data.download` fetches nothing (the corpus worker answers it with local bars); `from_order_func`, the per-bar callbacks of `from_signals` (`signal_func_nb`, `adjust_*_func_nb`), `call_seq='random'` or as an array and a random `reject_prob` between 0 and 1 are not supported (they raise) |
| `vectorbtpro` | scripts written for vectorbt PRO, on the simulation of `vectorbt` above [PRO-WORDS]: `Portfolio` / `PF` (`long_entries` ..., a Data object as prices, `tsl_stop` with `tsl_th`, `td_stop`, `dt_stop` beside `sl_stop` and `tp_stop` [MORE-STOPS], `delta_format`, `size_type` ...100, `price="nextopen"`, `from_ago`, `vbt.Param` as columns [PARAM-COLUMNS], `init_cash="auto"` [AUTO-CASH], weights of an optimizer [ALLOCATIONS]; figures are attributes), `Data` (`from_data`, `pull`, saved data by the symbol and time frame in its name, several coins where the script compares columns [SEVERAL-COINS], `resample`, `run`), `talib(...).run(timeframe=...)` [SEVERAL-FRAMES], `Resampler` with `realign_closing` / `realign_opening`, `parameterized`, `Splitter` and `SKLSplitter` [WINDOWS], RSI, ATR, BBANDS, MACD, STOCH, SUPERTREND, ADX, VWAP, PIVOTINFO with `wtype`, a part of `vbt.nb`, `vbt.dt_nb`, `vbt.ret_nb` [NB-WORDS] | written after the way public scripts call the package, whose own code is not public and was not read: no comparison with the original exists; `leverage` is not simulated [NO-LEVERAGE]; a signal or order function per bar, `column_stack` and expressions raise |
| `nautilus_trader` | nautilus_trader 1.231.0 as backtests use it: `BacktestEngine` with venues, test instruments, quote / trade ticks and bars, Strategy / Actor with subscriptions and timers, the order factory, cache, portfolio and accounts, `nautilus_trader.indicators`; the names, open configs and short handler names of the platform's second edition beside them (`_second.py`) | the probes that measured it are in `quantrolean_shims/probes/nautilus`; `tests/PythonShims/test_nautilus_editions.py` |
| `zipline` | zipline-reloaded 3.2.1 as scripts use it: `run_algorithm` and `TradingAlgorithm`, `zipline.api` (orders of every kind incl. target / percent / value, limit / stop styles, `schedule_function` with date and time rules, `record`, `symbol(s)` / `sid`, commission and slippage models, trading controls, `set_benchmark`), `BarData` (current, history, can_trade, is_stale), the performance frame with its ratios, data bundles (register / ingest / load, csvdir), the calendars XNYS, us_futures, CMES, 24/7 and 24/5, pipelines (`Pipeline`, `CustomFactor` / `CustomFilter`, the built-in factors and filters, `attach_pipeline` / `pipeline_output`) | own daily and minute simulation; bundles are kept in memory, not as bcolz / SQLite files; the probes that measured it are in `quantrolean_shims/probes/zipline` |
| `jesse` | jesse 3.7.7 as research scripts and strategies use it: `jesse.research.backtest` (routes, data routes, warm-up candles, gaps in the 1-minute candles), `Strategy` with every property and hook (entries as market / limit / stop orders, stop-loss and take-profit in parts, `update_position`, `liquidate`, filters, `@cached`, `trading_hours` / `is_trading_hours`), `jesse.utils`, `jesse.helpers`, the 35 indicators the collected strategies call (`ema`, `sma`, `rsi`, `atr`, `adx`, `bollinger_bands`, `donchian`, `ichimoku_cloud`, `macd`, `kdj`, `keltner`, `supertrend`, ...), `jesse.factories`, `jesse.services.trading_hours` | own timestamp simulator for dense and gapped data alike; not offered: `fast_mode`, live / paper trading, `research.get_candles` (it raises jesse's missing-.env error, as jesse does outside a project), `ma` types other than 0, 1, 2 and 11, Bollinger `devtype` 1 and 2, the other indicators (AttributeError); the probes are in `quantrolean_shims/probes/jesse` |
| `hummingbot` | hummingbot dev-2.12.0 as script strategies use it: `ScriptStrategyBase`, `DirectionalStrategyBase` and `StrategyV2Base` (markets, buy / sell / cancel, balances, prices, events, status text), the clock, the paper exchange `MockPaperExchange` (order book, fees, budget checks, fills), `LimitOrder`, the event types and forwarders, `CandlesFactory` / `CandlesBase`, `MarketDataProvider`, the strategy V2 data types, controllers, executor orchestrator and the position, DCA, grid, TWAP, order, arbitrage and XEMM executors ([EXECUTOR-STEPS], [DCA-STEPS], [GRID-STEPS], [TWAP-STEPS]), the module names `hummingbot.smart_components` of releases 1.14 to 1.25 ([OLD-COMPONENTS]), the client config classes, `RateOracle`, the performance report | the original's mock paper exchange has neither trading rules nor an order tracker, so the original's position, DCA, grid and TWAP executors end in their constructor there; QuantroLean's worker gives the exchange both ([PAPER-ORDERS]) and these executors trade; exchange connectors, the gateway, the terminal client, databases, MQTT, secrets and network fetches are importable and make no calls ([HB-NO-CLIENT], [HB-NO-GATEWAY], [HB-NO-DB], [HB-NO-MQTT], [HB-NO-SECRETS], [HB-NO-NETWORK], [HB-OFFLINE-FEEDS]); the probes are in `quantrolean_shims/probes/hummingbot` |
| `talib` | TA-Lib 0.6 (function and abstract API, `MA_Type`, function groups) | Lean's indicators first (`talib/_lean.py`) where they give TA-Lib's bits; TA-Lib-exact own code where Lean lacks a function or differs (`_exact.py` averages, Wilder oscillators, directional movement, stochastics, regressions, window statistics, extremes, CCI / MFI / ULTOSC, BETA; `_hilbert.py` HT_* and MAMA; `_candles.py`) |
| `freqtrade` | the parts of freqtrade a strategy imports (`IStrategy`, hyperopt parameters, `informative`, helpers, `DataProvider`, persistence, enums) | strategies run in `quantrolean_shims.freqtrade_engine` |
| `freqtrade.vendor.qtpylib` | qtpylib as bundled with freqtrade (up to its 2025 releases) | also attached to pandas objects (`df.rsi(...)`) as the original does |
| `technical` | freqtrade's `technical` package | `technical.qtpylib` is the qtpylib above |
| `pandas_ta` | pandas-ta 0.3.14b0 incl. the `df.ta` accessor | |
| `ta` | bukosabino ta 0.11 | |
| `finta` | finta 1.3 (`from finta import TA`) | |
| `rapidjson` | python-rapidjson's `dumps` / `loads` as freqtrade strategies use them | |
| `quantrolean_shims` | runtime: bar loading, sandbox, freqtrade backtest engine, the corpus workers (`run_freqtrade.py`, `run_backtrader.py`, `run_backtestingpy.py`, `run_vectorbt.py`, `run_nautilus.py`, `run_zipline.py`, `run_jesse.py`, `run_hummingbot.py`, `run_mt5_python.py`, `run_exchange_python.py`, `run_exchange_js.py`, `run_vnpy.py`, `run_pyalgotrade.py`, `run_lumibot.py`, `runner_common.py`, the yfinance / ccxt stand-ins `standins.py`), the option price model names of older Lean versions for Lean Python algorithms (`lean_compat.py`) | |
| `LeanSeries` | .NET helper that feeds numpy series through Lean indicators | builds with the solution |

## Fidelity

Each package was compared with the original library on generated series: plain random walks, tiny prices (x 1e-9),
huge volumes (x 1e10), a flat stretch with zero volume, gaps (NaN rows), a date index, upper-case and integer
columns, default and short periods. The comparison checks result type, names, index, NaN pattern and values
(relative 1e-12, TA-Lib-exact parts to the last bit).

- `talib` against TA-Lib 0.6.7, 1050 cases: equal except where a gap sits inside the input of AD, ADOSC, OBV,
  AROON / AROONOSC, STOCHF, STOCHRSI, WILLR and CDLHIKKAKE (TA-Lib's C loops pass a NaN on in their own way).
  Every function except MAVP gives TA-Lib's results to the last bit on random walks, coarse prices and a flat
  stretch: Lean's decimal arithmetic differs in the last bits, and such a bit decides a cross of two lines (a
  RSI -> stochastic -> SMA -> MOM chain changed sign on 136 of 120000 bars), so Lean's indicators serve only the
  functions where they give the same bits (MAX, MIN, MINMAX, MOM, OBV, ROCP, TRANGE, BOP, most candle patterns).
  The module functions of
  `talib.abstract` keep their last full input set and reuse it on a call without inputs (`abstract.EMA(None)`), as
  TA-Lib's do; parameters are not kept, as in TA-Lib.
- `ta`, `finta`, `freqtrade.vendor.qtpylib`: equal in every case. Where the original stops with an exception on
  input it cannot take (qtpylib's heikinashi on a non 0-based index, its numpy window helpers on fewer rows than the
  window), the shim returns the result instead.
- `technical`, `pandas_ta`: see their module docstrings for the documented differences.
- `backtrader` against backtrader 1.9.78.123, case by case on the same bars (orders of every type with their
  notifications, trades, broker value per bar, margin and futures accounts, several datas with gaps, resampling,
  signal strategies, cheat-on-open / -close, timers, fillers, observers, user indicators, OLS / cointegration,
  Fractal, trading calendars, data filters - `HeikinAshi`, `Renko`, `SessionFilter` / `SessionFilterSimple`,
  `SessionFiller`, `CalendarDays` and strategies' own filters that drop, split, hold back, rewrite or add bars -,
  optimisations (`optstrategy`: every combination in backtrader's order, each a run of its own on a fresh broker,
  `OptReturn` results, `optcallback`), the quickstart strategy): equal (float rounding aside). A whole corpus of
  backtrader files is checked against the original as well (see "Running a strategy and a corpus"). Known differences: `cerebro.replaydata` delivers the
  replayed bars like `resampledata` (one step per finished bar, not one per source bar with the bar still
  forming), and `DayStepsFilter` / `BarReplayer_Open` deliver each bar once, complete; a data that its filters
  empty runs with no bars (backtrader raises IndexError); a trading calendar does not end resampled bars at the
  session close; `data.resample()` / `data.replay()` called on a data itself do nothing; with
  `Cerebro(runonce=False)` indicators are still computed before the run, so an indicator that writes into past bars
  (Fractal) shows the value at once.
- `backtesting` against backtesting.py 0.6.6 on the same bars: market, limit, stop and stop-limit orders, stop-loss /
  take-profit, partial and full closes, `Trade.sl` / `Trade.tp` changes, cancels, fractional and unit sizes,
  commission as a fraction, (fixed, fraction) and with spread, margin, `trade_on_close`, `exclusive_orders`,
  `hedging`, `finalize_trades`, too little cash, SignalStrategy, TrailingStrategy, resample_apply: trades (with SL /
  TP / tag / indicator columns), equity curve, drawdown durations and every statistic equal (float rounding aside),
  including the order queue (a stop-loss goes to the front, a take-profit to the back) and which indicators delay the
  start (those kept as attributes of the strategy, scatter ones aside).

- `vectorbt` against vectorbt 1.2.2 on the same bars (26 cases: default and percent / value / amount sizes, too large sizes, fees, fixed fees and slippage, long / short / both directions, short entries, stop-loss, take-profit and trailing stops on close-only and OHLC data with gaps, entries without exits, accumulation, entry and exit on one bar, several windows and `run_combs` columns, hourly and daily data without a frequency, groups with cash sharing, `from_holding`, `from_orders` with target sizes, the indicators): orders, value, cash, returns, drawdown, trades (`records_readable`), `stats()` and every ratio equal (relative 1e-6), including the column labels of the indicator parameters. Probes outside the 26 cases: every `stop_exit_price` with slippage and trailing stops on bars whose open lies outside their high / low, and closes with NaN (leading, inside, at the end, a column without any close) for from_signals and from_orders, only short signals (no `entries`), short sales of a given size beyond the free cash and a long position bought with a short sale's proceeds under cash sharing (from_orders, pairs trading), `cash_sharing` without `group_by` (one
group), raw 1-D signal arrays beside 2-D prices (numpy's rule: a row, which widens a one-column result) and
`wrapper.shape` of a one-column result: trades, value, total profit, benchmark, shapes, warnings and errors
equal. Random signals (`from_random_signals` with one or several `n` or probabilities, `vbt.RAND` / `RANDX` / `RANDNX` / `RPROB` / `RPROBX` / `RPROBNX` with their parameter columns, the accessor's `generate_random`, `generate_random_both` and `generate_random_exits` with waits, `until_next` and `skip_until_exit`, seeds given or from `set_seed`): the same signals as vectorbt draws them (its generator is numba's, seeded and drawn like numpy's legacy `RandomState`; `vectorbt/signals.py`). Indexing of indicator results (`[]` with full and partial column keys, `loc`, `iloc`, `xs`) and `merge_dicts`: the same results, and the same errors where the original refuses a selection (a scalar, one row of a 2-D result).
- `nautilus_trader` against nautilus_trader 1.231.0 with the 89 probes in `quantrolean_shims/probes/nautilus`
  (`compare.py` runs each on both and diffs the output): 83 print the same as the original line for line; the other six differ in
  what they list of the packages (members, signatures, texts of a TypeError, lines of a traceback), not in what a backtest does.
- `zipline` against zipline-reloaded 3.2.1 with the 19 probes in `quantrolean_shims/probes/zipline` (`compare.py`
  with `--same-python`, both on the original's pandas and numpy): 18 print the same as the original line for
  line - calendars, the import surface, daily and minute runs with every column of the performance frame, bar
  rounding, commission / slippage / order types, the order of events, pipelines with their output checks
  (summaries, 1-D terms, assets alive only part of the run), errors and signatures, date rules and bundles, and the
  exit code; spec02 differs in four calendars the shim lacks (XLON, XTKS, XFRA, XETR).
- `jesse` against jesse 3.7.7 (with jesse-rust 1.3.1) with the probes in `quantrolean_shims/probes/jesse`:
  `kernels_vs_reference.py` compares every indicator recurrence of `jesse/indicators/_kernels.py` with jesse's
  compiled kernels bit for bit on random walks of 1 to 3000 candles and periods 2 to 60 - 43 of 45 equal; the
  rolling standard deviation, with and without NaN values (used only by Bollinger bands on another moving average
  than the SMA), differs in the last bit from a period of about 14. `engine_vs_reference.py` runs three strategies
  (market, limit and stop entries, stop-loss / take-profit in several parts, `update_position`, `liquidate()`, `@cached`) through
  `research.backtest` on 5m, 15m, 1h and 4h with and without gaps in the 1-minute candles: every trade, order and
  metric of the 12 runs equal. `trading_hours_vs_reference.py`: 12 of 12 schedules equal (moments, candles,
  ValueError texts). Edge cases of the kernels, each measured on jesse-rust 1.3.1 (`_kernels.py`): an Ichimoku
  midpoint whose window does not fit is NaN, its displaced values are NaN when their end is not before the last
  candle, a negative argument is refused ([ICHIMOKU-WINDOWS]); the SMA leaves NaN values out of its window and
  divides by the count of the others ([SMA-NAN]); a NaN move stays in RSI's averages from there on ([RSI-NAN]); a
  CMO window without an up or a down move is 0 ([CMO-FLAT]). The corpus run (every jesse
  file of the collected bots, one route per Strategy class, 4h, the corpus 1-minute bars as candles, through
  `run_jesse.py` on both): 310 of 312 files equal in status, trades, orders, net, fees, equity drawdown, trade list
  and error type, message and place ([JESSE-WHERE]: an error inside a library jesse uses counts as "library" on both
  engines). The other 2: one of jesse's own test files (the original stops importing `jesse.mcp` in the sandbox, the
  shim finds no strategy) and a ConnectionError whose message prints the library's connection object differently
  (the sandbox blocks the socket on both). The reference install was jesse 3.7.7 with jesse-rust 1.3.1 on the
  system's numpy 2.2.6 (jesse asks for numpy >= 2.2.6, < 2.6; with numpy 2.5 next to it numba refuses to load,
  "Numba needs NumPy 2.3 or less").
- `hummingbot` against hummingbot dev-2.12.0 (its source distribution with the Cython modules built in place,
  Windows, Python 3.13) with the probes in `quantrolean_shims/probes/hummingbot`: `imports_vs_reference.py` - the
  153 modules and 269 names the collected scripts import give the same result on both (0 differences). Measured behaviour the shim
  keeps: an AttributeError of the paper exchange names its Cython class
  (`hummingbot.connector.test_support.mock_paper_exchange.MockPaperExchange`, [HB-CYTHON-NAME]); on Windows the
  original keeps a limit order's creation time in a 32-bit C long, so a microsecond timestamp wraps and age-based
  cancels fire in the tick of the order - the shim keeps the full value as on Linux and macOS and truncates only
  with `QL_HB_LONG32=1` ([HB-WIN-LONG32]), which `corpus_vs_reference.py` sets when it compares with a Windows
  build.

Behaviour that differs on purpose: a library function that looks ahead or is not implemented in the original
(qtpylib `vwap`, finta's NotImplementedError functions, backtrader's `OLS_BetaN` on a current pandas) behaves as in
the original (it raises). backtrader's own quirks are kept where strategies depend on them: a line read before its
first bar counts from the end of the series (`close[-1]` on the first bar, `close[0]` in `__init__`, read the last
bar), and Fractal writes its mark two bars back. In `__init__` only a preloaded data's lines hold bars: an
indicator's or an operation's line, and a data's line in a run backtrader does not preload (`preload=False`,
`exactbars`, resampled, replayed or live data), are empty there, so `self.ind[0]` raises IndexError and iterating
them gives nothing, as in backtrader. Measured against the original as well: unknown keyword or extra positional
arguments to a built-in indicator, observer or analyzer raise backtrader's TypeError (`SMA(data, 20)`,
`SMA(data, periods=20)`; only `Indicator`, `MovingAverageBase`, `Accum` / `CumSum`, `NZD` and the observers that
take any arguments in backtrader take them); a line indexed with a slice raises TypeError; `self.dnames` holds the
named datas only and a missing name is a KeyError; `packages` / `frompackages` of a class are imported into its
module when an object of it is made; a signal strategy's own `next()` runs after the signals; `addminperiod` in a
strategy does not delay `next()` (backtrader starts it from the indicators' minimum periods on each data); a sell
limit filled at the open slips by the configured slippage down to the limit, also below the bar's low; a line of an
indicator handed to another (`Lowest(macd.macd, 30)`) starts at that line's own minimum period, not the
indicator's; and an operation that divides by zero from its first computed bar on stops the run with
ZeroDivisionError. Also as there: a line used as a number (`float(line)`, `'%.2f' % line`, `math.log(a / b)`,
`round(line)`) and the truth of a line before the strategies step (`if a > b:` or `a > b and c < d` in `__init__`)
are TypeErrors; outside the vectorised mode an indicator's buffer holds only the bars up to now, so a read ahead
(`sma[1]`) is an IndexError and a read before the first bar counts from now; `line.get(ago, size)` returns an
`array('d')` sliced with Python's rules; a number in front of an indicator's data becomes a constant line
(`SMA(20)` is an SMA of the constant 20, `PivotPoint(self.data[-1])` gets a one-line data without `.open`); orders
compare by `ref` only and are unhashable (`order != None` and `order == (a, b)` raise AttributeError); a trade's
profit comes from its own entry price, also when several strategies trade the same data through one broker; and a
position whose size a strategy set by hand has no `datetime`, so the broker's interest step raises AttributeError.
A feed class with `linesoverride = True` has only its own lines, in its own order, so its first line is the one
an indicator handed the data reads (`lines = ('open', ..., 'datetime')` makes an SMA of the data an SMA of the
opens); Interactive Brokers' and Oanda's stores, feeds and brokers are missing (`bt.stores.IBStore` is an
AttributeError), as in backtrader without ibpy and oandapy, and `bt.feeds.InfluxDB` imports the influxdb package
when made. An observer added to cerebro gets all the strategy's datas (`self.data1` in it is the second
data); `cerebro.resampledata(data)` turns the data passed in into the resampled one (unless it is already a data of
the run: then a copy is resampled), so `data[0]` or an analyzer with `data=data` reads the resampled bars; a class
declared with `alias = ('DCH', ...)` gets a subclass of that name in its module; `bt.stores.VChartFile().getdata()`
makes a data feed; a data's lines exist, empty, before the run (`data.open.array`); and a `WriterFile` opens its `out`
file when the run starts (it writes nothing into it). A `LinePlotterIndicator` starts at its line's period plus the
datas' period minus one, and so does the strategy that made it (plotting a condition of period 50 makes the strategy
start at bar 99); on a strategy or indicator of the script, `self.x = ...` stays a plain attribute even when `x`
names one of its lines (the line keeps NaN): only `self.lines.x = ...` binds the line, as in backtrader. A data
given `sessionstart` / `sessionend` as datetimes uses their times, and a `fromdate` / `todate` without a time starts
/ ends at those session bounds; an order made in a strategy's `__init__` is created at the preloaded data's last
bar, so a market order made there never executes, as in backtrader; a run with datas but no strategy runs
backtrader's base `Strategy`; bars resampled to weeks, months or years keep the time of their last source bar; a
`DataClone` given a `Resampler...` / `Replayer...` filter shows each bar from its own stamp on (`resampledata` one
source bar later).
An object coupled from another timeframe (`self.daily_ind()`, `ind(data0)`) runs on the clock of the object it is
used in (for an indicator of a resampled copy of a data of the run, on that data) and holds the source's latest value
on each of its bars, as backtrader's coupler; an indicator line bound in `__init__` (`self.lines.st =
self.data.close`) and then written in `next()` leaves the other line alone; a `PandasData` reads its frame's column
names when made (another feed as `dataname` is an AttributeError there); with `Cerebro(quicknotify=True)` order and
trade notifications arrive as the broker gives them out, before the strategy steps (`len(self)` is still the
previous bar's); and a strategy's own `clear()` replaces backtrader's, which empties the pending notifications after
each step, so they repeat on every later bar. In an optimisation over a resampled data the resampler keeps its state
from the run before (backtrader makes the filter once): the bar a run left open arrives as one bar at the end of each
later run, and a replay that ended inside a bar stops the later runs with IndexError. A
line handed to numpy or iterated (`np.asarray(self.data.close)`, `np.log(...)`, `list(...)`) gives what backtrader's
indexing gives: the values from the current bar to the end of the data, in `__init__` the last value first and then
the whole series.
In backtrader's default vectorised mode (runonce and preload on, no exactbars, no resampled, replayed or live data,
no Heikin-Ashi indicator) four more quirks hold, measured on backtrader 1.9.78.123: a coupled object (`ind()`,
`data.close()`, `ind(data0)`) reads NaN on every bar, as backtrader's couplers compute only in next mode; an
object an indicator built inside itself (`self.ind.inner[0]`, an indicator or a line operation that is not one of
its own lines) reads the last value of the series from the strategy, as backtrader steps only the strategy's own
indicators; and an indicator that defines `next()` but not `once()` and reads another indicator may get one value
only, at its last bar: backtrader moves such an indicator only while it is shorter than its input, and whether the
input has been moved by then depends on what was built before it (the shim replays backtrader's length counters
over the objects as built; an SMA, RSI or ATR as the only other indicator gives one value, a data line all of
them); and a line of the strategy's own bound in `__init__` (`self.lines.x = ema1 - ema2`) reads NaN in `next()`,
as backtrader resets the strategy's lines after its vectorised pass. With `runonce=False` all four read the current
bar,
as in backtrader. A run with a resampled or replayed data is in next mode: backtrader preloads no data then.
Resampling to minutes or seconds follows backtrader's resampler bar by bar: a bar takes the source bars after the
previous boundary up to and including its own (a source bar stamped on the boundary closes the bar at once), a bar
closed by a later source bar is stamped at its boundary, or at the end of the session when the later bar is past
it, and beside plain datas a resampled bar shows on the first of their steps at or after its stamp. Resampling
to ticks counts source bars (`compression` of them, across days) and stamps each bar with the end of the session
its last source bar is in, as backtrader's resampler does. A line pushed
forward n bars (`data.close(26)`, Ichimoku's chikou span) has backtrader's minimum period and, in vectorised mode,
its last bar holds the source's value at bar n - 1 when n is at least the source's minimum period (backtrader's
first vectorised step writes there). Not modelled: in
next mode an indicator that writes into its own past in `next()` (`self.l.x[-2] = ...`, the contrib Fractal) or
a line pushed forward shows the values written for later bars already on the current bar, where backtrader shows
them only from the bar that writes them on (none of the corpus bots does either in next mode); an indicator or
an operation made inside `next()` is computed over the whole series at once and a delayed line made there
(`line(-1)`) is the value that many bars back, where backtrader starts such an object empty (reading `[0]` is an
IndexError, numpy gets an empty array, `if` on a comparison with it is a TypeError) and fills it, in next mode
only, from the following bar on (the corpus files that do this fail in both, with different errors). The corpus runner
seeds `random` and `numpy.random` with 0 before a file runs and before every run, on both engines, and so every optuna
sampler made without a seed (`runner_common.seed_draws`, [SEEDED-DRAWS]): optuna draws from a numpy RandomState of its
own, seeded from the system's entropy, so a file that optimises with it picked other parameters in every run.

## Running a strategy and a corpus

`quantrolean_shims/run_freqtrade.py --file <strategy.py> --run-dir <empty folder>` runs every strategy class of one
file on one pair; `quantrolean_shims/run_backtrader.py` (same arguments) runs the file as `__main__` and takes over
the Cerebro it runs, replacing its data sources, or runs each Strategy class of the file in a Cerebro of its own
(details in its docstring; `yfinance` and `ccxt` are answered with corpus bars, the same on both engines; each data
gets the next corpus symbol, but a data built from the same source as an earlier one - the same path or ticker, the
same frame - gets that one's symbol and names it in its result's `same_source_as`, [SAME-SOURCE]; its `p.fromdate` and `p.todate`
are the days of the bars it got, [FEED-DATES]; a data source of the file's own Cerebro that names its market or its
time frame - `XAUUSD_5m_5Yea.csv`, `BTC-USD`, `SOL_USDT_5m.csv` [QUOTE-WORD] - gets the bars it names, a named market
undivided, [NAMED-FEED]; a share's ticker of two letters or one that is a word as well (KO, NOW) counts in a file name only
in capitals, [SHARE-TICKERS]; `--charts <csv>`
(`stem;symbol;timeframe`, also of the `backtesting.py` and `vectorbt` workers) names the market and the time frame a file
is meant for: a class that runs alone and a price file whose name states nothing get those bars instead of 1-hour or
daily ones, while a download without an interval stays daily as at its source, [OWN-CHART]; `--safediv` gives RSI and
Stochastic backtrader's own `safediv=True`
for files that stop with ZeroDivisionError on a bar without a down move or a range, [SAFE-DIVISION]; with datas of
several time frames a bar of a longer one shows with the last shorter bar inside it, [CLOSED-FRAMES]);
`quantrolean_shims/run_backtestingpy.py` does the same with the Backtest a file runs, and `quantrolean_shims/run_vectorbt.py` with every Portfolio a vectorbt script builds (its data downloads -
`vbt.YFData` / `BinanceData` / `CCXTData` / `AlpacaData`, `yfinance`, `ccxt` - answered with corpus bars; the
`yfinance` / `ccxt` stand-ins are `quantrolean_shims/standins.py`, shared with the other three workers). A download gets the time frame
it names (`interval="1h"`, `timeframe="15m"`) [ASKED-FRAME] and, where it asks for more history than `--max-bars` bars
(`start`, `since`, `period="2y"`, "1 year ago"), as much of it as the corpus has, at most 50000 bars [ASKED-RANGE]. It
gets the market it names when the bars folder holds it - by its own name or by the one of the price source (`EURUSD=X`,
`^GSPC`, `CL=F`, `SLV`; `quantrolean_shims/bars.py`, [MARKET-NAMES]) -, else the run's main market. ccxt
has its exception classes, `ccxt.base.errors`, `ccxt.async_support` and `ccxt.pro`, and its exchanges list the corpus'
crypto pairs. Test: `tests/PythonShims/test_standins.py`, which also covers the captured stdout
(`runner_common.Captured`) and the names newer Python, pandas and scikit-learn versions dropped (`compat.py`).

`quantrolean_shims/run_mt5_python.py` runs live programs that trade through the `MetaTrader5` package (also behind `mt5linux`), from
`--start` to `--end`: on a simulated terminal (`terminal5.py`: bid and ask minutes, bars built up to the moment, market and
pending orders, stop loss and take profit, margin, account and history) and a simulated clock (`simclock.py`: time, datetime,
sleeps, threads, queues, asyncio), so that a loop with `time.sleep(60)` passes a year in minutes. The terminal's day ends at
17:00 New York. The program never sees a price before its moment; no real terminal, account or network is reached.
`--quotes <folder>` holds `<MARKET>_t.npy`, `_x.npy` and `_v.npy` (minute starts UTC; bid and ask open high low close; ticks); the net has the
spread, commission and swaps are not in it. A program that looks once and ends runs again for every bar of its smallest time
frame [RUN-AGAIN], one that only defines its start is started [MAIN-CALL], one too slow for the period is asked less often
[COARSE] or cut [TIME-LIMIT] (`--time-limit` counts processor time, as in every worker: `cputime.py` [CPU-LIMIT]); its switches stand as in a live run (`--live` given, `DRY_RUN = True` off) [LIVE-SWITCH] and what it sends
to a phone is taken [MESSAGES]; one with a tkinter or customtkinter window runs without a screen, its start button pressed
(`windows.py`, Qt in `qt.py`) [WINDOW-PROGRAMS]; a FastAPI or Flask program opens no port, its own requests that start the bot are made (`webprogs.py`) [WEB-PROGRAMS]; APScheduler's jobs run on the clock (`scheduled.py`) [SCHEDULED-JOBS]; the settings files of its repository come with `--data` [SETTINGS-FILES]; a volume too large for 10000 USD gets an account of ten million [BIG-ACCOUNT] (`deposit` in the
result). Test: `tests/PythonShims/test_mt5_python.py`. `run_mt5_present.py`, with the same arguments, lays pandas on the simulated clock too
(`present.py` [PRESENT]: `Timestamp.now()`, "today", a bare "09:15"), and has what the runner of exchanges below has for databases, classes of settings [DATABASES] [SETTING-CLASSES],
commands and command lines [SUBCOMMANDS] [COMMAND-LINE], Linux' signals, the small packages, servers without a port, and the repository's own settings
file wherever the program looks for it [KEPT-ELSEWHERE]; use it for new runs. Test: `tests/PythonShims/test_mt5_present.py`.

`quantrolean_shims/run_exchange_python.py` runs live programs that trade through the client of an exchange or a broker - `ccxt` (plain, async and
pro, every exchange name one account), python-binance and Binance's own connectors, `alpaca_trade_api` and alpaca-py, `ib_insync`, `ib_async` and
`ibapi`, pybit (version 5 and the clients before it), pyupbit and pybithumb, oandapyV20, v20, tpqoa and oanda_candles, fxcmpy, iqoptionapi, gate_api, hyperliquid, okx,
bitmex, bitmex_websocket, kucoin, kucoin_futures, krakenex, pykrakenapi, coinbase, cbpro and gdax, futu (moomoo), robin_stocks, xtquant, metaapi_cloud_sdk, the clients of India's brokers (below), or that ask Binance's, Bybit's, Alpaca's, OANDA's, Hyperliquid's, OKX's, BitMEX's, KuCoin's,
Kraken's, Coinbase's, Bitget's, BingX's, MEXC's, Gate's and Delta's addresses themselves, with requests, urllib, httpx, aiohttp or a socket
(`addresses.py`; Yahoo's chart and CoinGecko's prices too). The host is `run_mt5_python.py` (clock, windows, scheduled jobs, live switches,
settings files); instead of a terminal stands one account of all markets with minutes here (`exchange.py`), and each client's names
(`ccxt_names.py`, `binance_names.py`, `bybit_names.py`, `alpaca_names.py`, `ib_names.py`, `upbit_names.py`, `oanda_names.py`,
`hyperliquid_names.py`, `okx_names.py`, `coin_names.py`, `coinbase_names.py`, `venue_names.py`, `futu_names.py`, `xt_names.py`,
`robin_names.py`, `metaapi_names.py`, `fxcm_names.py`, `iq_names.py`, `gate_names.py` over `venue_names.py`, `india_names.py`, `shoonya_names.py`) are a thin layer over it:

- pandas reads the computer clock in native code; `Timestamp.now()`, `"today"` and a bare time of day such as `"09:15"` in a comparison are given the
  simulated one too (`present.py`) [PRESENT].
- An order is walked through every minute from its moment on [WALKED]: a market order pays the price of its moment, a limit, stop, target or trailing
  order its level, or the minute's open where that lies beyond it; where a minute reaches a position's stop and its target, the stop counts, and a target fills no
  sooner than the minute after its entry. Candles are built up to the moment, the last one under way, as the exchanges give them.
- A share trades in the sessions of the New York exchange, holidays and short days included; an order of the night waits for the open [SHUT-MARKET].
  Programs for Alpaca and Interactive Brokers live in New York's time, those for Upbit and Bithumb in Seoul's [LOCAL-TIME]; the bars of `reqHistoricalData` stay
  numbers until a program looks at one, `util.df` makes its table of the numbers [LAZY-BARS]; programs for Upbit and Bithumb count in won, 1400
  to the dollar, and the result is in dollars again. Who asks api.upbit.com itself is answered in won too, also where the account counts in dollars [ADDRESSES].
- For OANDA every opening is a trade of its own with its own stop, target and trailing stop, and an order against it closes the oldest first [TRADES]; candles of
  two hours and more are counted from 17:00 New York [NEW-YORK-CANDLES], a market order at the weekend is cancelled [HALTED]. A program for currencies
  or shares begins on a day on which they trade [WORKING-DAY]; the time texts of candles it reads again for every bar are parsed once [QUICK-TIMES].
- MetaApi's MetaTrader account in the cloud, by its package or its addresses (`metaapi_names.py`): it hedges, each entry is a position under the number of its
  order with its own stop, target and trailing stop [TICKETS]; volumes are in lots, hundredths at the least [LOTS]; a broker's endings (XAUUSDm, US30.cash) are left
  off [BROKER-NAMES]; candles of two hours and more are counted from 17:00 New York, and a market order while the market is shut is refused [SHUT].
- IQ Option's client (`iq_names.py`): a bet on the way of a price up to a full minute [EXPIRY] is a position from its purchase to its expiry [AS-POSITION],
  the program's balance counts the bets (85 % for a won one); `bets` in the result says how many were won; the house's own week-end prices are the pair itself [OTC].
- FXCM's client (`fxcm_names.py`) keeps every trade by itself, both sides of a market at once; an amount counts thousands of a currency pair [THOUSANDS], its candles
  are over when they are given [WHOLE-CANDLES], bid and ask are one price [ONE-PRICE].
- Hyperliquid lists the coins with minutes here and those the program names itself [UNIVERSE]; an Ioc order fills where its limit allows it and is
  refused otherwise, a post-only one where it would fill at once [TIF]; wallets and sub-accounts are all the one account.
- OKX counts swaps and futures in contracts [CONTRACTS]; its algo orders are stops, targets, entries behind a trigger and trailing stops [ALGO].
- India's brokers - kiteconnect with its KiteTicker, dhanhq, SmartApi, fyers_apiv3, openalgo, NorenRestApiPy (Shoonya, Flattrade; `shoonya_names.py`) and the lists they
  publish (`india_names.py`) - trade shares of
  New York moved to India's session: 9:30 to 15:45 there is 9:15 to 15:30 of the same date [INDIAN-DAY]; NIFTY 50 is the S&P 500 times four, each share has
  one of its trade [STAND-INS]; the trades in the result carry the moment and the price of the market behind. An intraday position is closed at 15:20
  [SQUARE-OFF], what is bought for delivery is a holding from the next day on [HOLDINGS], an order for an option is refused [NO-OPTIONS]. An instrument list
  the program saved on another day lies on its disk; a login over the broker's page comes back with a token that opens nothing [WEB-LOGIN].
- A program on xtquant lives in Shanghai's day: New York's 9:30 to 13:30 is 9:30 to 11:30 and 13:00 to 15:00 there [SHANGHAI-DAY], an hour's candles end at 10:30,
  11:30, 14:00 and 15:00, shares are bought by the hundred and what was bought today is sold tomorrow [T+1] (`xt_names.py`).
- A program for Futu (futu, moomoo, futuquant) that names codes of Hong Kong or China and none of the US lives in Hong Kong's day: New York's 9:30 to 15:00 is 9:30
  to 12:00 and 13:00 to 16:00 there [HONG-KONG-DAY], each code has one US share behind it and the Hang Seng Index the S&P 500 in points [STAND-INS]; every
  other one trades US shares at their hours. A candle within the day carries the time of its end [END-OF-BAR]; an order ends with its session unless it is GTC
  [DAY-ORDERS]; selling more than is held goes short; options are refused.
- Robinhood's functions (robin_stocks) answer in text; an order is unconfirmed in its own answer and filled in what is asked afterwards; only what is held is sold
  [HELD-SHARES]; lists of options are empty [NO-OPTIONS].
- yfinance, pandas_datareader, pycoingecko, tvDatafeed, alpha_vantage and the addresses of Yahoo, CoinGecko and Alpha Vantage answer with the same prices.
- BitMEX counts contracts in dollars [INVERSE]; Kraken's pairs go by all their names [PAIRS].
- MEXC, Gate, KuCoin's futures and Delta count positions in contracts of a part of a coin [CONTRACTS]; an order of Bitget, BingX and MEXC that names the side
  it opens or closes works on a long and a short position of their own [TWO-WAY]; BingX and Delta give the newest candle first, BingX's version 2 the oldest [CANDLES]
  (`venue_names.py`: these exchanges are known by their addresses, not by their packages).
- Coinbase's answers are read by name, by key or as a dict [SAID]; the money stands in the one currency the program names most [ONE-CURRENCY]; its futures count in
  contracts of a part of a coin and trade on margin [FUTURES]; the exchange before it (cbpro) answers a new order before it is filled [PENDING].
- The clock stops ten seconds and one second before the end of every five minutes too, for a program that sells just before the day ends, and at the seconds the
  program itself waits for (`now.minute == 0 and 20 <= now.second <= 30`) [LAST-SECONDS].
- tradingview_ta rates a market by the rules TradingView publishes for its technical ratings, from the same prices (`rating_names.py`) [RATING]; `stockstats` is a
  package of its own beside `ta` and `finta`.
- One net position a market, or one a side where the program trades in hedge mode [ONE-NET-POSITION]; a spot account sells what it holds
  [SPOT-OR-MARGIN]; the first order the money does not reach for makes the account large enough [BIG-ACCOUNT] (`deposit` in the result);
  an order for more than 99 % of the money or of the coins means all of it, since no fee is taken here [NO-CRUMBS]. There is
  no spread and no commission in the net.
- What the program asks its environment, its command line or its user for gets a name its client knows [USUAL-NAMES], a file with keys exists and answers with
  names that open nothing, as do keys asked for among the program's globals or in a module `secrets` of its own [KEY-FILES]. A .env the program reads line by
  line itself holds the names it asks for [ENV-FILE]. `linux.py` has what a server under Linux has: signals and alarms [SIGNALS], a key in PEM form that opens
  nothing [DEMO-KEY], an empty picture for a window's own [PICTURES].
  `asked.py` answers the rest: a question that wants a yes gets the word the program compares it with [ASKED-ANSWER], a file of configparser that is not in the
  repository has a value for every option asked [INI-FILES], a missing module of settings one for the names that say what they are, with `from config import *` too [KEY-MODULES]; it holds small
  packages too (fcntl, pythonjsonlogger, pendulum, uvloop) [SMALL-PACKAGES]. `calendars.py` is pandas_market_calendars and exchange_calendars on the days the corpus
  shares trade [SESSION-DAYS]; every worker has them, and the package holidays, where the program's repository holds none [CALENDARS]
  (`compat.py`, test: `tests/PythonShims/test_old_names.py`).
- A file of its repository answers under a path of its author's machine, or where a module looks for it from its own place [KEPT-ELSEWHERE]. A settings
  file the repository does not hold ends a program as it does at home; within the first ten minutes, before any order, the program begins again with one that
  answers each question by its name (`asked_files` in the result) [ASKED-FILE], also when the program catches the missing file itself, says so and ends
  [CAUGHT-FILE]. A number of such a file reckons as one. Tables, models and databases are not made up (`lacking.py`).
- A program that ends at its start and names the setting of the environment it misses begins again with a demo's value for it [ASKED-NAME].
- A server's database (PostgreSQL, MySQL, with asyncpg and aiomysql too) that SQLAlchemy opens is an empty SQLite file in the run's folder; the tables of the program's own classes
  are there, and what only the server's language knows is said in SQLite's (`databases.py`) [DATABASES]. A class of settings of pydantic that refuses to
  start gets, for each field it names, its default or a value that the field's name and kind stand for (`setting_classes.py`) [SETTING-CLASSES]; the workers of strategy classes
  have it from `compat.py` when a program or its repository imports `pydantic_settings`. Tests: `tests/PythonShims/test_databases.py`, `test_old_names.py`.
- A program that reads `sys.argv[1]` and ends without it gets a market, a quantity or a span of candles by the names of its variables, unless its line is a
  single order (a side, a price) [COMMAND-LINE] (`arguments` in the result); a question with a default of its own (`input("size (1): ") or "1"`) keeps that. A module
  that is missing in the repository and by its name only tells people something (a logger, a mail, a chat) is quiet [QUIET]. The servers of aiohttp and websockets start
  and nobody calls them; `holidays` knows the days on which the shares here do not trade.
- A function that waits and then calls itself is a loop too: it goes on past Python's thousand calls, for its author starts it again before that [LOOP-BY-CALL].
- Of a program with commands the one that trades is run (`commands.py` [SUBCOMMANDS]). A market nobody has here, or whose prices end before the run begins, is stood in for by another; the result's `substituted` names it.
- A program behind a page of its own (Flask, waitress, gunicorn, gevent, `http.server`) opens no port, and one that takes orders from a chat (python-telegram-bot,
  telebot, aiogram, the messenger's address) hears nobody: `ports.py` and `chats.py` make the requests or give the commands that start the bot, once each - never one that
  stops, tests, resets or simulates; the result lists them with their status (`requests`) [WEB-PROGRAMS] [CHATS]. The page's own login lets them through. A question
  that waits for news takes the seconds it asks for (`addresses.py`) [LONG-POLL].
- A thread that waits for a lock, a condition or a semaphore waits on the clock, so another may sleep while it holds it (`locks.py`) [HELD-LOCK]; aiosqlite's
  database is asked at once, not on a thread of its own [NO-WORKER].
- A package that asks somebody outside - a language model, a news service, a network of people - lets the program make its client, and every question ends as on a
  machine without a net (`outside.py`) [ASKS-OUTSIDE]: the program goes on by the rule it keeps for that case, one that only follows a model trades nothing.

Test: `tests/PythonShims/test_exchange_python.py`.

`quantrolean_shims/run_exchange_js.py` does the same for live programs in JavaScript and TypeScript: on the npm packages `ccxt` (with `ccxt.pro`),
`node-binance-api`, `binance-api-node`, Binance's own connectors and `binance`, `bybit-api`, `okx-api`, `bitget-api`, `metaapi.cloud-sdk`,
`@alpacahq/alpaca-trade-api`, `kiteconnect` and others
(`js/live_clients.js`), or on the exchanges' addresses with `fetch`, `axios`, `request`, `got`, `https` or a socket (`js/live_net.js`). The program
runs in Node.js under the rights of `jsrun.py`; each question to an exchange goes to the Python side and is answered from the same account and clients
as above. `js/live.js` is its machine:

- Its clock stands still while anything can run - promises, immediates, answers - and goes to the earliest timer then [LOOP].
- `import` and `require` find the files of its repository (`--data`), names of tsconfig's paths and a workspace's own packages too; Node takes the types off TypeScript [MODULES], and
  decorators go with them [DECORATORS]. JSX is not read.
- A program of NestJS (or typedi, tsyringe, inversify) is a set of classes whose decorators say what they need: `js/live_nest.js` reads the decorators
  before they go, makes each service once and hands it to those that ask for it, runs what a module does when it comes up, then its plans (`@Cron`,
  `@Interval`, `@Timeout`), its listeners, queues and commands, and gives its page to `js/live_web.js` [INJECTION]. The entities of TypeORM are rows in memory
  with their relations and the query builder; a service nobody declares is quiet. A field that reads a property of its constructor is set after it, as
  TypeScript does it.
- Also there under their old names: `gdax` and `coinbase-pro` (public and signed-in client, stream, order book), `coinbase` (the wallet), `bitmex-node`,
  `bitmex-realtime-api` and `yahoo-finance2`; a stream speaks once a minute, for the prices are minutes.
- Indicators come from `technicalindicators`, from `trading-signals`, which is fed a value at a time, and from `indicatorts`, which takes whole columns
  (`js/live_packages.js`) [VALUE-BY-VALUE].
- A file the repository leaves out ends the program, unless its name says that it only tells people something (telegram, mail, log).
- A package that only shows, tells or keeps something is quiet [QUIET]. One that is not here is quiet too and is named in the result
  (`missing_modules`) - a result with such a name is to be read with care -, unless its name speaks of trading: then the program ends with an error
  that names it [UNKNOWN-PACKAGE].
- A program finds in its database what it wrote there and nothing else (`js/live_data.js`) [DATA-IN-MEMORY]: SQLite (better-sqlite3, sqlite3, sqlite,
  node:sqlite, libsql) is Node's own one in memory; pg, pg-promise, postgres, mysql and mysql2 speak to it as well, their words turned into its own, and a
  table made elsewhere comes up empty when it is first named; Redis, MongoDB, Supabase, Prisma (kinds, defaults and relations from the repository's
  schema.prisma), Drizzle, Sequelize, Firestore and the queues of Bull are small ones of our own. No file and no address is opened, `now()` is the
  simulated time, and what was written is still there when the program is started again.
- A settings module or a value of the environment that is not in the repository answers a question for a key, a market or an amount with one of ours
  [ASKED] [ASKED-ENV]; a switch that holds orders back is off [LIVE-SWITCH]. A list of markets that are kept out is empty, a number of markets is 5.
- `api_key` or `my_token` that the program reads and binds nowhere was struck out before the file was shown: it says `demo` [KEYS-TAKEN-OUT]; an
  import it lost the same way is there [FORGOTTEN-IMPORTS] (`unnamed`; programs of MetaTrader's Python package as well).
- `Bun` and `Deno` are there as far as programs that trade use them (settings, files, sleep, a page that is asked for nothing) [OTHER-RUNTIMES].
- A program with a page of its own (express, fastify, koa, `http`) opens no port, and one that listens to a chat (Telegram, socket.io) hears nobody: `js/live_web.js`
  makes the requests or gives the commands that start the bot, once each - never one that stops, tests, resets or simulates - and the result lists them with
  their status (`requests`) [WEB-PROGRAMS]. What a request must bring is answered by its name; the page's own login lets it through.
- A program that ends after one look at the market is started again for each new bar and finds what it wrote to its disk [RUN-AGAIN].
  One that ended with an error five times in a row begins every hour, 72 times, before it is given up: shares have no price at night [BY-DAY].
- Alpaca reads a moment without a zone as UTC. A program that asks for the prices up to `datetime.now()` lives on a machine in New York here
  [LOCAL-TIME] and means this minute: its window is moved by the hours between the two [MEANT-NOW].
- Small packages that are not installed: toml, environs, decorator, resource, requests_cache, streamlit_autorefresh, argon2, aiocache
  (`small_packages.py` [SMALL-PACKAGES]). `float(os.getenv("X"))` without a default gets a 1, a level of the log `INFO` [ASKED-ENV].
- `rich.prompt`: a question for a yes gets it, any other the program's own default or what `input()` answers [RICH-ASKS].

Test: `tests/PythonShims/test_exchange_js.py`; what the databases are asked is in `tests/PythonShims/databases.js`.

These three workers (backtrader, backtesting.py, vectorbt) also run what a script does with data it does not have here:

- [PRICE-FILES] a price file or download link the file names (`pd.read_csv("XAUUSD_M15.csv")`) that is not there is
  answered with corpus bars of the symbol and time frame of its name, in the columns and the date format the script
  reads (`quantrolean_shims/pricefiles.py`; the result's `price_files` lists them).
- [OWN-FRAME] a pandas feed (backtrader) or a Backtest frame that the script made from such bars stays as the script
  made it, with the signal columns it computed; every other data source is replaced by corpus bars, and columns those
  lack are NaN (`nan_lines`). The result's data says `own_frame`.
- [SAMPLE-PRICES] the sample prices of backtesting.py (GOOG, EURUSD, BTCUSD of backtesting.test) are bars of the run's folder; one the file
  worked on - signals in new columns, resampled - stays the frame of the run like any other bars it was given.
- [FILE-RUNS] a file whose backtest sits in a function nobody calls - a module of a larger project, a pytest test, a
  `main()` the author starts by hand - has its functions called that reach a Cerebro, a Backtest or a Portfolio,
  callers first, with their required parameters filled by name (`quantrolean_shims/driver.py`; the result's `driven`
  lists the calls). When none of them closes a trade, backtrader and backtesting.py files run each Strategy class
  alone, as before. A parameter named after a decision (`entries`, `signals`, `positions`) never gets prices, whatever its
  annotation says.
- [AUTHOR-SLIPS] a backtesting.py file that reads a name its library does not have, where only one thing can be meant
  (`self.data.Volume.rolling(20)`, `self.position.entry_price`, `self.broker.equity`, `talib.VORTEX`, `from backtesting.lib
  import crossunder`), gets
  the meant value instead of the original's AttributeError; an order with a fractional size of more than one unit is rounded,
  one with a stop on the wrong side is not placed. A column of a `pandas_ta` result is also found with its settings written
  differently or left out (`BBU_20_2`) and the vortex lines under their usual other names (`VIp_14`); price columns that `init`
  renamed stay the run's prices. The same holds for `len(self)`, `self.positions`, `self.enter_long()`, `self.equity()` and
  `self.equity[-1]`, a frame of the same length put in the place of `self.data`, and `plus, minus = ta.vortex(...)`, which gives the
  two columns and not their names. Only the author's own plain read of the name is answered: `hasattr` and
  `getattr` with a default still say no, so a file that runs in the original runs the same way here (`quantrolean_shims/slips.py`
  lists the names; the result's `author_slips` those that were used). Test: `tests/PythonShims/test_author_slips.py`.
- [ENOUGH-MARGIN] a backtesting.py run in which a flat account could not pay for more orders than it made trades (a size in
  units of another market) runs once more with 100 times the cash and a hundredth of the margin (`enough_margin`);
  `own_account` keeps the figures of the author's account, `unpaid_orders` says how many orders it could not pay.
- [SILENT-RUN] a backtrader or backtesting.py program that ends well without ever being in the market runs again with what may have been
  missing, and the first run that trades counts: six feeds for a backtrader class that walks along its feeds, an account of a million that
  pays the author's fixed size (backtesting.py has [ENOUGH-MARGIN] for that), and last the bars of a coin, where a fall of 5 % within a few
  bars happens. A backtesting.py rule that holds a position to the end and hardly trades gets `exclusive_orders=True`: the file has only
  the class, and without that switch of its author's `Backtest` a `sell()` against an all-in position is dropped. `silent_with` says with
  what the program had stayed out. Test: `tests/PythonShims/test_silent_runs.py`.
- [LIVE-FEED] backtrader files written for a live feed wait for its notice "LIVE" (`notify_data`) or ask its state before they trade.
  With `--live` the corpus bars send that notice once at the start and have such a feed's fields; the broker of a live library gives
  way to the engine's own, its store answers the name of a time frame, a price or size in the exchange's steps, the smallest order and an
  empty account, its orders carry the exchange's order number. Test: `tests/PythonShims/test_live_feed.py`.
- [SIGNAL-COUNT] a freqtrade class' result counts the candles with an entry signal (`signals`): 0 = its conditions never met on this pair,
  more without a trade = refused, or an exit signal on the same candle.
- [NAMED-STRATEGIES] a freqtrade strategy that loads others by name (`StrategyResolver.load_strategy`) gets them from its own file and
  from the module folder of its repository (`--modules`). Test: `tests/PythonShims/test_left_out.py`.
- [OTHER-FUTURE] `--other-future <epoch seconds>` (backtrader, vectorbt, backtesting.py) gives every bar that ends after that moment
  another price, mirrored at the open of the first of them; the bars that ended and the open of the running one stay. Set it to the
  moment of one of a strategy's own entries: whoever decides on what was known enters all the same, a strategy that reads the next
  bar does not.
- [LEFT-OUT] a normal run takes the first four strategy classes nobody derives from, or the strategies of the file's own run.
  `--rest` (freqtrade, backtrader, backtesting.py, nautilus) runs what stays behind instead: the classes after the fourth, those the
  file's own run does not use, and whole strategies another class derives from (`quantrolean_shims/leftout.py`; test:
  `tests/PythonShims/test_left_out.py`).
- [LEFT-BY-EXIT] a backtrader, backtesting.py or vectorbt file whose loading a module of its repository ends (`conf.parse_config()`: no settings file, `exit()`) is
  loaded again without that statement, so that the strategies behind it are found (`left_by_exit` lists the statements). A program that
  ends itself in its own file, by argparse or by a test runner, ends as before.
- What surrounded a backtrader, backtesting.py or vectorbt program on its author's machine (`quantrolean_shims/surroundings.py`; test:
  `tests/PythonShims/test_surroundings.py`): [ENV-KEYS] an account's key, token, name or address that the program reads with
  `os.environ["..."]` is "0" where it is not set (`environment_keys` lists them; `os.environ.get` still says None, other names still raise);
  [FORGOTTEN-IMPORTS] `bt`, `np`, `pd` and the like that the file uses and never imports are there (`forgotten_imports`);
  [NO-WINDOWS] `matplotlib.use("Qt5Agg")` opens nothing. The settings files of its repository come with `--data` [SETTINGS-FILES]
  (`runner_common.settings_files` names the layout of that folder; `settings` lists what was laid out).
- [PARAMETER-FILE] A freqtrade strategy's own file of values: `MyStrategy.json` beside `MyStrategy.py`, written by an optimisation, goes before the
  values in the program - parameters of every space, `minimal_roi`, stop loss, trailing stop - when it names the strategy (`run_freqtrade.py --data`,
  `parameters_file` in the result). Test: `tests/PythonShims/test_parameter_file.py`.
- [RENAMED-PLATFORM] A strategy for a copy of freqtrade under another name (`from coingro.strategy import IStrategy`) gets this package's freqtrade
  under that name, module by module (`renamed.py`, `renamed_platform` in the result). Test: `tests/PythonShims/test_renamed_platform.py`.
- [RENAMED-BACKTESTING] The same for a copy of backtesting.py (`from synapse.backtesting import Strategy`): `<name>.backtesting`, `.lib` and `.test` are
  this package's, the modules around them (stops, sizes) come from the repository's folder of that name. Its classes that test many markets, optimise or walk
  forward run the strategy once with the settings they are given; an indicator may be given as finished values, and `data.ta` is pandas_ta.
- [OWN-LIST] a backtrader strategy that asks a list with the names of the author's markets for a feed's place or walks along it
  (`self.stocks.index(name)`, `range(len(stocks))`) finds the names of the feeds of its run in that list (`own_list`); a list of more
  than one market gets three. Test of both: `tests/PythonShims/test_class_runs.py`.
- [CLASS-RUNS] in a vectorbt file the methods of its own classes that reach a Portfolio come after those functions
  (`quantrolean_shims/plans.py`): the object is made with the same values, a configuration class or dataclass of the author's with
  its defaults [OWN-CONFIG], `params` / `config` from the one dictionary of settings the file defines [OWN-PARAMS], `entries`
  and `exits` from the file's own signal functions, the first four that give them [OWN-SIGNALS], or else from the strategy
  modules of its repository [REPO-SIGNALS]; settings that are only read with a default (`params.get("fast", 20)`) are an
  empty dictionary [OWN-DEFAULTS]; a function that takes the name of a strategy runs with each name the file knows
  [EACH-CHOICE], one that takes a signal function with each of the file's [OWN-FUNCTIONS]; an engine that takes a
  strategy object runs with each strategy class of its repository that needs no other value, at most forty, and each result
  names the call that made it (`made_by`) [OWN-STRATEGY]; the bars have
  lower-case columns where the file writes them so [COLUMN-CASE]. What needs any other value is skipped and listed with the names
  it lacks: no strategy value is invented.
- [PRICE-CLIENTS] the price calls of python-binance, MetaTrader5, openalgo (with its `ta` helpers), alpaca, akshare, tushare,
  baostock, pandas_datareader, yahoo_fin, openbb, polygon, tvDatafeed and alpha_vantage answer with corpus bars in the shape of the client's documentation
  (`quantrolean_shims/clients.py`; the result's `price_clients`); their orders and accounts stay placeholders.
- [QUIET-MODULES] missing packages that only show, log or repeat something (streamlit, plotly, structlog, seaborn, tenacity,
  retrying, IPython ...) answer every use; a streamlit page runs with the values its widgets start with and with the button pressed
  that starts the run (`quantrolean_shims/quiet.py`; the result's `quiet_modules`).
- [ONE-PROCESS] pools of processes run in the worker's own process, multiprocessing.Value and Array are plain objects there,
  and [ASKED-ARGS] command line arguments a script demands are filled by name (symbol, dates, time frame, cash, a price file, an output folder; `quantrolean_shims/oneprocess.py`).
  Test of these five: `tests/PythonShims/test_class_runs.py`.
- [AUTHOR-DATES] the dates by which a script cuts its data - a start and an end, a train and a test part - move onto
  the bars it gets, in proportion (`quantrolean_shims/dates.py`; the result's `dates_moved`; test:
  `tests/PythonShims/test_dates.py`).

`backtrader` also has a few names of a widely copied fork that scripts import and backtrader itself lacks
([FORK-NAMES]: `ComminfoFuturesPercent`, `backtrader.utils.load_data`), written from how those scripts use them. Test
of all of this: `tests/PythonShims/test_price_files.py`; of the named feeds and `--charts`:
`tests/PythonShims/test_charts.py`.

`--trades` adds the trade
list to each result (one row per trade with its direction and size: backtrader open, close, data, average entry
price, net pnl, bars, direction, largest size, average exit price, commission, units in, number of adding fills, the
first 50 adding fills as [time, units, price] - size, prices and units from the trade's
fills, which come with the orders, because backtrader reports a trade only when it opens and when it closes, never
when a fill adds to it or reduces it [TRADE-FILLS]; the adding fills show a position that grows against the price,
which its largest size alone does not [ADD-FILLS]; a trade that backtrader reopens (it takes the last, closed trade
of a data for the next fill) is one row per closed pass, with that pass's own net pnl and commission
[REOPENED-TRADE], and a result whose trades went through 0 in one update - strategies sharing one data's position -
counts them in `crossed_zero` [CROSSED-ZERO]; freqtrade open, close, direction,
open and close rate, net profit, exit reason, pair, amount entered, filled entries and exits, the entry fills;
backtesting.py and vectorbt their own trade tables), `--equity` writes the daily equity of each result beside it (`equity_<n>.csv`, date_utc,equity:
the equity at the last step of each UTC day). A backtrader result whose run read a bar behind the one it read at
carries `future_reads` (count, distinct bars, the first read) [FUTURE-READ]: backtrader reads array[idx + ago], so a
position before the first bar counts from the end of a preloaded series - `high[-60]` on the 60th bar is the LAST bar
of the test window. The engine reads the same; the count marks a result built on bars the strategy could not know live.
`opening_reads` (line name: count) does it for a run with cheat-on-open or cheat timers [OPEN-READ]: there the feeds already
show the new bar, whose high, low, close and volume are not known at its open - nor is a line the script computed from them.
`quantrolean_shims/run_nautilus.py` (same arguments) runs each nautilus_trader Strategy subclass of a file in a
BacktestEngine of its own: the instruments are those the file writes out as ids (else one from its words), the config
keeps its defaults and takes the constant values of the file's own calls of the config and strategy classes, the
data are four quote ticks per corpus bar at the smallest bar step the strategy subscribes to, plus trade ticks and the
external bars it subscribes to, and trades and equity come from the order fills; details in its docstring
([FILE-INSTRUMENTS], [CONFIG-BY-USE], [FILE-CONFIG], [TEXT-BAR-TYPE], [NAUT-DATA], [NAUT-FILLS],
[RELATIVE-IMPORTS]). A program that takes a class from a module where another release has it finds it [OTHER-PLACES], a method or
constant under the name of another release too [OTHER-NAMES], and may call what older releases let it call [OLDER-CALLS]; its config
may be a dataclass of its own [PLAIN-CONFIG]; one that fails only in its `on_stop` keeps its trades [STOP-ERROR]; a config field
nobody gives a value gets the one another collected file writes (`--calls`, a list made by `tools/BotCorpus/config_calls.py`)
[OTHER-CALLS] or, for the size of an order, 10000 worth of the instrument [PLAIN-SIZE]; a strategy that reads quotes and no bars has
minutes [QUOTES-ONLY]; one whose orders are refused runs again without the instrument's and the account's limits [ENOUGH-MARGIN], one whose size rounds to
nothing with an instrument that trades in millionths [FINER-SIZES]. With
`QL_NAUT_REFERENCE` set to the site folder of an original nautilus_trader install it runs
the original instead.
`quantrolean_shims/run_zipline.py` (same arguments) writes one bundle "quantrolean" from the corpus 1-minute bars
on the XNYS sessions (daily bars of the whole window, minute bars of its end), replaces `zipline.run_algorithm` so
that a file's own call runs on that bundle, and takes trades and equity from the performance frame; with
`QL_ZIP_REFERENCE` set to the site folder of an original zipline-reloaded install it runs the original instead, and
with `QL_ZIP_SITE` the shim runs on that site's other packages, so the two runs differ in zipline only (details in
its docstring: [ZIP-ASSETS], [ZIP-BARS], [ZIP-RUNS], [ZIP-FILLS]).
On QuantroLean's engine (not with `QL_ZIP_REFERENCE`) it also runs what was never a Python module of today's zipline:
pages of quantopian.com, where the platform's names stand without an import (`old_zipline.py` [SCRIPT-NAMES], [OLD-API]),
with the page's own imports, share universes and estimated company sizes (`quantopian_names.py` [SHARE-UNIVERSE],
[COMPANY-FIGURES]: the corpus has no balance sheets, any other figure stops the run with its name), sources written for
Python 2 (`python2.py` [PAGE-PYTHON2]), and algorithms of Blueshift, pylivetrader, RustyBT and pipeline_live, whose API is
zipline's under another package name (`zipline_relatives.py` [RELATIVES], bars of other frequencies [MORE-FREQUENCIES], the calendar packages [CALENDARS]).
The corpus has no chains of futures contracts: a future is the market that stands for its root, with a multiplier of 1
([CFD-FUTURES]). An algorithm of currency pairs alone runs on their day, 17:00 to 17:00 New York, one of coins alone on every
day of the week in UTC ([THEIR-DAY]).
What a file took from these layers is listed in its result (`old_api`). `--prepare-daily <npz>` writes the session bars
of all shares once, `--daily <npz>` reads them; `--libs <folder>` holds packages a file imports.
`quantrolean_shims/run_jesse.py` (same arguments, plus `--timeframe`, default 4h, and `--days`) runs each jesse
Strategy subclass of a file through `jesse.research.backtest` on one route (Binance Perpetual Futures, the file's
crypto symbol as `<BASE>-USDT`, starting balance 10000, leverage 1, or 10 or 100 where an order needs it [ENOUGH-MARGIN]) with the corpus 1-minute bars as candles and data
routes for the other timeframes the file asks `get_candles` for; the equity drawdown is measured by replaying the
trades' executed orders on the 1-minute bars (details in its docstring: [JESSE-ROUTE], [JESSE-DATA-ROUTES],
[JESSE-CANDLES], [JESSE-EQUITY-DD]); with `QL_JESSE_REFERENCE` set to the site folder of an original jesse install
it runs the original instead. Strategies in the words of an older jesse (`self.capital`, `prepare`,
`on_close_position(self, order)`, a fee in the place of the precision, `jesse.services.selectors`) run too:
`older_jesse.py` [OLDER-JESSE], test `tests/PythonShims/test_older_jesse.py`.
`quantrolean_shims/run_hummingbot.py` (same arguments, plus `--days`, default 7) runs a hummingbot script as
hummingbot's loader picks its class, with a config class built with its defaults: a `MockPaperExchange` for every
connector of its markets, the corpus 1-minute bars as a 15 s clock along each bar's path, candles feeds filled from
the same bars, one event loop on the backtest clock, and `time.time()` returning the clock's time while the script
runs (details in its docstring: [HB-SCRIPT], [HB-PAPER], [HB-PRICES], [HB-CANDLES], [HB-LOOP], [HB-DATA-TIME]);
with `QL_HB_REFERENCE` set to the folder of an original hummingbot build it runs the original instead. A file that holds
a controller and no script runs under a script that starts it with its defaults ([CONTROLLER], [OLD-COMPONENTS]; the names of the last versions
before 2.0 lead to today's modules [MOVED-COMPONENTS]). A setting that hummingbot asks its user for is answered (binance_perpetual, BTC-USDT ...) and
named in `asked` [ASKED]. The
barriers of the executors are tested against a calculation of their own over the same prices:
`tests/PythonShims/test_hummingbot.py`.
Three more libraries whose strategies need no package of their own here - the workers put stand-ins under the libraries'
import paths, written after the public documentation:
- `quantrolean_shims/run_vnpy.py` (`vnpy_names.py`): vn.py CTA strategies of all versions (`vnpy_ctastrategy`,
  `vnpy.app.cta_strategy`, `vnpy.trader.app.ctaStrategy` with its camelCase names) and of copies of vn.py under other package
  names [FORKS], on the one-minute bars of `--markets`, with vn.py's rules for limit and stop orders on bars [VNPY-FILLS],
  the exchange's local time [SESSION-TIME] and the settings the file's own backtest gives its class [OWN-SETTINGS]. A class that
  sends no order from its bars runs once more on four ticks a minute made from them [TICKS-OF-BARS], and the event engine's
  timer strikes once a second of their time [TIMER]. A repository that carries a changed copy of vn.py keeps what it added: its
  classes and methods beside the framework's come from its own files [KEPT-NAMES], its words for direction and status become the
  engine's [OWN-WORDS] (`lent_methods`, `own_words`, `copies_without`, `copies_that_fail` in the result).
- `quantrolean_shims/run_pyalgotrade.py` (`pyalgotrade_names.py`): PyAlgoTrade strategies on the bars of the instruments their
  feeds name; day orders end with the next daily bar [ONE-DAY-ORDERS], a market above 500 is handed out divided by a power of
  ten [SHARE-PRICES], a text that compares a series' None as Python 2 did runs again in that order [NONE-FIRST].
- `quantrolean_shims/run_lumibot.py` (`lumibot_names.py`): Lumibot strategies, whether the file starts a backtest or a live
  trader; an iteration sees the bars that ended before it and trades at the open of the bar that begins [AT-THE-OPEN], brackets
  and trailing stops walk the bars that follow. Strategies that read news with a language model or trade options have no
  data here (`classify.py`: kinds `news-model`, `options`).
- `tqsdk_names.py` and `run_tqsdk.py`: programs for TqSdk (Chinese futures), endless loops around `api.wait_update()`. The market
  gives two moments a minute, its opening and its close; a program that looks at nothing but the start of a new candle meets that
  moment alone [QUIET-STEPS], one too slow for `--time-limit` gets longer steps [TQ-STEPS]. The first contract a program names is
  the market of the run, further products take the other markets [OTHER-CONTRACTS]; prices, tick and size are those of the
  author's product, so that sums and stops in points mean what they meant [AUTHOR-SCALE], and the trades come back in the
  market's own prices. Market orders fill at the last price, resting ones when a later minute trades beyond theirs [TQ-FILLS]. The
  time is the market's own as if it were Beijing's, a trading day begins at 17:00 New York (coins 00:00 UTC) [SESSION-TIME].
  Coroutines, `TargetPosTask`, notes of changes and the former `klines[-1]` work; several folders in `--bars` are joined, the
  oldest first.
Tests: `tests/PythonShims/test_vnpy.py`, `test_pyalgotrade.py`, `test_lumibot.py`, `test_tqsdk.py`.

Portfolios of funds and shares: the packages `bt` (strategies as stacks of algos, strategies inside strategies, `bt.run` and its
report) and `ffn` (figures and weights), written from their public documentation. Fixed income, hedges and the risk algos are not
there (`NotImplementedError`). `quantrolean_shims/run_bt.py` runs a script on daily corpus bars; every Backtest it runs is a
result, its trades are those of every holding, each sale against the oldest units bought. A strategy the script only builds runs over
eight funds [OWN-TABLE]; price files and simple database queries of closes are answered with a table, one column for each ticker
[PRICE-TABLE]. Test: `tests/PythonShims/test_bt.py`.

JavaScript strategies run in Node.js (20 or later), started by a Python worker; `quantrolean_shims/js` holds that side:
- `host.js` gives the file a context of its own without process, disk or network (Node's permission model behind it), the
  time of the bars and repeating random numbers; `small.js` has the part of lodash, moment and mathjs that strategies use.
- `ta.js` computes indicators as whole columns under the option and result names of TA-Lib and of Tulip Indicators.
- `gekko.js` and `run_gekko.py`: trading methods for Gekko on every pair of `--markets` and `--timeframes`. An advice trades at
  the close of its candle; each run is told as "spot" ('short' = flat) and with the sale as well [BOTH-SIDES]. Settings come
  from the method's `.toml`, its section of the repository's `sample-config.js`, Gekko's sample values or the name of the
  setting [OWN-SETTINGS]; a method that gives no advice with its repository's indicators runs again with the platform's
  [PLATFORM-INDICATORS]. A file `indicators/MACD.js` that holds a trading method is not the indicator of that name
  [A-METHOD]. Modules that write to somebody outside (request, twilio) take the message and never answer [TELLS]; joi gives
  settings their form's own values. `core/candleBatcher` makes wider candles out of those written to it; a method that wants
  one-minute candles for it gets them with `--timeframes 1m`, and reads the candle size of its chart.
  `nets.js` answers for the packages of neural networks such methods ask for (convnetjs, synaptic, neataptic): written from their
  documentation, the weights begin with random numbers of their own. `--seed N` begins with others, so that a result can be told
  from its luck; `--nets mended` counts an input or a target that is not there as zero instead of losing the net to it.
- `zenbot.js` and `run_zenbot.py`: Zenbot strategies, with the same worker: the period their `getOptions()` names (`own`) beside
  `--timeframes`, the options' defaults, `s.signal` traded at the close of its candle, the library functions of the repository
  or, without one, those of `zenbot.js` [OWN-LIBRARY]. The nets of `nets.js` learn here too; `cluster` is the one worker.
- `fmz.js` and `run_fmz.py`: programs for the FMZ platform (formerly BotVS), pages of its public collection or bare files. The
  program is an endless loop; the time that passes in `Sleep()` is that of the minute bars [SLEEP-A-BAR]. Market orders fill at
  the last price, resting ones when a later minute trades beyond their price [RESTING-ORDERS]; futures exchanges know directions
  and contracts [CONTRACTS]. A function given a pair answers for that market, `GetMarkets()` names the markets of the run and
  their contracts [BY-SYMBOL]. The page's table of arguments gives the program its settings [PAGE-ARGUMENTS], with a fourth column
  for their kind as they are [ARGUMENT-TYPE]. A program too slow
  for `--time-limit` runs again with longer steps [COARSER], one that needs coins to sell gets a run with some [WITH-STOCK].
- `fmz_names.py` and `run_fmz_python.py`: the pages of the same collection whose source is Python, with the same exchanges, fills
  and arguments, on the clock and in the host of the MetaTrader programs (`simclock.py`, `run_mt5_python.py`); a program too slow
  for `--time-limit` takes longer steps from then on.
- `jsrun.py` starts Node.js for the JavaScript platforms and the Lua one.
Tests: `tests/PythonShims/test_gekko.py`, `test_zenbot.py`, `test_fmz.py`, `test_fmz_python.py`.

Lua strategies of the Indicore platform (FXCM Trading Station, Marketscope) run in the same Node.js, without a Lua of their own:
- `lua.js` translates Lua 5.1 to JavaScript and holds its libraries. Every value nil can be is `undefined`, several results are a `Ret`,
  objects of the platform derive from `Host`; an error names the line of the Lua file. `goto` is known for a label at the end of a block.
- `indicore_streams.js`: dates (days since 30 December 1899 on the clock of New York, a trading day from 17:00), candles of any size,
  streams and `mathex`. A stream answers 0 where nothing was written, an index below zero counts from the end (`NOW` is -1).
- `indicore_indicators.js`: indicators written in Lua, with streams, candles or bars of their own, and those that came with the platform,
  written here from their usual definitions. A stream tells the indicators that read it from where on it has changed.
- `indicore_account.js`: markets, trades, orders and the trading tables. An order is carried out when the call that sent it has returned.
- `indicore.js`: `core`, `core.host`, `terminal`, `helper.lua` and the run on bid and ask minutes.
- `run_indicore.py` is the worker: `--indicators` names a folder with the Lua indicators the strategies ask for by name (of several with one
  name the one is taken that fits the call), `--timeframes own,H1` the periods, `--markets` the instruments. The account, the leave to
  trade and the instrument are filled in as a user would; everything else keeps the author's value, but for strategies that come with
  "no action" for all of their signals: they run once for each pair of opposite signals [EACH-CHOICE]. Drawings, mails and requests to the
  net are accepted and dropped.
Tests: `tests/PythonShims/test_indicore.py`.

Java strategies run in a Java process of their own, started by a Python worker; `quantrolean_shims/java` holds that side. It needs a
JDK 17 to 23 (`javac` compiles the strategy; those versions still have the security policy that keeps it from files, network and
other programs).
- `javarun.py` lays the strategy and the files of its repository out by package, compiles them and starts them; calls that ask the
  machine for the time ask the time of the bars [RUN-CLOCK].
- `java/host` (package `qljava`): the minutes and calendar of a market, bars of any size, orders and fills, the result.
- `java/motivewave` and `run_motivewave.py`: strategies for MotiveWave's study interface on every pair of `--markets` and
  `--timeframes`. The first bars are history, then the strategy is activated; a market order gets the next quote, stops and limits
  fill at their price or where the market jumps over them. A strategy that reads volume runs on the markets of `--volume-bars`
  [VOLUME-BARS]. The look of a study (paths, markers, menus) is accepted and dropped; volume profiles and the order book are not there.
- `java/jforex` and `run_jforex.py`: strategies for JForex (`IStrategy`), run on bid and ask minutes as the market of their own fields
  (`--markets OWN`) or any other. `java/jforex/com/dukascopy` holds the interfaces and value types, `java/jforex/qljava/jforex` what is
  behind them: feeds of time, range, renko and tick bars, the indicators, orders with their messages, the account. An order gets the
  quote of the moment, stops, limits and targets their price when a minute passes it and the first quote beyond when it jumps.
  What this reckons in its own way: the alligator's lines are not shifted; the spans of the Ichimoku stand at the bar they are drawn
  under and the Chikou is the bar's own close; the SMI is Blau's; pivots come from the bar before; bars of less than a minute and of
  a few ticks are bars of a minute [COARSER]; an indicator reckoned on a smaller base period has one value for every bar of the
  larger [BASE-PERIOD]; MAMA, the Hilbert indicators, point and figure, kagi and line break
  are not made and say so; compiled indicators (.jfx) are not
  loaded; leverage is 1:100. A day of a currency ends at 17:00 New York. The program's clock is GMT.
- `java/ta4j`, `run_ta4j.py` and `javaplain.py`: strategies made with the library ta4j (a library, not a platform: a program makes a
  strategy from a series of bars). `--libs` is a folder with the library's own sources, one subfolder for each version; they are not
  part of this repository (MIT licence, github.com/ta4j/ta4j). The worker finds what makes strategies in a file - methods that return
  one, classes that are one, methods that make one and keep it [CAUGHT] -, picks the version the source was written for
  [LIBRARY-VERSION], gives a method the numbers its own repository calls it with [MAKERS] and lets the series grow bar by bar: a
  strategy never sees a bar that has not ended, what it asks for at a bar's end is filled at the open of the next minute
  [GROWING-SERIES]. Most of these files lie in services that lean on frameworks nobody has here. `javaplain.py` writes the members
  Lombok would write, fills the fields a framework would fill [GIVEN], reads message definitions (.proto), and takes out, statement by statement, what does not compile
  [WITHOUT-ITS-SURROUNDINGS]; `left_out` of the result names it. A strategy buys unless its name or its record says that it sells
  short.
- `java/libraries`: small stand-ins for the libraries such programs name (logging, joda.time, spreadsheets, XML, mail that goes
  nowhere, repositories of Spring Data that a run answers from memory), written from their public use. A platform takes them by `LIBRARIES` in `javarun.py`.
- `qljava.Slips`: calls that would open a window, change the machine or write to the author's own folders. A dialog is answered at
  once, a file of the author's disk lies in the folder of the run [OWN-DISK], a window is one nobody sees [NO-WINDOWS]. An import nobody uses is left out
  [UNUSED-IMPORTS].
Tests: `tests/PythonShims/test_motivewave.py`, `test_jforex.py`, `test_ta4j.py` (the last one runs its programs when
`QUANTROLEAN_TA4J` names the folder of the library's versions).

Catalyst (Enigma's zipline for coins) has a small engine of its own, `catalyst_names.py`, run by `run_catalyst.py`: minutes around the clock, UTC
days, an order at the next bar's close, `data.history` on the clock with the bar so far, one asset or several. A pair of two coins is played as the dollar
market of the first and listed as substituted. Pipelines and an exchange's own data are not there. Test: `tests/PythonShims/test_catalyst.py`.

thinkScript, the language of thinkorswim's charts, is read by `thinkscript.py` and run by `run_thinkscript.py`. A strategy is worked out at the
end of every bar: whole rows at once where it can be, one bar at a time for values that refer to themselves or hang on the position. The studies
it names (RSI, MACD, Ichimoku ... ) are in `thinkscript_studies.txt`, written in the same language in formulas of our own. The platform's own
report books an order at the price the script asks for, even one that has passed, shows a day's close to the hours of that day, and lets a
condition read the next bar; here an order gets the next bar's open [NEXT-OPEN], a larger period is the day so far [CLOSED-BARS], and what a bar
ahead tells is known a bar later [KNOWN-LATER]; `asked_bp` of a result tells how much better the asked prices were. What is not there (implied
volatility, earnings dates, company figures, zigzags that change afterwards) is refused by name where the strategy comes to ask for it.
Test: `tests/PythonShims/test_thinkscript.py`.

Scripts in R that describe a strategy for quantstrat are read by `rlang.py` (the language), `rlibrary.py` (time series, the usual functions,
the indicators) and `quantstrat.py` (indicators, signals, rules, the order book, sizes, rebalancing) and run by `run_quantstrat.py`; no R is needed. All
of it is written from the packages' manual pages, none of their code is part of this repository. An order is looked at from the next bar on,
a market order gets that bar's close, or its open where the rule prefers it. Where the original's report is kinder than a market, the order gets
less, and the result says so (`stricter`): a stop the market opens beyond is filled at the open [GAP-FILL], never at the high or low a rule
prefers [NO-HIGH-FILL], and on bars of a week or more a market order gets the open [LONG-BARS]; a size function that asks for a position limit nobody
has set takes one order as the limit [NO-LIMIT]. The years a script asks its source for do not count, it gets
every bar there is [ALL-BARS]. A search over parameters is one run with the values as written, or the middle of each range where these make no
trade [PARAMSETS]; a strategy the script describes and never applies is applied here (`applied_here`), one inside a function nobody calls is called
[UNCALLED]. Indicators that read bars to come (zigzags, centred windows) and models fitted to the whole series are refused by name.
A statement that fails is skipped, as at a console (`skipped`). Files a script reads from its repository and functions of packages it loads come from
`--data` [R-FILES]; they are not part of this repository. Test: `tests/PythonShims/test_quantstrat.py`.

QSTrader has a small engine of its own, `qstrader_names.py`, run by `run_qstrader.py`, for both forms of the package: strategies that get one
bar event after the other and put signals into a queue, and alpha models whose weights a session rebalances to. An order made of a bar's
close is filled at the open of that market's next bar [NEXT-OPEN]; a script's dates do not cut the prices [ALL-BARS]; a data handler tells nothing
later than the session's time [KNOWN-ONLY]. A file that runs no backtest gets its functions called or its strategies built, with arguments by
name (`called`, `filled`), and one that trades a single market runs on every market of `--markets` [EVERY-MARKET]. Sentiment scores and
trained models are not there. Test: `tests/PythonShims/test_qstrader.py`.

PyBroker has a small engine of its own as well, `pybroker_names.py`, run by `run_pybroker.py`: contexts, indicators, models, rotation, stops and
position sizes as its public guide tells them. An order without a price of its own is filled at the open of its bar, not in the middle of its
range [MARKET-FILL]; a stop beyond the open is filled at the open [GAP-FILL]; an indicator that tells something else once later bars are known is
worked out again from the bars so far and named in `saw_ahead` [AS-OF]; a walkforward trains each window's models on the bars before it [WALK].
`optimize` runs the defaults once. A file that runs no backtest gets its functions called with what they ask for (`called`, `filled`,
`prepared`), one that trades a single market runs on every market of `--markets` [EVERY-MARKET], and prices a script draws itself are replaced
or marked `own_prices` [OWN-NUMBERS]. Test: `tests/PythonShims/test_pybroker.py`.

Strategies of Chinese platforms run in `run_china.py`, on one market, day and account (`china.py`) that each platform's names are laid over:
JoinQuant (`joinquant_names.py`: `initialize`, `handle_data`, `run_daily`, `order_target_value`, `attribute_history`, `get_fundamentals` ..., with the
studies of `jqlib` and the cleaners of `jqfactor` in `china_studies.py`, the filters, stops and sizes of `kuanke.wizard` and the portfolio optimizer in
`wizard_names.py`), RiceQuant or rqalpha (`ricequant_names.py`: `init`, `handle_bar`, `scheduler`,
`history_bars`, `run_func` ...), MyQuant (`myquant_names.py`: `schedule`, `subscribe`, `on_bar`, `history_n`, `order_target_percent` ... of `gm.api`), QMT
(`qmt_names.py`: `handlebar`, `ContextInfo`, `passorder`, `get_trade_detail_data` ...), PTrade (`ptrade_names.py`: `before_trading_start`,
`handle_data(context, data)`, `get_history`, `get_snapshot`, `check_limit` ...; on days once at the close [AT-THE-CLOSE], on minutes where the text asks for them [FREQUENCY]) and SuperMind (`supermind_names.py`: `mindgo_api`, a daily `handle_bar`
at the open with the history until yesterday [OPEN-OF-THE-DAY]). The clock shows Shanghai's session and the prices are those of a New York session [CHINESE-DAY]; a code stands for a share,
an index or a fund of the bar folder [CODES]; what was bought today is sold tomorrow, funds on foreign markets, gold and bonds aside [T+1]; today's bar goes as
far as the day has come [NO-LOOK-AHEAD]. A company's market value is estimated from its turnover; any other figure of a balance sheet ends the run with the
status `refused` and its name [COMPANY-FIGURES]. A strategy that needs more history than `--lead` sessions starts when
it is there [LATER-START]; the computer's clock is that of the run (`china_clock.py`) [COMPUTER-CLOCK], and the platform's days still have the type `datetime.date` [SAME-CLASS]; a file that says GBK and holds UTF-8 is read as what it is [SAID-ENCODING]; all shares together are spread over the four boards by name [BOARDS].
`run_quarterly` runs at the n-th session of the quarter, and a planned function gets the context alone where its other arguments have values of their own.
`import MyTT` without a copy beside the strategy gives `mytt.py`, the usual charting functions on arrays (test: `tests/PythonShims/test_mytt.py`). Test: `tests/PythonShims/test_china.py`. A program on QMT's client `xtquant` runs in `run_exchange_python.py`.

Scripts in NTSL, the language of Nelogica's Profit (Brazil), run in `run_ntsl.py`: `ntsl.py` makes Python of each script of a file that sends orders (English and
Portuguese words, several scripts in one file, code blocks of a document), `ntsl_studies.py` holds the indicators, `ntsl_market.py` the bars with the clock of Sao
Paulo and the orders: they are good for the next bar alone, an entry's bar runs the code once more for its exits [RUN-AGAIN], an order against the position only
closes it [LEAVING], the largest position is the largest size one entry asked for [ONE-SIZE]. A market is shown at the price level of the index or dollar future the
scripts are written for (`--level`), so that 200 points are what their author meant; the trades are given in the market's own prices [BRAZIL]. With `--minute-way` prices
walk through the 1-minute bars of a bar instead of from its low to its high in one go, as Profit's own backtest does: on the bar alone a breakout runs straight on to the
high, so a stop close behind the entry is hardly ever met. A script on hourly NAS100 bars made 1655.8 points in two years that way and 24.7 by the minutes [MINUTE-WAY]. With `--sides <folder>`
(`<market>_1m.sides.npz`) a script sees the contracts bought and sold at market and the number of trades of a bar [BY-SIDE]. The order book, the volume at a price and
brokers' balances are not in price bars: a script that asks for them ends with the word it used. Test: `tests/PythonShims/test_ntsl.py`.

Strategies in the Chinese formula languages - Wenhua's My language, FMZ's edition of it, Tongdaxin's `ENTERLONG` formulas - run in `run_formula.py`: `formula.py`
makes one Python function of a formula (bare text, a page of FMZ with its table of arguments, code blocks of a document), `formula_studies.py` holds the languages'
functions, `formula_market.py` the bars, their clock and the fills. A formula is reckoned at the close of a bar and filled at the next open [BAR-CLOSE], one with
`MULTSIG` every minute on the bar as far as it has come [MULTSIG]; with `AUTOFILTER` openings and closings take turns [AUTOFILTER]. Lots are given as parts of the first
order [CONSTANT-MONEY]. A formula that looks at the clock gets a day's session that shows 09:00 to 15:00 [CHINESE-DAY]. Functions that change bars that are over
[NO-LOOK-AHEAD] and figures that are not in price bars [NOT-IN-BARS] end the run with their name; a parameter without a value in the text gets the one of the page's
table, of a comment or a usual one, and the result says which [ASKED]. Scripts of TradeBlazer (`Params`, `Vars`, `Begin` ... `End`) run in the same worker
(`tradeblazer.py`): every minute on the bar as far as it has come, from the values the series had when the bar began [MINUTES], filled at the close of the minute that sent
the order, whatever price it names [AT-MARKET]. Test: `tests/PythonShims/test_formula.py`.

Trading systems of the Quantiacs toolbox (`mySettings` and `myTradingSystem`) run in `run_quantiacs.py`, which brings its own module `quantiacsToolbox`: daily tables of all markets of
the system, weights decided on a day's close and held from the next open [NEXT-OPEN] as shares of the starting capital [CONSTANT-CAPITAL]. The futures are the markets of the bar folder that
follow the same thing [MARKETS]; what has no candles is left out or, for a system that counts on its columns, given a relative. Open interest and economic series are refused
[NO-SUCH-SERIES]. Test: `tests/PythonShims/test_quantiacs.py`.

Programs that test their strategy by themselves, without any engine - prices into a pandas table, a column with the position, times the returns, or a loop over the rows with a list of
trades - run in `run_plain.py`. `plain_tables.py` finds the position in the tables, series and lists of the program and of its functions when they return [ON-RETURN]: a column is the
position if another one is it times a return, which also says over which bar it was held [CHECKED]; without such a result the names of the columns decide. It is filled at the next open
[NEXT-OPEN], once for each market in place of the program's own ticker [ONE-MARKET]. Results that gain are tested again on prices that change after one of their orders [CUT-TEST]: what
knew the bar it traded is held a bar later, what read further ahead is refused. A program that stops with yfinance's columns of one level runs once more
with those of two, as its later versions have them for one ticker too, and the other way round [TWO-LEVELS]. `hmmlearn` (`hidden_states.py`, its GaussianHMM) and
`stocktrends` (`indicator_packages.py`, its Renko bricks) are written anew from their guides [LESSER-PACKAGES]. Tests: `tests/PythonShims/test_plain.py`, `test_hidden_states.py`.

Bots of Trality (`@schedule` handlers, `order_market_value`, `query_open_position_by_symbol`, `OrderScope`) and programs on blankly (`Strategy.add_price_event`, `state.interface`) run in
`run_handlers.py`, with the words in `trality_names.py` and `blankly_names.py`. A handler is called at the close of every candle it asked for, sees closed candles only, and
`minutebook.py` fills its orders on minutes: a market order at the open of the next minute [NEXT-OPEN], a stop or trailing stop before a target where one minute reached both
[WORSE-FIRST], and the first of two orders that cancel each other ends the other. The bot runs on its own symbols first and then, if it treats every symbol by itself, on each market
alone [OWN-THEN-ALONE]; an error in a handler ends that call, not the bot [STUMBLES]. Test: `tests/PythonShims/test_handlers.py`.
Strategies for QuantDinger's Strategy API V2 (`context.set_universe`, `handle_data`, `order_target_percent`) run in the same worker with `quantdinger_names.py`: every timeframe ends
with its last closed candle [CLOSED-CANDLES], parameters come from the `# @param` lines [PARAMETERS], and stops, targets, trails that wake up, partial exits and time limits given with
an order wait on the minutes from its fill on [PROTECTION]. The account may be short; pools, factors and company figures are not there [NOT-HERE].

The investing algorithm framework has `investing_names.py`, run by `run_investing_framework.py`: a strategy with its data sources, schedule,
position sizes, stops, targets, scaling rules and cooldowns, in every form its versions gave it (`run_strategy`, `generate_signals`,
`generate_signal_series`, `generate_buy_signals`, `apply_strategy`, signal cards, pipelines over many symbols). It is shown closed bars only, from
the bar on at which every source has its warm-up [WARM-UP]; signals and market orders fill at the open of the next bar [NEXT-OPEN], a limit order
waits until the price is there, stops and targets beyond the open fill at the open [GAP-FILL]. Signals that come as whole series are read once and
asked again on bars cut short; where the two differ the strategy is asked bar by bar and named in `saw_ahead` [SERIES-FIRST]. A file that runs no
backtest gets its application's strategies or its strategy classes run (`called`, `filled`), and one that trades a single market runs on every
market of `--markets` [EVERY-MARKET]. `indicator_packages.py` stands in for the packages `tulipy`, `pyindicators`, `pyti` and `stocktrends` such files import. Test:
`tests/PythonShims/test_investing_framework.py`.

OctoBot has `octobot_names.py`, run by `run_octobot.py`: every technical and real-time evaluator of a file is asked at the close of each bar for its
note from -1 (buy) to 1 (sell), and the note trades on its own [ONE-EVALUATOR] with the thresholds the platform's daily trading mode publishes, at a
risk of a half: long below -0.15, short from 0.15 on, the state before in between; fills are at the open of the next bar [NEXT-OPEN]. An evaluator
that answers with weights buys each dip with a share of the money left and sells at the price of the weight, without a stop (`adds`) [DIPS]; one that
answers yes or no confirms others and does not trade [CONFIRMATION]. The helpers such files import from `tentacles.Evaluator.Util` and the settings
the platform publishes are read from a folder given with `--libs` (`tentacles/Evaluator/Util/*.py`, `config/<Evaluator>.json`). Test:
`tests/PythonShims/test_octobot.py`.

`run_freqtrade.py --lookahead N` checks every class that traded for look-ahead: the strategy is analyzed again on N
cut-off data sets (the candles up to the cut, every other timeframe with the candles closed by then) and each signal
column of every candle up to the cut must equal the full run's; the result's `lookahead` names the cuts and candles
that differ (a signal the backtest had and a live bot would not have - `scipy.signal.argrelextrema`, `shift(-n)`,
`np.gradient`, a value of the whole frame such as `iloc[-1]`). The cuts end on candles of the full run, shared out
evenly over each signal column's candles and the candles without a signal ([SIGNAL-CUTS]): a one-candle look-ahead
changes only the cut's last candle, so a cut elsewhere would not see it. `state_differs` names the plain values the
strategy keeps on itself after populate_* that differ between a cut and the full run ([STATE-LOOKAHEAD]: the
backtest analyzes once, so a callback that reads such a value reads the run end's value at every trade).
`run_freqtrade.py --detail 1m` checks the exits on the 1-minute candles inside each candle of the strategy
([MINUTE-EXITS] in `freqtrade_engine.py`; the original's `--timeframe-detail` serves the same purpose): on one coarse
candle a trailing stop is moved with the high before the low is looked at, so a trail closer than the candle's range
leaves near the high every time. `--trail-next` is the cautious bound: a trailed stop counts from the next minute on and
fills at the open of a minute that opens beyond it. Measured on a 1-hour strategy with a 0.1 % trail (BTC/USDT,
1623 trades): 19970 before fees on hourly candles, 3664 on minutes, 2226 with `--trail-next`.
With `QL_BT_REFERENCE` / `QL_BTPY_REFERENCE` / `QL_VBT_REFERENCE` set to the site folder of the original
package, the backtrader / backtesting.py / vectorbt worker runs the file on the original instead, the same way
on the same bars, for a differential test (the original vectorbt compiles with numba: the sandbox lets numba and
llvmlite load their native code, nothing else). Both use the bars in `%LOCALAPPDATA%\Quantrosoft\BotCorpus\bars` (see
`quantrolean_shims/bars.py`) and write `result.json`. A module the file imports that is not installed (helper files
of the bot's own repository, other packages) becomes a placeholder, so the classes still get defined; using it is
reported as `missing-module`, an environment gap rather than a shim gap (`quantrolean_shims/runner_common.py`). Its classes may be
named - in an annotation, as a base, as the type of a pydantic field, in an except clause [TYPE-ONLY].
Clients of live trading terminals, brokers and exchange accounts (`LIVE_CLIENTS` there: MetaTrader5, ib_insync,
ibapi, alpaca, ctrader_open_api ...) are placeholders even where the package is installed and are never preloaded, so
no corpus file reaches a real terminal or account; a library importing one sees it as not installed (what they answer:
[PRICE-CLIENTS] above). With
`--libs <folder>` a folder of extra library packages (pure Python, such as the plotting package the original
library's own environment has) goes on the search path before preload, so both sides of a comparison have it.
With `--modules <folder>`, `<folder>/<stem of the file>` holds the modules the file imports from its own repository
(laid out as one entry of the module search path); every worker, `tools/BotCorpus/run_lean.py` included, puts it last
on the search path once the sandbox is on, preloads the installed packages those modules import, and answers what
they import but this environment lacks with placeholders as for the file itself; run_lean.py applies its refusal
rules to them as well. Folder names of any project (`lib`, `scripts`, `tests` ...) come from that folder first
[GENERIC-NAMES]: installed packages leave stray folders of these names on the search path (test:
`tests/PythonShims/test_generic_names.py`). A file its modules load by path from the folder above the repository's is looked for in
`_ql_above` [ABOVE-ROOT]. A file that imports relative to its own folder [RELATIVE-IMPORTS] finds `from .x` in that folder,
`from ..x` in its subfolder `_ql_up1`, `from ...x` in `_ql_up2` and so on (`runner_common.own_package`; test:
`tests/PythonShims/test_relative_imports.py`). A Python file that does not parse although its
strategy is whole - code inside a chat answer, a terminal's lines around it, dates with leading zeros, Python 2 print
statements, a text cut off behind the last class - runs from its readable text in every worker, `run_lean.py` included,
and so do the modules of its repository [READABLE-SOURCE] (`quantrolean_shims/readable.py`; the result's `source_steps`; test:
`tests/PythonShims/test_readable.py`). `run_lean.py` also corrects two slips that end Initialize in the original as well
and can mean only one thing [AUTHOR-SLIPS]: the resolution in the place of the moving average type
(`self.rsi(symbol, 14, Resolution.DAILY)`) and a `BrokerageName` that does not exist. The strategy file is untrusted: it runs in its own `python -I` process behind the sandbox
(`quantrolean_shims/sandbox.py`: no network, no new processes, no native libraries, no file changes outside the run
folder). What it writes elsewhere - a log folder beside its file, a report on the author's drive - is made in the run
folder's `_disk`, read there again, and a missing folder is made [OWN-DISK] (`quantrolean_shims/owndisk.py`; test:
`tests/PythonShims/test_own_disk.py`); nothing waits for the disk itself, neither `os.fsync` nor a database's commit, and a
live program's `flush` of each line it prints and its `gc.collect` in each round cost it no time [NO-FLUSH]. A
file renamed onto one that exists takes its place, as on Linux and macOS [RENAME-REPLACES]: on Windows a program that keeps its state in
one file failed there and wrote it again at every bar. The computer it sees holds the program alone [OWN-MACHINE] (`quantrolean_shims/machine.py`; test: `tests/PythonShims/test_own_machine.py`):
psutil and `os.kill` know its own process and, for a MetaTrader program, a terminal that is not real - many programs end every process whose
command line holds "main.py" or "terminal64" before they start, which psutil does without an event the audit hook could see. Libraries that
reach other windows, keys, the mouse or COM do nothing, installed or not. A program that leaves by `os._exit` ends itself and not its worker,
so its result is written [LEAVES]. Installed packages the file imports are loaded before the sandbox (some load native libraries on import),
and a native library can open connections the audit hook does not see (yfinance fetches through curl_cffi): the
workers therefore never load the data packages `yfinance` and `ccxt` but answer them with corpus bars.

The Java and JavaScript hosts (ta4j, MotiveWave, Gekko, Zenbot, FMZ) read a market's bars as a file of plain numbers. It lies once
for all runs in `%LOCALAPPDATA%/Quantrosoft/BotCorpus/price_files`, named after its content; the run that laid it holds it open, and it goes
20 minutes after the last one asked for it [SHARED-PRICES] (`quantrolean_shims/shared_prices.py`; test: `tests/PythonShims/test_shared_prices.py`). Before, every run
wrote its own copy and removed it again: 600 MB a program on five markets over seven years.

`tools/BotCorpus/run_corpus.py` runs a worker over every bot of a corpus, N at a time at idle priority (with
`--modules`, a bot that fails with its repository modules loaded runs once more without them, `modules_fallback` in
its result), and `tools/BotCorpus/gap_report.py` lists what the shims lack (missing names, exceptions inside the shims) ranked by the
number of bots each gap stops. The corpus itself stays outside the repository.

# MultiCharts .NET shim

Runs MultiCharts .NET strategies (PowerLanguage .NET, `SignalObject`) unchanged on Lean. The shim is QuantroLean's own
code: the PowerLanguage .NET types a strategy compiles against (`PowerLanguage` / `PowerLanguage.Function` namespaces)
and an engine that calculates the strategy bar by bar and decides its fills. MultiCharts .NET itself is not needed.

| Path | Content |
|---|---|
| `PowerLanguage/Api.cs` | attributes (`Input`, `IOGMode`, `CalcAtOpenNextBar` ...), enums, series (`VariableSeries<T>`, `VariableObject<T>`, `ISeries<T>`), order types (`SOrderParameters`, `Contracts`, `OrderExit`, market / priced / stop-limit orders), instrument, positions, trades, environment, drawings |
| `PowerLanguage/Studies.cs` | `CStudyControl`, `SignalObject`, `IndicatorObject`, `FunctionSeries<T>`, `FunctionSimple<T>` and the objects a study reads (`Bars`, `StrategyInfo`, `CurrentPosition`, `Positions`, `ExecInfo`, `Environment`, `Output`) |
| `PowerLanguage/Functions.cs` | the standard functions the corpus strategies use (`AverageFC`, `XAverage`, `RSI`, `MACD`, `Stochastic`, `ParabolicSAR`, `SwingHigh` / `SwingLow`, `LinearRegValue`, `StandardDeviation`, `ADX`, `Dema`, ...) and the extension methods (`Highest`, `Lowest`, `Average`, `CrossesOver` / `CrossesUnder`, `AverageTrueRange`, `EntryPrice`, `BarsSinceEntry`, `MarketPosition`, `PublicFunctions` ...) |
| `PowerLanguage/Platform.cs` | the parts of the platform around a study: the symbol's description (`ASymbolInfo2`), the bars of the whole chart (`FullSymbolData`), sessions, `PortfolioData`, data requests, and the names of trade manager and broker accounts, which hold nothing |
| `PowerLanguage/VolumeProfile.cs` | the chart's volume profile (`VolumeProfile`, `IProfile`, `ILevel`): one per session |
| `Engine/McEngine.cs` | builds the bars from ticks, calculates the study, holds its orders, positions and trades, fills orders on the price path and hands each fill to a router (the Lean host) |
| `../MultiChartsHost/MultiChartsAlgorithm.cs` | the Lean algorithm that feeds the engine Lean's ticks and books each fill in Lean at the engine's price |
| `PowerLanguage/ChartDrawing.cs` | the types of custom drawing, the chart's tool bar and the status line, without effect |
| `PowerLanguage/Namespaces.cs` | the namespaces corpus files name in a `using` without using a type of them (`ATCenterProxy.interop`, `PowerLanguage.Strategy`, `PowerLanguage.Indicator`) |
| `EasyLanguage/ElRuntime.cs` | what translated EasyLanguage calls: the math and history functions (`El.Average`, `El.Highest`, `El.StandardDev`, `El.CrossesOver` ...) and the array type `ElArray<T>` |
| `../../tools/MultiChartsCorpus` | compiles one strategy file with the shim and the host into one Lean algorithm assembly and runs it (`tools/BotCorpus/run_mc.py` is its worker) |
| `../../tools/EasyLanguage` | `el_parse.py` and `el_translate.py`: EasyLanguage strategies to C# studies of this shim (`tools/BotCorpus/run_el.py` is their worker) |

## What the engine does

- **Bars** are built from the ticks: N-minute bars from the session's open, the last one ending at the session's close.
  `Day,1` is a bar per session (a future's from 18:00 to 17:00 New York), `Week,1` the sessions of a week.
  A bar's time is its close, in the exchange's time zone (`local-bar-times true`: this PC's zone).
- **Calculation** once per bar at its close; with `[CalcAtOpenNextBar(true)]` at the open of the next bar, where
  `Bars.OpenNextBar()` / `Bars.TimeNextBar()` are known. Strategies with intra-bar order generation (`IOGMode.Enabled`)
  are calculated once per bar as well; the worker lists them in `iog_as_bar_close`.
- **Maximum bars back** is found automatically: a reference beyond it restarts the run from the first bar with the
  larger number, as MultiCharts does (at most 1000 restarts). Once an order has been filled the host stops with
  `[MCHOST][MBB-RERUN] max bars back N` and the worker runs the strategy again starting with N. A function that
  always reads its whole span (`Summation`, `Average`, `StandardDeviation`, `Highest`, `Lowest`, `LinearRegValue`,
  `AverageTrueRange`) reads its oldest value first, so one restart takes the whole span; the final number is the same.
  A strategy may assign `ExecInfo.MaxBarsBack`; as on the platform that has no effect for a signal.
- **`Create`** runs when the study object is made, **`StartCalc`** when the first bar to calculate is complete, directly
  before its `CalcBar`: bars read in `StartCalc` (a text placed at `Bars.Time[0]`) are that bar and the bars before it.
- `LinearRegValue`'s target bar counts back from the current bar, negative is ahead (TradeStation's TgtBar).
- **Further data series** (`BarsOfData(2)` and higher, `streams 2=Minute,5;3=Day,1`, also `Week,1`) are bars of the same symbol. At a bar of
  data 1 the current bar of a further series is the last one that has ended by then: `Status` is `Close` when it ends
  with the bar of data 1, else `None`; a bar in the making is not shown. A study starts when each series has as many
  bars as it asks for; the maximum bars back is detected per series.
- **Volume profile**: one profile per session of data 1, from the volume at each price of the ticks; it holds the bars up
  to the current one, as in real time, never a later one. The value area is 70 % of the volume, grown from the price with
  the most by two prices at a time. Volume above the price of the trade before counts as traded at the ask, below it as
  traded at the bid. `EChanged` is raised when a session's profile is new.
- **Portfolio signals** (`PortfolioSignalObject`) run as one strategy on one chart: the portfolio holds nothing else.
- **Orders**: `MarketNextBar` fills at the next bar's open, `MarketThisBar` at the close of the calculated bar, stop /
  limit / stop-limit orders on the price path of the bar after the calculation - at their level when the path crosses
  it, at the tick price when the bar opens beyond it. A level between two prices of the symbol (an average, a percentage)
  is moved to the first tradeable price that reaches it: up for a buy stop and a sell limit, down for the other two; the
  special orders' levels likewise. An order sent again in the same calculation replaces its earlier
  send; an order not sent again in a calculation is cancelled.
- **Positions**: an entry against the position closes it first; exits from all entries or one named entry
  (`OrderExit.FromAll`, `FromEntry`, `Total` first-in-first-out).
- **Special orders** (`GenerateStopLoss`, `GenerateProfitTarget`, `GenerateBreakEven`, the dollar / percent
  trailing stops, the `Pt` variants) are checked on every tick of the price path; `GenerateExitOnClose` closes the
  position at the close of the session's last bar.

## Conventions of a corpus run

MultiCharts leaves these to the user's settings; a corpus run fixes them:

- 1 contract per order that names no size of its own (`Contracts.Default`).
- No second entry in the direction of a held position.
- `Bars.CurrentBar` is 1 at the study's first calculation, also when a further data series starts it later than the maximum
  bars back of the chart alone. A `VariableSeries` of a further data series has a value per bar of that series.
- Special orders per position (`CurSpecOrdersMode` of the strategy overrides it).
- The bars' times in the exchange's time zone (`bar-time-zone`: another one, as Chicago for CME futures).
- A future is one dated contract in its whole session, 18:00 to 17:00 New York; its category, root, expiry and sessions
  are those of the contract.
- Dates and numbers in a strategy's own texts are read as on an English platform (`11/29/2023`).
- `Bars.LastBarOnChart` is true on the last bar of the run's last session.
- `IsRealTimeCalc` and `IsAutoTradingMode` are false (a backtest), the broker position is the strategy position.
- `EResolution.IsDayBased()` is true for Day, Week, Month, Quarter and Year bars.
- `SwingHigh` / `SwingLow` follow the EasyLanguage swing rule: the swing bar lies within the last `length` bars, its
  `strength` older bars may lie before them; a swing high is at least as high as each older bar and higher than each
  newer bar (a swing low mirrored).

## Not supported

- A further data series of another symbol, a cumulative delta or footprint chart, a volume profile of a further series.
- Bars loaded by the study itself (`DataLoader.BeginLoadData`) stop the run with a named error.
- The broker functions of real-time auto trading (`GenerateATMarketOrder`, `ChangeMarketPosition`): the corpus
  calls them only when `IsRealTimeCalc` and `IsAutoTradingMode`; reached in a backtest they stop the run with a
  named error. `TradeManager` answers with no accounts, orders or positions.
- A portfolio of several strategies or symbols; Windows Forms windows and drawings (drawings are kept but not shown);
  a custom drawer (`IChartCustomDrawer`) is accepted and never called, the chart's tool bar never opens.
- Real-time quotes: `Bars.StatusLine` reads 0.

## EasyLanguage

`tools/EasyLanguage/el_translate.py` translates the strategies of an EasyLanguage file (its text, as `.els` listings
are published) into C# studies of this shim; they compile and run as a MultiCharts .NET file, with the conventions
above. The translator handles the language, not the objects of TradeStation's `elsystem`: a study that uses them, or an
array by reference, is reported with the construct and its line, nothing is approximated. Indicators are not translated; a
function becomes a `FunctionSeries` with one object per call site, as EasyLanguage keeps a function's history per call.

A function the strategy calls is taken from its file, then from a folder with the text files of its author's functions
(`--functions`), then from the language's standard functions, which `el_library.py` holds written in EasyLanguage from
their published formulas (FastK ... SlowD, Stochastic, MACD, DirMovement, ADX, Parabolic, MoneyFlow, SwingHigh, HighD ...).

Where EasyLanguage leaves a detail to the platform, the translation fixes it (`ElRuntime.cs`):

- A division by 0 and a count or index that is not a finite number stop the run with `[ELRT]`; a count or index is
  the number's integer part.
- `Close of data2`, `Average(Close, 9) of data2`, `X(0, data2)`: the chart's further data series (`--streams` of the worker);
  a variable declared for it keeps a value per bar of that series.
- A file without study headers holds one study until inputs are declared after statements or a name is declared again.
- An initial value that is no constant (`Alpha(2 / (Length + 1))`) is taken at the study's first bar.
- `20 points` is twenty steps of the price scale; `Buy this bar 2 contracts at close` is read like `Buy 2 contracts this bar
  on close`; `all contracts` is the position. `Print(Close:8:2)` prints the number without the format, `Print(File(..), ..)`
  to the log.
- `BarType` is 1 for minute bars, 2 for day and 3 for week bars, `BarInterval` the minutes of a minute bar, 0 of a day bar.
- `BarStatus` is 2 at a bar's close and -1 for a series the chart does not have; `GetAppInfo` is 0.
- An array element read bars back (`A[i][1]`) takes its index at the current bar: element i one bar ago.
- `Round` rounds half away from zero; `Sine`, `Cosine`, `Tangent` and `ArcTangent` work in degrees.
- `crosses over` / `crosses under` look back over equal values within the maximum bars back the strategy already has
  (the look-back does not raise it; only the previous bar is a need of its own).
- A drawing call (`TL_New`, `Text_New` ...) draws nothing; used for its id it is 0. `Plot`, `Alert`, file output
  are dropped; `Print` goes to the log, `BarDateTime.ToString()` as yyyy-MM-dd HH:mm:ss.
- A listing with study headers (`Indicator: <name>`, `Strategy: <name>` ...) keeps its other studies when one does not
  parse: an indicator or function that does not parse is left out (a strategy calling that function fails).

# NinjaTrader 7 layer on the NinjaShim

Runs NinjaTrader 7 strategies on Lean from their source code. NinjaTrader 7 scripts do not compile for NinjaTrader 8:
the script life cycle, many type names and the generated region of the indicators differ. This layer gives them back on
top of `src/NinjaShim`; bars, orders, fills, positions and the equity measurement are the shim's, so a NinjaTrader 7
strategy fills by the same rules as a NinjaTrader 8 one. The layer is compiled in for NinjaTrader 7 files only
(`NinjaCorpus compile --platform nt7`, `tools/BotCorpus/run_nt8.py --platform nt7`); a NinjaTrader 8 file never sees it.

| Path | Content |
|---|---|
| `Script.cs` | what every script has: `Initialize`, `OnStartUp`, `OnTermination`, `CalculateOnBarClose`, `Historical`, `FirstTickOfBar`, `Add(PeriodType, value)`, `Typicals` / `Medians` / `Weighteds`, bar colours, the `DrawXxx` methods, `Variable0` .. `Variable9` |
| `Strategy.cs` | `NinjaTrader.Strategy.Strategy`: `ExitOnClose`, `BarsRequired`, `Unmanaged`, the order methods under their old names (`EnterLongStop`, `ExitShortStop`, `SubmitOrder` ...), `BarsSinceEntry` / `BarsSinceExit`, `GetAccountValue`, the events `OnOrderUpdate(IOrder)`, `OnExecution(IExecution)`, `OnPositionUpdate(IPosition)` |
| `Indicator.cs` | `NinjaTrader.Indicator.Indicator`: what the region NinjaTrader 7 generated into every indicator file calls (`Indicators.Add`, `SetUp`), the plots, `LeadIndicator` |
| `Surface.cs` | the members NinjaTrader 8 renamed on orders, executions, positions, bars and series (`Set`, `Get`, `AvgPrice`, `GetDayBar`, `Bars.Session` ...), plots with a `Pen`, what a script reads of a chart, the property grid attributes, a silent log4net |
| `Database.cs` | the MySQL client's types without a server: opening a connection fails as on a machine that has none |
| `../../tools/NinjaCorpus/Nt7Source.cs` | the names of the source file: a using alias for each NinjaTrader 7 type that NinjaTrader 8 calls otherwise (`IOrder`, `DataSeries`, `PeriodType` ...) and for each stock indicator the file uses; renamed enum members (`OrderType.Stop`). The script's own code and its line numbers stay |

## Rules

From NinjaTrader 7's help guide; the marks stand in the code.

- **`[NT7-INITIALIZE]`** `Initialize()` runs once at the start, `OnStartUp()` once after it, right before the first
  `OnBarUpdate()`, `OnTermination()` at the end. (NinjaTrader 8: `State.Configure`, `State.Historical`,
  `State.Terminated`.)
- **`[NT7-BARS-REQUIRED]`** A strategy hears of no bar before `CurrentBar >= BarsRequired` (default 20; with several
  series the primary one counts). NinjaTrader 8 instead calls it from the first bar on and ignores its orders until
  `BarsRequiredToTrade`. In an indicator `BarsRequired` is only the first bar its plots show.
- **`[NT7-DEFAULTS]`** A strategy that sets nothing exits 30 seconds before the session's close (`ExitOnClose`).
- **`[NT7-DAY-BAR]`** `Bars.GetDayBar(n)` is null when the series does not reach back n trading days.
- **`[NT7-ACCOUNT-VALUE]`** `GetAccountValue` is 0 on historical bars.
- **`[NT7-POSITION-INSTRUMENT]`** `Position.Instrument` is there from the first bar on, also before a trade.
- **`[NT7-COLORS]`** The colours a script sets per bar are kept and come back as it reads them; nothing is drawn.
- **`[UNMANAGED-NET]`** The orders of an unmanaged strategy net into one position per instrument in every run.
- **`Indicators.Add` and `SetUp`** The generated region of older files sets an indicator up before it adds it, later ones
  the other way round; both host it.
- **`Get(barIndex)`** gives the type's default for a bar the series does not have (scripts loop to `Count` included).
- **`[NO-DATABASE]`** `MySqlConnection.Open()` throws `MySqlException` 1042. A script that catches it trades on.

## Stock indicators

`SMA`, `RSI`, `ATR` ... are NinjaTrader 8's stock files of the local installation, as for NinjaTrader 8 strategies. An
indicator that the strategy's own repository declares wins over the stock one. NinjaTrader 7's own stock files are not
needed.

## Not supported

- What reads a web page, a file outside the sandbox or a DLL of a vendor is refused or does not compile.
- `ChartControl` is null: a strategy that reads the chart without asking for null first stops there.
- `Bars.PercentComplete` is 0 in a backtest (NinjaTrader 7: 1).
- ATM strategies (`AtmStrategyCreate`) belong to the platform's order entry; a call stops the strategy with a named error.
- The market data and the order book of an event hold the last trade, bid and ask; there is no depth.

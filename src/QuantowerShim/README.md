# Quantower shim

Runs Quantower Algo strategies (C#, classes derived from `TradingPlatform.BusinessLayer.Strategy`) on Lean. The shim gives a
strategy the platform's types - symbols, orders, positions, history, indicators, settings - and an engine that calls its
handlers tick by tick and decides its fills. The shim is QuantroLean's own code, written from the public API documentation
and the public examples; Quantower itself is not needed and no part of it is in this repository.

| Path | Content |
|---|---|
| `BusinessLayer/Core.cs` | `Core.Instance`: symbols, accounts, orders, positions, trades, their events, the trading requests, the loggers |
| `BusinessLayer/Market.cs` | `Symbol`, `Account`, quotes and trades, `Period`, sessions, the (empty) order book |
| `BusinessLayer/History.cs` | `HistoricalData` with its aggregations (time, ticks, bars of a number of ticks), volume analysis |
| `BusinessLayer/Indicators.cs` | the `Indicator` base class and the platform's built-in indicators |
| `BusinessLayer/Trading.cs` | orders, positions, trades, the request types, stop loss and take profit holders |
| `BusinessLayer/Strategy.cs` | `Strategy`, input parameters, setting items, metrics |
| `Engine/QtEngine.cs` | the account of the run: orders, fills, positions, the order of the events |
| `Engine/QtMarketData.cs` | the data of a symbol as it goes by: what `GetHistory` finds, the bar grid |
| `Engine/SimClock.cs` | clock, timers, delays and stopwatches on the time of the data |
| `../QuantowerHost/QuantowerAlgorithm.cs` | the Lean algorithm that feeds the engine Lean's ticks and books each fill in Lean at the engine's price |
| `../../tools/QuantowerCorpus` | compiles a strategy file with the shim and the host into one Lean algorithm assembly and runs it (`tools/BotCorpus/run_qt.py` is its worker) |

## What the engine does

- **Time** `[SIM-CLOCK]`: `DateTime.Now`, `Core.TimeUtils`, timers, `Task.Delay` and stopwatches of a strategy follow the time of
  the data. A timer fires between two ticks, at most once per second. `[SLEEP-PASSES-TIME]` `Thread.Sleep` in a handler
  moves the clock the strategy reads by the wait; no tick arrives meanwhile. `[NO-THREADS]` A thread of the strategy's own
  does not run; the end line of the run counts it.
- **Events** `[EVENT-ORDER]`: a request (place, modify, cancel, close) returns at once with its result; what follows from it is
  delivered after the handler that made it has returned, before the next tick. A handler that throws is counted
  and does not stop the others.
- **Fills**: with recorded trades and quotes a market order fills at the other side of the book, a stop becomes a market
  order on the trade that reaches it, a limit fills when the other side reaches it or a trade goes through it.
  `[PRICE-PATH]` With ticks made from 1-minute bars (open, two extremes, close) the price moves through every level between two of
  them, and at a minute's first tick everything crossed fills at that price. Such ticks have three price moves per minute: a
  strategy that enters and leaves within seconds trades the path, not the market. Judge it on recorded ticks only.
- `[MARKET-CLOSED]` An order without a price of the last 90 seconds (a timer in the daily pause) waits for the next one.
- **Stop loss and take profit** `[SL-TP]` of an entry become orders of its position, in pairs that cancel each other.
  `[OFFSET-TICKS]` An offset counts ticks, as the platform's documentation and examples have it. Some authors multiply it by the tick
  size themselves: `offset-in-ticks=false` reads it as a distance in price.
- **Day orders** end with their trading day (18:00 New York for futures), a position's stop loss and take profit stay.
  `[NO-TIF]` The documentation does not say what an order request without a time in force is. The run takes it as a day order, the
  default of `Core.PlaceOrder`; `default-time-in-force=GTC` keeps it until it is cancelled. A strategy that places its
  protective orders this way holds an unprotected position after the first day end with `Day`.
- **Closing** a position (`Position.Close`, `Core.ClosePosition`) gives the closing trade the comment of the position, so that
  strategies that count their trades by their own comment find both sides. This is an assumption.
- `[BAR-GRID]` Seconds, minutes and hours lie on the grid of UTC, days and longer on the trading day of the instrument.
- `[VOLUME-ANALYSIS]` Volume by aggressor and price level is counted from the trades; for the past only as far as the run still
  holds single trades, before that as totals of the minutes.
- `[NO-DEPTH]` The data has the best bid and ask, not the book: the order book is empty, `NewLevel2` never fires, and every read is
  counted.
- `[OWN-INDICATORS]` `Core.Indicators.All` lists the built-in indicators of the shim and the indicator classes compiled with the
  strategy. Any other name is not found, as on a platform without that indicator.
- **Symbols** are found by id, name or root (`MGC`): the run has one contract of a root.

## Conventions of a corpus run

- The first `history-days` (20) are only stored: `GetHistory` finds them, the strategy starts after them.
- A `Symbol` input gets the instrument of the run unless `symbol-inputs` names another one; `member=` (nothing after it) leaves
  it empty. An `Account` input gets the one account of the run, whose money is not checked.
- `[DAILY-START]` `restart-daily=true` starts the strategy again at each new trading day it begins without a position: a new instance,
  without the handlers, timers, series and working orders of the old one. For strategies whose trade counters are never reset, because
  their authors start them every day. Static members keep their values.
- Files go to the sandbox folder of the run, `[OFFLINE-NET]` network requests fail as on a computer without a network. A
  file that starts other processes or calls native code is refused.

## Not supported

- Strategies that trade from the order book, from a web service or from another program's files: they run, and find nothing.
- Range, Renko, volume and other bars that are not made of time or of a number of ticks: the file does not compile.
- Options, more than one account, connections of the strategy's own.

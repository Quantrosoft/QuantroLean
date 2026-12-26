# AFL shim

Runs AmiBroker formulas (AFL) as strategies on Lean. The formula is parsed and interpreted here; an engine runs it bar by
bar, reads its signals, prices, sizes and stops, and decides its fills. The shim is QuantroLean's own code, written from the
public documentation of the language; AmiBroker itself and its data are not needed and no part of them is in this repository.

| Path | Content |
|---|---|
| `Syntax.cs` | lexer, parser and syntax tree; which names a formula assigns, reads and calls |
| `Interpreter.cs` | evaluation over whole price arrays, variables, reserved names and constants, the settings a formula makes |
| `Maths.cs` | array operators and the calculation functions: averages, oscillators, statistics, zigzag, regression |
| `Library.cs` | every function by its name: options, stops, time, other symbols, time frames, text; what does nothing here and what is refused |
| `MoreFunctions.cs` | the rest of the function reference: CCI, MFI, SAR, random walk, statistics, zigzag line, gaps, static and dynamic variables, dates, categories |
| `Needed.cs` | whether a signal depends on a function that is not there `[NOT-NEEDED]` |
| `Engine.cs` | bars, signals, entries, exits, stops, scaling (`AflEngine`) and the platform's own backtest over finished bars (`BarBacktest`) |
| `../AflHost/AflAlgorithm.cs` | the Lean algorithm that feeds the engine Lean's minute quote bars and books each fill in Lean at the engine's price |
| `../../tools/AflCorpus` | `read` parses a formula and names what it needs, `run` runs it as one Lean backtest (`tools/BotCorpus/run_afl.py` is its worker) |

## The language

- Names are not case-sensitive. `[ASSIGN-ANYWHERE]` An assignment is an expression: `A AND B = 1` sets B.
- `[SCOPE]` A name first used outside of a function is global, one first used inside is local to it, `local` / `global` say it.
- `[NULL]` An empty value takes part in no comparison; the calculation functions start at the first value that is there.
- A variable read before it was set stops the run with its line, as on the platform. A function the shim does not have is an
  error that names it. Nothing is approximated silently: where a construct is read the way it is meant, the run has a note.
- `[TYPEOF]` `typeof(name)` says "undefined" for a name that was never set, and does not read it.
- `[NOT-NEEDED]` A function of a plug-in, a database or a script gives Null when no signal, price, size, stop or option can
  depend on it - a title, a drawing, an exploration column - and stops the run when one can. The same holds for a variable
  only the plug-in sets.
- `[STATIC-VARIABLES]` A number or a text in a static variable stays from one run of the formula to the next, an array only
  within its run. `[RANDOM-BY-BAR]` A random number belongs to its bar: the bar keeps it when the formula runs again.
- `Param()` and `Optimize()` return their default value unless the run sets the parameter.
- `#include` takes the file from the folders given to the tool.

## What the engine does

- `[LIVE-EVALUATION]` **A formula is evaluated as it would trade live**: whenever a bar closes it runs over the bars so far,
  and only its newest element decides. The platform's backtest computes the arrays once over all bars; a formula that reads
  later bars wins there and not here. The run also makes that backtest from the same bars (`platform_trades`,
  `platform_net`), so the two can be compared.
- **Bars** are built from the minutes, their prices are the bid. A daily bar of a market that trades around the clock ends at
  17:00 New York time, another one with its session. `[EARLY-CLOSE]` A shortened session ends when the calendar says so.
- `[DAILY-BREAK]` A day whose quotes end up to ten minutes before its end closes at its last quote. `[LATE-CLOSE]` Any other
  bar whose end no quote tells trades at the first quote after it, and is counted.
- **Prices**: a buy pays the ask, a sale gets the bid. Trade prices are the formula's `BuyPrice`, `SellPrice`, `ShortPrice`,
  `CoverPrice` (preset: the close) within the bar's range. Where they or the delays refer to a bar's open the formula also
  runs on the first quote of the bar; what it says there without the rest of the bar trades at the open.
- `[LOOK-AHEAD]` A signal that asks for the open of a bar but needs that bar's later prices cannot be traded. It trades at the
  next open and is counted. `[NEXT-OPEN]` `BuyPrice = Ref(Open, 1)` is the next open: it trades there.
- `[TURN-AT-OPEN]` A position that leaves at the next open makes room for the entry of the other side at the same open.
- **Order within a bar**: stops before or after the regular signals (`ActivateStopsImmediately`), then the exit, then an
  opposite entry (`ReverseSignalForcesExit`), then the entry; one position per market. After a stop inside the bar the bar's
  close may enter again in the same direction; `platform_trades` waits for the next bar there.
- **`ApplyStop`** loss, profit, trailing and N-bar stops in percent, points or percent of the profit, with their exit at the
  stop, at the trade price or on the next bar (`[NEXT-BAR-STOP]`), sampled at the entry (`[STOP-AMOUNT]`) or moving with the
  bars (`[VOLATILE-STOP]`). A stop at its price is watched on every minute.
- **Size**: `[SIZE-CODE]` `PositionSize` as money, percent of the equity, percent of the position or a number of units.
  `[CONSTANT-SIZE]` Percent sizes refer to a constant equity. `[SCALE-CASH]` A position scales in as far as that equity
  carries it. `[ROUND-LOT]` `RoundLotSize` is not applied: a stock exchange's lot is no unit of an index or a currency pair.
- `[ZIG-CONFIRMED]` `Peak`, `Trough` and their bars count from the bar that confirms the turning point. `[ZIG-REPAINTS]` `Zig` is
  the line a chart shows on the bar the formula runs: through the turning points known by then, its last piece to the last bar.
- `[COMPRESSED-RIGHT]`, `[EXPAND-LAST]` A longer time frame shows a bar once it is over.
- `[COMPOSITE]` A composite over a watch list holds the one symbol of the run. `[COMPOSITE-SCAN]` A formula that reads a
  composite before it writes it runs as a scan first: that is how its user fills the composite.

## Conventions of a corpus run

- A formula names no market and mostly no time frame, its user picks both. A run gives the markets, their bar minutes and, for
  `Foreign()`, the feed that stands for a symbol (`--foreign "^NDX=NAS100"`).
- Bars before the first day of the period are the formula's history; nothing trades on them. `[WINDOW]` It sees at most
  `max-bars` bars. `[INTRADAY-WINDOW]` Bars shorter than a day get a window of 1000 unless the run sets another.
- `[CASH]` Lean gets cash no formula uses up, the result states the equity from 100000 on.
- Commissions a formula sets are not charged, there is no slippage model beyond the spread of the data.
- `[VOLUME-FEED]` Quote bars have no volume. `--volume-dir` gives the volume per market from a file; without it a formula that
  reads the volume gets 0 and the run a note (`[NO-VOLUME]`).
- Charts, titles, exploration columns, message boxes, sounds and files do nothing.

## Not supported

- Portfolio features: rotational trading, `PositionScore` across symbols, `MaxOpenPositions`, a custom backtest procedure (the
  part under `Status("action") == actionPortfolio` is not run), categories and index membership.
- Script blocks (`<% ... %>`), objects of the platform or of Windows, plug-ins and DLL functions, databases: refused by name when a
  signal depends on them. Fundamental data are Null; the symbol belongs to no sector, industry, group or watch list.
- Tick data and bars shorter than one minute.

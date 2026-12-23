# Sierra Chart shim

Runs Sierra Chart trading studies (ACSIL, C++) as strategies on Lean. A study is not compiled: clang reads it against the
shim's own headers and writes its syntax tree, the shim interprets the tree. So a study can do nothing but call the functions
listed here; it has no file, network or process of the machine. The shim is QuantroLean's own code, written from the public
documentation of the interface; Sierra Chart itself, its headers and its data are not needed and no part of them is in this
repository. What is needed is `clang++` (17 or later) for the syntax tree.

| Path | Content |
|---|---|
| `include/` | the interface as the studies see it (`sierrachart.h`) and the part of the C and C++ standard library they use (`qs_std.h`); a function without a body is one of the shim's own |
| `Unit.cs` | reads the syntax tree: types, records, functions |
| `Compiler.cs`, `Nodes.cs`, `Memory.cs` | turns a function into a tree of nodes that evaluate themselves, and the memory they work on |
| `Machine.cs`, `Natives.cs` | the interpreter and the functions without a study: mathematics, text, dates, persistent variables |
| `Study.cs` | the interface structure of one study: its settings, subgraphs and calls |
| `Engine.cs` | the chart (`SierraEngine`): bars out of minutes, when a study is called, what it reads of the chart |
| `Formulas.cs` | the calculations the platform offers: averages, oscillators, extremes, crossings |
| `Trading.cs`, `Broker.cs` | the platform's rules for automated orders, and the orders in the market |
| `../SierraHost/SierraAlgorithm.cs` | the Lean algorithm that feeds the engine Lean's minute quote bars and books each fill in Lean at the engine's price |
| `../../tools/SierraCorpus` | `read` names the studies of a syntax tree, `chart` runs one on minutes from a file, `run` runs one as a Lean backtest (`tools/BotCorpus/run_sierra.py` is its worker) |

## The language

- C++17 as far as the studies of the corpus use it: classes, inheritance, templates, lambdas, references, the containers and
  algorithms in `qs_std.h`. What is missing stops the study
  by name. `[ERROR-PLACE]` An error names the function and the byte offset in its file; the worker makes a line of it.
- `[FLOAT-AS-DOUBLE]` The arrays of a chart and the floats of a study keep double precision, so a price compares with itself.
- `[FLOAT-TO-INT]` A number outside the range of an integer becomes the smallest one, as the processor does it.
- `[SIZE-IN-SLOTS]` `sizeof` counts one per number; `memset`, `memcpy` and element counts agree with it.
- `[CLAMPED-INDEX]` An element before the start of a chart array is the first one, one behind its end the last one.
- `[NO-FILES]` Files a study writes stay in memory and end with the run.

## The chart

- Bars are built from the minutes of the market and stand on the session's begin. Their prices are the middle between bid and
  ask, rounded to the tick. `[CHART-ZONE]` The chart has a time zone, by default New York; every time a study sees is in it.
- The minutes before the first day of the period only make bars; then the study is called once for the whole history
  (`IsFullRecalculation`), and from then on with every change of the price. A minute has four prices: its open, its low and
  high (the low first when the close is nearer to the high) and its close. The last bar never counts as closed.
- `[MINUTE-ENDS]` A call that stands exactly on the high or low of a minute flatters every rule that trades against the move: it
  sells at the high, where a study called with every tick would have sold on the way there. An RSI reversal on gold made
  +1.5 basis points a trade that way and -0.9 on the closes of the minutes. The parameter `calls=ends` calls the study with
  the open and the close of a minute only; resting orders still meet its high and low. Take that for studies that decide
  within a bar.
- `AutoLoop` 1 calls the study per bar, 0 once per change with `UpdateStartIndex`.
- `[OTHER-STUDY]` A study may read other studies its user has put on the chart. They are not there: the arrays are empty and the
  run has a note, unless the run names a stand-in for the study's id: `sma:20`, `ema:9`, `wma:20`, `atr:14`, `rsi:14`, `stddev:20`, `vwap`,
  `upper:20:2`, `lower:20:2`.
- `[OTHER-CHART]` There is one chart; a study that reads another one gets this one, with a note.
- `[NO-FOOTPRINT]` The data have no volume per price, no market depth and no trades of their own. `[VOLUME-FEED]` Quote bars have no
  volume at all; `--volume-dir` gives it per market from a file.

## Orders

- Market orders buy at the ask and sell at the bid. A stop is triggered by the last price, a limit is filled at its price once the
  other side of the market reaches it, and nothing is filled in the history before the period.
- The platform's rules decide which order is accepted, with the settings of the study: `MaximumPositionAllowed`,
  `AllowMultipleEntriesInSameDirection`, `SupportReversals`, `AllowOppositeEntryWithOpposingPositionOrOrders`, `AllowEntryWithWorkingOrders`,
  `CancelAllOrdersOnEntriesAndReversals`, `CancelAllWorkingOrdersOnExit`, `AllowOnlyOneTradePerBar`. The run counts what was refused and why.
- `[NO-MAXIMUM]` The documentation does not state the preset of `MaximumPositionAllowed`. A study that does not set it is not
  limited, and the run has a note.
- Attached orders: up to eight targets and stops, a common stop for all, `[EVEN-GROUPS]` quantities per group, trailing,
  triggered trailing and step trailing stops, move to break-even. `[NEW-POSITION]` The part of an order that closes an old
  position gets none.
- One-cancels-other orders, changing and cancelling orders, flattening, day orders that end with their session.
- `[FILL-TO-FILL]` The trades list closes the oldest entry first. `[ORDER-LIST]` Finished orders leave the order list after a while.
- Commissions a study sets are not charged; there is no slippage model beyond the spread of the data.

## Conventions of a corpus run

- A study names no market and mostly no bar size: the run gives both, and the time zone the author's times are in.
- Most studies have an input that switches trading on, off by default. The plan of a run sets it (`i:<index>=1`).
- `[TRADE-WINDOW]` Some leave their exits to the attached orders of the user's trade window (`SupportAttachedOrdersForTrading`):
  `attach=8/16` gives target and stop in ticks; without it they have none, and the run a note.
- `[BUTTONS]` Some wait for a button of the platform's bar: `buttons=1+2` switches those tools on once at the start.
- `[CASH]` Lean gets cash no study uses up, the result states the equity from 100000 on.
- Drawings, colors, alerts and sounds do nothing.

## Not supported

- Alert condition formulas, the records of the platform's data files, arrays of a study on another chart: they stop the run by name.
  A function of the interface that `sierrachart.h` does not declare is an error of the syntax tree.
- Bars other than of time (range, renko, volume, ticks), bars shorter than one minute.
- Orders for another symbol or account than the chart's.

# ProBuilder shim

Runs ProRealTime trading programs (ProBuilder / ProOrder, the code of the platform's automatic trading) as strategies on Lean.
A program is parsed and interpreted here; an engine runs it at the close of every bar and decides its fills. The shim is
QuantroLean's own code, written from the public documentation of the language; ProRealTime itself and its data are not needed
and no part of them is in this repository.

| Path | Content |
|---|---|
| `Syntax.cs` | lexer, parser and syntax tree; finds the programs in a text |
| `Interpreter.cs` | one run of a program over the bar that closed: variables with their history, expressions, loops, called indicators |
| `Library.cs` | the platform's words and functions: prices, time, averages, oscillators, mathematics |
| `Engine.cs` | bars, orders, stops and targets, the position and what a program can ask about it (`PrtEngine`) |
| `../ProBuilderHost/ProBuilderAlgorithm.cs` | the Lean algorithm that feeds the engine Lean's minute quote bars and books each fill in Lean at the engine's price |
| `../../tools/ProBuilderCorpus` | `read` names the programs of a file, `run` runs one as a Lean backtest (`tools/BotCorpus/run_prt.py` is its worker), `chart` runs one on minutes from a file |
| `../../tests/ProBuilderShim` | the language, the calculations against their formulas and every order rule |

## The language

- Names are not case-sensitive. A variable is 0 until it is set and keeps its value from bar to bar; `x[n]` is its value n bars
  ago, `ONCE` sets it on the first bar only.
- `[WHOLE-SERIES]` The call of a function that a bar's run does not come by is evaluated at its end, so `Average[10](x)[1]` has
  a value on every bar.
- Angles are degrees, `LOG` is the natural logarithm, a condition is 1 or 0. `[DIV-ZERO]` A division by zero has no value and
  every comparison with it is false; the run has a note.
- `CALL "name"` runs another program, an indicator, on the same bars and takes the values of its `RETURN`. Without its file the
  run ends (`missing_module`). Values in brackets for the variables of a called indicator are refused: their order is known to
  the platform only.
- A variable that is read and never set is one the platform's user fills in. The run needs its value (`v:NAME`) or ends as
  `config_required`.
- `[FIRST-BAR]` A length that a program sets below the call is 0 on the first bar only: the function then has that one bar.
- `[CURRENT]` `CurrentTime`, `CurrentDayOfWeek` ... are the end of the bar that just closed, as `TIME` and `DAYOFWEEK`. `UNDEFINED` is no
  value: every comparison with it is false.
- `[TIME-FRAMES]` `TIMEFRAME(1 hour)` ... `TIMEFRAME(default)`: the lines between read the bars of that time frame, made of the chart's
  bars. They run at every close of the chart, with the unfinished bar as far as it has come; with `UPDATEONCLOSE` only when a bar
  of the time frame ends. `x[1]` is the value one bar ago of the time frame it is read in. A time frame shorter than the chart's, or
  no multiple of it, is refused.
- `REM` and the rest of its line are a remark. A `DEFPARAM` the platform does not know does nothing, the run has a note.
- `ADX`, `ADXR`, `DIplus`, `DIminus`, `DI` and `SAR` are made of the bar's high, low and close, after Wilder.
- `GRAPH`, `DRAW...`, colours and names of lines do nothing.
- `[CODE-IN-TEXT]` A file that is a description with its code: the parts between lines of dashes, equal signs or code fences
  that are programs with an order count. `[SAME-BUT-SIZE]` The same program with other order sizes counts once.
- A function the shim does not have is an error that names it. Nothing is approximated silently.

## What the engine does

- **When**: a program runs once at the close of a bar; its orders trade on the next bar, market orders at its open. `AT p LIMIT`
  and `AT p STOP` are there for that one bar; an order the price is already beyond trades at once.
- `[PRELOAD]` `PreloadBars` bars before the start (default 1000) run without orders, so averages and `ONCE` have their past.
- `BUY` and `SELLSHORT` open (one contract unless they say otherwise), `SELL` and `EXITSHORT` close (the whole position unless
  they say otherwise) and do nothing without it. `[TURN]` An entry against the position closes all of it, then opens its own size.
- `CumulateOrders = False` lets no entry add to a position. Otherwise entries add up. `[NO-CASH]` The position may be worth
  twenty times the constant account of 100000, in its currency; entries beyond it are skipped with a note.
- `SET STOP` and `SET TARGET` belong to the position: the last statement of each kind counts, 0 takes it away, a new position
  begins without those of the one before. `LOSS`, `PROFIT` and `TRAILING` are distances in price, with `p` in points, with `%` in
  percent of the entry, with `$` in money of the whole position; `BREAKEVEN` and `PRICE`. A trailing stop follows the best quote
  since the entry; with `LOSS x TRAILING y` the nearer of the two levels counts.
- `[MINUTE-PATH]` Within a bar the minutes tell what came first. Within a minute the quotes go from the open to the nearer extreme,
  to the other one and to the close. `in one minute` in the log counts the minutes in which more than one position ended.
- **Prices**: bars are the bid. A buy pays the ask, a sale gets the bid, stops and limits are reached by the side they trade on.
- `FlatBefore` / `FlatAfter` close the position at that time and let nothing in before or after it. `QUIT` ends the program at the
  bar's close.
- `[CONTRACT]` One contract is one unit of an index or a coin, 100000 of a currency pair, 100 ounces of gold, 5000 of silver;
  a point is 1.0, a pip, or 0.01 of silver and of a stock. Both can be set.

## Conventions of a corpus run

- A program names no market and no time frame, its user starts it on a chart. A run gives both (`--markets GER40:15`; 1440 is a day,
  10080 a week).
- Days of a market around the clock end at 17:00 New York time, weeks begin on Monday. `TIME`, `HOUR`, `DATE` and the begin of
  intraday bars follow the chart's time zone (default Europe/Paris).
- `[CASH]` Lean gets cash no program uses up, the result states the equity from 100000 on. There are no commissions and no slippage
  beyond the spread of the data.
- `[VOLUME-FEED]` Quote bars have no volume. `--volume-dir` gives the volume per market from a file; without it a program that reads
  the volume gets 0 and the run a note (`[NO-VOLUME]`).

## Not supported

- Arrays (`$x[n]`), screeners, `MinOrder` / `MaxOrder`, functions missing in `Library.cs`: refused by name.
- Tick data and bars shorter than one minute.

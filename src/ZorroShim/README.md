# Zorro shim

Runs Zorro trading scripts (lite-C) on Lean. A script is translated into C# (`tools/LiteC`), the shim gives it the
platform's functions, variables and indicators, and an engine calls it bar by bar and decides its fills. The shim is
QuantroLean's own code, written from the public manual; Zorro itself, its headers and its data are not needed and no part
of them is in this repository.

| Path | Content |
|---|---|
| `Api.cs` | the platform's variables and functions a script calls: prices, series, time, trade variables, enter / exit commands, asset and algo loops, strings, output |
| `Indicators.cs` | the indicators, statistics, signal functions and spectral filters |
| `Types.cs` | `Ptr<T>` (an array and an offset: the script's pointers and series), the trade record, the asset data, the exceptions |
| `Engine.cs` | bars, initial run, lookback, entries, stops, targets, trailing, trade management functions, statistics |
| `../ZorroHost/ZorroAlgorithm.cs` | the Lean algorithm that feeds the engine Lean's minute quote bars and books each fill in Lean at the engine's price |
| `../../tools/LiteC` | `litec_translate.py`: lite-C to C#; `include/`: empty stand-ins for the headers scripts include, and the macros and constants they use (`lite_c.h`) |
| `../../tools/ZorroCorpus` | compiles a translated script with the shim and the host into one Lean algorithm assembly and runs it (`tools/BotCorpus/run_zorro.py` is its worker) |

## Translation

- The script goes through a C preprocessor and a C parser; nothing of it is compiled natively.
- `&&` and `||` always evaluate both sides, a missing argument is 0, integer division of integers, `function` returns
  nothing or an int - the rules of lite-C.
- A name that is neither the script's nor the shim's is an error that names it. Nothing is approximated silently: where
  the translator reads a construct the way it is meant, the result carries a note.
- `[ONE-PASS]` `while(asset("EUR/USD"))` and `while(algo("X"))` with one fixed name run once.

## What the engine does

- **Bars** are built from the minutes. `BarPeriod` is 60 minutes unless the script sets it, daily bars end at 15:40 in
  the bar zone unless `BarOffset` is set. No bar ends over the weekend (`BarMode`, `[WEEKEND]`). `[FIRST-ASSET]` The bars are
  those of the first asset: a minute without its quote makes none, another asset's gap keeps its last price.
- **Initial run** once before the simulation: it fixes the assets, the bar period and the lookback. All prices are ask
  prices; `price()` is the bar's time-weighted average, here the mean over its minutes. `[NO-PRICE]` The first
  bar waits up to three days until every asset has its first quote; an asset still without one has the price 50, the flat
  price of the platform's dummy assets. (A price of 0 there turned `1/price()` into infinity, which a recursive filter
  keeps for the whole run.) A value that is not finite in a series is noted with its bar, asset and call.
- **Lookback** 80 bars, more when an indicator needs more. `[LOOKBACK]` A script that sets it too short stops on the
  platform; here the indicators get the history they need, `LookBack` keeps the script's value and the run carries a note.
  `[LOOKBACK-RERUN]` An indicator that asks for more only while the script runs stops the run, and the worker starts it
  again with that lookback. The lookback lies before the start date; `[BAR-NUMBER]` bar `LookBack` is the first that may trade.
- **Entries** at the end of a bar at the current price, a long trade at the ask, a short trade at the bid; `Entry` as a
  stop (positive) or a limit (negative), a value below half the price is a distance. An entry whose stop or target lies on
  the wrong side is skipped and counted.
- `[MINUTE-WALK]` **Entry limits, stops, targets and trailing** are checked on every minute, with or without `TICKS`: the
  stop before the target within one minute, a level the minute opens beyond fills at the open.
- `[TMF-EVENTS]` **Trade management functions** run every bar, with `TICKS` every minute, and at the events: right
  before a trade opens at its limit (`TradeIsEntry`), right before it closes at its stop or target (`TradeIsStop`,
  `TradeIsProfit`) and once after it was closed. Their return value works as documented: 1 exit, 2 enter, 4 leave the
  limit alone, 8 once per bar, 16 at the events only.
- **Own headers** `[OWN-HEADERS]`: headers of the script's repository lie beside it (`run_zorro.py --deps`); of their
  functions only those the script reaches are translated.
- **Series** are the static arrays of the platform: one per call, in the order of the calls, shifted once per time frame.
- **Recursive indicators** (`EMA`, `ATR`, `RSI`, ...) run over `UnstablePeriod` bars at every call, so their value does not
  depend on the length of the history.

## Conventions of a corpus run

- The period of the run replaces the script's `StartDate` and `EndDate`.
- 1 lot of a currency pair is 1000 units; `Lots`, `Margin`, `Risk` and `Capital` work as the script sets them. `[CASH]` Lean
  gets cash no script uses up, the result states the equity from 100000 on: the platform goes on with a negative balance.
- The spread is the one of the data; what a script sets for `Spread`, `Commission`, `RollLong`, `Interest` and `Slippage` changes no
  fill.
  There is no slippage model, and commission and swap are not part of the run.
- `Hedge` is 1 unless the script sets it: an entry closes the opposite trades of the same asset and algo.
- A script without an `asset()` call trades the asset chosen in the platform's panel: `--default-asset`, EUR/USD unless
  given. `[ASSET-LIST]` `Assets` is the platform's default list, less the assets without data; a script's own list file is
  not there, but `run_zorro.py --asset-lists <csv list;assets>` can name its assets. `Symbol` is the asset's name unless the
  script sets it.
- `optimize()` returns its default value; `Train` mode, rules, factors and saved parameters do not exist.
- `[TRADE-VAR]` A trade variable outside a trade loop or a management function has no meaning on the platform; it gives the
  last trade of the current asset and algo, with a note.
- `random()` has a generator of its own with a fixed seed: runs repeat, but do not match the platform's numbers.
- `[EHLERS-CYCLE]` The filter constants of the dominant-cycle functions are not published; the shim uses Ehlers' own.
- `[NO-FILES]` Files a script writes stay in memory for the run. Plots, panels and message boxes do nothing; `quit()` ends
  the run.

## Not supported

- Trained models (`adviseLong`, `neural`, ...), option chains (`contract`, `combo`), network calls, data sets, R, Python and
  DLL functions: refused before the run, with the name and the line.
- Bars shorter than one minute.
- `call()`, series of structures and scripts that build trade records themselves are reported by the translator.

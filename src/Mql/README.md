# MQL4 / MQL5 (MetaTrader) on QuantroLean

MetaTrader 4 (MQL4) and MetaTrader 5 (MQL5) Expert Advisors compiled to C# and run as Lean algorithms: backtests on
Lean's tick data, parameter optimization with the QuantroLean optimizer and walk-forward through WfoCore. A sub-project
of QuantroLean, MIT licensed, written from scratch the way `src/Pine` is: its own compiler with a Roslyn back end and a
runtime, on top of Lean the way the NinjaShim host (`src/NinjaHost`) and the Pine host (`src/Pine/PineHost`) sit on it.

## Requirements

1. **MIT license** — everything in this folder, nothing copied from MetaQuotes or a GPL/AGPL project. MQL is MetaQuotes'
   proprietary language; only the published language documentation and the semantics measured by "MT4/MT5 (Server2)"
   (see References) are used, never MetaTrader's own source or runtime.
2. It runs on top of QuantroLean: Lean does the portfolio, the orders, the data and the results; the MQL engine sits on
   it the way the Pine engine does.
3. Our optimizer and walk-forward drive it: every `input` / `sinput` / `extern` variable of an EA is a parameter the
   optimizer can sweep, and the engine is a WfoCore host.
4. It runs on Lean's tick data (Dukascopy for forex and CFDs). For the differential test (below) the SAME ticks feed
   both engines.
5. **Roslyn is the back end**: the compiler emits C#, Roslyn compiles it in memory, no hand-written IL. The owner's
   question of 2026-12-16 settled this: "Roslyn" is the C#/VB compiler only; F# and C++/CLI are separate compilers that
   merely share the IL target; none takes MQL, so a hand-written IL emitter would be more work (own overload resolution,
   no verifier/optimizer) for the same MQL front end. The generated C# is also readable and debuggable.

## What MT4/MT5-exact means here

An EA on this engine must produce the same trades as the original MetaTrader strategy tester on the same bars/ticks,
trade for trade (time, price, volume, direction), and the same per-bar indicator values. Where MetaTrader's own numbers
are available (the headless MT5 tester, see References) they are the reference; the engine is wrong until it matches
them, and a construct the engine cannot execute faithfully is refused at compile time with the file, line and column,
never emitted as a silent approximation — the same rule as the Pine engine.

## Differential test (owner 2026-12-16)

> "Zum Testen nehme alle Bots, die Bots sammeln und MT4, MT5 kennen und schicke sie durch deinen neuen Compiler und als
> Vergleich durch den originalen MT4, MT5 Compiler. Dann muss das gleiche rauskommen. Verwende bei beiden natürlich die
> gleichen Backtest-Daten als Input."

The whole collected MQL4/MQL5 EA corpus runs through BOTH this compiler (→ Lean) and the original MT4/MT5
compiler+tester on the SAME backtest data; the results must match, trade for trade, the way Pine is checked against
TradingView. Data parity: both engines are fed from the SAME Dukascopy ticks — Lean via `src/DataSources/Dukascopy`,
MetaTrader as a custom symbol with those exact ticks imported (`MTx\MT5\Scripts\ImportTape.mq5` via
`CustomTicksReplace`, run by `Lib\CsToMql5\tools\mt5_strategy_pass.ps1`). MetaTrader builds its bars itself from those
ticks, so the comparison is on ticks, not bars. `tools/MqlCorpus` collects freely obtainable EAs (MQL5 CodeBase,
GitHub) into a working folder outside the repository, the way `tools/PineCorpus` does for Pine.

## MT4 vs MT5

Both are compiled by the same front end, with the version taken from the file extension (`.mq4` / `.mq5`) and the
`#property` / API surface. The differences the engine must honour:

| | MQL4 | MQL5 |
|---|---|---|
| Market data | `iMA(sym,tf,period,shift,method,price,bar)` returns the value directly | `iMA(...)` returns a handle; `CopyBuffer(handle,buf,start,count,dst)` reads values |
| Bars/series | predefined `Open[]`, `High[]`, `Close[]`, `Time[]`, `Bars` (series order, `[0]` = current) | `CopyRates`/`CopyClose`/… into arrays; `ArraySetAsSeries` chooses order; `Bars()` function |
| Trading | `OrderSend(sym,cmd,lots,price,slippage,sl,tp,…)`, `OrderSelect`, `OrderClose` | `MqlTradeRequest`/`OrderSend(req,res)`, or the `CTrade` class (Include\Trade\Trade.mqh) |
| Position model | every ticket a separate order (hedging) | one net position per symbol by default (netting), or hedging account |
| Entry points | `OnInit`/`OnTick`/`OnDeinit`/`start`/`init`/`deinit` (MQL4 legacy) | `OnInit`/`OnTick`/`OnDeinit`/`OnTimer`/`OnTrade`/`OnTradeTransaction` |
| OOP | none (procedural + structs) | classes, templates, interfaces, `new`/`delete`, references |

MQL5 is the superset; MQL4 is treated as a dialect (its legacy single-value indicator calls and `Order*` functions map
onto the same runtime). Semantics MetaTrader fixes that the language docs do not spell out are measured against the MT5
tester before they enter the runtime, never guessed — including the right-to-left argument evaluation order
"MT4/MT5 (Server2)" measured (`Lib\CsToMql5\README.md`). Their claim that MQL has no fused multiply-add is UNVERIFIED
and is treated as open until measured.

## Pipeline (same shape as src/Pine)

```
 expert.mq4 / expert.mq5
    |  Lexer      words, numbers, strings, operators, preprocessor lines; C-style, ; and { } carry structure
    v
 tokens
    |  Parser     recursive descent, precedence climbing; every node keeps its line and column
    v
 syntax tree (QuantroLean.Mql.Syntax)
    |  Binder     scopes, declarations, types, the built-in catalog, event handlers, inputs manifest
    v
 bound tree
    |  CodeGen    one C# class per EA: fields for globals and inputs, the event handlers as methods
    v
 C# source  (kept next to the results when asked, for reading)
    |  Roslyn     CSharpCompilation in memory -> collectible AssemblyLoadContext; cached by SHA-256 of source + compiler
    v
 MqlProgram instance (a fresh one per run)
    |  Host       Lean algorithm (MqlExpertAlgorithm) feeds ticks/bars, runs the broker emulator, mirrors fills to Lean
    v
 Lean results + trades CSV + report JSON (WfoCore schema)
```

## Layout (planned)

- `MqlCompiler` — lexer, parser, syntax tree (`Syntax`), the built-in catalog (`Builtins`), the binder (`Binding`) and
  the C# code generator with the Roslyn driver (`CodeGen`).
- `MqlRuntime` — values and series, the built-in library (indicators via Lean where it computes the same thing the same
  way, trade functions, `Mql*` structs), and the broker emulator with MetaTrader's fill and position rules.
- `MqlHost` / `MqlLauncher` — the Lean host (`MqlExpertAlgorithm`) and the launcher, as for Pine.
- `tests/` — parse, bind and run tests; the run test checked against the MT5 tester on identical ticks.
- `tools/MqlCorpus` — collects freely obtainable EAs into a working folder outside the repository.

## Status

Under construction (started 2026-12-16).

- **Front end — done.** `MqlCompiler/Syntax` (lexer, parser, syntax tree) and the parse test
  `tests/MqlCompiler.ParseTest`. Parses 7 of the 10 MetaQuotes example EAs (Moving Average and MACD Sample among them);
  the 3 that fail do so on known, not-yet-built features, not parser bugs: preprocessor macro expansion
  (`EVENT_MAP_BEGIN` and the event-map macros) and `typedef` function pointers.
- **Binder — done.** `MqlCompiler/Binding` (`MqlType`, `Symbols`, `Binder`) and the bind test
  `tests/MqlCompiler.BindTest`. Resolves user types, globals, functions and scopes, recognises the event handlers,
  collects the inputs manifest and infers a best-effort expression type for the integer-vs-floating division. It is
  lenient: an unresolved name is a built-in (not an error); the code generator reports the unsupported ones. All 7
  parsing example EAs bind with no errors.
- **Code generator, Roslyn driver and runtime — done; the first EA runs end to end.** `MqlCompiler/CodeGen`
  (`CSharpEmitter` turns the bound AST into C# deriving from `MqlProgram`, emitting MQL names verbatim;
  `MqlProgramCompiler` is the in-memory Roslyn driver, the same shape as the Pine driver, returning a
  `Func<MqlProgram>` factory from a collectible `AssemblyLoadContext`). `MqlRuntime` has the `MqlProgram` base (event
  dispatch, `Print`/`Comment`, `_Symbol`/`_Period`, a starter built-in set), the `IMqlEnvironment` the host attaches,
  and the market enums/constants. `src/Mql/examples/mini.mq5` compiles through the whole pipeline and runs:
  `tests/MqlCompiler.RunTest` drives `OnInit`/`OnTick`/`OnDeinit` with synthetic ticks.
- **Next:** grow the runtime's built-in set (indicators via Lean, the trade functions and `CTrade`, `MqlRates`/
  `CopyRates`/`CopyBuffer`) and the emitter (classes, dynamic arrays, `#include` resolution) to carry the real example
  EAs; the broker emulator with MT5 fill/position rules; the Lean host (`MqlExpertAlgorithm : QCAlgorithm`) and
  launcher; then the first EA checked trade-for-trade against the MT5 tester on identical Dukascopy ticks.

Reference semantics and the MT5 tester are owned by "MT4/MT5 (Server2)".

## References

- Measured MQL5 semantics, one row per C# construct → MQL5 with what was measured in MT5: `Lib\CsToMql5\README.md`
  ("How it works"); the byte-compared tests in `Lib\CsToMql5\tests\`.
- Runtime catalog (C# library → MQL5): `Lib\CsToMql5\NinjaShim\NsCs.mqh`, `NsCollections.mqh`, `NsReflection.mqh`.
- Headless MT5: compile `MTx\tools\mt5_compile.ps1`, tester `Lib\CsToMql5\tools\mt5_strategy_pass.ps1`, instance
  `C:\Users\HMz\Work\HOLD_MTX_TestInstances_20261014\mt5_test_instance` (one terminal at a time; coordinate with
  "MT4/MT5 (Server2)" on the bus before a run). Tick import: `MTx\MT5\Scripts\ImportTape.mq5`, `MTx\tools\tape_to_mt5.py`.
- Starter EAs: MetaQuotes samples `...\MQL5\Experts\Examples\Moving Average\Moving Average.mq5` and `MACD\MACD Sample.mq5`.

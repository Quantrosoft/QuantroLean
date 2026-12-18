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

It is built in two fidelity stages. **First (done): "open prices only".** The standalone backtest host (Status below)
runs an EA on bars and `tools/mql_diff.py` compares its trade list against MetaTrader 5 run in "open prices only" mode;
to remove any bar-aggregation doubt the exact MT5 bars are taken with `tools/BarDump.mq5` and fed to our host, so both
sides use byte-identical bars. **Then: "every tick based on real ticks" (Model 4).** The full-fidelity target replays
the same imported ticks on both sides (the ticks-parity paragraph above), which most intrabar-sensitive EAs need; the
host grows a tick-replay model to match it. A construct the host cannot execute faithfully is still refused, never
silently approximated.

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
- **Backtest host with a broker emulator — done; an EA produces a real trade list on bars, trade-for-trade matched to MT5.**
  `tests/MqlCompiler.RunTest/MqlBacktestEnvironment.cs` is an `IMqlEnvironment` that serves real OHLC bars and emulates
  the broker, so a compiled EA trades deterministically — the EA side of the differential test. Run it with
  `MqlCompiler.RunTest --backtest --bars <csv> [--out trades.csv] [--deals deals.csv] [--from D] [--to D] [--close-at-end]`
  `[--mql-symbol|--mql-period|--digits|--spread|--contract|--balance|--warmup]` (`--ma-probe <time>` dumps the SMA at a
  bar for diagnosis); it prints the trade list and a summary (closed trades, wins/losses, gross, profit factor, balance,
  equity). Fidelity model: MetaTrader 5 **"open prices only"** — per bar the quote is the open, `OnTick` fires once, then
  the bar's O→H→L→C path fills any stop-loss / take-profit at the level; the forming bar shows only its open and
  `tick_volume` 1, so an EA that gates on the first tick of a new bar behaves as in MT5. The rules below were measured on
  the GBE EURUSD reference: hedging account; a sell fills at the bar open (Bid), a buy at the open plus the bar's spread
  (Ask), and a spread-0 bar carries the last non-zero spread forward; the trade session is Mon–Fri and opens in the first
  five minutes of the server day are refused ("market closed"); at the end of the test the open position is closed at the
  last Close; each deal's profit is rounded to the account currency's cents, so an EA that sizes from its own deal history
  counts the same wins and losses MT5 does. A moving-average handle (SMA/EMA/SMMA/LWMA, `iMA`) is computed from the bars —
  the SMA by MetaTrader's own carried-forward recurrence (`SimpleMAOnBuffer`, seed then `prev + (new − dropped)/period`),
  not a fresh window sum, so its last floating-point bit matches MT5 at an exact price-vs-MA tie. The EMA (iMA method 1,
  `ExponentialMAOnBuffer` from the first bar), RSI (`iRSI`, Wilder smoothing) and MACD (`iMACD`, EMA(fast)−EMA(slow) with
  a simple-MA signal line whose SMA begins at `slowEMA−1`, as MetaTrader's built-in MACD does) are computed from the bars
  by the same carried-forward recurrences. An indicator read at the **forming bar** (series 0) is recomputed with its
  close equal to its open — MetaTrader's series 0 runs on a bar whose close is still its open — while series 1 is the
  previous bar's final value; `CopyBuffer` honours the destination array's `ArraySetAsSeries` flag so element 0 is the
  forming value, as MT5 delivers it. The Stochastic oscillator (`iStochastic`, MetaQuotes' `Stochastic.mq5` order: the
  lowest low and highest high over K bars, the slowing sum over the last bars newest first, `sumlow/sumhigh*100`, and a
  recursive simple-MA signal) is wired the same way, and so are the Bollinger Bands (`iBands`: a recursive simple-MA
  base, the population standard deviation over the window summed oldest-first with a fused multiply-add, the bands at
  base ± deviation·std; buffer 0 = base, 1 = upper, 2 = lower). `iCCI` (typical price, a recursive simple-MA mean, the
  mean-deviation scaling `s*0.015/period` left to right) and `iATR` (true range `max(high,close₋₁)−min(low,close₋₁)`, a
  simple moving average of it seeded at bar period−1) are wired the same way; only the MFI handle still returns the
  current price until wired and verified. `examples/btsmoke.mq5` (always in the market, fixed SL/TP) exercises the
  emulator's open / SL / TP path. The Ask quote the EA reads is the bid plus the spread normalized to the price grid
  (`NormalizeDouble(bid+spread·point, digits)`, as MetaTrader quotes it); the raw bid stays the exact feed double. At
  the end of the test the open position is closed at the last bar's close — a long at that close (Bid), a short at the
  close plus the bar's spread (the normalized Ask), the same side rule as any market close.
- **Differential test — PASSES for 34 real EAs (6 reference samples + all 28 Free Robots).** On MT5's own EURUSD M1 bars
  (dumped with `BarDump`, January 2024, warm-up history from 2023), all are **trade-for-trade identical** to MetaTrader
  5 (`mql_diff` VERDICT IDENTICAL, 0 price and 0 profit mismatches each), over nine indicators (SMA, EMA, RSI, MACD,
  Stochastic, Bollinger, CCI, ATR, MFI). The six reference samples:
  - **Moving Average** (SMA + money management): all 1410 round trips match in time, type, price, volume and profit
    (`mql_diff` VERDICT IDENTICAL), net −351.24 against MT5's −351.24 (the ≈0.83 balance gap is swap, posted outside the
    profit column).
  - **MACD Sample** (OOP `CSampleExpert`, `iMACD` + `iMA` EMA, take-profit and trailing stop) with `InpMACDOpenLevel=0`:
    all 50 round trips match (VERDICT IDENTICAL, 0 price and 0 profit mismatches), including the 1 take-profit fill and
    33 trailing-stop modifications. The EMA, MACD main and the iMA EMA buffers also match MT5's per-bar `iMACD`/`iMA`
    dump to ~1 ULP (the terminal's native indicators use 80-bit intermediates; the sub-ULP drift flips none of the 50
    trades). A tighter variant (trailing 5, TP 10) is 195 of 196 — the one divergence is a trailing-stop trigger that sits
    exactly on MetaTrader's strict `> distance` boundary and turns on the ask to the fifth digit, a precision limit of the
    open-prices bar model, not a structural difference.
  - **StochSample** (crosses of `iStochastic(5,3,3,MODE_SMA,STO_LOWHIGH)`, buy below 20 / sell above 80, close on the
    opposite cross, no SL/TP): all 1417 round trips match (VERDICT IDENTICAL, 0 price and 0 profit mismatches). The
    forming Stochastic main and signal at series 0 and 1 match MT5's per-tick dump bit for bit on all 31658 ticks, with
    zero cross-relation flips. Fed with the %.17g OHLC MT5 dumped: 3540 of the range's bars carry a price 1 ulp off its
    5-digit value, which shifts the oscillator by up to 4.4e-10, so the 5-digit bars of cases 1 and 2 cannot rebuild it.
  - **BandsSample** (re-entries into `iBands(20,0,2.0,PRICE_CLOSE)`: long when the previous close is at/below the lower
    band and the Bid crosses back above it, the mirror for shorts, exit when the Bid reaches the middle band): all 939
    round trips match (VERDICT IDENTICAL, 0 price and 0 profit mismatches). The forming base, upper and lower at series 0
    and 1 match MT5's per-tick dump bit for bit on all 31658 ticks. The built-in `iBands` is not `Examples\BB.mq5`; its
    standard deviation is the running fused-multiply-add sum over the window (without the FMA, 26 bars drift 1 ulp).
  - **CciAtrSample** (`iCCI(14,PRICE_TYPICAL)` crosses of ±100, exit at `iATR(14)` from the open price): all 2202 round
    trips match (VERDICT IDENTICAL, 0 price and 0 profit mismatches). The forming CCI and ATR at series 0 and 1 match
    MT5's per-tick dump bit for bit on all 31658 ticks. Both are the built-in indicators, not `Examples\CCI.mq5` /
    `Examples\ATR.mq5` (whose first values and scaling differ). The one exit that first came out a bar late is the fix
    above: MT5's Ask quote is the normalized `bid+spread·point`, and the raw binary sum was 1 ulp high, so the strict
    `Ask ≤ open−atr` compare missed; normalizing the Ask makes all 2202 match.
  - **MfiSample** (`iMFI(14,VOLUME_TICK)` crosses of 20/80, exit at 50, the MACD Sample trade classes): all 248 round
    trips match (VERDICT IDENTICAL, 0 price and 0 profit mismatches). `iMFI` is the built-in, not `Examples\MFI.mq5`:
    `tp=(h+l+c)/3`; for each bar `i ≥ period` a fresh sum over `k=i-period+1..i` oldest first, `pos=fma(volume[k],tp[k],pos)`
    when `tp[k]>tp[k-1]` and `neg=fma(…)` when `tp[k]<tp[k-1]` (the same fused multiply-add as the iBands std), then
    `mfi = neg≠0 ? 100−100/(1+pos/neg) : 100`, first value at index `period`; volume is the bar tick volume, the forming
    bar uses `tp=open` and tick volume 1. Bit-equal to MT5 on 402998/402998 (MFI 14) and 402975/402975 (MFI 37).

  All 28 **Free Robots** are MetaQuotes' candlestick EAs (7 pattern families × the iCCI / iRSI / iStochastic / iMFI
  filter variants), each with an entry on a completed-bar pattern, a signal close and a bar-count hold timer
  (`BarsHold` over `CopyRates(open_time, TimeCurrent())`), several of them on a hedging account (long and short open at
  once). All 28 are trade-for-trade identical over the month (thousands of round trips in the DarkCloud/Engulfing pairs).
  It took two measured MT5-fidelity fixes beyond the samples: (1) no SL/TP fill in the 00:00–00:05
  market-closed window (a session-open spread spike otherwise tripped a short's stop at a level MT5 never fills), and
  (2) consuming MT5's **exact open-tick time** (the bars file's `tickutc` column). MT5 "Open prices only" stamps most
  bars' open tick at the bar open, but ~95 of the month's 31658 bars at a sub-minute `+30 s` (no gap/spread/quiet rule
  reproduces which) — that sub-minute `POSITION_TIME` shifts the `BarsHold` `CopyRates` window by one bar, so a time exit
  lands one M1 off; feeding MT5's own tick time (not a guessed rule) makes all three day-boundary cases match.
  The MT5 references (deals ledgers, modification logs, per-tick indicator dumps, per-bar tick times and the measured
  fill rules) came from "MT4/MT5 (Server2)".
- **Differential-test tooling — done.** `tools/mql_diff.py` compares our host's trade list against MetaTrader 5's for the
  same EA on the same bars (exit 0 = identical within tolerance); it reads a round-trip CSV (ours, NsHost `_trades.csv`,
  or generic) or an MT5 deals ledger (IN/OUT rows paired into round trips). `tools/BarDump.mq5` is a probe EA that dumps
  the MT5 tester symbol's exact bars in the layout `--bars` reads, so both sides compare on identical bars; `--bars` also
  reads an optional `tickutc` column (MT5's exact open-tick time per bar) that the host uses for `TimeCurrent` and
  `POSITION_TIME`. `BarDump` (1.10) writes it as its last column: the time of each bar's first tick in the pass, in the
  clock and format of `endUtc` (the broker's server time), empty for the warm-up bars before the tester range.
- **Next:** widen the corpus to further collected EAs (adding any new indicator the same verified way, each against an
  MT5 reference); a tick-replay
  fidelity model to match MT5 "every tick based on real ticks" (Model 4) on imported ticks; finally the in-Lean host
  (`MqlExpertAlgorithm : QCAlgorithm`) and launcher, so an EA also runs inside Lean itself, not only the standalone host.

Reference semantics and the MT5 tester are owned by "MT4/MT5 (Server2)".

## References

- Measured MQL5 semantics, one row per C# construct → MQL5 with what was measured in MT5: `Lib\CsToMql5\README.md`
  ("How it works"); the byte-compared tests in `Lib\CsToMql5\tests\`.
- Runtime catalog (C# library → MQL5): `Lib\CsToMql5\NinjaShim\NsCs.mqh`, `NsCollections.mqh`, `NsReflection.mqh`.
- Headless MT5: compile `MTx\tools\mt5_compile.ps1`, tester `Lib\CsToMql5\tools\mt5_strategy_pass.ps1`, instance
  `C:\Users\HMz\Work\HOLD_MTX_TestInstances_20261014\mt5_test_instance` (one terminal at a time; coordinate with
  "MT4/MT5 (Server2)" on the bus before a run). Tick import: `MTx\MT5\Scripts\ImportTape.mq5`, `MTx\tools\tape_to_mt5.py`.
- Starter EAs: MetaQuotes samples `...\MQL5\Experts\Examples\Moving Average\Moving Average.mq5` and `MACD\MACD Sample.mq5`.

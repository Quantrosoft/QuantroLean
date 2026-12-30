# QuantroLean — notes for an AI assistant

You are helping someone use this repository. `README.md` is the full guide (layout, build, run, every feature). This
file says what the repository can do and how to drive it without breaking anything. Read both before the first build.

QuantroLean is a set of projects on top of [QuantConnect Lean](https://github.com/QuantConnect/Lean), the open-source
algorithmic trading engine. Lean is consumed as the official `QuantConnect.*` NuGet packages; this repository holds the
launchers, example algorithms, a data folder and extensions.

## Language

Talk to the user in the user's language: answers, questions, plans and reports. Keep in ENGLISH: this documentation,
the code, the comments and everything the programs print — quote program output and log lines verbatim in English and
explain them in the user's language.

## What this repository can do

See the feature table in `README.md`. In short:

- **Lean as the official NuGet packages**, one version for all of them (`Directory.Packages.props`), with the launcher,
  optimizer and downloader as projects of this solution.
- **Example algorithms** in C# (`src/Algorithms/QuantroLeanAlgo.CSharp`) and Python (`src/Algorithms/QuantroLeanAlgo.Python`).
- **Run NinjaTrader 8 strategy source unchanged on Lean** (the NinjaShim): backtest a NinjaScript strategy on Lean's
  tick data, with tick-exact equity-drawdown measurement. Needs a local NinjaTrader 8 for its stock indicators and
  bars types.
- **NinjaTrader 8 as a Lean brokerage** (futures): live connection, accounts and market data of a local NinjaTrader 8
  through a companion gateway process. The gateway companion is bundled (binaries only, no source) and copied next to
  the launcher, so a clone live-connects out of the box; `NinjaTrader8LiveTicksAlgorithm` is a read-only live-ticks
  example.
- **Dukascopy** as a free source of historical tick data (forex and CFDs): an in-repo data-source project
  (`src/DataSources/Dukascopy`), referenced by the launcher and downloader, so a clone downloads out of the box.
- **Monte Carlo** analysis of a strategy: resampling the closed trades (`tools/MonteCarlo`), and re-running the
  backtest on synthetic price paths (`tools/MonteCarloSpp`).
- **Pine Script (TradingView) strategies on Lean** (`src/Pine`): an own compiler with a Roslyn back end and a
  runtime, driven by the optimizer and the WfoCore walk-forward and checked trade for trade against TradingView's own
  trade lists (the per-bar check of plots against the chart export is not built yet). It has: lexer, parser, syntax
  tree and binder (checked against a built-in catalog made by
  `tools/PineBuiltinCatalog`; state layouts per call site and the inputs manifest; Pine v1-v4 upgraded to v5 and
  library imports linked), the C# code generator with the Roslyn driver, the runtime library
  (`src/Pine/PineRuntime`: built-ins, broker emulator, script runner), the Lean host (`src/Pine/PineHost`, launcher
  `src/Pine/PineLauncher`: a strategy through Lean, checked against the emulator on every bar) and the WfoCore host
  (`tools/PineLeanHost`: a backtest with Quantrosoft's report, and the walk-forward), with a parse test, a bind test,
  a run test and a check of the broker emulator's sizing, margin and fill rules (`tests/PineRuntime.GateTest`); design in
  `src/Pine/README.md`.
  `tools/TradingViewBarDump` takes a chart's bars out of the Pine logs on any TradingView plan (the chart export is
  paid): indicator, browser-console collector and CSV converter. `tools/PineFeeds` writes further bars feeds (other
  timeframes and symbols, for `request.security()`) from published exchange data. `tools/PineCorpus` collects every
  freely obtainable Pine script (GitHub, Hugging Face) into a working folder outside the repository and reports the
  parse test per source.
- **Walk-forward and backtests of a C# or Python Lean algorithm with Quantrosoft's report** (`tools/LeanWfoHost`): one
  backtest or a WfoCore walk-forward of any Lean algorithm, every pass driven through `QuantroLeanLauncher`, with the
  trades/equity-drawdown report, Calmar/Sharpe/Sortino (CoFu), goal fitness (QuantroFitness), per-window winner configs
  and the trial ledger with the Deflated Sharpe ratio — the Lean sibling of `tools/PineLeanHost`.

## Build

Requires the .NET 10 SDK.

    dotnet build QuantroLean.sln

With NinjaTrader 8 installed (Windows only):

    dotnet build QuantroLean.NinjaTrader.sln

## Sample data

No data is part of this repository; the examples run on Lean's sample data. `tools/SampleData` puts it into `data/`
and checks every file against its size and SHA-256 at the Lean commit of the package version; a file with other content
stops it. The market-hours database (`market-hours.json`, which Lean reads, and the older format
`market-hours-database.json`) and the symbol-properties database are Lean's base with this repository's own Dukascopy
rows (the MIT overlay in `data-overlay/`) merged in. Run the tool again after an update of the Lean packages.

    dotnet run --project tools/SampleData -- --to data --download

## Run a backtest

Each tool reads `config.json` from the current directory, so run the tool from its output folder.

    cd src/Lean/QuantroLeanLauncher/bin/Debug
    QuantroLeanLauncher

The default configuration backtests the example `SmaCrossoverAlgorithm` on the SPY minute sample data. Command-line
options override the configuration, for example `--algorithm-type-name`, `--algorithm-location` and `--data-folder`.
Python algorithms need Lean's Python runtime (see `README.md`).

The launcher exits automatically when the run finishes (`close-automatically` is `true` in `config.json`; set it to
`false` to keep the console open until a key press). On the sample data two `ERROR` lines are expected and harmless:
`map_files` and `interest-rate.csv` are missing — the examples use neither equity symbol mapping nor an interest-rate
curve, so the results are unaffected.

## Optimize

    cd src/Lean/QuantroLeanOptimizer/bin/Debug
    QuantConnect.Optimizer.Launcher

The optimizer's `config.json` searches the example's parameters; each backtest runs as a separate `QuantroLeanLauncher` process.

## Download historical data

    cd src/Lean/QuantroLeanDownloader/bin/Debug
    QuantroLeanDownloader --tickers <SYMBOLS> --data-downloader <NAME> --data-type Quote --security-type <TYPE> \
                 --market <MARKET> --resolution Tick --start-date YYYYMMDD --end-date YYYYMMDD

Downloaded ticks are written to the data folder and also aggregated to minute, hour and daily quote bars, with UTC as
the data and exchange time zone. For the free Dukascopy source see the next section.

## NinjaTrader 8 strategies on Lean (NinjaShim)

A NinjaScript strategy (a `NinjaTrader.NinjaScript.Strategies.Strategy` subclass, written for NinjaTrader 8) is compiled
unchanged together with the shim and the Lean host into one algorithm assembly and run by Lean as `NinjaScriptAlgorithm`:

    dotnet build QuantroLean.NinjaTrader.sln
    cd src/Lean/QuantroLeanLauncher.NinjaTrader/bin/Debug
    QuantroLeanLauncher.NinjaTrader

What it does and does not do:

- The strategy's bars are built from Lean's ticks; with `verify-bars` each bar is compared with Lean's own
  consolidation and a difference stops the run. Fills follow NinjaTrader's rules (buy at ask, sell at bid, stops on the
  opposite side, stop loss and target checked tick by tick, open positions closed at the regular session end). Every
  order goes to Lean as a market order; the host compares the positions after every tick and stops on a difference, and
  measures the equity drawdown itself with the open position at its exit price.
- Equities, forex, CFDs and futures. Primary series: time (`Minute,N` / `Second,N`), tick count (`Tick,N`), and the
  hosted NinjaTrader bars types `Range,N` and `Renko,N` (these need the shim built with a local NinjaTrader 8 install).
- NinjaTrader's chart drawing and GUI are stubs. The ATM API (`AtmStrategyCreate` and the rest) does not exist in the
  shim; a strategy that calls it does not compile.

`tests/NinjaHost.SmokeTest` runs the example end to end and checks bars, trades and every fill against Lean (exit code
0 = pass); `--config <file>` runs another configuration.

## NinjaTrader 8 brokerage (live)

`src/Brokerages/NinjaTrader8` is a Lean brokerage and live data source for NinjaTrader 8 futures, in the same shape as
Lean's other brokerages. It trades one account of one connection configured in a local NinjaTrader 8, through a
companion gateway process it talks to over a local TCP socket. Configure it in `config.json` (keys in `README.md`).
Market, limit, stop market and stop limit orders; Day or GoodTilCanceled; whole futures contracts. History is not
served. On connect it checks the gateway's wire-protocol version (the `hello` reply's first field) and stops loudly if
it does not match the version the brokerage was built for. The gateway companion is bundled as binaries only (no
source) in `src/Brokerages/NinjaTrader8/gateway/`, copied next to the launcher so a clone live-connects out of the box
and `ninjatrader8-gateway` defaults to it; it is a separate, licensed build and keeps its native core current itself.
Run it live
with the `live-ninjatrader8` environment; `NinjaTrader8LiveTicksAlgorithm` is a read-only example that streams one
futures contract's live ticks to the console (parameter `nt8-contract`, e.g. `MNQ 12-26`) and places no orders.

## Dukascopy historical data (free)

The data source `QuantConnect.DataSource.Dukascopy` (`src/DataSources/Dukascopy`) downloads free historical tick
data for forex and CFDs from Dukascopy's public feed. It is part of this repository and is referenced by
`QuantroLeanLauncher` and `QuantroLeanDownloader`, so a clone can download Dukascopy data out of the box. Run a download through
`QuantroLeanDownloader`:

    QuantroLeanDownloader --tickers EUR_USD --data-downloader DukascopyDataDownloader --data-type Quote \
                 --security-type Cfd --market dukascopy --resolution Tick --start-date 20240102 --end-date 20240103

Notes:

- Symbols use Lean's Dukascopy names (`EUR_USD`, `XAU_USD`, `DEU.IDX_EUR`, ...); the full list is the `dukascopy`
  market in `data/symbol-properties/symbol-properties-database.csv`. The Dukascopy instrument code and the price scale
  are read from that file (its market ticker and minimum price variation), so there is no hard-coded table.
- Times are UTC. The feed serves one LZMA-compressed file per instrument and hour; hours without data (weekends,
  holidays, before the instrument existed) are simply absent.
- The feed throttles heavy use, so large ranges are slow. The downloader paces its requests and retries transient
  throttling (HTTP 503/429) patiently; a truly corrupt file stops the run rather than writing a gap.

## Monte Carlo

`tools/MonteCarlo` resamples a strategy's closed-trade profits (reshuffle, bootstrap, block bootstrap, stationary
bootstrap) and reports the distribution of net profit, equity drawdown, profit factor, Sharpe ratio and final
equity (mean/median/min/max/P5/P95, histograms, the real run's percentile) with the risk measures P(profitable),
risk of ruin, value at risk, conditional VaR and equity confidence bands. Input is a CSV of closed-trade profits,
for example the closed trades of a QuantroLean backtest result (`totalPerformance.closedTrades[].profitLoss`). Output is
CSV / JSON / optional HTML; the same seed gives an identical result. `tools/MonteCarloSpp` is the synthetic price
path method: it resamples the backtest's bar returns, writes synthetic Lean data and re-runs the whole backtest on
each path (so it is much slower). Drawdown always means the equity drawdown, built from the trades, not from daily
returns. Both tools are an independent implementation from the methods' textbook definitions.

    cd tools/MonteCarlo/bin/Debug
    MonteCarlo --trades trades.csv --method bootstrap --iterations 2000 --seed 42 --html

## Python strategies of other platforms (src/Shims/Python)

freqtrade, backtrader, backtesting.py and vectorbt strategies run unchanged: the packages in `src/Shims/Python`
stand in for `backtrader`, `backtesting`, `vectorbt`, `talib`, `freqtrade` (with qtpylib), `technical`, `pandas_ta`, `ta` and `finta` under the
same import paths, names, parameters and results. All of it is own code (MIT); the originals were only run and compared as black boxes.
Lean's indicators are used where Lean computes the same thing the same way.

- One strategy file: `python -I src/Shims/Python/quantrolean_shims/run_freqtrade.py --file <strategy.py> --run-dir
  <empty folder>` (or `run_backtrader.py` / `run_backtestingpy.py` / `run_vectorbt.py`, same arguments) writes `result.json` (per class: trades, net, equity
  drawdown, or the exception with where it lies: shim, strategy, library, missing-module). Bars come from
  `%LOCALAPPDATA%\Quantrosoft\BotCorpus\bars` (`quantrolean_shims/bars.py`).
- Differential test: `QL_BT_REFERENCE` / `QL_BTPY_REFERENCE` / `QL_VBT_REFERENCE` = site folder of the original
  backtrader / backtesting.py / vectorbt makes the worker run the file on the original, same bars (docs/TESTING.md
  section 17).
- A strategy file is untrusted: it runs in its own `python -I` process behind `quantrolean_shims/sandbox.py`.
- Lean algorithms of a corpus (C# and Python): `tools/BotCorpus/lean_bars.py` writes a Lean data folder from the corpus
  bars, `tools/BotCorpus/run_lean.py` runs one file through `tools/LeanCorpus` (compile with a refusal scan, then a
  backtest with tickers mapped to corpus symbols) - docs/TESTING.md section 18.
- NinjaTrader 8 strategies of a corpus: `tools/BotCorpus/lean_ticks.py` writes Lean ticks from the corpus bars,
  `tools/BotCorpus/run_nt8.py` compiles one file with `tools/NinjaCorpus` (NinjaShim + NinjaHost + the local NT8 stock
  files in one assembly, repository files with `--deps`) and runs each strategy class on `NinjaScriptAlgorithm` -
  docs/TESTING.md section 19. NT8 stock sources are read from the local installation, never copied into the repository.
- A corpus: `tools/BotCorpus/run_corpus.py` (one process per bot, N at a time) and `tools/BotCorpus/gap_report.py`
  (what stops how many bots). The corpus stays outside the repository.
- Fidelity and the known differences per package: `src/Shims/Python/README.md`. A gap is fixed in the shim, never
  by changing a strategy.

## Pine Script (TradingView) on Lean

`src/Pine` is the Pine Script sub-project: `PineCompiler` (lexer, parser, syntax tree, built-in catalog, binder with
the state layouts, the inputs manifest, the v1-v4 upgrade and the library linker, and the C# code generator with the
Roslyn driver), `PineRuntime` (the built-ins, the broker emulator with TradingView's rules and the script runner), then
the Lean host and a WfoCore host, all described in `src/Pine/README.md`. Rules: a construct the engine cannot execute
as TradingView does is refused at compile time with file, line and column, never approximated silently; ideas may come
from the open Pine implementations named there, code never (MIT); test inputs that are not ours (the pineforge corpus,
TradingView's documentation examples) stay outside the repository and are passed by path. The parse test:

    tests/PineCompiler.ParseTest/bin/Debug/PineCompiler.ParseTest [--quiet] [--skip <file name>]... <file-or-directory>...

Exit code 0 = every file parsed; the commands and expected numbers are in `docs/TESTING.md`, step 10. The bind test:

    tests/PineCompiler.BindTest/bin/Debug/PineCompiler.BindTest [--quiet] [--all] [--state] [--examples N] [--libraries <dir>]... [--any-library-version] [--skip <file name>]... [--expect-error <file name>]... <file-or-directory>...

Exit code 0 = no unexpected error and every `--expect-error` file rejected; commands and expected numbers in
`docs/TESTING.md`, step 11. An error on a script published on TradingView is a gap of the catalog
(`src/Pine/PineCompiler/Builtins/builtins.manual.txt`, every entry with its evidence) or of the binder, never of the
script. The run test (build it with `-c Release`; Debug runs about five times slower):

    tests/PineCompiler.RunTest/bin/Release/PineCompiler.RunTest --bars <csv> [--ticker T] [--quiet] [--limit N] [--threads N] [--time-limit S] [--examples N] [--dump <dir>] [--only <class>] [--version N]... [--libraries <dir>]... [--any-library-version] [--fingerprints <file>] [--trades <dir>] [--evaluate-all-requests] [--bar-magnifier-bars N] [--feed <csv>]... [--skip <file name>]... <file-or-directory>...

Exit code 0 = no script in the classes `codegen` (a fault of the generator) and `crash`; commands and expected numbers
in `docs/TESTING.md`, step 12. `--libraries` names the folders of imported libraries (`tools/PineCorpus/libraries.py`
builds one); a script run on a library copy of unknown version is counted as `unverified`. `--feed` adds bars of
another timeframe or symbol for `request.security()` (the symbol in `<csv>.json`; `tools/PineFeeds` writes them from
Binance kline files); a run that read bars from outside TradingView is `unverified` as well.

Run a Pine strategy through Lean with the Pine launcher (`src/Pine/PineLauncher`, the Lean host
`PineScriptAlgorithm` in `src/Pine/PineHost`); its `config.json` runs `src/Pine/examples/sma_cross.pine` on the bars in
`data/tradingview/SPY_1D.csv` (a chart taken out of TradingView with `tools/TradingViewBarDump`; data, not committed):

    dotnet build src/Pine/PineLauncher/PineLauncher.csproj
    cd src/Pine/PineLauncher/bin/Debug
    QuantroLeanLauncher.Pine

The parameters (`script`, `bars`, `ticker`, `prefix`, `feeds`, `libraries`, `start`, `end`, `sizes-proportional`,
`input:<key>` or `input-<N>`, ...) are in `src/Pine/README.md`, Lean host. The host runs the script with TradingView's
broker emulator, mirrors every fill to Lean, stops on any difference of position or equity between Lean and the
emulator, measures the equity drawdown on the emulator's intrabar path and writes the trade list as
`<script>-<ticker>-trades.csv` next to Lean's results. Built with Quantrosoft's in-repo TdsCommons library (`src/Lib/TdsCommons`), it adds
Calmar, Sharpe and Sortino (CoFu) and the goal fitness (QuantroFitness) as the summary statistics `CoFu Calmar`,
`CoFu Sharpe`, `CoFu Sortino`, `Evenness`, `Winners Per Month` and `Goal Fitness`.
Expected output in `docs/TESTING.md`, step 13. To optimize a Pine strategy, run the optimizer from
`src/Pine/examples/optimizer` (its `config.json` passes the inputs as `input-<N>` and names the target with the full
path, `Statistics.Goal Fitness`; a bare name is never found); expected output in `docs/TESTING.md`, step 14.
For a walk-forward, `tools/PineLeanHost` (uses Quantrosoft's in-repo WfoCore library, `src/Lib/WfoCore`):

    dotnet build tools/PineLeanHost/PineLeanHost.csproj
    tools/PineLeanHost/bin/Debug/PineLeanHost wfo --script=<file.pine> --bars=<chart.csv> --opt=input-1:2:4:1,... \
        --start=DD/MM/YYYY --end=DD/MM/YYYY --wfo-is=2y --wfo-oos=6m --wfo-out=<folder> --criteria=goal

Every pass is a `PineLeanHost backtest` child that writes Quantrosoft's backtest report (the host's parameter
`report-json`). Each window's chosen set is written as `w<NN>_winner.json`, a launcher configuration that runs with
`QuantroLeanLauncher.Pine --config <file>`; built with the in-repo Quantrosoft TdsCommons, every
evaluated set is a row of the script's trial ledger and `wfo_summary.json` gets `overfit` (Deflated Sharpe ratio and the
rest). Options in `tools/PineLeanHost/README.md`, expected output in `docs/TESTING.md`, step 15.

## Walk-forward of a C# or Python algorithm (LeanWfoHost)

`tools/LeanWfoHost` is the Lean sibling of `tools/PineLeanHost`: `backtest` runs one backtest of a C# or Python Lean
algorithm through `QuantroLeanLauncher` and writes Quantrosoft's report (`report-json`) from Lean's own result JSON;
`wfo` is Quantrosoft's WfoCore walk-forward with this tool as its host (uses the in-repo `src/Lib/WfoCore` and
`src/Lib/TdsCommons`), every pass a `LeanWfoHost backtest` child.

    dotnet build tools/LeanWfoHost/LeanWfoHost.csproj
    cd src/Lean/QuantroLeanLauncher/bin/Debug   # the launcher and the C# algorithm are built here
    tools/LeanWfoHost/bin/Debug/LeanWfoHost backtest --algorithm-type-name=SmaCrossoverAlgorithm \
        --algorithm-language=CSharp --algorithm-location=QuantroLeanAlgo.CSharp.dll \
        --report-json=<report.json> --start=07/10/2013 --end=11/10/2013
    tools/LeanWfoHost/bin/Debug/LeanWfoHost wfo --algorithm-type-name=SmaCrossoverAlgorithm \
        --algorithm-language=CSharp --algorithm-location=QuantroLeanAlgo.CSharp.dll \
        --opt=fast-period:5:15:5 --start=01/01/2016 --end=31/12/2019 --wfo-is=2y --wfo-oos=6m \
        --wfo-out=<folder> --criteria=goal

Because a Lean algorithm sets its own backtest period in `Initialize`, `--start` / `--end` reach the algorithm as the
parameters `wfo-start` / `wfo-end` (`yyyy-MM-dd`); a walk-forward-ready algorithm reads them (both example algorithms
do). A Python algorithm needs Lean's embedded Python runtime: install Python 3.11 with `pandas`/`numpy` and set
`PYTHONNET_PYDLL` to its `python311.dll` (a C# algorithm needs nothing of this). Options and the expected output are in
`tools/LeanWfoHost/README.md` and `docs/TESTING.md`, step 16.

## Reporting results

- Report numbers only from the result files and name the file. "Drawdown" means the equity drawdown, which the
  NinjaShim host measures per tick and writes next to Lean's results as `<strategy>-<symbol>-trades.csv`.
- A non-zero exit code is a result, not something to retry blindly; read the log and quote the relevant lines.

## Rules for an assistant

1. Never commit data; `tools/SampleData` and the downloaders fetch it and git ignores it.
2. Keep the code, the comments, `README.md` and this file in sync — after any change, no stale names or paths remain.
3. Build before you say it is done. For the NinjaShim, the smoke test's exit code 0 is the pass.
4. The NinjaTrader bars types and the live brokerage need a local NinjaTrader 8; without it, build `QuantroLean.sln` only.

## License

Every source file in this repository carries an MIT header (Quantrosoft Pte. Ltd.) and the umbrella `LICENSE.txt` is
the MIT License. No Lean source is copied in: Lean is used as the official `QuantConnect.*` NuGet packages (Apache
License 2.0, restored from NuGet, not redistributed). The bundled NinjaTrader 8 gateway binaries in
`src/Brokerages/NinjaTrader8/gateway/` (`NinjaTrader8.Gateway.exe`, `NinjaTrader8.Gateway.exe.config`,
`nt8native.dll`) are **not** open source: they are proprietary (Copyright &copy; Quantrosoft Pte. Ltd., all rights
reserved) and licensed only under Quantrosoft's own terms &mdash; see `src/Brokerages/NinjaTrader8/gateway/LICENSE.txt`.

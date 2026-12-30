# QuantroLean

Projects on top of [QuantConnect Lean](https://github.com/QuantConnect/Lean), the open-source algorithmic trading
engine. Lean is consumed as the official `QuantConnect.*` NuGet packages; this repository holds the launchers,
example algorithms, a data folder and extensions.

## Features

| Feature | Status |
|---|---|
| Lean as the official NuGet packages, one version for all of them, weekly Dependabot updates | available |
| Launcher, optimizer and downloader as projects of this solution | available |
| Downloader: downloaded ticks are also aggregated to minute, hour and daily quote bars | available |
| Example algorithm in C# and Python, with a tool that fetches the sample data from Lean bit-exact | available |
| Market hours and symbol properties for Dukascopy forex and CFD symbols | available |
| Run NinjaTrader 8 strategy source code unchanged on Lean (NinjaShim), backtest on Lean's tick data with tick-exact equity-drawdown measurement | available: equities, forex, CFDs, futures; primary series time / tick / Range / Renko bars |
| Run NinjaTrader 7 strategy source code on Lean: a layer on the NinjaShim (`src/Ninja7Shim`) gives the older API back | works on the bot corpus: time bars, backtest only (`src/Ninja7Shim/README.md`) |
| NinjaTrader 8 strategies live through Lean's brokerages | built in, not yet run live |
| Run MultiCharts .NET strategy source code (PowerLanguage .NET) unchanged on Lean (`src/MultiChartsShim`), and EasyLanguage strategies translated to it (`tools/EasyLanguage`) | works on the bot corpus: time bars, further series and the volume profile of the same symbol, dated futures; portfolios of several strategies and broker functions not (`src/MultiChartsShim/README.md`) |
| Run Zorro trading scripts (lite-C), translated to C# (`tools/LiteC`), on Lean (`src/ZorroShim`) | works on the bot corpus: minute bars and longer; trained models, option chains and DLL functions not (`src/ZorroShim/README.md`) |
| Run AmiBroker formulas (AFL) as strategies on Lean, evaluated bar by bar as they would trade live (`src/AflShim`) | works on the bot corpus: one market at a time, minute bars and longer; portfolio features and script blocks not (`src/AflShim/README.md`) |
| Run Sierra Chart trading studies (ACSIL, C++) as strategies on Lean without compiling them: clang writes the syntax tree, the shim interprets it (`src/SierraShim`) | works on the bot corpus: one chart, minute bars and longer; footprint, market depth and other charts not (`src/SierraShim/README.md`) |
| Run ProRealTime trading programs (ProBuilder / ProOrder) as strategies on Lean (`src/ProBuilderShim`) | works on the bot corpus: one market at a time, minute bars to weekly ones; other time frames inside a program and arrays not (`src/ProBuilderShim/README.md`) |
| NinjaTrader 8 as a Lean brokerage: live connection, accounts and market data of a local NinjaTrader 8 (futures) | available; orders built, not yet run live |
| Gateway companion bundled (binaries only, no source) and copied next to the launcher, so a clone live-connects out of the box; the host keeps its native core current itself | available |
| Read-only live example: stream a NinjaTrader 8 contract's ticks to the console (NinjaTrader8LiveTicksAlgorithm) | available; needs a local NinjaTrader 8 and the gateway companion |
| Dukascopy as free source of historical data, mainly forex and CFDs | available |
| Monte Carlo analysis of a strategy: trade resampling (reshuffle, bootstrap, block, stationary) and synthetic price paths | available |
| Python strategies of other platforms unchanged (Python shims): freqtrade, backtrader, backtesting.py and vectorbt strategies with the libraries they import (TA-Lib, qtpylib, technical, pandas-ta, ta, finta), compared case by case with the originals and run over a corpus of published bots | works: freqtrade, backtrader, backtesting.py and vectorbt strategies run on the corpus bars with their own backtest engines (`src/Shims/Python/README.md`); not yet as a Lean algorithm |
| Pine Script (TradingView) strategies on Lean: own compiler (Roslyn back end) and runtime, driven by the optimizer and the WfoCore walk-forward, verified against TradingView's chart and trade-list exports | works: lexer, parser, syntax tree and binder (names, types, qualifiers, calls against the built-in catalog, state layouts per call site, inputs manifest; Pine v1-v4 upgraded to v5, library imports linked), the C# code generator with the Roslyn driver, the runtime library (built-ins, broker emulator, script runner, `request.security` on the chart's bars and further feeds), the Lean host with the optimizer and the WfoCore walk-forward (`tools/PineLeanHost`), with a parse test, a bind test and a run test; checked trade for trade against TradingView's own trade lists; the per-bar check of plots against TradingView's chart export is not built yet (`src/Pine/README.md`) |

## Layout

| Path | Content |
|---|---|
| `Directory.Packages.props` | package versions; all `QuantConnect.*` packages share one Lean version |
| `Directory.Build.props` | repository-wide MSBuild properties |
| `QuantroLean.sln` | everything that builds without NinjaTrader |
| `QuantroLean.NinjaTrader.sln` | the NinjaScript projects; needs NinjaTrader 8 on the PC |
| `src/Lean/QuantroLeanLauncher` | Lean's `Launcher`: backtesting and live trading (`Program.cs` unchanged) |
| `src/Lean/QuantroLeanLauncher.NinjaTrader` | the same launcher on the Windows desktop runtime, for NinjaScript algorithms |
| `src/Lean/QuantroLeanOptimizer` | Lean's `Optimizer.Launcher` (unchanged); runs every backtest as a QuantroLeanLauncher process |
| `src/Lean/QuantroLeanDownloader` | Lean's `DownloaderDataProvider`; downloaded ticks are also aggregated to minute, hour and daily quote bars |
| `src/Algorithms/QuantroLeanAlgo.CSharp` | C# algorithms (assembly `QuantroLeanAlgo.CSharp.dll`) |
| `src/Algorithms/QuantroLeanAlgo.Python` | Python algorithms |
| `src/Algorithms/QuantroLeanAlgo.NinjaScript` | NinjaScript strategies, compiled with the NinjaShim and the Lean host |
| `src/NinjaShim` | NinjaScript compatibility layer: NinjaTrader 8's strategy API, run by a host on any engine |
| `src/Ninja7Shim` | NinjaTrader 7 layer on the NinjaShim: the script life cycle, type and member names of NinjaTrader 7 for its strategies and indicators (`src/Ninja7Shim/README.md`) |
| `src/NinjaHost` | the Lean host of the NinjaShim (`NinjaScriptAlgorithm`) |
| `src/MultiChartsShim` | MultiCharts .NET compatibility layer: the PowerLanguage .NET types a strategy compiles against and an engine that calculates it bar by bar and fills its orders; the runtime of translated EasyLanguage (`src/MultiChartsShim/README.md`) |
| `src/MultiChartsHost` | the Lean host of the MultiCharts .NET shim (`MultiChartsAlgorithm`) |
| `src/ZorroShim` | Zorro compatibility layer: the functions, variables and indicators a lite-C script uses and an engine that calls it bar by bar and decides its fills (`src/ZorroShim/README.md`) |
| `src/ZorroHost` | the Lean host of the Zorro shim (`ZorroAlgorithm`) |
| `src/AflShim` | AmiBroker compatibility layer: parser and interpreter of AFL and an engine that runs a formula bar by bar and decides its fills (`src/AflShim/README.md`) |
| `src/SierraShim` | Sierra Chart compatibility layer: the headers a study is read against, an interpreter of its C++, the chart and the platform's order rules (`src/SierraShim/README.md`) |
| `src/ProBuilderShim` | ProRealTime compatibility layer: parser and interpreter of ProBuilder and an engine with the platform's order rules (`src/ProBuilderShim/README.md`) |
| `src/AflHost` | the Lean host of the AFL shim (`AflAlgorithm`) |
| `src/QuantowerShim` | Quantower compatibility layer: the types a Quantower Algo strategy (C#) compiles against and an engine that calls its handlers tick by tick and decides its fills (`src/QuantowerShim/README.md`) |
| `src/QuantowerHost` | the Lean host of the Quantower shim (`QuantowerAlgorithm`) |
| `src/Brokerages/NinjaTrader8` | Lean brokerage and live data source for NinjaTrader 8 (futures), through a companion gateway process |
| `src/DataSources/Dukascopy` | Dukascopy data source: free historical ticks for forex and CFDs (an `IDataDownloader`) |
| `src/Pine` | Pine Script (TradingView) on Lean: compiler, runtime and host; design and status in `src/Pine/README.md` |
| `src/Pine/PineCompiler` | `QuantroLean.Pine.Compiler`: lexer, parser, syntax tree, built-in catalog, binder (with the v1-v4 upgrade and the library linker) and the C# code generator with the Roslyn driver |
| `src/Pine/PineRuntime` | `QuantroLean.Pine.Runtime`: the Pine built-ins, TradingView's broker emulator and the script runner |
| `src/Pine/PineHost` | `QuantroLean.Pine.Host`: the Lean algorithm `PineScriptAlgorithm` that runs a Pine strategy through Lean |
| `src/Pine/PineLauncher` | `QuantroLeanLauncher.Pine`: the Lean launcher for the Pine host, with its `config.json` |
| `src/Shims/Python` | Python shims: `backtrader`, `backtesting`, `talib`, `freqtrade`, `technical`, `pandas_ta`, `ta`, `finta` as their strategies import them, and the workers that run one strategy file (`src/Shims/Python/README.md`) |
| `tools/SampleData` | fetches Lean's sample data for the examples into `data/` |
| `tools/MonteCarlo` | Monte Carlo analysis of a strategy's closed-trade profits (resampling) |
| `tools/MonteCarloSpp` | Monte Carlo on synthetic price paths (re-runs the backtest on resampled price series) |
| `tools/PineLeanHost` | a Pine strategy's backtest with Quantrosoft's backtest report, and its walk-forward with Quantrosoft's WfoCore (the in-repo library at `src/Lib/WfoCore`) |
| `tools/TradingViewBarDump` | a TradingView chart's bars out of the Pine logs on any plan (indicator, panel collector, CSV converter): the chart data the Pine engine runs on, without the paid chart export |
| `tools/PineFeeds` | bars feeds for the Pine run test from published exchange data (Binance kline files): CSV plus the symbol in a JSON next to it, checked bar by bar |
| `tools/PineCorpus` | collects every freely obtainable Pine script (GitHub repositories, Hugging Face datasets) into a working folder outside the repository, de-duplicates it and reports the Pine parse test per source |
| `tools/PineMatrix` | runs many Pine strategies over many charts: each script compiled once, one JSON line per script and chart, all trades in one compressed file, a look-ahead check (`tools/PineMatrix/README.md`) |
| `tools/BotCorpus` | runs a shim worker over every bot of a strategy corpus kept outside the repository (`run_corpus.py`) and ranks what stops them (`gap_report.py`); `classify.py` sorts downloaded files by platform; `lean_bars.py` and `run_lean.py` run C# and Python Lean algorithms of such a corpus on QuantroLean, `lean_ticks.py` and `run_nt8.py` its NinjaTrader 8 and (`--platform nt7`) NinjaTrader 7 strategies (`nt8_market_hours.py` gives the futures of the Lean data the holidays of a NinjaTrader 8 trading-hours template), `run_mc.py` its MultiCharts .NET, `run_el.py` its EasyLanguage, `run_zorro.py` its Zorro, `run_qt.py` its Quantower, `run_afl.py` its AmiBroker, `run_sierra.py` its Sierra Chart and `run_pine.py` its Pine strategies |
| `tools/LeanCorpus` | compiles one C# Lean algorithm file (file access redirected to a sandbox folder of the run, network requests that fail as without a network, a refusal scan for process access and native code) and runs one C# or Python Lean algorithm on the corpus bars: missing tickers are mapped to a corpus symbol of the same asset class |
| `tools/NinjaCorpus` | compiles one NinjaTrader 8 or (`--platform nt7`) NinjaTrader 7 strategy file with the NinjaShim, the NinjaHost and the stock files of the local NinjaTrader installation into one Lean algorithm assembly (same file sandbox and refusal scan) and runs it like `tools/LeanCorpus` |
| `tools/MultiChartsCorpus` | compiles one MultiCharts .NET strategy file with the shim and the host into one Lean algorithm assembly (same file sandbox and refusal scan) and runs it like `tools/LeanCorpus` |
| `tools/EasyLanguage` | EasyLanguage parser and translator: the strategies of an EasyLanguage file as MultiCharts .NET studies of the shim, with the standard functions they call (`el_library.py`) |
| `tools/LiteC` | lite-C parser and translator: a Zorro script as one C# class of the shim |
| `tools/ZorroCorpus` | compiles one translated Zorro script with the shim and the host into one Lean algorithm assembly (same file sandbox and refusal scan) and runs it like `tools/LeanCorpus` |
| `tools/AflCorpus` | parses one AmiBroker formula and names what it needs, or runs it with the shim and the host as one Lean backtest |
| `tools/SierraCorpus` | names the studies in the syntax tree of a Sierra Chart file, runs one on minutes from a file, or with the host as one Lean backtest |
| `tools/ProBuilderCorpus` | names the trading programs of a ProRealTime file, runs one on minutes from a file, or with the host as one Lean backtest |
| `tools/QuantowerCorpus` | compiles one Quantower strategy file with the shim and the host into one Lean algorithm assembly (same file sandbox and refusal scan) and runs it like `tools/LeanCorpus` |
| `tools/PineBuiltinCatalog` | generates the Pine binder's built-in catalog from a machine-readable Pine v6 reference and compares it with a newer one |
| `tests/NinjaHost.SmokeTest` | end-to-end test of the NinjaScript host |
| `tests/BarStreamFormingTest` | unit test of the NinjaShim forming-bar logic, of its bars cut at the session, of its session VWAP and of single members of the platform |
| `tests/NinjaCompile` | which companion files of a repository `tools/NinjaCorpus` takes and which it leaves out (`python tests/NinjaCompile/test_ninja_compile.py`, compiles only) |
| `tests/EasyLanguage` | the EasyLanguage translator and its standard functions: a strategy runs on made-up bars, its values are computed a second time in Python (`python -I tests/EasyLanguage/test_easylanguage.py`) |
| `tests/SierraShim` | the Sierra Chart shim's C++ interpreter, its calculations and its order rules on made-up minutes (`python -I tests/SierraShim/test_studies.py`, needs `clang++`) |
| `tests/ProBuilderShim` | the ProRealTime shim's language, its calculations and its order rules on made-up minutes (`python -I tests/ProBuilderShim/test_programs.py`) |
| `tests/Nt8GatewayContractTest` | test of the NinjaTrader 8 gateway wire protocol (needs the gateway companion) |
| `tests/PineCompiler.ParseTest` | parses every `.pine` file under the given paths with the Pine front end; exit code 0 = all parsed |
| `tests/PineCompiler.BindTest` | parses and binds every `.pine` file under the given paths and groups the findings; exit code 0 = no unexpected error |
| `tests/PineCompiler.RunTest` | compiles every `.pine` file under the given paths with Roslyn and runs it on a bars CSV, grouping the results by class; exit code 0 = no generator fault and no crash |
| `tests/PineRuntime.GateTest` | checks the Pine broker emulator's sizing and margin rules, exits and fills against what PyneSys measured on TradingView, `time()` and `time_close()` with sessions and offsets against values measured there, the trading days of sessions over midnight against the user manual, and the trailing stop that follows closed bars only (PineMatrix `--trail-closed`); exit code 0 = every case as measured |
| `data` | Lean data folder layout; `tools/SampleData` and the downloaders put the data here, none of it is committed (only `cfd/dukascopy/Placeholder.txt`) |

## Build

Requires the .NET 10 SDK.

    dotnet build QuantroLean.sln

With NinjaTrader 8 installed (Windows):

    dotnet build QuantroLean.NinjaTrader.sln

`docs/TESTING.md` lists commands and the expected results to verify every feature on a clean checkout.

## Sample data

No data is part of this repository; the examples run on Lean's sample data, which `tools/SampleData` puts into
`data/`. It fetches each file from Lean at the exact commit the `QuantConnect.*` packages were built from and checks
it against that commit's size and SHA-256; a file already present with other content stops it. Three of the files, the
market-hours database in both of its formats and the symbol-properties database, are Lean's base plus this
repository's own Dukascopy rows: the tool fetches Lean's base (SHA-256 checked), merges in the MIT overlay shipped in
`data-overlay/` and writes them anew on every run. Run it again after an update of the Lean packages. Take the data
from a local clone of Lean, or download it from Lean's GitHub repository:

    dotnet run --project tools/SampleData -- --to data --from <Lean clone>/Data
    dotnet run --project tools/SampleData -- --to data --download

## Run

Each tool reads `config.json` from the current directory. The build copies it into the tool's output folder, and
the relative paths in it are relative to that folder, so run the tools from there.

Backtest:

    cd src/Lean/QuantroLeanLauncher/bin/Debug
    QuantroLeanLauncher

The default configuration backtests the example `SmaCrossoverAlgorithm` on the SPY minute sample data
(2013-10-07 to 2013-10-11). Command line options override the configuration, for example
`--algorithm-type-name`, `--algorithm-location` and `--data-folder`.

The launcher exits automatically when the run finishes (`close-automatically` is `true` in `config.json`; set it to
`false` to keep the console window open until a key press). Two `ERROR` lines on the sample data are expected and
harmless — `map_files` and `interest-rate.csv` are missing; the examples use neither equity symbol mapping nor an
interest-rate curve, so the results are unaffected.

Python algorithms: set `"algorithm-language"` to `"Python"` and `"algorithm-location"` to the `.py` file; both
lines are prepared in `config.json`. Lean needs Python 3.11 and the environment variable `PYTHONNET_PYDLL`, see
Lean's [Algorithm.Python/readme.md](https://github.com/QuantConnect/Lean/blob/master/Algorithm.Python/readme.md). A
Python algorithm begins with `from AlgorithmImports import *`; QuantroLean ships its own trimmed `AlgorithmImports.py`
in every output folder (it leaves out `QuantConnect.Research` and two more namespaces this repository does not ship),
so a Python algorithm located anywhere — the examples, or your own `.py` outside the repository — runs the same.

Optimization:

    cd src/Lean/QuantroLeanOptimizer/bin/Debug
    QuantConnect.Optimizer.Launcher

The optimizer's `config.json` searches the example's parameters `fast-period` and `slow-period`. The optimizer
assembly keeps Lean's name `QuantConnect.Optimizer.Launcher` because Lean's Composer collects exported types only
from `QuantConnect.*.dll` files.

## NinjaTrader 8 strategies on Lean

A NinjaScript strategy (a `NinjaTrader.NinjaScript.Strategies.Strategy` subclass, as written for NinjaTrader 8) is
compiled unchanged together with the NinjaShim and the Lean host into one algorithm assembly
(`src/Algorithms/QuantroLeanAlgo.NinjaScript`). Lean runs it as the algorithm `NinjaScriptAlgorithm`:

    dotnet run --project tools/SampleData -- --to data --from <Lean clone>/Data
    dotnet build QuantroLean.NinjaTrader.sln
    cd src/Lean/QuantroLeanLauncher.NinjaTrader/bin/Debug
    QuantroLeanLauncher.NinjaTrader

The configuration runs the example `SmaCrossoverStrategy` on SPY's ticks of 2013-10-07. Its parameters
(`config.json`, `"parameters"`) are described in `src/NinjaHost/NinjaScriptAlgorithm.cs`: the strategy class, the
security, the period, the primary bar series (`Minute,N`, `Second,N`, `Tick,N`) and `p_<Property>` values for the
strategy's own properties. `security-type` `Future` with `contract-expiry` runs on a dated futures contract (the strategy
sees `MNQ 12-26`, the contract's tick size and point value). `platform-time-zone` is the time zone NinjaTrader is set to
(default: the PC's), the zone of `Time[0]`; `trading-hours` (`09:30-16:00`, exchange time) is a chart whose trading hours
template covers a part of the day: the strategy gets no tick outside it and its session ends with it.

How it runs:

- The strategy's bars are built from Lean's ticks. With `verify-bars` every bar is compared with Lean's own
  consolidation of the same ticks (open, high, low, close, volume, end time); a difference stops the run.
- Fills follow NinjaTrader's rules in the shim: a buy fills at the ask, a sell at the bid, a long stop triggers on
  the bid, a short stop on the ask; stop loss and profit target are checked tick by tick, open positions are closed
  at the end of the regular session. Within one time step the quotes are handed over before the trades (trades and
  quotes are separate recordings, their order inside the step is unknown).
- Every order of the strategy is sent to Lean as a market order. In a backtest the host compares Lean's position
  with the strategy's after every tick and stops on a difference. Live, the orders go to the brokerage the launcher
  is configured with; stop loss and profit target then exist only in the shim, not as resting orders at the broker.
- The host measures the equity drawdown itself on every tick, with the open position at its exit price, and writes
  the strategy's trade list (`<strategy>-<symbol>-trades.csv`) next to Lean's results.

`tests/NinjaHost.SmokeTest` runs the example and checks bars, trades and every fill against Lean (exit code 0 =
pass); with `--config <file>` it runs another configuration, for example one that must fail.

What it needs and what it does not do:

- NinjaTrader 8 on the PC: NinjaTrader's stock indicators and bars types (`@SMA.cs`, `@RenkoBarsType.cs`, ...) are
  linked from its `bin\Custom` folder at build time (`src/NinjaShim/NinjaTrader8.props`) and never copied here.
- Equities, forex, CFDs and futures. A future is one dated contract (`security-type: Future`, `symbol`, `market`
  e.g. `cme`, `contract-expiry: yyyy-MM-dd`); a window that crosses the contract's roll is run per contract.
- Primary series: time (`Minute,N` / `Second,N`), tick count (`Tick,N`), and the hosted NT8 bars types `Range,N`
  and `Renko,N` (these need the NinjaShim built with NINJASHIM_NT8_BARSTYPES, i.e. a local NinjaTrader 8 install;
  `verify-bars` is not available for them). `reset-on-new-day` restarts a hosted series each trading day.
- Time bars align to UTC multiples of the period, so daily bars are UTC days. The session end is the regular close
  of the first trading day; early closes of single days are not taken over.
- Chart drawing and NinjaTrader's GUI are stubs without effect. ATM strategies (`AtmStrategyCreate` and the rest of
  NinjaTrader's ATM API) do not exist in the shim; a strategy that calls them does not compile.

## NinjaTrader 8 brokerage (live)

`src/Brokerages/NinjaTrader8` is a Lean brokerage and live data source (`IDataQueueHandler`) for NinjaTrader 8
futures, in the same shape as Lean's other brokerages. It trades one account of one connection configured in a local
NinjaTrader 8, through a companion gateway process that the brokerage starts and talks to over a local TCP socket.

Configure it in `config.json` (or the live job's brokerage data):

| Key | Value |
|---|---|
| `ninjatrader8-gateway` | path of the gateway host; defaults to the bundled `gateway/NinjaTrader8.Gateway.exe` next to the launcher |
| `ninjatrader8-connection` | name of the connection as configured in NinjaTrader; may be left empty (see below) |
| `ninjatrader8-account` | name of the account on that connection; may be left empty (see below) |
| `ninjatrader8-user-data-dir` | optional NinjaTrader data folder for the gateway (default: NinjaTrader's own; one process per data folder) |
| `ninjatrader8-start-timeout` | optional seconds until the gateway must be ready (default 300) |

If `ninjatrader8-connection` or `ninjatrader8-account` is empty or does not match a configured one, the gateway shows
a dropdown on the desktop, and the brokerage writes the chosen name back into this `config.json` (only that one value
changes, comments and the rest stay), so the next start passes it and no dropdown appears. Clear the stored value to
be asked again, or set the right name by hand. On a machine without an interactive desktop (a service or Session 0)
the dropdown cannot show, so a valid connection and account must be set there.

It needs a local NinjaTrader 8. The gateway companion is bundled with this repository as binaries only (no source) in
`src/Brokerages/NinjaTrader8/gateway/` and copied next to the launcher, so a clone live-connects out of the box; it is
a separate, licensed build and keeps its native core up to date itself (see that folder's `README.md`). Market and
limit, stop market and stop limit orders, Day or GoodTilCanceled, whole futures contracts; history is not served.

On connect the brokerage checks the gateway's wire-protocol version (the first field of its `hello` reply) against the
version it was built for and stops loudly if they differ: a higher version means the gateway is newer and this
brokerage must be updated to the matching release, a lower one means the gateway must be updated. A plain gateway
update keeps the protocol version, so the brokerage keeps working across gateway releases unless the wire format
actually changed.

Run it live with the `live-ninjatrader8` environment (the bundled gateway is the default; set the Demo/Sim
`ninjatrader8-connection` / `ninjatrader8-account` in `config.json`, or leave them empty to pick from a dropdown):

    QuantroLeanLauncher --environment live-ninjatrader8 --algorithm-type-name NinjaTrader8LiveTicksAlgorithm

`NinjaTrader8LiveTicksAlgorithm` (`src/Algorithms/QuantroLeanAlgo.CSharp`) is a read-only example: it streams the live ticks of
one futures contract (parameter `nt8-contract`, a NinjaTrader name like `MNQ 12-26`) to the console and places no
orders.

## Pine Script (TradingView) on Lean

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
Expected output in `docs/TESTING.md`, step 13. The optimizer drives the Pine launcher with the inputs as `input-<N>`;
`src/Pine/examples/optimizer/config.json` searches the example's two inputs for the highest `Statistics.Goal Fitness`
(run the optimizer from that folder, `docs/TESTING.md`, step 14). `tools/PineLeanHost` runs a backtest as a
walk-forward child (`PineLeanHost backtest ... --report-json=<file>`, the host's parameter `report-json`: Quantrosoft's
backtest report with the trades, the equity drawdowns and the ratios) and the walk-forward with Quantrosoft's in-repo
WfoCore library (`src/Lib/WfoCore`) (`PineLeanHost wfo`, every pass a backtest child;
`tools/PineLeanHost/README.md`, `docs/TESTING.md`, step 15; each window's chosen set as a launcher configuration, and,
with the in-repo TdsCommons, the trial ledger and the Deflated Sharpe ratio). Design, status and the parse, bind and
run tests: `src/Pine/README.md` and `docs/TESTING.md`, steps 10 to 15.

Your own strategy, without editing a configuration: take the chart's bars out of TradingView with
`tools/TradingViewBarDump` (the same symbol, interval and adjustments as on the chart), put Lean's data-folder files
into `data/` once (`tools/SampleData`, see "Sample data"; Lean reads its market-hours and symbol-properties databases
there), build the launcher and `tools/PineLeanHost`, then

    tools/PineLeanHost/bin/Debug/PineLeanHost backtest --script=<my_strategy.pine> --bars=<bars.csv> \
        --ticker=<symbol> --prefix=<exchange> --report-json=<folder>/report.json

prints one line with the closed trades, net profit, equity drawdown, Calmar, Sharpe, Sortino and goal fitness, and
writes the report; `--input-<N>=<value>` sets the N-th input, `--start`/`--end` a window. The same options with
`PineLeanHost wfo --opt=input-<N>:<min>:<max>:<step>,...` run the walk-forward (`tools/PineLeanHost/README.md`). A
construct the engine cannot run as TradingView does stops the run with its reason (file, line, column); bars of
another symbol or a lower timeframe that `request.security()` needs come with `--feeds`. Orders follow TradingView's
margin rules: with Pine v6's default margin of 100 %, an entry whose position costs more than the equity is not
filled (`sma_cross.pine`'s fixed quantity of 1 on Binance's BTCUSDT bars with 10,000 USDT fills nothing).

## Data

`data/` has Lean's data folder layout, but none of it is committed (only `cfd/dukascopy/Placeholder.txt`);
`tools/SampleData` and the downloaders put it there (see "Sample data"). `market-hours/market-hours.json`,
`market-hours/market-hours-database.json` and `symbol-properties/symbol-properties-database.csv` are Lean's files at
the package version with this repository's own entries for the market `dukascopy` merged in: the CFD market hours
`Cfd-dukascopy-[*]` and 1,148 CFD symbol definitions (the MIT overlay in `data-overlay/`). Lean reads
`market-hours.json`; the other file holds the same database in the older format, which Lean takes only when the first
is missing (with an `ERROR` line in the log) and the tools in `tools/BotCorpus` read. The Dukascopy holidays are those
of the currency pairs, up to 2022 as EUR/USD traded on the public feed, from 2023 to New Year's Day 2027 from
Dukascopy's Trading Breaks Calendar; metals and indices close on more days. Dukascopy publishes the next Christmas and
New Year hours in that calendar in December: add them to
`data-overlay/market-hours-dukascopy.json` (times in New York time) and run `tools/SampleData` again. From November on
Lean reminds of it with one `ERROR` line per run, `calendar 'cfd-dukascopy' has no dates after ...`. Market data (bars,
ticks, factor files) comes from `tools/SampleData` or the downloader and is ignored by git.

## Dukascopy

Free historical tick data for forex and CFDs from Dukascopy's public feed. The data source is a project of this
repository, `src/DataSources/Dukascopy` (assembly `QuantConnect.DataSource.Dukascopy`), referenced by `QuantroLeanLauncher`
and `QuantroLeanDownloader`, so a clone can download Dukascopy data out of the box. It has no runtime NuGet dependency of its
own: the LZMA decoder it needs is the public-domain LZMA SDK, compiled in (`src/DataSources/Dukascopy/Lzma`).

Download (see also `src/Lean/QuantroLeanDownloader/Load.bat`), from the downloader's output folder:

    QuantroLeanDownloader --tickers EUR_USD --data-downloader DukascopyDataDownloader --data-type Quote \
                 --security-type Cfd --market dukascopy --resolution Tick --start-date 20240102 --end-date 20240103

The ticks are written and also aggregated to minute, hour and daily quote bars, with UTC as the data and exchange
time zone. Symbols use Lean's Dukascopy names (`EUR_USD`, `XAU_USD`, `DEU.IDX_EUR`, ...); the full list is the
`dukascopy` market in `data/symbol-properties/symbol-properties-database.csv`. The Dukascopy instrument code and the
price scale come from that file, so there is no hard-coded table. The feed throttles heavy use, so large ranges are
slow; the downloader paces its requests and retries transient throttling patiently. `DukascopyExampleAlgorithm`
(`src/Algorithms/QuantroLeanAlgo.CSharp`) backtests a moving-average crossover on the EUR_USD CFD using this data.

## Monte Carlo

`tools/MonteCarlo` resamples a strategy's closed-trade profits to estimate how much of a backtest's result is luck
and what the downside looks like. Methods: reshuffle, i.i.d. bootstrap, circular block bootstrap and the stationary
bootstrap. Per-metric distributions (net profit, equity drawdown, profit factor, Sharpe ratio, final equity) with
mean/median/min/max/P5/P95 and a histogram, plus the backtesting percentile of the real run; risk measures
P(profitable), risk of ruin, value at risk, conditional VaR and equity confidence bands. Input is a CSV of
closed-trade profits (for example the closed trades of a QuantroLean backtest result). Output is CSV, JSON and an optional
HTML page; it is deterministic for a given seed. See `tools/MonteCarlo/README.md`.

`tools/MonteCarloSpp` is the synthetic price path method: it resamples the backtest's bar returns into synthetic
price series, writes each as Lean data and re-runs the whole backtest on it, then analyses the distribution of the
result metrics with the same statistics. It drives `QuantroLeanLauncher`, so it is much slower than the trade resampling.
See `tools/MonteCarloSpp/README.md`.

Drawdown always means the equity drawdown, built from the trade profits (or the host's tick-exact equity), not from
daily returns. The Monte Carlo is an independent implementation written from the methods' textbook definitions.
`docs/montecarlo.html` is a short overview.

## Updating Lean

1. Set the new version on all `QuantConnect.*` entries in `Directory.Packages.props`. Dependabot
   (`.github/dependabot.yml`) opens a pull request for new versions once a week.
2. Look up the Lean commit the packages were built from: the `<repository ... commit="...">` element in the
   `.nuspec` of `QuantConnect.Lean.Engine`.
3. Set the new commit and every fetched file's size and SHA-256 in `tools/SampleData/Program.cs` (the market data,
   the security database, and the Lean base of the three merged files), then run `tools/SampleData` and confirm it
   fetches and merges without a mismatch. If Lean changed the schema of the market-hours or symbol-properties
   database, update this repository's Dukascopy overlay in `data-overlay/` to match.
4. The launcher, optimizer and downloader entry points (`src/Lean`) are this repository's own thin wrappers over
   Lean's public API; adjust them only if that API changed. No Lean source is copied into the repository.

Current: `2.5.18356` = Lean commit `78ec670f01303b9c2d6724b06af1033e3ceabbb3`.

## Relationship to Lean

Lean is used only as the official `QuantConnect.*` NuGet packages; no Lean source code is copied into this
repository. The launcher, optimizer and downloader (`src/Lean`) are this repository's own entry points written
against Lean's public API, and do the little this repository adds on top:

| File | What it adds |
|---|---|
| `src/Lean/QuantroLeanLauncher/Program.cs`, `src/Lean/QuantroLeanOptimizer/Program.cs` | start Lean's engine / optimizer and clean up on exit |
| `src/Lean/QuantroLeanDownloader/Program.cs` | aggregates downloaded ticks to minute, hour and daily quote bars, with UTC as data and exchange time zone |
| `src/Lean/QuantroLeanDownloader/Models/BrokerageDataDownloader.cs` | an `IDataDownloader` over a brokerage's history |
| `src/Algorithms/QuantroLeanAlgo.Python/AlgorithmImports.py` | bootstraps the Python algorithm API from the installed `QuantConnect.*` assemblies |

The `config.json` files (`src/Lean/*/config.json`) are this repository's own settings, modelled on Lean's
`config.example.json` of the same tools. The data in `data/` is fetched, not committed (see "Sample data"); its
`dukascopy` entries are this repository's own MIT overlay (`data-overlay/`).

## License

Every source file in this repository carries the MIT License header of Quantrosoft Pte. Ltd., and the umbrella
[LICENSE.txt](LICENSE.txt) is the MIT License. No Lean source code is copied in: Lean is used as the official
`QuantConnect.*` NuGet packages, which QuantConnect Corporation licenses under the Apache License 2.0 and which are
restored from NuGet, not redistributed here. NinjaTrader's own NinjaScript sources are not part of this repository
either; the build links them from the local NinjaTrader 8 installation. The LZMA SDK compiled into the Dukascopy data
source (`src/DataSources/Dukascopy/Lzma`) is public domain.

**The bundled NinjaTrader 8 gateway binaries are not open source.** The files in
`src/Brokerages/NinjaTrader8/gateway/` &mdash; `NinjaTrader8.Gateway.exe`, `NinjaTrader8.Gateway.exe.config` and
`nt8native.dll` &mdash; are proprietary software, Copyright &copy; Quantrosoft Pte. Ltd., all rights reserved. They
are **not** covered by the MIT License above; they are a separate, licensed build bundled for convenience, and their
use is governed by Quantrosoft's own licence terms (see
[`src/Brokerages/NinjaTrader8/gateway/LICENSE.txt`](src/Brokerages/NinjaTrader8/gateway/LICENSE.txt)). Redistribution,
modification and reverse engineering are not permitted.

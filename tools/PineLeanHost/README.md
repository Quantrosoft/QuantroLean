# PineLeanHost

Backtests and walk-forward optimizations of a Pine Script (TradingView) strategy on Lean. Part of QuantroLean's Pine
sub-project (`src/Pine/README.md`); MIT licensed.

- `PineLeanHost backtest` runs one backtest through the Pine launcher (`src/Pine/PineLauncher`, the Lean host
  `PineScriptAlgorithm`) and leaves Quantrosoft's backtest report: `main`, `tradeStatistics` (with `equityRatios`:
  Calmar, Sharpe, Sortino and the goal fitness when the host is built with TdsCommons), `equity` (the equity drawdown on
  the emulator's intrabar path, the drawdown on the start balance, the balance drawdown, the equity per bar),
  `parameters` (`input-<N>` with the value the run used) and `history.items` (every closed trade with its times, side,
  size, prices and net profit). The launcher's own `config.json` is the base; the run gets its own configuration and
  results folder (`<report>.lean` next to the report), so backtests can run side by side.
- `PineLeanHost wfo` is Quantrosoft's walk-forward engine WfoCore with this tool as its host: the window geometry, the
  in-sample optimization (WfoCore's own grid or genetic optimizer), the test backtests, the walk-forward efficiency and
  the summary are WfoCore's; every pass is a `PineLeanHost backtest` child. The strategy is named by `--script` and
  `--bars`, its parameters are the script's inputs as `input-<N>` (N = 1 for the first input in source order) and their
  base values are the defaults the compiler folds from the script.

## Build

    dotnet build tools/PineLeanHost/PineLeanHost.csproj
    dotnet build src/Pine/PineLauncher/PineLauncher.csproj

The tool finds the launcher of the same build configuration in this repository
(`src/Pine/PineLauncher/bin/<configuration>/QuantroLeanLauncher.Pine`); `--launcher=<file>` names another one. Lean
reads its market-hours and symbol-properties databases from the repository's `data/` folder: put them there once with
`tools/SampleData` (`README.md`, "Sample data"; `docs/TESTING.md`, step 2).

WfoCore is Quantrosoft's walk-forward library, in this repository at `src/Lib/WfoCore` (MIT). `PineLeanHost.csproj`
references its project from the MSBuild property `WfoCoreDir` (default `src/Lib/WfoCore/` of this repository) and the
build prints whether it found it. Without it the tool builds the same, `backtest` works and `wfo` ends with exit code
2 and "wfo is not available".
The figures from TdsCommons (Calmar, Sharpe, Sortino, goal fitness and the daily equity P&L of the report) come from
the Pine launcher's own build: see `src/Pine/README.md`, Lean host. The walk-forward's trial ledger and overfitting
measures are TdsCommons as well: with WfoCore present, `PineLeanHost.csproj` links `OosTrialLedger.cs`,
`CoFu.Ratios.cs` and `CoFu.Overfit.cs` from `TdsCommonsDir` (default `src/Lib/TdsCommons/` of this repository), never copied,
and the build prints whether it did; without them the walk-forward runs the same and its summary says
`"overfit": null`.

## Backtest

    PineLeanHost backtest --script=<file.pine> --bars=<chart.csv> --report-json=<report.json> [--start=<day>] [--end=<day>]
                 [--ticker=T] [--prefix=P] [--feeds=<csv>;...] [--libraries=<folder>;...] [--any-library-version=true]
                 [--sizes-proportional=true|false] [--time-limit=<seconds>] [--input-<N>=<value> ...]
                 [--launcher=<QuantroLeanLauncher.Pine executable>] [--keep-run=true]

`<day>` is `DD/MM/YYYY` (WfoCore's form) or `YYYY-MM-DD`; the chart keeps the bars that open from `<start>` 00:00 UTC
to the end of `<end>`. The other options are the Lean host's parameters of the same names (`src/Pine/README.md`, Lean
host). The console gets one line per run (closed trades, net profit, equity drawdown, Calmar, Sharpe, Sortino, goal
fitness); the launcher's whole output is kept in `<report>.lean/lean.log`. A run that fails keeps its folder and prints
the host's last lines; a run that succeeds keeps only the log, unless `--keep-run=true`. Exit code 0 = the launcher
completed and the report is written.

## Walk-forward

    PineLeanHost wfo --script=<file.pine> --bars=<chart.csv> --opt=input-<N>:<min>:<max>:<step>[,...]
                 --start=DD/MM/YYYY --end=DD/MM/YYYY --wfo-out=<folder>
                 --wfo-is=<span> --wfo-oos=<span> [--wfo-step=<span>] [--wfo-anchored] [--wfo-final]
                 [--criteria=goal|net|calmar|...] [--optimizer=grid|genetic] [--parallel=P]
                 <every backtest option but --report-json, --start and --end>

Spans are `N[d|w|m|y]`. `--opt-engine=backtest` is set by the tool (every pass is a backtest child; another engine is
a usage error). `--criteria=goal` ranks the passes by the goal fitness WfoCore computes from the reports' trades and
equity drawdown on the start balance; a pass with fewer than one closed trade per month of its window is not ranked.
WfoCore writes `wfo_summary.json`, `wfo_windows.csv` and one report per pass under `--wfo-out`. The script's default
values are the base configuration; WfoCore leaves the base out of every test window that its provenance (the git commit
of the script) does not precede, since those defaults may have been chosen knowing that period.

Every window's chosen set is written as a file of its own, `w<NN>_winner.json` under the run folder: a configuration of
the Pine launcher (its `config.json` with the script, the bars and the options as absolute paths, the optimized inputs
as `input-<N>`, the other inputs keep the script's defaults, `algorithm-location` and `data-folder` absolute) that runs
from any folder with `QuantroLeanLauncher.Pine --config <file>` (Lean writes its results to the current folder). WfoCore
writes the provenance sidecar `<file>.provenance.json` next to it (what that choice has seen). With `--wfo-final` the
last window has no test: its file is the set to trade.

Trial ledger (built with TdsCommons): every parameter set a window evaluates (in-sample passes and the test of the chosen
set) and the chosen procedure's stitched test path are rows of the strategy's ledger, TdsCommons `OosTrialLedger`, one
file per run under `%LOCALAPPDATA%\Quantrosoft\OosGuard\trials\<script name>\`; a row names the script's SHA-256,
the launcher's compiler, runtime and host assemblies (SHA-256), the chart's symbol and the bars file (SHA-256).
`wfo_summary.json` gets `overfit` for the stitched path from TdsCommons CoFu: the number of procedures tried on the same
symbols and the variance of their Sharpe ratios, the expected maximum Sharpe of that many trials, the probabilistic
Sharpe ratio against 0, the Deflated Sharpe ratio and the minimum track record length (all per daily period, from the
reports' `equityRatios.periods.daily`). The first procedure of a script has no variance: the Deflated Sharpe ratio is
then the probabilistic one against 0. The probability of backtest overfitting is not computed (`pbo` null, the note
says why). A ledger row that cannot be written stops the walk-forward (exit code 3).

Example, the expected output in `docs/TESTING.md`, step 15:

    PineLeanHost wfo --script=src/Pine/examples/sma_cross.pine --bars=data/tradingview/SPY_1D.csv --ticker=SPY --prefix=AMEX
                 --opt=input-1:2:4:1,input-2:6:10:2 --start=01/01/2016 --end=31/12/2019 --wfo-is=2y --wfo-oos=6m
                 --wfo-out=<folder> --criteria=goal --optimizer=grid --parallel=3 --wfo-final

Exit codes: 0 done, 1 a run failed, 2 a usage error, 3 the walk-forward stopped (WfoCore).

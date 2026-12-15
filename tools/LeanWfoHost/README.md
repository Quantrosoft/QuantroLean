# LeanWfoHost

Backtests and walk-forward optimizations of a Lean algorithm — C# or Python — through QuantroLean's own launcher. The
sibling of `tools/PineLeanHost` for Lean's native algorithms; MIT licensed.

- `LeanWfoHost backtest` runs one backtest through `QuantroLeanLauncher` and leaves Quantrosoft's backtest report, built
  from Lean's own result JSON: `main`, `tradeStatistics` (with `equityRatios`: Calmar, Sharpe, Sortino and the goal
  fitness when the tool is built with TdsCommons), `equity` (the equity per point from Lean's "Strategy Equity" chart,
  the equity drawdown and the drawdown on the start balance measured tick-by-candle with TdsCommons
  `EquityDrawdownWatermark`), `parameters` (every Lean parameter with the value the run used) and `history.items` (every
  closed trade from `totalPerformance.closedTrades` with its times, side, size, prices and net profit). The launcher's
  own `config.json` is the base; the run gets its own configuration and results folder (`<report>.lean` next to the
  report), so backtests can run side by side.
- `LeanWfoHost wfo` is Quantrosoft's walk-forward engine WfoCore with this tool as its host: the window geometry, the
  in-sample optimization (WfoCore's own grid or genetic optimizer), the test backtests, the walk-forward efficiency and
  the summary are WfoCore's; every pass is a `LeanWfoHost backtest` child. The algorithm is named by
  `--algorithm-type-name`, `--algorithm-language` and `--algorithm-location` (the identity every child gets); its
  parameters are the launcher config's own `parameters` and their values are the base configuration.

## The walk-forward window as algorithm parameters

A Lean algorithm sets its own backtest period in `Initialize` with `SetStartDate` / `SetEndDate`, so WfoCore cannot move
the window from the outside the way it does for Pine. Instead `backtest` passes `--start` / `--end` to the algorithm as
the parameters `wfo-start` and `wfo-end` (`yyyy-MM-dd`), and a **walk-forward-ready algorithm reads them** and sets its
period from them, falling back to its own default dates when they are absent. Both example algorithms do this
(`src/Algorithms/QuantroLeanAlgo.CSharp/SmaCrossoverAlgorithm.cs` and
`src/Algorithms/QuantroLeanAlgo.Python/SmaCrossoverAlgorithm.py`); an algorithm that ignores them runs its own fixed
period in every window, which is not a walk-forward.

## Build

    dotnet build tools/LeanWfoHost/LeanWfoHost.csproj
    dotnet build src/Lean/QuantroLeanLauncher/QuantroLeanLauncher.csproj

The tool finds the launcher of the same build configuration in this repository
(`src/Lean/QuantroLeanLauncher/bin/<configuration>/QuantroLeanLauncher`); `--launcher=<file>` names another one. Lean
reads its market-hours and symbol-properties databases and the sample price data from the repository's `data/` folder:
put them there once with `tools/SampleData` (`README.md`, "Sample data"; `docs/TESTING.md`, step 2).

WfoCore is Quantrosoft's walk-forward library, in this repository at `src/Lib/WfoCore` (MIT). `LeanWfoHost.csproj`
references its project from the MSBuild property `WfoCoreDir` (default `src/Lib/WfoCore/` of this repository) and the
build prints whether it found it. Without it the tool builds the same, `backtest` works and `wfo` ends with exit code 2
and "wfo is not available". The report's figures (Calmar, Sharpe, Sortino, goal fitness, the daily equity P&L) come from
TdsCommons (`src/Lib/TdsCommons`, linked from `TdsCommonsDir`, never copied): `EquityDrawdownWatermark`, `CoFu` and
`QuantroFitness`; without them the report omits the ratios. The walk-forward's trial ledger and overfitting measures are
TdsCommons as well (`OosTrialLedger`, `CoFu.Overfit`): with WfoCore present the project links them and the build prints
whether it did; without them the walk-forward runs the same and its summary says `"overfit": null`.

## Python algorithms need Lean's embedded Python runtime

A Python algorithm (`--algorithm-language=Python`) needs a CPython runtime that Lean can embed through pythonnet, the
same requirement as a plain `QuantroLeanLauncher` Python run (`README.md`). Install the Python version the Lean package
is built for (Lean 2.5.x: **Python 3.11**) with the packages the algorithm uses (`pandas`, `numpy`), and point
pythonnet at its runtime DLL with the environment variable `PYTHONNET_PYDLL`, for example:

    PYTHONNET_PYDLL=C:\path\to\Python311\python311.dll

The variable is inherited by the launcher children the tool starts, so set it once in the shell before `backtest` or
`wfo`. Without it Lean stops in `Loader.TryCreatePythonAlgorithm` with "Runtime.PythonDLL was not set"; the tool reports
the launcher's non-zero exit and keeps its `lean.log`. C# algorithms need nothing of this.

## Backtest

    LeanWfoHost backtest --algorithm-type-name=<Class> --algorithm-language=CSharp|Python --algorithm-location=<dll-or-py>
                 --report-json=<report.json> [--start=<day>] [--end=<day>] [--data-folder=<folder>]
                 [--sizes-proportional=true|false] [--launcher=<QuantroLeanLauncher executable>] [--keep-run=true]
                 [--<param>=<value> ...]

`<day>` is `DD/MM/YYYY` (WfoCore's form) or `YYYY-MM-DD`; it reaches the algorithm as the `wfo-start` / `wfo-end`
parameters. `--algorithm-location` is relative to the launcher folder (a C# `.dll` sits next to the launcher, so its
bare name; a Python `.py` is given relative to it). Any other `--<param>=<value>` is a Lean parameter
(`QCAlgorithm.GetParameter`), overlaid on the launcher config's own `parameters`. The console gets one line per run
(closed trades, net profit, equity drawdown on start, Calmar, Sharpe, Sortino, goal fitness); the launcher's whole
output is kept in `<report>.lean/lean.log`. A run that fails keeps its folder and prints the host's last lines; a run
that succeeds keeps only the log, unless `--keep-run=true`. Exit code 0 = the launcher completed and the report is
written.

Example (from the repository root, launcher and algorithm built; a Python run needs `PYTHONNET_PYDLL`, see above):

    LeanWfoHost backtest --algorithm-type-name=SmaCrossoverAlgorithm --algorithm-language=CSharp \
                 --algorithm-location=QuantroLeanAlgo.CSharp.dll --report-json=out/csharp.json \
                 --start=07/10/2013 --end=11/10/2013

    LeanWfoHost backtest --algorithm-type-name=SmaCrossoverAlgorithm --algorithm-language=Python \
                 --algorithm-location=../../../../Algorithms/QuantroLeanAlgo.Python/SmaCrossoverAlgorithm.py \
                 --report-json=out/python.json --start=07/10/2013 --end=11/10/2013

## Walk-forward

    LeanWfoHost wfo --algorithm-type-name=<Class> --algorithm-language=CSharp|Python --algorithm-location=<dll-or-py>
                 --opt=<param>:<min>:<max>:<step>[,...] --start=DD/MM/YYYY --end=DD/MM/YYYY --wfo-out=<folder>
                 --wfo-is=<span> --wfo-oos=<span> [--wfo-step=<span>] [--wfo-anchored] [--wfo-final]
                 [--criteria=goal|net|calmar|...] [--optimizer=grid|genetic] [--parallel=P]
                 <every backtest option but --report-json, --start and --end>

Spans are `N[d|w|m|y]`. `--opt-engine=backtest` is set by the tool (every pass is a backtest child; another engine is a
usage error). `--opt` names the optimized parameters; their base values are the launcher config's own `parameters`
defaults, so give an optimized parameter a default there. `--criteria=goal` ranks the passes by the goal fitness WfoCore
computes from the reports' trades and equity drawdown on the start balance; a pass with fewer than one closed trade per
month of its window is not ranked. WfoCore writes `wfo_summary.json`, `wfo_windows.csv` and one report per pass under
`--wfo-out`. The base configuration (the launcher-config defaults) is left out of every test window whose period its
provenance does not precede; the provenance is read from the algorithm file itself (a C# `.dll` is not in git, so
"unknown — everything seen"; a Python `.py` in git carries its commit date).

Every window's chosen set is written as `w<NN>_winner.json` under the run folder: a `QuantroLeanLauncher` configuration
(the launcher's `config.json` with the algorithm identity, the optimized parameters, the other parameters at their base
values, `algorithm-location` and `data-folder` absolute) that runs from any folder with `QuantroLeanLauncher --config
<file>`. WfoCore writes the provenance sidecar `<file>.provenance.json` next to it. With `--wfo-final` the last window
has no test: its file is the set to trade.

Trial ledger (built with TdsCommons): every parameter set a window evaluates and the chosen procedure's stitched test
path are rows of the algorithm's ledger, TdsCommons `OosTrialLedger`, one file per run under
`%LOCALAPPDATA%\Quantrosoft\OosGuard\trials\<algorithm type name>\`; a row names the algorithm file's SHA-256, the
language, and the launcher as the engine. `wfo_summary.json` gets `overfit` for the stitched path from TdsCommons CoFu:
the number of procedures tried on the same symbols and the variance of their Sharpe ratios, the expected maximum Sharpe
of that many trials, the probabilistic Sharpe ratio against 0, the Deflated Sharpe ratio and the minimum track record
length (all per daily period, from the reports' `equityRatios.periods.daily`). The first procedure of an algorithm has
no variance: the Deflated Sharpe ratio is then the probabilistic one against 0. The probability of backtest overfitting
is not computed (`pbo` null, the note says why). A ledger row that cannot be written stops the walk-forward (exit code 3).

Example, the expected output in `docs/TESTING.md`, step 16:

    LeanWfoHost wfo --algorithm-type-name=SmaCrossoverAlgorithm --algorithm-language=CSharp \
                 --algorithm-location=QuantroLeanAlgo.CSharp.dll --opt=fast-period:5:15:5 \
                 --start=01/01/2016 --end=31/12/2019 --wfo-is=2y --wfo-oos=6m --wfo-out=<folder> \
                 --criteria=goal --optimizer=grid --parallel=3 --wfo-final

Exit codes: 0 done, 1 a run failed, 2 a usage error, 3 the walk-forward stopped (WfoCore).

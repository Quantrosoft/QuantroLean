# Testing QuantroLean

Commands and expected results to verify every feature on a clean checkout. The numeric results are deterministic:
Lean backtests, the immutable Dukascopy history and the seeded Monte Carlo all reproduce the same values. Run from
the repository root unless noted. `.NET 10 SDK` is required; the NinjaShim tests also need a local NinjaTrader 8.

## 1. Build

    dotnet build QuantroLean.sln

Expected: build succeeds, 0 errors. With NinjaTrader 8 installed, also `dotnet build QuantroLean.NinjaTrader.sln`.

## 2. Sample data

    dotnet run --project tools/SampleData -- --to data --download

Expected: the SPY sample data and the data-folder files are written into `data/` and pass their SHA-256 check.

## 3. Backtest (C# example, no network)

    cd src/Lean/QuantroLeanLauncher/bin/Debug
    QuantroLeanLauncher --results-destination-folder out

Expected (SmaCrossoverAlgorithm on the SPY minute sample):
- `STATISTICS:: Total Orders 85`
- `STATISTICS:: End Equity 99889.20`
- `STATISTICS:: OrderListHash de803e729bf9ff126459e165d7f3ad0e`

`OrderListHash` is Lean's own serialization of the order list and is specific to the Lean package version: it can change
on a Lean upgrade even when the orders and the equity are identical (it changed with the upgrade to QuantConnect.*
2.5.18257 while `Total Orders` 85 and `End Equity` 99889.20 stayed the same; the current 2.5.18356 gives all three
values unchanged), so `Total Orders` and `End Equity` are the primary checks and the hash is a tie-breaker for the
pinned package version.

## 4. Dukascopy download and content check (network)

    cd src/Lean/QuantroLeanDownloader/bin/Debug
    QuantroLeanDownloader --tickers EUR_USD --data-downloader DukascopyDataDownloader --data-type Quote \
                 --security-type Cfd --market dukascopy --resolution Tick --start-date 20240102 --end-date 20240103

Expected:
- log line `EUR_USD done: 101427 ticks from 24 hourly files (0 empty/absent hours).`
- the written tick file `data/cfd/dukascopy/tick/eur_usd/20240102_quote.zip` decompresses to 101427 rows of
  `ms,bid,ask`; the first row at or after 36000000 ms (hour 10 UTC) is `36000224,1.10149,1.1015`.

The feed throttles heavy use; a day can take a few minutes with retries. This is the only step that downloads data.

## 5. Dukascopy backtest (needs step 4's data, no network)

    cd src/Lean/QuantroLeanLauncher/bin/Debug
    QuantroLeanLauncher --algorithm-type-name DukascopyExampleAlgorithm --results-destination-folder out_duka

Expected (DukascopyExampleAlgorithm on the EUR_USD minute data of 2024-01-02):
- `STATISTICS:: Total Orders 44`
- `STATISTICS:: End Equity 99767.06`
- `STATISTICS:: OrderListHash e758949603f063a0d6d898e87d1aca67`

A Forex/CFD-currency backtest runs on the New York trading day: the session boundary is always 17:00 New York time
(`exchangeTimeZone` `America/New_York` in `data-overlay/market-hours-dukascopy.json`), not the UTC day, even though the
Dukascopy data is UTC. These figures are for QuantConnect.* 2.5.18356 and the overlay with the evening of New Year's
Day 2024 open, as Dukascopy trades it from 17:00: Lean now also reads the last minute before midnight, the averages
are ready one minute earlier (before: 44 orders, 99773.83). A Lean market-hours bugfix at that 17:00-NY boundary had
shifted the result from the earlier 30 orders / 99643.87 (same data, same algorithm) - a Forex/CFD backtest can move
between Lean package versions when Lean corrects its session handling, so `Total Orders` and `End Equity` are the
primary checks and `OrderListHash` is the version tie-breaker.

An `ERROR` line that `market-hours.json` was not found, or `calendar 'cfd-dukascopy' has no dates after ...`, is not
expected: run step 2 again. If the second one stays, the overlay needs the holidays of the next year (`README.md`, Data).

## 6. Monte Carlo, trade resampling (no network)

Make a trades CSV from a backtest result (the closed trades' profit and loss), for example from step 3's
`out/SmaCrossoverAlgorithm.json` (`totalPerformance.closedTrades[].profitLoss`), as `trades.csv` with a `profit`
column. Then:

    cd tools/MonteCarlo/bin/Debug
    MonteCarlo --trades trades.csv --method bootstrap --iterations 2000 --seed 42 --out-dir a
    MonteCarlo --trades trades.csv --method bootstrap --iterations 2000 --seed 42 --out-dir b

Expected:
- determinism: `a/montecarlo_bootstrap_summary.json` and `b/...` are byte-identical (same for the `_simulations.csv`).
- reshuffle invariant: with `--method reshuffle`, the NetProfit distribution's min, max and real value are equal
  (reshuffle keeps the total), while MaxDrawdown's min and max differ.
- the figures move by a few hundredths against a Lean version before 2.5.18356: since then `closedTrades[].profitLoss`
  is no longer rounded to cents (249.4794 instead of 249.48; the 42 trades of step 3 add up to 176.8767 instead of
  176.88).
- all four methods (`reshuffle`, `bootstrap`, `block`, `stationary`) finish with exit code 0.

## 7. Monte Carlo, synthetic price path (needs step 4's data, no extra network)

    cd tools/MonteCarloSpp/bin/Debug
    MonteCarloSpp --data-folder <repo>/data --launcher <repo>/src/Lean/QuantroLeanLauncher/bin/Debug/QuantroLeanLauncher.exe \
                  --start-date 20240102 --end-date 20240103 --method block --iterations 30 --seed 42 --out-dir a
    MonteCarloSpp ... (identical, --out-dir b)

Expected:
- it reads 1438 EUR_USD minute bars, re-runs the backtest on 30 synthetic paths, and reports `real run: 22 trades,
  net -226.17` (step 5's 44 orders).
- determinism: `a` and `b` are byte-identical (each re-runs 30 deterministic backtests).

## 8. NinjaShim host smoke test (needs NinjaTrader 8)

    dotnet build QuantroLean.NinjaTrader.sln
    dotnet run --project tests/NinjaHost.SmokeTest

Expected: exit code 0 and a final `PASS:` line (bars equal to Lean's, the strategy traded, every fill equals Lean's
fill in time, quantity and price). The NinjaTrader 8 gateway contract test is `tests/Nt8GatewayContractTest` and
needs the live gateway companion; it is not part of this offline suite.

## 9. NinjaTrader 8 live read-only ticks (needs a local NinjaTrader 8; the gateway companion is bundled)

The gateway host is bundled (`gateway/` next to the launcher) and is the `ninjatrader8-gateway` default. Set a Demo/Sim
`ninjatrader8-connection` / `ninjatrader8-account` in `config.json` (or leave empty for the dropdown), and the contract
your Demo streams in `"parameters"`: `"nt8-contract": "MNQ 12-26"`, then:

    cd src/Lean/QuantroLeanLauncher/bin/Debug
    QuantroLeanLauncher --environment live-ninjatrader8 --algorithm-type-name NinjaTrader8LiveTicksAlgorithm

Expected: the gateway starts, the brokerage connects to the Demo/Sim account, and the console logs live quote/trade
ticks of the contract. The connect log line names the gateway protocol and version; a gateway protocol the brokerage
was not built for aborts the run with a message naming both versions. It places no orders (read-only); the market must
be open for ticks. Stop with Ctrl+C.

## 10. Pine Script parser (network for the two clones only)

The parse test runs over two public corpora that are not part of this repository: the pineforge corpus (Apache-2.0;
312 Pine v6 strategies with TradingView trade lists) and the TradingView documentation examples collected by
OpenPineScript (GPL-3.0; only its `examples` folder is read, nothing of it is built or copied). Clone them next to the
repository:

    git clone https://github.com/pineforge-4pass/pineforge-corpus.git ../pineforge-corpus
    git clone https://github.com/be-thomas/OpenPineScript.git ../OpenPineScript

Then, after step 1:

    tests/PineCompiler.ParseTest/bin/Debug/PineCompiler.ParseTest --quiet ../pineforge-corpus
    tests/PineCompiler.ParseTest/bin/Debug/PineCompiler.ParseTest --quiet ../OpenPineScript/examples --skip v5-release-notes-07.pine --skip v5-release-notes-16.pine --skip v5-release-notes-17.pine --skip v5-release-notes-19.pine --skip v5-concepts-libraries-00.pine --skip v5-writing-limitations-06.pine --skip v5-error-messages-06.pine

Expected (exit code 0 for both; `ms` varies):
- `[PARSETEST][END] files=320 parsed=320 failed=0 skipped=0 ms=...`
- `[PARSETEST][END] files=761 parsed=761 failed=0 skipped=7 ms=...`

The seven skipped files are documentation extracts that are not complete Pine code; every other file parses. A failure
is printed as `file(line,column): error: detail` and counted in a summary by detail. Without `--quiet` the test prints
one `ok` line per file with the script version and the statement count; `--dump` prints the syntax tree instead.

The large corpus (network, Python with `pandas` and `pyarrow`, and for the GitHub part the GitHub CLI): collect the
Hugging Face datasets and the two clones above into a working folder `<dir>` outside the repository (with the clones
moved or cloned to `<dir>/github/pineforge-4pass__pineforge-corpus` and `<dir>/github/be-thomas__OpenPineScript`),
index, parse and report, as `tools/PineCorpus/README.md` describes:

    python -I tools/PineCorpus/hf.py --out <dir> mrmegatelo/PineScripts-Permissive anthonym21/pinescript-v5-instructions themastermindpt/pinescript-financial-training suneetk/tradingview_indicators suneetk/tradingview-indicators-instruct
    python -I tools/PineCorpus/index.py --out <dir> --exclude-file tools/PineCorpus/exclude.txt <dir>/github <dir>/huggingface
    tests/PineCompiler.ParseTest/bin/Debug/PineCompiler.ParseTest --quiet <dir>/flat > <dir>/parse.log
    python -I tools/PineCorpus/report.py --out <dir> <dir>/parse.log

Result on 08.12.2026 (the datasets change over time; each `manifest.json` records the files' SHA-256):
- `[INDEX][END] files=13648 pine=13634 unique=13624 ...`
- `[PARSETEST][END] files=13624 parsed=13602 failed=22 ...` (exit code 1)

All 7,013 published TradingView scripts (`mrmegatelo/PineScripts-Permissive`), all 4,819 scripts of
`anthonym21/pinescript-v5-instructions` and both clones (minus the two damaged v1 scrapes) parse. The 22 failures are
input that is not valid Pine, listed with their reason in `<dir>/parse_report.md`: 19 synthetic scripts of
`themastermindpt/pinescript-financial-training`, one documentation text, and the OpenPineScript v1 corpus files
`squeeze_indicator.pine` and `lbr_paintbars.pine`, whose line breaks were lost in the scrape (several statements on one
line; OpenPineScript records TradingView refusing the first). `discover.py` and `fetch.py` add the public GitHub
repositories; a failure in a published script is a parser gap and gets fixed.

## 11. Pine Script binder (needs step 10's corpora)

The bind test parses and binds every `.pine` file under the given paths: names, types, qualifiers and every call
against the built-in catalog, Pine v1-v4 scripts after their upgrade to v5, and the libraries a script imports, linked
in from a library folder. Scripts published on TradingView compiled there, so every error on one of them is a gap of
the catalog or the binder. The library folder comes from the published libraries of the large corpus, the two
repositories of it that keep libraries at the version their imports name, and every other imported library version
fetched from TradingView (`tools/PineCorpus/README.md`; `facade.py` needs network access to TradingView):

    python -I tools/PineCorpus/libraries.py --data <dir>/huggingface/mrmegatelo__PineScripts-Permissive/data/train-00000-of-00001.parquet --vendored <dir>/github/folknor__pine-tools/vendor --vendored <dir>/github/theonetrade__pynecore-strategies/assets/lib --out <dir>/libraries
    python -I tools/PineCorpus/facade.py --libraries <dir>/libraries --out <dir>/facade <dir>/flat
    python -I tools/PineCorpus/libraries.py --data <dir>/huggingface/mrmegatelo__PineScripts-Permissive/data/train-00000-of-00001.parquet --vendored <dir>/github/folknor__pine-tools/vendor --vendored <dir>/github/theonetrade__pynecore-strategies/assets/lib --vendored <dir>/facade --out <dir>/libraries

On 12.12.2026 `facade.py` ended with `[FACADE][END] imports=779 in_folder=576 fetched=483 not_fetched=202 errors=0`
(a re-run fetches only what is missing; `not_fetched` are imports TradingView does not serve, mostly placeholder names
such as `user/udt/1` in generated scripts, each with its reason in `<dir>/facade/manifest.json`), and the second
`libraries.py` run with `exact=613`.

Then over the two clones of step 10 and the published scripts of the large corpus (`hf.py` of step 10 puts them into
`<dir>/huggingface/mrmegatelo__PineScripts-Permissive`), after step 1:

    tests/PineCompiler.BindTest/bin/Debug/PineCompiler.BindTest --quiet --libraries <dir>/libraries --any-library-version <dir>/huggingface/mrmegatelo__PineScripts-Permissive
    tests/PineCompiler.BindTest/bin/Debug/PineCompiler.BindTest --quiet ../pineforge-corpus
    tests/PineCompiler.BindTest/bin/Debug/PineCompiler.BindTest --quiet --libraries <dir>/libraries --any-library-version --skip v5-release-notes-07.pine --skip v5-release-notes-16.pine --skip v5-release-notes-17.pine --skip v5-release-notes-19.pine --skip v5-concepts-libraries-00.pine --skip v5-writing-limitations-06.pine --skip v5-error-messages-06.pine --expect-error v5-concepts-colors-04.pine --expect-error v5-faq-programming-00.pine --expect-error v5-faq-programming-02.pine --expect-error v5-language-enums-05.pine --expect-error v5-language-loops-04.pine --expect-error v5-language-operators-00.pine --expect-error v5-language-type-system-01.pine --expect-error v5-language-type-system-02.pine --expect-error v5-language-type-system-36.pine --expect-error v4-language-type-system-15.pine ../OpenPineScript/examples

Expected on 12.12.2026 (exit code 0 for all three; `expressions`, `any_pct` and `ms` vary with the binder and the
machine, the library counts with the library folder: without the libraries fetched from TradingView the published
scripts gave `ok=6455 unverified=456 unsupported=108`):
- `[BINDTEST][END] files=7019 ok=6998 unverified=1 error=0 expected_error=0 missed_expected=0 unsupported=20 parse_failed=0 internal=0 skipped=0 expressions=... any_pct=... inputs=84693 inputs_unfolded=5 state_slots=177719 stateful_instances=12862 ms=...`
- `[BINDTEST][END] files=320 ok=320 unverified=0 error=0 expected_error=0 missed_expected=0 unsupported=0 parse_failed=0 internal=0 skipped=0 expressions=... any_pct=... inputs=674 inputs_unfolded=0 state_slots=1336 stateful_instances=11 ms=...`
- `[BINDTEST][END] files=761 ok=747 unverified=0 error=0 expected_error=10 missed_expected=0 unsupported=4 parse_failed=0 internal=0 skipped=7 expressions=... any_pct=... inputs=422 inputs_unfolded=0 state_slots=1495 stateful_instances=94 ms=...`

`ok` scripts bound without a finding; `unverified` ones bound with a library source of unknown version (a copy from
the dataset, which does not keep versions); `unsupported` counts the scripts that import a library the folder does not
have, or whose library copy of unknown version does not fit the script (another version), and the few Pine v4
constructs the upgrade cannot carry over because TradingView does not document them (a `display` that is not a
`display.*` constant, an input type constant outside the `type` argument of `input()`, an undocumented v4 name). The ten `--expect-error` files are documentation examples that
TradingView shows as compilation errors (an undeclared variable, variables used outside their scope, a `const`
variable reassigned, an `OscType2` passed as `OscType`, a float length in v5 and in v4, a series length where
a simple one is needed, a simple title in `indicator()`); the binder must reject them, and one it accepts is counted in
`missed_expected` and fails the run. The first line names the catalog's size; the report groups the first error of
every script by its message with the names masked and prints examples (`--examples N`). Without `--quiet` it prints
one line per script, `--all` every finding of every script. `inputs` counts the entries of the inputs manifests,
`inputs_unfolded` those whose default the constant folder cannot reduce to a value (listed by function with examples;
colors and `input.time` are not counted, the generated code evaluates their defaults), `state_slots` the state slots of
all layouts and `stateful_instances` the user function instances that hold state; `--state` prints every script's
layouts and inputs.

## 12. Pine Script code generator and runtime (needs step 11)

The run test compiles every `.pine` file under the given paths to C# with Roslyn and runs it on a chart's bars. The
bars: TradingView's daily SPY bars (`AMEX:SPY`, dividend-adjusted, 8522 bars from 1993-01-29 to 2026-12-07) taken out
of the Pine logs with `tools/TradingViewBarDump` (its README; on any TradingView plan), saved as a CSV `<bars>` with
the columns `time,open,high,low,close,Volume` (SHA-256 of the file used here
`f0dbdbd7b961236dfcf65ed22a6dfd6e9a6cd0b2f1255cc8f30e87ab4bccbd41`) and the converter's sidecar `<bars>.json` next to it
(`"prefix": "AMEX"`, `"ticker": "SPY"`, `"type": "fund"`, `"timeframe": "1D"`, `"mincontract": 1`; without it a
fractional quantity is not floored to whole shares and makes the run `unverified`). Build the run test in Release (Debug runs about
five times slower), then:

    dotnet build tests/PineCompiler.RunTest/PineCompiler.RunTest.csproj -c Release
    tests/PineCompiler.RunTest/bin/Release/PineCompiler.RunTest --bars <bars> --quiet --threads 4 --examples 2 --libraries <dir>/libraries --any-library-version <dir>/huggingface/mrmegatelo__PineScripts-Permissive
    tests/PineCompiler.RunTest/bin/Release/PineCompiler.RunTest --bars <bars> --quiet --threads 4 --examples 2 ../pineforge-corpus
    tests/PineCompiler.RunTest/bin/Release/PineCompiler.RunTest --bars <bars> --quiet --threads 4 --examples 2 --libraries <dir>/libraries --any-library-version --skip v5-release-notes-07.pine --skip v5-release-notes-16.pine --skip v5-release-notes-17.pine --skip v5-release-notes-19.pine --skip v5-concepts-libraries-00.pine --skip v5-writing-limitations-06.pine --skip v5-error-messages-06.pine ../OpenPineScript/examples

Expected on 30.12.2026 (exit code 0 for all three; `ms` varies with the machine, the library counts with the library
folder):
- `[RUNTEST][END] files=7019 ok=5456 unverified=1 parse=0 bind=0 unsupported=43 codegen=0 runtime=61 refused=1458 timeout=0 crash=0 strategies=959 trades=207023 ms=...`
- `[RUNTEST][END] files=320 ok=297 unverified=0 parse=0 bind=0 unsupported=0 codegen=0 runtime=0 refused=23 timeout=0 crash=0 strategies=297 trades=85541 ms=...`
- `[RUNTEST][END] files=761 ok=654 unverified=0 parse=0 bind=10 unsupported=4 codegen=0 runtime=20 refused=72 timeout=1 crash=0 strategies=86 trades=76268 ms=...`

Every script lands in one class. `ok`: it ran over every bar (`strategies` and `trades` count the strategies among
them and their trades). `unverified`: the same, with a library source of unknown version. `parse` / `bind`: the front
end rejects it (in the documentation run the ten examples TradingView shows as compilation errors). `unsupported`: as in
step 11, or a construct the generator does not translate. `codegen`: the generated C# does not compile, a fault of the
generator; `crash`: any other exception, a fault of the generator or the runtime; one of either fails the run.
`runtime`: a Pine runtime error. Of the published scripts' 61, 33 are the scripts' or their libraries' own
`runtime.error()` (most refuse a daily chart, a symbol or an exchange); the other 28 are errors of built-ins: a
length of 0 or na in `ta.highest` / `ta.lowest` 5 (TradingView's runtime errors RE10001 and RE10003), an array index
out of range 6, a collection past TradingView's limit of 100,000 elements 6 (TradingView's wording of that error is not
recorded, the text is our own), a default size of a negative equity 5, a reference further back than the history kept 4, a
text past 40,960 characters 1 and a session string the built-in rejects 1. In the documentation run one of the 20 is TradingView's own example of the collection limit
(`indicator("Matrix too large demo")`). `refused`: the runtime
refused what it cannot execute as TradingView does: of the published scripts' 1458, 835 request another symbol (152
of them through an `input.symbol` without an exchange prefix, which TradingView resolves with its symbol search) and
382 a lower timeframe than the chart's (this run has only the chart's daily bars), 113 request financial, earnings,
dividend or other non-price data, and 128 use a setting or a case whose TradingView behaviour is not measured yet or
need other bars (a `for` loop with an na start 21, `str.tostring()` masks with an unquoted '%' or without an integer
digit 22, an extended session 16, periods of several days on symbols of an exchange, `indicator(timeframe=...)` on a lower timeframe 10, a
`request.security()` call site that did not run on a bar of its requested context 7, date strings and years of
`timestamp()`, `strategy.risk.*` limits, `str.split` with an empty part 6, a `matrix.add_col()` / `add_row()` of na
values on an empty matrix, ...). The `timeout` count depends on the
machine's load (two to five of the published scripts in four runs on 09.12.2026, none in the runs since
10.12.2026); the documentation run's one is `v5-error-messages-08`, TradingView's example of a loop past its time
limit. Of the flat corpus 7 passed the limit on 12.12.2026: three loop without end or for hundreds of millions of
steps (`37029b9c1fac`, `b455a6bc623b`, and `8822c9108b57`, TradingView's example of a loop that runs too long), and
four finish alone in 28 s (`8a5d8fd30200`, 54,572 trades of `strategy.order`) and 13 to 19 s (`0178b2d105f9`,
`5dc05babb514`, `5f01d940bde0`), but passed the limit while four threads ran.
Two runs of the same scripts can be compared with `--fingerprints <file>` (one line per script: path, class and a hash
of its outputs, a number by its bits and every NaN as one): between two runs on 09.12.2026 (02:50 and 08:53 Berlin)
every script that ran in both has the same outputs (5322 published, 290 pineforge, 648 documentation examples), and
so between the runs of the builds 8a059c9 and af94e3f on 10.12.2026 (5395 published, 297 pineforge, 652
documentation examples, 767 PyneSys scripts and 35,066 scripts of the flat corpus) and between the builds af94e3f
and f2c7d98 (5396 published, 297 pineforge, 652 documentation examples, 767 PyneSys scripts, 35,067 flat). Between
f2c7d98 and 3ff0cb5 (12.12.2026) only scripts that import a library changed their outputs (13 published, 32 flat):
they ran on a library copy of unknown version before and on the exact version from TradingView after (step 11);
between 3ff0cb5 and 04a47e4 no script did (5468 published, 297 pineforge, 653 documentation examples, 767 PyneSys
scripts, 35,253 flat), and none between 04a47e4 and the speedups of 12.12.2026 (two runs, 5469 published, 297
pineforge, 653 documentation examples, 767 PyneSys scripts, 35,270 flat, and the runs on Binance's BTCUSDT bars). On
10.12.2026 the PyneSys indicator `auto_fib_retracement_alerts` gave a plot's na values as a NaN of either sign bit in
two runs of the same build on four threads (Pine cannot tell them apart); since then every NaN counts as one. Compare
the paths with the same separators, as the file writes them as given on the command line.
`timeout`: the run's thread used more CPU time than `--time-limit` (default 30 s; CPU time, so that waiting for a
processor does not count, though the CPU time itself still grows on a busy machine), or the script did not finish
within four times that on the clock, at least two minutes, compile
included (a line `[RUNTEST] hang: <file>: ... (in <phase>)` names it; it is left running in the
background and the run test goes on). The report groups the first finding of every script by its
message with the numbers masked; `--only <class>` lists the files of one class and `--dump <dir>` writes the generated
C# of every script that is not ok.

Results measured on TradingView (cited in the scripts) are checked by seven scripts that stop with
`FAILED: <case>` at the first case that differs: `measured.pine` (built-ins), `exports.pine` and `exports_v5.pine` (rules
read off chart exports: grouping of sums, `na` in arrays and in the source of `ta.*`, colors, matrices, `math.random()`,
the drawing limit, bools that are `na` in v5), `calc_bars.pine` (`indicator(calc_bars_count)`), `kernels.pine` (`ta.linreg` in a branch, `ta.cross`, sums near zero, tick rounding, periods of
several weeks and months, `timeframe.from_seconds()`), `objects.pine` (objects sorted and searched by a field, constant references, qualifiers) and
`order_fills.pine` (the executions `strategy(calc_on_order_fills=true)` adds after a fill: what goes back to the bar's
start, a reversal and a partial close placed by such an execution):

    tests/PineCompiler.RunTest/bin/Release/PineCompiler.RunTest --bars <bars> --threads 1 tests/PineCompiler.RunTest/measured

Expected on 30.12.2026 (exit code 0): `[RUNTEST][END] files=7 ok=7 ... runtime=0 refused=0 ... strategies=1 trades=5 ...`.

Chart exports of TradingView ("Export chart data": the bars and one column per plot) are compared value by value:

    tests/PineCompiler.RunTest/bin/Release/PineCompiler.RunTest --compare <list.csv> --threads 4 --libraries <dir>/libraries --any-library-version

`<list.csv>` has one line `<script>.pine,<export>.csv` per script, `<list.csv>.json` names the symbol as the sidecar of
`<bars>` does. Every script runs on the bars of its own export; plots and columns pair by title, and a relative
difference above 1e-9 (`--tolerance <x>`, 0 for the same bits) puts the script into the class `differs` with the first
differing bar; `--differences <csv>` lists every differing column with its first and last differing bar. A symbol with days
that end early names them in the sidecar (`"early_closes": {"2024-12-24": "1300"}`), a broker's CFD on an index, a share or a
metal says there that its feed knows no holidays (`"holidays": false`; CAPITALCOM's need not). The last bar of an export
is left out (it can have been open; with `--last-bar-open` the scripts know that it was, and `barstate.islastconfirmedhistory` is the
bar before it), and so is a cell that holds `?`: rows with the time, flat prices and `?` in every
plot column, put before an export that does not begin with the chart's first bar, give `bar_index` the chart's count. The
values a script builds up from the bars before such an export cannot be shown, and an export without the volume column
gives na for `volume`.

The broker emulator's sizing and margin rules are checked against entries PyneSys recorded on TradingView (12 sizes, 24
attempts of large accounts that filled or were refused, 3 margin calls; EURUSD, BTCUSDT, DOGEUSDT, WIFUSDT 30m) and with
17 short strategies of our own (`MarginRules.cs`). The same program
checks the trading days of sessions that run over midnight against the user manual (Concepts / Time, `time_tradingday`):
the Monday bar of EURUSD opens on Sunday at 17:00 New York, days, weeks, months and 4-hour bars are cut there, and
sessions within one calendar day are cut as before. Then it checks the trailing stop of PineMatrix `--trail-closed`
on an hour whose minutes are known: a minute that marks 104 and falls to 99.5 is sold at 103.8 on the assumed path, and
at the next minute's open 99.6 when the stop follows closed minutes only. Last it checks PineMatrix `--live-requests` on a chart
of hours that asks for the day with `lookahead_on`: the day's prices, volume, averages and counters as far as the day has come,
counted by hand from the hours before, and `close[1]`, `lookahead_off` and the chart's own timeframe as without the switch.
Last, 33 short scripts that TradingView stops with a runtime error, or that lie just inside such a limit: each must stop on
the same bar with TradingView's text, or run to the end (`Stops.cs`), 16 on what the history of an array, a matrix, a map and
an object gives (`History.cs`), 53 on the types of expressions, the choice of an overload, `na` in objects, maps and text,
loops, comparisons and an `if` with a constant condition (`Language.cs`), 28 on which variables and fields still hold one array after the bar on which they took it
(`Owners.cs`), 67 on what TradingView does not compile and what it compiles right beside it (`Rules.cs`), 69 on what built-ins do with the values they are given: other texts than those of the constants, undefined points,
sizes of a negative equity, arguments in another order (`Arguments.cs`), 52 on the bars `calc_bars_count` leaves a script and its requests (`CalcBars.cs`), 17 on
which bars a requested context has and which of them a chart bar reads (`Requests.cs`), and 59
short strategies on bars of our own that check
which trades the exits and closes take, in which order and at which price (`Fills.cs`). `Sessions.cs` holds 231 calls of
`time()` and `time_close()` with the open and the close TradingView gave them (sessions, offsets, holidays, the turn of the year, the
nights the clocks change), and compares two years of hourly bars with a chart of each bar alone:

    dotnet build tests/PineRuntime.GateTest/PineRuntime.GateTest.csproj -c Release
    tests/PineRuntime.GateTest/bin/Release/PineRuntime.GateTest

Expected on 31.12.2026 (exit code 0): 774 lines `ok ...` and `[GATETEST][END] all cases as measured`.

The broker emulator is checked trade for trade against TradingView's own trade lists: every probe of the pineforge
corpus (`validation/<probe>/`) holds a strategy and the list TradingView exported for it on BINANCE:ETHUSDT.P 15m,
and the corpus's 1-minute feed. `tools/PineParity/pineforge_parity.py prepare` writes the 15-minute chart (with the
symbol's lot, `mincontract` 0.0001), a copy per series start (the corpus's capture starts or the whole feed, and the
UTC midnight of TradingView's first entry; `compare` takes the one with the fewest of our trades before that entry),
one folder of probes per chart and
`runs.txt`; every line of `runs.txt` is one run test with `--trades`; `compare` pairs the trades (same direction,
entry and exit within an hour, entry price within 3) and prints one line per probe:

    py tools/PineParity/pineforge_parity.py prepare <corpus> <work>
    tests/PineCompiler.RunTest/bin/Release/PineCompiler.RunTest <line of runs.txt> --threads 4 --quiet --time-limit 600 --trades <work>/trades
    py tools/PineParity/pineforge_parity.py compare <corpus> <work> --details 400

The runs are `unverified` (the corpus's bars are Binance's, not TradingView's). Expected on 30.12.2026:
`[PARITY][END] differs=1 exact=308 skipped=3` (`exact`: every trade of TradingView's window paired
with the same entry and exit times, prices and size; `close`: paired within the corpus's tolerances; `skipped`: a probe
whose list was taken with overridden properties or inputs; a probe whose script is refused would be counted as
`no run`). The `calc_on_order_fills` probe bracket-rivet-calc-on-fill-01 is `exact` (541 trades). The four probes of `strategy.risk.max_intraday_filled_orders` and the one of
`strategy.risk.max_drawdown` are `exact`. The probes that declare the bar magnifier get the 1-minute feed and
`--bar-magnifier-bars` (the whole chart magnified); all five are `exact`. The one that `differs`, order-stop-entry-cancel-opposite-01, pairs all 1747 trades
of TradingView's list and has one more: the list ends with a close at the open of 2026-05-03 22:15 UTC and lacks the
reversing stop entry that gapped at the same open, the pair it lists at every earlier reversal of the probe; the list
was taken on that bar.

## 13. Pine Script strategy on Lean (needs step 2's data and step 12's bars)

The Lean host runs one Pine strategy through Lean and checks Lean against TradingView's broker emulator on every bar
(`src/Pine/README.md`, Lean host). Copy step 12's `<bars>` to `data/tradingview/SPY_1D.csv` and its sidecar
`<bars>.json` to `data/tradingview/SPY_1D.csv.json` (the launcher's `config.json` points there; or set the parameter
`bars` to its path), then:

    dotnet build src/Pine/PineLauncher/PineLauncher.csproj
    cd src/Pine/PineLauncher/bin/Debug
    QuantroLeanLauncher.Pine

Expected on 12.12.2026 (exit code 0; `src/Pine/examples/sma_cross.pine` with its inputs 10 and 30):
- `[PINEHOST] input-1 'Fast length' = 10 (default)` and `[PINEHOST] input-2 'Slow length' = 30 (default)`
- `[PINEHOST] sma_cross on AMEX:SPY 1D: 8522 bars 1993-01-29 14:30Z to 2026-12-07 21:00Z, 282 fills to mirror, initial capital 10000 USD`
- `[PINEHOST] 141 closed and 0 open trades, 282 fills mirrored; net profit 403.63732 USD; equity 10403.63732 USD (Lean 10403.637319999999917, largest difference over the bars 3.637978807091713E-12)`
- `[PINEHOST] max equity drawdown 80.09 USD = 0.79 % of the high = 0.80 % of the start equity 10000.00 (high 2022-01-04 14:30:00Z, low 2023-01-19 14:30:00Z); ...`
- `[PINEHOST] TradingView's max drawdown 63.22803000000107 USD (0.6214580273169956 %), max run-up 442.8055799999984 USD`
- With TdsCommons found by the build (`PineHost: Calmar, Sharpe, Sortino and the goal fitness from TdsCommons in ...`):
  `[PINEHOST] Calmar 0.1488640939840594, Sharpe 0.4502427862971638, Sortino 0.6272297772471436 (CoFu: net profit 403.63732 USD over 8832 trading days of 260.89 a year, equity drawdown on the start balance 80.09482999999818 USD with sizes fixed; ...)`
- `[PINEHOST] goal fitness not defined (QuantroFitness.GoalFitness: evenness 0.7513313349142895, Calmar 0.1488640939840594, winners per month 0.1619148457320566; 141 closed trades in 8832 trading days, at least 406 needed, a verdict on one set needs 100)`,
  then `[PINEHOST] [MIN-TRADES] no fitness: ...` and `[PINEHOST] summary statistic 'Goal Fitness' left out: not defined`
- Lean's statistics: `Total Orders 282`, `End Equity 10403.64`, `Total Fees $47.76`, `CoFu Calmar 0.1488640939840594`,
  `CoFu Sharpe 0.4502427862971638`, `CoFu Sortino 0.6272297772471436`, `Evenness 0.7513313349142895`,
  `Winners Per Month 0.1619148457320566` (no `Goal Fitness`).

The emulator books every fill on the symbol's tick grid and Lean values the holdings at the close on that grid (the
bars are dividend-adjusted, most closes lie between two ticks). TradingView's max drawdown runs from the highest
realized equity down to the open trades marked at the bar's adverse extreme (TradingView's rule as PyneSys measured
it, `src/Pine/README.md`, broker emulator); the host's equity drawdown is the largest drop of the equity on the whole
intrabar path, open positions included, so the two differ.

Built without TdsCommons (`-p:TdsCommonsDir=<a folder without it>`), the same run logs `Calmar, Sharpe, Sortino and
the goal fitness: not available, the host was built without TdsCommons` instead, with the other lines unchanged.

The trade list is `sma_cross-SPY-trades.csv` in the results folder (141 trades and the header). A difference of bar
index, bar time, position or equity between Lean and the emulator stops the run with a `[PINEHOST]` error and a
non-zero exit code. The two `ERROR` lines about `interest-rate.csv` and `map_files` are expected, as in step 3.

## 14. Optimizing a Pine strategy (needs step 13)

QuantroLean's optimizer runs the Pine launcher once per input set (`src/Pine/examples/optimizer/config.json`: the
inputs `input-1` 2 to 4 and `input-2` 5, 7, 9 of `sma_cross.pine`, target `Statistics.Goal Fitness`, two backtests at
a time):

    dotnet build src/Lean/QuantroLeanOptimizer/QuantroLeanOptimizer.csproj
    cd src/Pine/examples/optimizer
    ../../../Lean/QuantroLeanOptimizer/bin/Debug/QuantConnect.Optimizer.Launcher

Expected on 12.12.2026 (exit code 0, about 80 s): nine backtests, `Failed:0`, each in its own folder under
`src/Pine/PineLauncher/bin/Debug/pine-optimization/`, and at the end
`Optimization has ended. Result for Target: ['Statistics'].['Goal Fitness'] at: -0,02731356656507239: was reached using ParameterSet: (input-1:3,input-2:9)`.
That set has 538 closed trades and 1 open trade, 1077 fills, net profit 19.753110000000106 USD, `CoFu Calmar
0.004308946153392606`, `CoFu Sharpe 0.0063439171400230055`, `CoFu Sortino 0.008466963017468288`. The goal fitness of
the nine sets, `input-1`/`input-2`:

| | 5 | 7 | 9 |
|---|---|---|---|
| 2 | -0.8790438102056506 | -0.8480085375002591 | -0.6219566655017003 |
| 3 | -0.8803105861780589 | -0.6430050696488282 | -0.02731356656507239 |
| 4 | -0.8586167904536204 | -0.5449869518595775 | -0.4443000640146695 |

The target names its statistic with the full path: a bare `Goal Fitness` is looked up at the top of the result JSON,
never found, and the run ends with `Result was not reached` (Lean 2.5.18356, `src/Pine/README.md`, Lean host).

## 15. Walk-forward of a Pine strategy (needs step 13)

`tools/PineLeanHost` runs one backtest as a walk-forward child and the walk-forward itself (WfoCore, Quantrosoft's
library, in this repository at `src/Lib/WfoCore`, found at build time in `WfoCoreDir`; the build prints
`PineLeanHost: walk-forward from WfoCore in ...`, and with TdsCommons in `TdsCommonsDir`, default `src/Lib/TdsCommons`,
`PineLeanHost: trial ledger and overfitting measures from TdsCommons in ...`). Build it and the launcher in the same
configuration:

    dotnet build src/Pine/PineLauncher/PineLauncher.csproj
    dotnet build tools/PineLeanHost/PineLeanHost.csproj

One backtest child, `sma_cross.pine` with its defaults on 2015 to 2019:

    tools/PineLeanHost/bin/Debug/PineLeanHost backtest --script=src/Pine/examples/sma_cross.pine \
        --bars=data/tradingview/SPY_1D.csv --ticker=SPY --prefix=AMEX --start=01/01/2015 --end=31/12/2019 \
        --report-json=<folder>/child1.json

Expected on 12.12.2026 (exit code 0, about 10 s): `[PINELEANHOST] sma_cross.pine 2015-01-01..2019-12-31 : 18 closed
trades, net profit 20.721 USD, max equity drawdown 0.3952 %, Calmar 0.1031, Sharpe 0.4554, Sortino 0.5945, goal
fitness n/a`. The report has `main.testingPeriod` `02/01/2015 - 31/12/2019`, 1258 bars, `endingBalance` 10020.72105,
one open trade, `equity.equityDrawdownOnStart` 39.71783000000141 USD, `history.count` 18 and the parameters `input-1`
10 and `input-2` 30 (defaults). The report's `main.netProfit` counts the closed trades (`endingBalance` less the
initial balance); TradingView's `strategy.netprofit` in the host's log also takes the open trade's entry fee. The goal fitness is not defined: 18 closed trades in 1303 trading
days, at least 60 needed (one per month; `<folder>/child1.lean/lean.log`).

The walk-forward, 2 years in-sample and 6 months test, rolling, 9 sets per window ranked by the goal fitness, a last
window without a test (the set to trade), three children at a time. The trial ledger is
`%LOCALAPPDATA%\Quantrosoft\OosGuard\trials\sma_cross`: every further procedure (other windows, inputs or criteria)
counts as one more trial and changes the overfitting figures below; running the same command again only adds its 55
rows (measured 12.12.2026: the third run found 165 rows in 3 files and the same figures).

    tools/PineLeanHost/bin/Debug/PineLeanHost wfo --script=src/Pine/examples/sma_cross.pine \
        --bars=data/tradingview/SPY_1D.csv --ticker=SPY --prefix=AMEX --opt=input-1:2:4:1,input-2:6:10:2 \
        --start=01/01/2016 --end=31/12/2019 --wfo-is=2y --wfo-oos=6m --wfo-out=<folder>/wfo1 \
        --criteria=goal --optimizer=grid --parallel=3 --wfo-final

Expected on 12.12.2026 (exit code 0; 250 s with `--parallel=3`; 506 s with `--parallel=1` on 09.12.2026): 54
children, all with exit
code 0 (per window 9 in-sample passes and the base, and the test of the best set in windows 1 to 4), and
`wfo_windows.csv`:

| window | test | in-sample best fitness | best `input-1`/`input-2` | test net (USD) | test trades |
|---|---|---|---|---|---|
| 1 | 01/01/2018..30/06/2018 | 0.5352639101319779 | 2 / 6 | 5.317240000000311 | 9 |
| 2 | 01/07/2018..31/12/2018 | 0.9151992004364782 | 2 / 6 | -12.040510000000722 | 10 |
| 3 | 01/01/2019..30/06/2019 | 0.9479853269931297 | 2 / 10 | 14.798109999999724 | 6 |
| 4 | 01/07/2019..31/12/2019 | 1.003382100477411 | 2 / 10 | 10.074640000000727 | 4 |
| 5 | none (in-sample 01/01/2018..31/12/2019) | 0.9874320770943689 | 2 / 10 | - | - |

`wfo_summary.json`: `windowsDone` 5, `oosBestNet` 18.14948000000004, `walkForwardEfficiency` 0.5151321584258624,
`baseWindowsExcluded` 4 (the base is the script's defaults, whose provenance is the git commit that added the script,
after every test window). Sets with fewer than one closed trade per month of their window show `-` as fitness (not
ranked), as `input-1=3 input-2=10` and `input-1=4 input-2=10` in window 4. `overfit` (built with TdsCommons):
`trialsProcedures` 1, `trialsSets` 10, `sharpeVariance` null, `periods` 520, `sharpeDaily` 0.04253465108783356,
`skew` -1.0056382413298937, `kurt` 12.62592522571753, `expectedMaxSharpe` 0, `psr0` and `dsr` 0.8280634573176344,
`minTrackRecordLength` 1568.2694464600384, `pbo` null, `ledger.rows` 55 per run (54 evaluated sets and the stitched
path). Every window has `w<NN>_winner.json` and `w<NN>_winner.json.provenance.json`; the last one runs from any
folder:

    src/Pine/PineLauncher/bin/Debug/QuantroLeanLauncher.Pine --config <folder>/wfo1/run_<...>/w05_winner.json

Expected: exit code 0, the log has `[PINEHOST] input-1 'Fast length' = 2` and `input-2 'Slow length' = 10` and
`572 closed and 1 open trades, 1145 fills mirrored; net profit 2.5167600000003176 USD` over all 8522 bars. Lean writes
its results to the current folder.

## 16. Walk-forward of a C# or Python Lean algorithm (needs step 2's data)

`tools/LeanWfoHost` is the Lean sibling of `tools/PineLeanHost` (step 15): `backtest` runs one backtest of a C# or
Python Lean algorithm through `QuantroLeanLauncher` and writes Quantrosoft's report; `wfo` is the same WfoCore
walk-forward with this tool as its host, every pass a `LeanWfoHost backtest` child (the build prints `LeanWfoHost:
walk-forward from WfoCore in ...` and, with `TdsCommonsDir`, `... report ratios ...` and `... trial ledger and
overfitting measures ...`). Build it and the launcher in the same configuration:

    dotnet build src/Lean/QuantroLeanLauncher/QuantroLeanLauncher.csproj
    dotnet build tools/LeanWfoHost/LeanWfoHost.csproj

A Lean algorithm sets its own backtest period in `Initialize`, so `--start` / `--end` reach it as the parameters
`wfo-start` / `wfo-end` (`yyyy-MM-dd`); both example algorithms read them (`SmaCrossoverAlgorithm` in C# and Python). A
Python run also needs Lean's embedded Python runtime: Python 3.11 with `pandas`/`numpy`, and `PYTHONNET_PYDLL` set to its
`python311.dll` (a C# run needs neither). A Python algorithm located outside the repository runs the same: QuantroLean
ships its trimmed `AlgorithmImports.py` in every output folder (`Directory.Build.targets`), so a `.py` whose own folder
has no `AlgorithmImports.py` does not fall back to Lean's (which imports `QuantConnect.Research`, not shipped) — to
check, run the C# command with `--algorithm-language=Python` and `--algorithm-location=<absolute path to a .py outside
the repo>`. The sample data (step 2) has SPY minute bars for 07.10.2013 to 11.10.2013 only, so these smokes use that
span with tiny windows; they prove the mechanism end to end, not meaningful figures (the `tools/LeanWfoHost/README.md`
example shows a realistic 2y/6m run on your own data).

One backtest, the C# example (paths are relative to the launcher folder, so `--algorithm-location` is the bare DLL name):

    tools/LeanWfoHost/bin/Debug/LeanWfoHost backtest --algorithm-type-name=SmaCrossoverAlgorithm \
        --algorithm-language=CSharp --algorithm-location=QuantroLeanAlgo.CSharp.dll \
        --report-json=<folder>/csharp.json --start=07/10/2013 --end=11/10/2013

Expected on 15.12.2026 (exit code 0, about 4 s): `[LEANWFOHOST] SmaCrossoverAlgorithm (CSharp) 2013-10-07..2013-10-11:
42 closed trades, net profit -110.8033 USD, equity drawdown on start 1792.8125 USD, Calmar -3.2249, Sharpe -0.5362,
Sortino -0.8451, goal fitness -0.3443`. The net profit is net of fees: the 42 trades' gross profit/loss sums to 176.88
USD and the commission to 287.68 USD, so the net is -110.80 — this example is a loser once fees are paid, and Calmar is
negative. The report has `main.netProfit` -110.8033 (symbol SPY, currency USD), `tradeStatistics.netProfit.all`
-110.8033 and `commission.all` 287.68, `tradeStatistics.equityRatios` with `calmar` -3.22485363280957, `sharpeDaily`
-0.5361637148992114, `sortinoDaily` -0.8451181793802518, `drawdownOnStart` 1792.8125, `tradingDays` 5 and
`periods.daily` (5 days), `equity` with 396 `points`, `maxEquityDrawdownAbsolute` 1792.8125, `maxEquityDrawdownPercent`
1.7860838933137526 and `equitySamples` 1584, `parameters` `wfo-start` 2013-10-07 / `wfo-end` 2013-10-11, and
`history.count` 42. The Python example gives the
same figures (set `PYTHONNET_PYDLL` first, about 20 s):

    tools/LeanWfoHost/bin/Debug/LeanWfoHost backtest --algorithm-type-name=SmaCrossoverAlgorithm \
        --algorithm-language=Python --algorithm-location=../../../../Algorithms/QuantroLeanAlgo.Python/SmaCrossoverAlgorithm.py \
        --report-json=<folder>/python.json --start=07/10/2013 --end=11/10/2013

The walk-forward, 2 days in-sample and 1 day test, rolling, 2 sets per window (`fast-period` 5 and 10) ranked by the
goal fitness, a last window without a test (the set to trade). Add `--algorithm-language=Python` and the `.py` location
for the Python run (its figures are identical):

    tools/LeanWfoHost/bin/Debug/LeanWfoHost wfo --algorithm-type-name=SmaCrossoverAlgorithm \
        --algorithm-language=CSharp --algorithm-location=QuantroLeanAlgo.CSharp.dll --opt=fast-period:5:10:5 \
        --start=07/10/2013 --end=11/10/2013 --wfo-is=2d --wfo-oos=1d --wfo-step=1d --wfo-final \
        --criteria=goal --optimizer=grid --parallel=1 --wfo-out=<folder>/wfo1

Expected on 15.12.2026 (exit code 0; C# about 55 s, Python about 230 s with `--parallel=1`): 11 child backtests, all
exit code 0 (per window 2 in-sample passes; the test of the best set in windows 1 to 3; the in-sample base is recycled
from the matching in-sample pass, and the out-of-sample base is excluded because the C# DLL has no git provenance, so
its "seen" interval overlaps every test), `w01_winner.json` to `w04_winner.json` each with a `.provenance.json`
sidecar, and the window table (the `test best net` column is net of fees):

| window | test | best parameters | test best net (USD) |
|---|---|---|---|
| 1 | 09/10/2013..09/10/2013 | fast-period=10 | -437.44 |
| 2 | 10/10/2013..10/10/2013 | fast-period=5 | 400.79 |
| 3 | 11/10/2013..11/10/2013 | fast-period=5 | -42.97 |
| 4 | live (no test) | fast-period=10 | - |

The in-sample fitness of windows 1 and 2 is a huge negative number: one trading day of returns makes Sharpe and the goal
fitness degenerate — an artefact of the one-day windows, not a fault. `overfit` on the stitched test path (TdsCommons
CoFu, first run of this algorithm): `trialsProcedures` 1, `trialsSets` 11, Sharpe 0.0987 per period over 3 periods,
`expectedMaxSharpe` 0, `psr0` and `dsr` 0.5550, `minTrackRecordLength` 283.9561, `pbo` null, `ledger` 12 rows in 1 file
(11 evaluated sets and the stitched path). A second run of either language adds another procedure (the C# and Python
smokes together show `trialsProcedures` 2, `ledger` 24 rows in 2 files, the same `dsr` 0.5550).

## 17. Python shims over a strategy corpus (no network)

Needs the corpus bars in `%LOCALAPPDATA%\Quantrosoft\BotCorpus\bars` (one CSV per symbol and time frame,
`<SYMBOL>_<tf>.csv` with `time` in Unix seconds, `open`, `high`, `low`, `close`, `volume`; see
`src/Shims/Python/quantrolean_shims/bars.py`) and a corpus folder of strategy files `<sha256>.py` with an
inventory CSV (`;`-separated: `sha256`, `ext`, `platform`, `kind`), both outside the repository.

```
python -I tools/BotCorpus/run_corpus.py --inventory <inventory.csv> --platform backtrader --corpus <folder>
       --worker src/Shims/Python/quantrolean_shims/run_backtrader.py --out <out> --workers 8 --timeout 600
python -I tools/BotCorpus/gap_report.py --out <out> --top 60
```

Pass: every bot has a `result.json`; `gaps.md` lists the failures grouped by exception and place. Failures with
where = `shim` are gaps of the shims; `strategy`, `library` and `missing-module` failures are the bot's own (the
original platform stops there as well, or a module of the bot's repository is missing). The same with
`--platform freqtrade --worker .../run_freqtrade.py`, `--platform backtestingpy --worker
.../run_backtestingpy.py` and `--platform vectorbt --worker .../run_vectorbt.py`. Live programs of the `MetaTrader5` package:
`--platform mt5_python --worker .../run_mt5_present.py --timeout 1100 -- --quotes <folder> --trades --time-limit 900` (bid and ask minutes as
in `src/Shims/Python/README.md`). vn.py, PyAlgoTrade and Lumibot:
`--platform vnpy --worker .../run_vnpy.py -- --bars <folder> --markets XAUUSD,NAS100 --trades`, `--platform pyalgotrade --worker
.../run_pyalgotrade.py` and `--platform lumibot --worker .../run_lumibot.py`; TqSdk `--platform tqsdk --worker .../run_tqsdk.py --
--bars <folder> --markets XAUUSD,NAS100 --trades` (minute bars); bt `--platform bt --worker .../run_bt.py -- --bars <folder with daily bars
of funds and shares> --trades`. Gekko (needs Node.js): `--platform gekko --worker
.../run_gekko.py -- --bars <folder> --data <folder of the repositories' files> --markets BTCUSD,XAUUSD --timeframes 1h,4h --trades`;
Zenbot the same with `--platform zenbot --worker .../run_zenbot.py` and `--timeframes own,1h,4h`; FMZ `--platform fmz --worker
.../run_fmz.py -- --bars <folder> --markets BTCUSD,ETHUSD,XAUUSD --trades` (minute bars), its Python pages with `--platform fmz_python
--worker .../run_fmz_python.py`. MotiveWave (needs a JDK 17 to 23): `--platform motivewave --worker .../run_motivewave.py --
--bars <folder> --data <folder of the repositories' Java files> --markets NAS100,XAUUSD --timeframes 15m,1h --trades` (minute bars). JForex (the
same JDK): `--platform jforex --worker .../run_jforex.py -- --quotes <folder with bid and ask minutes> --data <folder of the repositories' Java
files> --markets OWN --trades`. ta4j (the same JDK): `--platform ta4j --worker .../run_ta4j.py -- --libs <folder with the library's sources by
version> --bars <folder> --data <folder of the repositories' Java files> --markets NAS100,XAUUSD --timeframes 15m,1h,4h,1d --trades` (minute
bars); its test `tests/PythonShims/test_ta4j.py` runs one crossing of averages in every way a program holds a strategy, with every family of the
library's versions, against a reckoning in numpy (`QUANTROLEAN_TA4J` names the same folder). Lua strategies of the Indicore platform (need Node.js): `--platform indicore_lua --worker
.../run_indicore.py -- --quotes <folder with bid and ask minutes> --indicators <folder with Lua indicators> --markets EURUSD,XAUUSD
--timeframes own,H1 --trades`. Catalyst (coins): `--platform catalyst --worker .../run_catalyst.py -- --bars <folder>,<folder>
--start 2025-01-01 --end 2026-12-01 --time-limit 300 --trades`. thinkScript (thinkorswim): `--platform thinkscript --worker .../run_thinkscript.py -- --bars <folder>
--volume-bars <folder> --markets NAS100,XAUUSD --timeframes 15m,1h,4h,1d --trades`; its test `tests/PythonShims/test_thinkscript.py` reckons every
function, study and order rule again in plain Python. quantstrat (R, no R needed): `--platform quantstrat --worker .../run_quantstrat.py -- --bars <folder with
daily and hourly bars> --data <folder of the repositories' R files> --markets US500,NAS100,XAUUSD --timeframes 1d,1h --trades`; its test
`tests/PythonShims/test_quantstrat.py` checks the language against known answers, every indicator against a reckoning bar by bar and against the
same bars cut short, and the fills of small strategies against a reckoning by hand. QSTrader: `--platform qstrader --worker .../run_qstrader.py -- --bars <folder>
--modules <folder of the repositories' modules> --markets US500,XAUUSD --trades`; its test `tests/PythonShims/test_qstrader.py` reckons signals, orders,
money and rebalancing again bar by bar. PyBroker: `--platform pybroker --worker .../run_pybroker.py` with the same options; its test
`tests/PythonShims/test_pybroker.py` reckons crossings, stops with gaps, limits, ranks, rotation and windows again bar by bar and runs small scripts
through the worker. Chinese platforms: `--platform joinquant` (PTrade's strategies too, told by their text), `ricequant`, `supermind`, `goldminer` or `qmt`, `--worker .../run_china.py -- --bars <folder of minute bars> --daily <the npz
run_zipline.py --prepare-daily writes> --minutes <the file run_china.py --prepare-minutes <file> writes, shared by all workers> --modules <folder> --trades`; its test
`tests/PythonShims/test_china.py` reckons a crossing, a limit, the day so far, weeks, months, turnover ranks, `handle_bar`, a scheduled function of MyQuant, QMT's `handlebar`, SuperMind's daily open, PTrade's day and its minutes and the functions of JoinQuant's wizard again from the same minutes. Quantiacs:
`--platform quantiacs --worker .../run_quantiacs.py -- --bars <folder of daily bars> --trades`; its test `tests/PythonShims/test_quantiacs.py` checks fills, units, the clock, the futures that
rise where their market falls, stand-ins and refusals on bars made up by hand. Programs with a backtest of their own:
`--platform plain --worker .../run_plain.py -- --bars <folder> --markets NAS100,XAUUSD --timeframes own,4h,1h --trades --gaining`; its test `tests/PythonShims/test_plain.py` runs ten
small programs (a table, a table of weeks, series, orders, a list of trades, open to close, a live loop, a function nobody calls, two that know too much) and reckons their trades again.
Bots of Trality and programs on blankly: `--platform trality` or `blankly`, `--worker .../run_handlers.py -- --bars <folder of minute bars> --markets BTCUSD,ETHUSD --trades --gaining`; its test
`tests/PythonShims/test_handlers.py` reckons a crossing on both, a barrier on two sides, a trailing stop and a class of a library again from the same minutes.
Strategies for QuantDinger: the same with `--platform quantdinger`; the test reckons a turning position, stop, target and trail on both sides, and an exit in two parts with a time limit.
Formulas of Wenhua and Tongdaxin:
`--platform mylanguage`, `tdx` or `tradeblazer`, `--worker .../run_formula.py -- --bars <folder> --markets NAS100,XAUUSD --timeframes 15m,1h,1d --trades`; its test
`tests/PythonShims/test_formula.py` holds the functions against pandas and reckons the order rules on bars made up by hand. NTSL (Profit):
`--platform ntsl --worker .../run_ntsl.py -- --bars <folder> --markets NAS100,XAUUSD --timeframes 5m,1h --minute-way --trades`; its test `tests/PythonShims/test_ntsl.py`
reckons order kinds, gaps, the exits of an entry's own bar, series, functions, the clock and the indicators on bars made up by hand, and cuts the bars short
to show that no indicator looks ahead. The words of vectorbt PRO: `tests/PythonShims/test_vectorbtpro.py`
reckons its stops, parameters, windows and time frames by hand on ten bars and runs a rotation of several coins through the vectorbt worker.
Jesse strategies of older editions: `tests/PythonShims/test_older_jesse.py`. The
investing algorithm framework: `--platform investing_framework --worker .../run_investing_framework.py` with the same options and
a folder with hourly bars; its test `tests/PythonShims/test_investing_framework.py` reckons a crossing rule in each of its forms again bar by bar, checks
the fills of orders, stops, targets, scaling and cooldowns against prices worked out by hand and the indicators, pyti's names too, against TA-Lib. OctoBot:
`--platform octobot --worker .../run_octobot.py -- --bars <folder> --libs <folder with tentacles/Evaluator/Util and config> --markets BTCUSD,US500
--timeframes 1d,4h,1h --trades`; its test `tests/PythonShims/test_octobot.py` reckons an evaluator's notes again in plain Python, checks the trades of
notes and of dip weights against prices worked out by hand and the added tulipy functions against the check values their project publishes.

`--platform exchange_py --worker .../run_exchange_python.py --timeout 1100 -- --bars <folder>[,<folder>] --trades --time-limit 900`: programs around
ccxt, python-binance, pybit, pyupbit, pybithumb, Alpaca's clients, ib_insync, ibapi, OANDA's clients, fxcmpy, iqoptionapi, gate_api, hyperliquid, okx, bitmex, kucoin, krakenex or the clients of India's brokers (`exchange.py` holds the account), or that ask the exchanges' addresses. Its test `tests/PythonShims/test_exchange_python.py` writes one
rule for each client and each web package - the crossing of two averages of closed hourly candles - and wants the very trades the test computes itself from the same
minutes, checks a program that sells ten seconds before its day ends, and the fills of single orders: gaps, a stop and a target in one minute, a
trailing stop, an order over a holiday, OANDA's trades (the oldest closed first, each with its own stop) and its candles from 17:00 New York on, MetaApi's positions by their number and what a MetaTrader server refuses,
Hyperliquid's refusals, changed orders and an entry with its stop and target, OKX's contracts and algo orders, single orders of BitMEX, KuCoin, Kraken, Coinbase, Bitget, BingX, MEXC, Gate and Delta, every known address of the last six and of KuCoin's futures once, orders, refusals and every list of Futu's and Robinhood's clients, FXCM's trades by their number and in parts, India's moved session with its closing at 15:20, its holdings and its names, what pandas calls now, today and 09:15, and runs a main program whose module trades.
A page with a guard, two kinds of chats, a program that asks the messenger for news itself and threads that hold locks while they sleep trade the same rule.

`--platform exchange_js --worker .../run_exchange_js.py --timeout 1100 -- --bars <folder>[,<folder>] --trades --time-limit 900 --data <folder>`: the same
for programs in JavaScript and TypeScript, which run in Node.js (22.13 or later, for the types of TypeScript). Its test
`tests/PythonShims/test_exchange_js.py` writes the same rule for each package, for signed addresses, for a socket and as a repository of six files in
TypeScript, wants the trades the test computes itself, and checks that nothing leads from the program to a process, a disk, a net or the host's
own functions.

`--timeout` (and the compile and run timeouts of `run_lean.py` and `run_nt8.py`) count the processor time a bot uses, at
most the time on the wall, not the time its processes wait for a core or are suspended by a load limiter or a debugger, and
a timed-out bot is killed with every process it started [ACTIVE-TIMEOUT] (`tools/BotCorpus/active_run.py`; psutil sees a
suspended process as `stopped`); one that uses no processor time for ten minutes (or its timeout, if that is shorter) is
killed as well, and one that stays below a hundredth of a core for half an hour, as a program does that asks a server which
is not there again and again [WAITING]. The workers' own `--time-limit` counts processor time too [CPU-LIMIT] (`quantrolean_shims/cputime.py`,
`js/used.js`, `qljava.Job.used()`; `python tests/PythonShims/test_cputime.py`): by the clock on the wall a full machine cut
652 of 1472 runs of one platform, each at another day. Check:
`active_run.run` on a child that is suspended for 20 s with a timeout of 12 s completes; one that never ends stops
after the timeout, its own child gone too. `run_corpus.py --memory-gb` (24) ends a worker that, with what it started, has
reserved more memory than that, held or not, and records it as stage `memory` [MEMORY-LIMIT]; `--write-gb` (20) one that has written more
than that to files, as stage `written` [WRITE-LIMIT]. Test:
`python tests/PythonShims/test_active_run.py`.

`run_corpus.py --scratch <folder>` runs each bot in a folder of its own there (a fast disk) and brings it to `--out` when it has
ended, `result.json` last, without what the program wrote outside its run folder [SCRATCH]: the same results as without it, nothing
left in the scratch folder, and a run that was cut off is made again whole: `python tests/PythonShims/test_scratch_runs.py`.

nautilus_trader programs of either edition, with names at other places, values from other files, orders below the instrument's
smallest or below one unit, a trailing stop on the bars' last price, a dataclass as config and an `on_stop` that fails:
`python tests/PythonShims/test_nautilus_editions.py`.

Names a file reads that its library lacks: `python tests/PythonShims/test_author_slips.py` (each answered name, that
`hasattr` still says no, that the answers are off without `slips.use`, and one file through the worker). A TA-Lib function
refuses an argument it does not have and one positional argument too many, as the original does. Before a change of these
answers is accepted, a sample of the corpus runs with the layer before and after it: a bot that was ok before and had
every order paid must show the same trades.

Differential run of the backtrader corpus: install the original backtrader (and TA-Lib) in a folder of its own,
set `QL_BT_REFERENCE=<that site folder>` and run the same command into a second `--out`. The runner then imports the
original backtrader with the installed TA-Lib and feeds every data the same corpus bars. The backtesting.py corpus
the same way with `QL_BTPY_REFERENCE=<site folder of the original backtesting.py>`, the vectorbt corpus with
`QL_VBT_REFERENCE=<site folder of the original vectorbt>` (numba and llvmlite installed; each file compiles for
about a minute there). Pass: a bot that is ok on the
original is ok on the shim with the same trades, net and equity drawdown; a bot that fails on both fails the same
way.

## 18. Lean algorithms of a strategy corpus (C# and Python)

Needs the corpus bars of step 17, Lean's market-hours and symbol-properties files in `data/` (step 2) and a corpus
folder of Lean algorithm files `<sha256>.cs` / `<sha256>.py` with the inventory CSV (platforms `lean_cs`,
`lean_py`), all outside the repository except `data/`.

```
dotnet build tools/LeanCorpus -c Debug
python -I tools/BotCorpus/lean_bars.py --out %LOCALAPPDATA%/Quantrosoft/BotCorpus/lean_data
python -I tools/BotCorpus/run_lean.py --file <algorithm.cs|.py> --run-dir <empty folder>
python -I tools/BotCorpus/run_corpus.py --inventory <inventory.csv> --platform lean_cs --corpus <folder>
       --worker tools/BotCorpus/run_lean.py --out <out> --workers 8 --timeout 1100
```

`lean_bars.py` writes the Lean data folder (`%LOCALAPPDATA%\Quantrosoft\BotCorpus\lean_data`): SPY and QQQ
(equity, trade bars), EURUSD and GBPUSD (forex, quote bars), BTCUSD and ETHUSD (crypto, trade and quote bars), XAUUSD,
SPX500USD and NAS100USD (CFD, quote bars). The hour and daily bars of the two equities hold the regular New York session and
carry its date [EQUITY-DAYS]; a folder written before 24.12.2026 has them one day early (an algorithm with daily and minute
data then read the close of the running day) and gets new ones with `lean_bars.py --out <folder> --equity-days`.
The daily bars of forex and CFD follow the trading day of the market, which changes at 17:00 New York (gold and the indices
18:00) [NY-DAYS]; `lean_bars.py --out <folder> --fx-days` writes them anew when the corpus' daily bars changed
(test: `python -I tests/PythonShims/test_bar_stamps.py`). `lean_bars.py --out <folder> --add <bars folder>` [ADD-MARKETS]
writes further markets into it: every symbol of a bars folder whose `<symbol>_1m.csv.json` names its place in Lean
(`"lean": "equity/usa/aapl"`). An algorithm that asks for a ticker the folder lacks gets the bars of the type's corpus ticker,
as the run's `substituted` says; a ticker with minutes of its own is never mixed with them on the days it lacks [OWN-DATA], and
a pair, CFD or coin of another market (`binance btcusdt`) reads the folder's own file of it [SAME-MARKET]
(`tools/LeanCorpus/CorpusDataProvider.cs`). `--earlier <bars folder> --from <day>` [EARLIER-DAYS] puts older days
in front of the ones a folder has. `lean_bars.py --out <folder> --share-list` [SHARE-LIST] writes the daily list of all
shares that an algorithm chooses its universe from (`AddUniverse(coarse => ...)`): close, volume and dollar volume of the folder's
shares, and whether the ticker is a company (`--funds <file>` names the exchange-traded funds, which are none);
`tools/LeanCorpus/CorpusFundamentalProvider.cs` reads it, because Lean's own reader
of these files answers "no" to `HasFundamentalData` for every share. Company figures (price/earnings, sector ...) stay empty; the
result names the ones an algorithm asked for (`company_figures`). An older C# algorithm that takes its data in `OnData(TradeBars data)`
or another method per collection gets the calls Lean made until April 2024 [TYPED-DATA]; today's Lean calls only `OnData(Slice)`,
and such an algorithm runs to the end without one bar (194 files of one collection). A C# file is compiled by `LeanCorpus compile`; its file access
(`File`, `Directory`, `FileInfo`, `DirectoryInfo`, `StreamWriter`, `StreamReader`, `FileStream`, `FileSystemWatcher`)
is rewritten to the sandbox types of `tools/LeanCorpus/SandboxIO.cs` [SANDBOX-IO]: every path, absolute or with `..`,
lands below `out_<class>/sandbox_fs` of the run, which starts empty (the result keeps the count and size of the files,
`--keep-sandbox` the files). The network classes (`HttpClient`, `WebClient`, `WebRequest`, `Dns`, `Socket`, `TcpClient`,
`TcpListener`, `UdpClient`, `HttpListener`, `ClientWebSocket`, `SmtpClient`) are rewritten to those of `SandboxNet.cs`
[OFFLINE-NET]: every request fails at once with the exception .NET raises on a computer without a network, nothing opens
a socket, and the log says once that the strategy asked for it. Before, such a file was refused (354 of 1663 NinjaTrader 8
files), also when it only reports its trades to a chat. A file that starts processes or calls native code, or that uses
another way to the network, is refused, not run; a `using` of such a namespace that the file does not need refuses
nothing [UNUSED-USING]. A Python file runs behind `quantrolean_shims/sandbox.py`. `run_lean.py --deps <folder>` [CS-DEPS] hands `LeanCorpus compile` the
.cs files of a C# file's own repository that declare types it uses (`<folder>/<sha256>/`, written outside the
repository); they compile into the same assembly, one that clashes or does not compile stays out
(`compile.deps_dropped`), and only the corpus file's own algorithm classes run.
Lean's own Python framework models (`Alphas`, `Execution`, `Portfolio`, `Risk`, `Selection`, as
`from Selection.FundamentalUniverseSelectionModel import ...`) lie in the LeanCorpus output folder (copied there by
`Directory.Build.targets` from the QuantConnect packages); `quantrolean_shims/lean_compat.py` gives a Python file the
option price model names of older Lean versions (`OptionPriceModels.CrankNicolsonFD()`, now under
`OptionPriceModels.QuantLib`), and the order tag passed by position as Lean had it before v17282
(`self.limit_order("AAPL", 100, 700.25, "Order information")`; v17282 put `asynchronous` in front of `tag`)
[ORDER-TAG-POSITION]: the run takes a subclass of the algorithm class whose order methods move a string in an
`asynchronous` position to `tag` (not `Liquidate`, which has a virtual overload). With `--modules`, a repository module
that the refusal rules stop stays out of the run (`modules_dropped` in `result.json`) [DROP-REFUSED-MODULES]; a file
is refused only for its own text. An algorithm class may derive from a class of such a module (`class Bot(BaseAlgorithm)`
with `from base import BaseAlgorithm`) [REPO-BASE] (test: `tests/PythonShims/test_lean_classes.py`). `LeanCorpus run` maps a ticker without data to the corpus symbol of the same asset class (`substituted` in
`result.json`) and runs the test period (default 2025-12-01 to 2026-11-30). `--slim` [SLIM] (also in `run_nt8.py`,
`run_mc.py`, `run_zorro.py`, `run_qt.py` and `run_afl.py`) deletes Lean's own result files of a class once its figures are in
`result.json` and keeps the first and last 256 KB of a longer `lean.log` (`lean_log_ends.txt`); `--reparse` leaves such a class as it is.
A Lean algorithm that does not compile gets a second attempt [OLD-LEAN] with what an older Lean or a project's usual using
directives gave its author (`tools/LeanCorpus/OldLean.cs` lists the rules, `adapted` in the report what was used; a file that
compiles is never touched): `python tests/LeanCompile/test_old_lean.py` compiles one small algorithm per rule.
Every C# corpus tool runs its strategies in the en-US culture, whatever the machine's own is [US-CULTURE]:
`DateTime.Parse("01/20/2015")` and `double.Parse("0.5")` give what their authors meant.

Pass: every file has a `result.json` with per class `ok` (trades, orders, net, equity drawdown from Lean's statistics)
or an error with where it lies: `lean` (Lean API or data QuantroLean does not provide - a gap; an undefined
type-like name such as `CBOE` counts here), `strategy` (syntax, compile errors of the file itself, its own exceptions,
an undefined variable or constant name), `missing-module`, `sandbox`, `refused`.

## 19. NinjaTrader 8 strategies of a strategy corpus

Needs the Lean data folder of step 18, a local NinjaTrader 8 installation (its stock indicators, bars types and drawing
tools are read from `Documents\NinjaTrader 8\bin\Custom`, never copied into the repository) and a corpus folder of
NinjaScript files `<sha256>.cs` with the inventory CSV (platform `nt8`), outside the repository.

```
dotnet build tools/NinjaCorpus/NinjaCorpus.csproj -c Debug
python -I tools/BotCorpus/lean_ticks.py --tickers spy,qqq
python -I tools/BotCorpus/lean_ticks.py --futures mnq,nq,mes,es,mgc,gc,6e,6b,mbt,met
python -I tools/BotCorpus/run_nt8.py --file <strategy.cs> --run-dir <empty folder> --stock-cache <stock.json>
python -I tools/BotCorpus/run_corpus.py --inventory <inventory.csv> --platform nt8 --corpus <folder>
       --worker tools/BotCorpus/run_nt8.py --out <out> --workers 16 --timeout 900
```

`lean_ticks.py` writes Lean trade and quote ticks from the corpus minute bars (four ticks per bar: open, low, high,
close for a bar that closes at or above its open, open, high, low, close for one that closes below), as the NinjaHost
runs on ticks. With `--futures` it writes the same four ticks a minute for one dated futures contract per root
(`[FUTURE-TICKS]`), on the contract's tick grid and round the clock, from the corpus bars of the index, metal or currency
behind it; the contract is the first quarterly one that expires after `--end`, so a window needs no roll. The price is the
index's, metal's or currency's, not the contract's own history.

`run_nt8.py --plan <plan.csv>` (`[RUN-PLAN]`; columns `stem;root;bars;zone;hours`, one line per corpus file, a file without
a line stops) runs each file on the chart it was written for: the contract of `root` with its prices, tick size, point
value and night session (the strategy sees the instrument as `MNQ 12-26`), `bars` as primary series, a platform set to the
time zone `zone` and, where `hours` holds a window such as `09:30-16:00`, a chart that has ticks of that window only (in
exchange time) and ends its session there. The result names the contract, its corpus symbol and its point value. Without a plan
every file runs on an equity's cash hours at a hundredth of the index and on this PC's clock: rules written in points or in New
York time then act at the wrong size or hour. Measured on a strategy that trades the New York cash
session, on a PC six hours ahead of New York: first entries at 14:36 UTC with the plan (one minute bars, winter time).
Runs without the new arguments are
unchanged (four files: same trades, net and equity file).

`run_nt8.py --platform nt7` runs a NinjaTrader 7 file (inventory platform `nt7`): the layer of `src/Ninja7Shim` is
compiled in and the file is rewritten to its names. Such a run needs a `--stock-cache` of its own - the cache holds
which stock files compile against the shim, and the layer changes that. A NinjaTrader 7 file seldom comes with the
indicators it calls; those of the same author's other repositories can lie in its `--deps` folder like the ones of its
own repository. What the layer does not do is listed in `src/Ninja7Shim/README.md`. An unmanaged strategy's orders net
into one position (`unmanaged-net`) in every NinjaTrader 7 run, not only with `--market-replay`.

Two market entries of a managed strategy on both sides in one call (`EnterLong()` and `EnterShort()` on one bar while
flat) `[MANAGED-ORDER-RULES]`: the second one closes the position the first one has just opened, as a market entry
always reverses. Before, the shim opened both, each with its own stop and target - a long and a short at once. Of 448
corpus files that traded, 9 had such trades, and a NinjaTrader 7 scalper half of its 41822. The check reads the
strategy's own trade list for a long and a short that overlap in time.

A stop or target set after the entry call protects that entry (`protection-at-fill`, set by run_nt8.py)
`[PROTECTION-AT-FILL]`: the platform's documentation says the orders of `SetStopLoss` are submitted "upon receiving an
execution from an entry order", so the values that count are those of the fill. The shim took those of the entry call: a
strategy that calls `EnterLong` and then `SetStopLoss` with a price in one `OnBarUpdate` got the price of the trade
before and left its position on the first tick. 165 of the 1,614 corpus strategies set a stop or target after the entry;
a market replay hides the fault, as its entries fill inside the call (`fill-entries-in-call`). One of them, on the same
1-minute bars once as a replay and once as history (04/2024 to 03/2026): of the trades entered in the same minute 0 of
267 left at the replay's price without the switch, 278 of 286 with it. Without the switch, as for other hosts, the
values of the entry call are used.

Time series are cut at the session (`session-bars`, set by run_nt8.py) `[SESSION-BARS]`: minute and second bars count
from the session begin and the last one ends with the session, a `Day` series has one bar per session, and
`SessionIterator.ActualSessionBegin` is the begin of the session. This is the rule of the platform's own Minute, Second
and Day bars types (their source is part of its installation) for a series that resets on a new trading day, its
default. Before, every bar was a slice of the UTC clock: 15-minute bars of a session that ends at 16:10 closed at 16:15,
so `Bars.IsLastBarOfSession` was never true and a strategy that resets its daily trade counter there made 3 trades in
seven years; 390-minute bars of the regular session (a daily chart) ran across its days and market orders filled at
12:30; a `Day` series ended at midnight UTC, one or two hours into the next session. Of 9635 traded results, 74 (36
files) had such a primary chart, and 29 of 867 trading strategies add a `Day` series. A day bar is stamped with the end
of its session (the platform's source gives it the date of the trading day); sessions that end early keep the ordinary
end. Without the switch, as for other hosts, nothing changes. Check: `tests/BarStreamFormingTest`.

Casts of floating-point values to integers give the .NET Framework's result (`--framework-casts true` of `NinjaCorpus
compile` and `MultiChartsCorpus compile`, set by run_nt8.py and run_mc.py) `[FRAMEWORK-CASTS]`: NinjaTrader and MultiCharts
.NET run on it, and there a value outside the integer's range, infinity and NaN become `int.MinValue`; since .NET 9 the
same cast saturates and makes NaN 0. A strategy that divides its risk by a stop distance of 0 and takes
`Math.Max(1, (int)size)` trades one contract on the platform and bought 2147483647 here, which ended the run with its first
order. `framework_casts` in the compile report counts the casts per file, `casts_out_of_range` in result.json lists the
source lines whose value was outside the range in the run (at most 20, with the first value).

`NinjaCorpus compile` builds the file with
the NinjaShim, the NinjaHost and the stock files into one assembly (NinjaScript strategies are partial classes of
NinjaTrader's Strategy); a stock file that does not compile against the shim is left out (the stock cache lists which
and why, `left_out_errors`: up to 60 different compiler errors per file), the Draw methods of the stock drawing tools come in as generated stubs, and the same file sandbox and
refusal rules as for Lean files apply. `--deps <folder>` (run_nt8.py: `<folder>/<sha256>`) adds .cs files of the strategy's own repository
(its indicators, enums, helpers); one of them that does not compile is left out (`deps_dropped`; `deps_errors` lists what the
compiler said about them first). A repository file
with a type or member that is already there (in the shim, a stock file or another repository file - a repository's
stub of the platform's types, for example) is left out before any stock file; a stock file goes only when the corpus
file itself has its own copy of its type [STOCK-BEFORE-DEPS]. `clashes` in the compile report lists the first
duplicates of every round. Before a file counts as broken, two things its author's PC would have hidden are put right: a
using directive of a namespace no file declares goes (`usings_dropped`, [LOST-USING]), and a type named with a namespace it
is no longer in is read as the one type of that name the files declare [MOVED-TYPE]. A repository file that is refused
(it opens an address, for example) is left out too when the strategy compiles without it; else the strategy is refused.
Of the XML classes only the members that open an address count for that, not `LoadXml` or `Parse` of a text [XML-TEXT].
Test: `python tests/NinjaCompile/test_ninja_compile.py`. The shim's own files `MoreSurface.cs` (members of the platform that
one indicator in a repository needs to compile, [MORE-SURFACE]) and `OrderFlowVwap.cs` (the session VWAP with its bands,
written from its definition, not measured against the platform, [ORDER-FLOW-VWAP]) and `OrderFlow.cs` [ORDER-FLOW] are checked by hand
calculation in `tests/BarStreamFormingTest`. `OrderFlow.cs` has volumetric bars (`VolumetricBarsType`, `AddVolumetric`) and
`OrderFlowCumulativeDelta`, also written from their public description, not measured against the platform: a trade at the ask or above is
bought, one at the bid or below is sold, one between the two counts for neither. It is as fine as the ticks of the run: on ticks made from
minute bars (four for each minute) a delta is coarse; recorded ticks (`--real-ticks`) give the real one. A series keeps volumes by price only
when a script asks for them. run_nt8.py makes the primary series volumetric (`volumetric-bars`) for a strategy that reads
`VolumetricBarsType` and adds no such series itself: it was written for a chart of these bars. `NLog.cs` has the names of the logging library
some repositories use; it writes nothing. When `NinjaCorpus compile` ends without writing its report, run_nt8.py keeps the tool's exit
code and the end of its output in the error message [COMPILE-NO-REPORT] (in one corpus run two files failed this way
once and compiled on a rerun with the same build; the run had kept no cause). run_nt8.py runs every strategy as the platform does: `book-managed-trades` (its
SystemPerformance holds its managed trades too, [BOOK-MANAGED-TRADES]), `exit-on-session-close` (a strategy with
IsExitOnSessionCloseStrategy - on for a strategy that does not set it, as on the platform [PLATFORM-DEFAULTS] - closes
before the session end, once per session [SESSION-CLOSE-ONCE]: measured on a
replay of the platform, a position opened after that exit inside the window is carried into the next session and
closed by its exit on session close) and `no-buying-power-check` (Lean fills every order
whatever the account's money and makes no margin call, [NO-BUYING-POWER-CHECK]: measured on a replay of the platform, a
market entry of 100000 contracts on an account of 100000 filled in full; before, Lean refused such entries and the run
stopped with a position mismatch) and `instrument-stand-in` (`[OTHER-INSTRUMENT-SERIES]`: the run serves one
instrument's data; `AddDataSeries` of the run's instrument or of a name it stands for - ES, MES, SPX, US500 for SPY;
NQ, MNQ, NDX, NAS100 for QQQ, by the name's first word - gets the run's series, any other instrument stops the run with
a named error after `State.Configure` (the rest of that Configure did not run). Before, the shim ignored the instrument name: a strategy that adds MSFT on a 1-minute chart got no
second series and failed on `BarsArray[1]`, one that adds another instrument on another period got a copy of its own
series - a pair or spread strategy then traded two equal legs. Without the switch, as for other hosts, every name
still gets the hosted data) and `round-order-prices` (`[ORDER-PRICE-TICK-GRID]`: the price of a managed order goes on
the tick grid when it is submitted; measured on a replay of the platform, SetStopLoss and SetProfitTarget in price
mode, EnterLongLimit, EnterShortStopMarket and ExitShortStopMarket 0.52 ticks off the grid were submitted at the nearest
tick in 20 of 20 cases and a limit filled at that tick; stops and targets in ticks mode go on the grid too. A second
replay measured the same for stops and targets in percent and currency mode, a percent trail stop, `ChangeOrder` of a
managed order and the prices of `SubmitOrderUnmanaged`; these go on the grid as well, `ChangeOrder` of an unmanaged
order (not measured) does not. Before, the shim kept the strategy's price, so an off-grid limit filled between two
ticks. The price is the double a price of the data has, by the rule of `RoundToTickSize` (`[ROUND-TO-TICK]` below):
`round(price / tick) * tick` in double put 696.68 at 696.6800000000001 (1800 of the 15000 SPY prices 600.00-749.99 one
unit off), and a target there did not fill on a trade at 696.68) and `duplicate-series`
(`[DUPLICATE-SERIES]`: `AddDataSeries` with the primary's period, or a period added before, is a series of its own;
measured on a replay of the platform with a 1-minute chart and `AddDataSeries(Minute, 1)`,
`AddDataSeries(Instrument.FullName, Minute, 1)` and `AddDataSeries(Minute, 5)`, `BarsArray.Length` was 4 and every
minute `OnBarUpdate` came for `BarsInProgress` 0, 1, 2 in this order. Before, the shim dropped such a call, so a
strategy that reads `BarsArray[1]` failed; not built: on the platform `CurrentBars` of all three 1-minute series had
advanced already at the call for `BarsInProgress` 0, the shim advances a secondary series at its own call; an
indicator that adds in its `State.Configure` a period the run already has uses that series, and a new series it
adds reaches its own `BarsArray` and `CurrentBars` (`[HOSTED-INDICATOR-SERIES]`; before, with the switch, such an
indicator kept its old arrays and ran on its first bar only; the platform's behaviour for it is not measured yet)).
Check: a strategy that prints
`SystemPerformance.AllTrades.TradesPerformance.Currency.CumProfit` shows each closed trade's profit from the exit's
execution event on (0 without the switch). It also sets `mirror-strategy-fills` (`[MIRROR-FILLS]`: Lean books every
order the shim routes at the price of the strategy's fill - a limit at its limit, a stop at its stop, a market order
at the side of the book - through the router's `MirrorFills()` fill model; the fee stays Lean's; backtest only, and only with
`fill-at-next-tick` false, as a market entry is routed when it is submitted. Before, Lean filled the routed market
order at the tick after the shim's fill, beyond a limit's or stop's level: on 1-minute SPY bars a strategy with limit
entries and stop / target exits had 938 of 962 trades at other prices in Lean's account, +9073.00 USD before fees where
its own trades made -5188.00 USD; over the corpus run 349 of 388 results with trades differed, 61 of them positive in
Lean's account and negative in the strategy's trades. With the switch, 12 of 12 checked results agree to the cent,
apart from a position open at the end (the strategy books it as `EndOfData`, Lean keeps it) and runs Lean stops when
the portfolio value reaches 0). Each strategy class
then runs as a backtest of `NinjaScriptAlgorithm` with its default parameters on 1-minute bars of SPY (QQQ when the
file speaks of the Nasdaq).

A strategy's own `Series<T>` (`new Series<double>(this)`) grows with the strategy's primary bars, one slot per bar,
invalid until written [STRATEGY-SERIES-SYNC]; a series of bars (`new Series<double>(BarsArray[1])`, the platform's
`Series(Bars, MaximumBarsLookBack = Infinite)`) grows with those bars [SERIES-OF-BARS]; `AddPlot` on a strategy adds a `Values` series of the same kind
[STRATEGY-PLOTS]. `Series<T>` lies in `NinjaTrader.NinjaScript` as in NinjaTrader 8. `Bars.IsLastBarOfSession` flags a
bar whose close stamp reaches its session end (a shortened trading day has none); `Bars.BarsSinceNewTradingDay` and
`Bars.IsFirstBarOfSessionByIndex` follow the same session of a bar. `Account.CreateOrder` builds an order object;
`Account.Submit`, `Change`, `Cancel` and `CancelAllOrders` (a script's own orders on an account, outside the strategy's
order methods, e.g. a trade copier's) throw a `[NO-ACCOUNT-ORDERS]` exception - the backtest routes only the strategy's
own orders; the run records it under `strategy_exceptions`. Check with a strategy that creates an order on its account
and trades with its own order methods (runs, trades) and one that submits the order (`strategy_exceptions` 1 with that
message, no trade). The account's connection carries its options (`Account.Connection.Options`: name, provider, mode;
`[CONNECT-OPTIONS]`): every run is no live connection (`Mode.Simulation`), a market replay's provider is `Playback`;
what the platform reports there for a replay or backtest account is not measured yet. `Code.Output.Process` writes
where `Print` writes; `Bars.BarsSeries` gives the series' bars type, period, trading hours and dates of its `Bars`;
`DrawObjects` is empty (`[NO-DRAW-OBJECTS]`: no chart, Draw keeps nothing - a tag gives null). A drawing a Draw method
returns carries its points (`StartAnchor`, `EndAnchor`, `Anchor`; `[DRAW-ANCHORS]`): price, bars ago and time as the
call gave them (a time missing beside its bars ago is read from the bars) and the bar it was drawn on; nothing moves
them, there is no chart. Check with a strategy that prints `Account.Connection.Options` (`'' Unknown Simulation` in a
backtest) and one that draws a horizontal line at a price and reads `StartAnchor.Price` back (the same price).
`CountIf(condition, period)` evaluates the condition once for each of the last `period` bars, this one included, with
every series read shifted back to that bar (`[COUNT-IF]`, `SeriesReadShift`: `Close[0]` and an indicator's `[0]` in the
condition are that bar's values; an indicator catching up meanwhile computes unshifted); before the data holds `period`
bars only the bars it holds count (what the platform counts there is being measured). Check with a strategy that
compares `CountIf` over prices and over two moving averages with a count by hand on every bar (0 differences).
An indicator a script creates itself (`new MAX { Period = 5 }`) gets its lifecycle when it joins its parent's
`NinjaScripts` (`[CHILD-INDICATORS]`; `Parent` and `SetInput(series)` are kept): the runtime hosts it like a cached
indicator, drives it to the parent's state and catches it up to the current bar at once, as the platform's
`Swing.SwingLowBar` checks `barsAgo` against `Count` before its own `Update()`. `SetState` on an indicator before that,
or to a state it has already reached, does nothing. The platform's `Log.Process` writes to the run log
(`[LOG] level name: arguments`). An exit without a matching position (`ExitLong()` while flat) closes nothing and sends
no engine order (`[NO-EXIT-WITHOUT-POSITION]`; measured on a replay of the platform: it ignores the call with "This
was an exit order but no position exists to exit."); before, the engine sold and held a short the strategy did not
have. An exit of one entry with a quantity below its open quantity closes that much and leaves the rest open
(`[PARTIAL-EXIT]`, one trade per exit); an exit asking for more closes what is open (measured: an exit of 5 with 2 open
sent an order of 2). The engine always gets the
quantity the ledger closed. Every script has `Lines` (strategies too, as on the platform);
`AddLine` appends a line with its value and name (`[SCRIPT-LINES]`), and `ChartIndicators` of a strategy lists the
indicators `AddChartIndicator` was given (`[CHART-INDICATORS]`). Check with a strategy that creates `MAX` of the highs
this way in the middle of the run and compares it with the cached `MAX(High, 5)` on every bar (0 differences in 97414
bars); with a corpus strategy that calls `ExitLong()` on every falling bar while flat (it stopped at its first trade
with a position mismatch, now runs: 1177 trades) and one that trims its position with `ExitLong(quantity, name,
entry)` (stopped after 2 trades, now trades until the engine refuses an entry for lack of money); and with a strategy
that adds two lines and two chart indicators (prints `Floor:25 Ceiling:75`, the stock RSI's `Lower:30 Upper:70` and
`RSI SMA`). `Entry` and `Exit` of a trade in `SystemPerformance` are executions, as on the platform
(`[TRADE-EXECUTIONS]`): time, price, quantity, name, direction of the entry, the instrument and the index of the data
series the order was submitted to (an exit other than `ExitLong`/`ExitShort` - stop, target, session end - carries the
entry's series). Check with a strategy that enters on a 5-minute series added with `AddDataSeries` and on the primary
series and prints both trades (series 1 and 0 for entry and exit). What `Convert.ToString` of an instrument returns on
the platform is not measured yet (its method body cannot be read from the assembly). A trade's MAE and MFE
(`MaePoints`, `MaeTicks`, `MaeCurrency`, `MfePoints`, `MfeTicks`, `MfeCurrency`) are the distance from the entry price
to the worst and the best trade price while the trade was open (`[TRADE-MAE-MFE]`). Measured on a replay of the
platform (7 trades of one contract, entries and exits at a bar's open): its values equal the distance from the entry
price to the high and low of the bars the position was open, currency = points x point value, ticks = points / tick
size; the quantity factor of the currency value is not measured beyond one contract. The shim counts the exit price
as well (whether the platform does is not measured: in the 7 trades the exit price lay inside the bars' range). Check
with a strategy that holds a position over 20 one-minute bars and prints the trade's MAE/MFE next to the high and low
of those bars: 240 of 251 trades equal, the other 11 exit at a price beyond that range, and their MAE or MFE is the
distance to the exit price. A market-if-touched entry (`EnterLongMIT`, `EnterShortMIT`, an unmanaged
`OrderType.MIT` entry; `[MIT-ORDERS]`) waits until a trade reaches its trigger - a buy's at or below it, a sell's at or
above it, the trade it is submitted on included - and then becomes a market order that fills like `EnterLong` /
`EnterShort`. Measured on a replay of the platform against the recorded trades and quotes (8 orders): each filled at
the ask (buy) or bid (sell) of the event after the touching trade, from 5 ticks worse to 11 ticks better than the
trigger. Check
with a strategy that places a long one 4 ticks below the close, a short one 4 ticks above and a long one above the
market: on four-tick minute bars 497 of 500 fill at the bar's open, at its low or high, or are cancelled with the
bar as the rule says; the other 3 fill on the next bar's opening trade, which the runtime checks before it cancels an
order that was not submitted again (limit orders too). Times handed to the script - of an order (`OnOrderUpdate`,
`Order.Time`), an execution and a trade in `SystemPerformance` - are in the zone of its bar times
(`[SCRIPT-TIME-ZONE]`), as on the platform (measured: a bar closing at 08:30:00, the order submitted on that close
and its execution at 08:30:03); before, they were UTC beside local bar times. The time of a market data event
(`OnMarketData`) stays UTC: what the platform reports there is not measured yet. A script's `Dispatcher` is the
dispatcher of a user-interface thread (`[SCRIPT-DISPATCHER]`, one per process): as measured on a replay of the
platform, `CheckAccess()` is false on the script's thread, `Invoke` runs its action before it returns, and the actions
of `InvokeAsync` / `BeginInvoke` run on that thread after the bar update that posted them - the ones posted on bar 10
had run when bar 11 began, all 101 of the run ran. The runtime waits after every call into the script until the
actions posted meanwhile have run, so that a run gives the same result every time; an exception in such an action is
logged for the script. `ChartControl` stays null, as on the platform. Check with the same strategy in the shim (bar
10's actions run before bar 11, `Invoke` inline, 101 of 101 run, `CheckAccess` false). `Account.Get` gives the
account's values (`[ACCOUNT-VALUES]`, before always 0), as measured on the platform's replay account (39 readings over
four days, seven trades of one contract, no commission): `CashValue` is the starting cash plus the realized profit, and a closed
trade shows there only from the bar update after its exit execution (inside the exit's `OnExecutionUpdate` the old
value stands); `RealizedProfitLoss` and `GrossRealizedProfitLoss` follow the same way. `UnrealizedProfitLoss` is 0 at
every bar update while a position is open; at the exit execution it holds the closing position marked at the last
trade price before the fill (7 of 7 exits against the tick tape of those days; 0 to 30 currency units from the
trade's profit, which uses the fill) and keeps that value until the next entry execution sets it to 0.
`NetLiquidation` is the cash plus that unrealized value as of the last of those events. `BuyingPower` and `Commission`
are 0, `ExcessInitialMargin` the starting cash; any other item is not measured and throws. The account's `Orders` and
`Executions` gain an order and its execution at the execution event (inside the first `OnExecutionUpdate` both count
1); its `Positions` change only after the execution event (still flat inside the entry's, still open inside the
exit's, as of the next bar update). Check with the same strategy in the shim (the values at each bar and execution
as listed, the counts and the position the same). `Account.ConnectionStatus` is the status of the account's
connection, and `ConnectionStatus` with `ConnectionStatusEventArgs` sit in the platform's namespace with its enum
values (`[CONNECTION-STATUS]`, by reflection: `Connected` is 3). Two entries without a signal name before a trade
closes (`EntriesPerDirection` 2) are two positions (`[UNNAMED-ENTRY-LABELS]`): the second got the first one's internal
label, replaced it, and the run stopped at the next exit with the broker holding one more than the strategy (a corpus
strategy with 7780 trades runs now).
`Bars.GetAsk` / `GetBid` give the ask / bid of the bar's opening tick (`[BAR-OPEN-QUOTE]`; measured on a replay of
the platform: in 644 of 644 one-minute bars one of the two equals the bar's open; which quote the platform takes
exactly is not identified - the tape's quote at the bar's first trade matched both in 19 of 643); a bar built from
other bars has no quote and gives its open. The platform's helpers for render code compile and keep their values
(`[PLATFORM-HELPERS]`, signatures by reflection on its metadata): the library's named colours with the values of its
own assembly, `ToDxBrush` (the colour of a solid brush; nothing renders), `SimpleFont` with a `FontFamily` and a
`double` size and `ToDirectWriteTextFormat` (measured on the platform's type: Arial 12 bold gives family Arial, size
12, weight Bold, style Normal, wrapping Wrap, alignment Leading / Near; italic gives weight 400 and style Italic),
`Extensions.IsNullOrEmpty` (measured: null and an empty list true, one element false), the text tool's `Font` and
`OutlineStroke` with `TextFixed : TextFixedBase : Text`, `Order.Id` / `Execution.Id` unique in a run,
`Execution.OrderId` and `Fee` (0, the backtest charges none). `DefaultQuantity` is an `int`, as on the platform;
`ISeries<T>.IsValidDataPointAt` (absolute bar index) is a member of every series, as on the platform.
Types sit in the platform's namespaces (`[PLATFORM-NAMESPACES]`, by reflection on its metadata): `EntryHandling` in
`NinjaTrader.NinjaScript`, `SystemPerformance`, `TradeCollection`, `Trade`, `TradesPerformance` and
`TradesPerformanceValues` in `NinjaTrader.Cbi` (before in `NinjaTrader.NinjaScript`, the last two named
`TradePerformance(Values)`); corpus files name `Cbi.Trade` and `Cbi.SystemPerformance`, and a file without the
platform's using lines sets `EntryHandling = EntryHandling.UniqueEntries`. The namespace of one of the platform's feed
adapters, `NinjaTrader.CQG.ProtoBuf`, exists with its `Trade`, so that its using line (left by the editor) compiles and
an unqualified `Trade` is ambiguous there as on the platform, and with empty `MarketDataSubscription.Types` and
`Quote.Types` for the editor's `using static` lines (their nested enums are not modelled). `StrategyBase.Category` is
the platform's enum (`Atm` 0 ... `MultiObjective` 6, values by reflection) and reads `Backtest`, the kind of a corpus
run (the value on a market replay is not measured). Further members with the platform's signatures
(`[PLATFORM-MEMBERS]`): `SessionIterator.GetNextSession` returns `bool` (true when a session was set; when the
platform answers false is not measured); `MasterInstrument.Currency` is the `Currency` enum, `Description` an empty
string (the corpus data has none), `RolloverCollection` empty (no futures); `Account.GetAccountItem` gives the value
of `Get` in an `AccountItemEventArgs`, `Account.FlattenEverything` is an account order and throws
`[NO-ACCOUNT-ORDERS]`; `SendMail` sends nothing; `BarsPeriod` can be set (read back while the script has no bars;
whether the platform then runs the strategy on that period is not measured, the run keeps the host's series);
`Connection.PlaybackConnection.Now` is the replay's time of the event being processed (not measured); `Panel`;
`Order.IsLiveUntilCancelled` (from the order method's argument; an unmanaged order carries true, the platform's value
is not measured); the overridable `OnAccountItemUpdate(Account, AccountItem, double)`, which the shim never raises
(when the platform raises it in a backtest or a replay is not measured); `VendorLicense` by vendor and product name
(no license check, as the vendor id form); `Stroke.Width` is a `float` and `Stroke.Opacity` an `int`, with the
platform's constructors (width `float`, opacity `int`, a copy constructor) - render code passes `Width` as the stroke
width of `DrawLine`, which takes a float; `ChartTrader.AtmStrategy`, `Account`, `Quantity` and `Instrument` (no chart
in a backtest, nothing sets them) and the type `AtmStrategy : StrategyBase` with `StrategyBase.Template` (no ATM
strategy runs, `[NO-ATM]`); `Closes`, `Opens`, ... have `Length` (the platform's are arrays, `PriceSeries[]`);
`AddDataSeries(string, BarsPeriod)` (the overloads with a trading hours template are not built: a series on another
template has other session bounds); `SubmitOrderUnmanaged` with 5, 6 and 7 parameters; `Share` (posts nothing); `FindFirst` of the platform's
`NinjaTrader.NinjaScript.Extensions`, an extension of a window (finds nothing: a backtest has no window; the
platform's `Chart` has no `FindFirst` of its own, and the shim's went); `ChartTrader` as a `UserControl`;
`BackBrushes`, `BackBrushesAll`, `BackBrushAll` (nothing is drawn); `Instruments` (one per entry of `BarsArray`);
the `MarketDataType` names `LastClose`, `Opening`, `OpenInterest`, `Settlement` (added after the shim's own names,
so their numbers differ from the platform's 0..10; `Last` stays the first and default);
`IsInHitTest` (false: no chart asks) and `ChartControl.CanvasLeft` / `CanvasRight` as `int`;
`AreaBrush`, `AreaOpacity` and `OutlineStroke` of a rectangle (the platform's `ShapeBase`); the edges of SharpDX's
`RectangleF`. Each of these was checked against the platform assemblies' metadata. A `BarsPeriod` a strategy sets
itself is kept, but the run's primary series is the one the host gives - as measured on a market replay, where a period
set in `State.SetDefaults` only went into the strategy's template and the run kept the period it was given. A Bid or Ask
series (`MarketDataType` other than Last) stops the run with a named error (`[SERIES-MARKET-DATA-TYPE]`): every series
is built from the trade data, and before, such a series got that data without a word.
An indicator follows the state of the strategy hosting it (`[INDICATOR-STATES]`): one created in `State.Configure`
(154 corpus files do) reached only Configure, never ran its `DataLoaded` branch where the stock indicators create
their working series, and RSI and ADX threw a null reference on every bar and stayed at 0; one created before an
`AddDataSeries` call kept the strategy's old bar count array and never computed past its first bar
(`[INDICATOR-HOST-ARRAYS]`; a corpus strategy read 97461 times out of range). Check with a strategy that creates EMA,
RSI and ADX in Configure before and after an `AddDataSeries` and the same ones in DataLoaded, and prints `Count` and
`[0]` of each every 60 bars (Configure and DataLoaded equal, no exception). An indicator runs on the bar series of its
input (`[INPUT-HOST-SERIES]`): `BarsArray[k]` itself, its price series, another indicator, one of its plots or one of
its own series. Before, `ATR(BarsArray[1], 14)` ran on the primary bars (the bars object was not matched, only its
closes), and so did `SMA(atr, 5)` on it, which read `Input[5]` while the ATR held fewer values; 204 corpus files pass
a secondary bars object or its price series to an indicator. Check with a strategy that adds a 5-minute series and
compares `SMA(ATR(BarsArray[1], 14), 5)` with the mean of the last five ATR values on every primary bar: before 0 of
97439 equal (the SMA on the primary bars), now 97439/97439 with the SMA's CurrentBar on the secondary series. The
platform's own answer to this probe was requested on a market replay and is not in yet. The loops over the working orders that fill
or cancel one of them run over a snapshot (`[ORDER-SCAN-SNAPSHOT]`): a strategy that cancels the other stop of its pair
in `OnExecutionUpdate` stopped the run with an index out of range. `Bars.TradingHours.Name` is the template the
platform's instrument database assigns (`[TRADING-HOURS-NAME]`: US stocks "US Equities RTH", the CME index futures "CME
US Index Futures ETH"; a strategy that trades only on an RTH template refused the shim's former name), and
`Globals.GeneralOptions.TimeZoneInfo` is the zone of the bar times (`[GENERAL-OPTIONS-ZONE]`: the PC's zone, or the one
the parameter `platform-time-zone` sets, `[PLATFORM-TIME-ZONE]`; it stayed UTC while `Time[0]` is in the PC's zone, so a script converting a bar time to the exchange zone was an hour off). `run_nt8.py
--param NAME=VALUE` sets a strategy property before the run (a strategy whose automatic mode is a property that
defaults to off). `--market-replay` runs a file as the platform's market replay: the strategy reaches
`State.Realtime`, so one that trades only in real time trades (62 corpus files with such a check ran with 0 trades
without it), and a market entry in real time fills inside its `EnterLong` / `EnterShort` call (`fill-entries-in-call`,
`[FILL-IN-CALL]`: measured on a market replay, 44 of 44 market and marketable calls returned their order filled with
`Position` already updated and all its events inside the call; without it an `EnterLong` followed by an `ExitLong` in
one `OnBarUpdate` left the shim long, as the exit found no position yet); the first `--replay-history-days` (7) of the period run as `State.Historical` before it
(`market-replay-start`, `[REPLAY-HISTORY]`: the history the platform processes before it plays back; without it the
strategy reached Realtime without a bar, and one reading `Time[0]` in its Realtime branch threw). In that run a
`Calculate.OnPriceChange` strategy sees the forming bar as an `OnEachTick` one does and runs at every trade at another
price than the trade before it and at the first trade of a bar (`[ON-PRICE-CHANGE]`; it ran on bar closes before), and
`Bars.IsFirstBarOfSession` at the first tick of a bar is the flag of that bar (`[FIRST-BAR-FLAG]`; it was the flag of the
bar the tick closed, so a strategy that starts its day at `IsFirstTickOfBar && Bars.IsFirstBarOfSession` started it one
bar late). Check of both: `tests/BarStreamFormingTest`. The stock
indicators Pivots, CamarillaPivots and FibonacciPivots compile (`[PERIOD-END-TIMES]`: `GetEndOfWeekTime` and
`GetEndOfMonthTime` as measured on the platform, the Friday of the week and the last day of the month at 00:00;
`[PROPERTY-DESCRIPTOR-EXTENDED]`; `Point.ToVector2`; the chart panel bounds are `int` as on the platform), and so do
ZigZag and IchimokuCloud (their OnRender parts: path geometries, `BarSpacingType`, `ChartBars.GetTimeByBarIdx(chartControl,
index)`, and `IsValidDataPointAt` on the script as on the platform's NinjaScriptBase), so the corpus files that build
on them are no longer left without them. A script's own `SessionIterator` takes and gives times as
the script reads its bar times (`[SESSION-SCRIPT-TIMES]`: PC wall time, Kind Unspecified, when the series has local
bar times; it took them as UTC and gave the session end in UTC, so Pivots, which converts the session end from the
general options' zone to the exchange zone, threw on every new session); the shadow series of a hosted bars type is
fed in UTC and stays in UTC. A new `SessionIterator(Bars)` holds 1800-01-01 00:00:00 (Kind Unspecified) as begin and
end until its first `GetNextSession` (`[SESSION-ITERATOR-FRESH]`, measured on a market replay in DataLoaded and on bar
0; `end.AddSeconds(-30)` gives 1799-12-31 23:59:30); before, it held `DateTime.MinValue`, and two corpus files that
subtract their exit seconds from the session end threw on every bar until they had a session (389 exceptions;
without them 49988 instead of 49994 trades), a third logged that exception 97459 times. `Instrument.ToString()` is
the full name and the exchange (`[INSTRUMENT-TOSTRING]`, measured for NQ: 'NQ ##-## Globex'; the corpus SPY gives
'SPY Default'); before, it gave the type name, and a strategy that cuts it at its first space threw on each
entry fill (190). `Bars.GetTime(index)` gives the bar time as `Time` does (`[BARS-GETTIME-SCRIPT-TIME]`, measured on
a market replay: equal to `Time[0]`, `Time[1]` and `Time[CurrentBar]` for the same bar, Kind Unspecified, and
`GetBar(Time[0])` is `CurrentBar`); before, it gave the stored UTC time with Kind Utc, and a strategy that converts it
from the general options' zone threw on 97460 bars (now none).
`ActualSessionBegin` is the previous session end: the shim has no session begin. Check
with a strategy that prints, at the first bar of each session, the bar time, `ActualSessionBegin`/`End` with their
Kind, `GetTradingDay` and the session end converted to the exchange zone the way Pivots does (SPY on a PC in Central European Time:
bar 15:31, end 22:00, 15:59:59 exchange time on the bar's day). Scripts that test the time left in the session
change with it: one that compares the bar time with the session end minus some seconds stopped trading, and stopped
setting its targets, one hour before the close in winter and two in summer; one that allows a trade only when its
holding time fits before the close let a trade 13 minutes before the close run overnight, because the bar time read
as UTC lay after the session end and the iterator gave the next session's end. The stock TrendLines compiles too
(the platform's chain HorizontalLine, VerticalLine and Ray : Line with its `Stroke`, `Stroke.DashStyleHelper`,
`ChartControl.GetXByTime` as `int` and `GetSlotIndexByTime`, `ChartBars.GetBarIdxByTime(chartControl, time)`,
`PropertyEditorAttribute.Filter`), and it ran into the stock Swing's range test: Swing checks `barsAgo >= Count`
before it updates itself, and an indicator's `Count` was the length of its value series, empty before the first
read. `[INDICATOR-COUNT]`: outside its own computation an indicator's `Count` is the bar count of its host series,
as on the platform; check with the stock TrendLines on its first bars (no exception from `SwingHighBar`). While an
indicator catches up over past bars, that count is the one at the bar being computed: before, the `Count` of an
indicator it reads was already that of the last bar, so `CrossBelow(ROC(7), x, 1)` on the first bar of a catch-up
read a bar before the first one and stopped the script. The same
`Count` limited how far an indicator catches up when its input is another indicator that had not computed the
current bar yet: an indicator that creates EMA(Close), EMA(E1) ... EMA(E5) in its OnBarUpdate and reads E6 first
(the corpus TillsonT3) gave the value of the bar before on every bar, and so did the stock ChoppinessIndex, which
reads `SUM(ATR(1), Period)[0]`. `[CATCHUP-ANCHOR-INDICATOR]`: an indicator that is the input of one catching up is
read at the bar being computed, as price series are; before, a child created during the run read its input's
current value for every past bar. Check with a strategy that compares TillsonT3(Close, 8, 0.7) with the same six
EMAs computed by the stock formula from bar 0: before 0 of 97463 bars equal (97367 one bar late, the rest in the
first 95 bars), now 97463 of 97463; and EMA(EMA(Close, 5), 5) created in DataLoaded stays equal on 97464 of 97464.
Check with a strategy that writes a series every second bar and prints
`Count`, `[2]` and `IsValidDataPoint(1)` against `High[2] - Low[2]`, and counts the bars where
`BarsSinceNewTradingDay == 0`, `Bars.IsFirstBarOfSession` and `IsFirstBarOfSessionByIndex(CurrentBar)` disagree (0).
A managed strategy gets the order life cycle of the platform (`[MANAGED-ORDER-EVENTS]`, `ShimManagedOrders.cs`): the
strategy's `Orders` collection holds every order it submitted, and `OnOrderUpdate` / `OnPositionUpdate` fire for its
managed entries, exits and their "Stop loss", "Profit target", "Trail stop" and "Parabolic stop" orders (one Oco id per
pair, `FromEntrySignal` the signal name the `Set...` call named, empty for the form without one: measured both ways,
`[BRACKET-FROM-ENTRY]`). Before, they fired only for unmanaged orders, so 39 corpus files that read `Orders`
did not compile and the managed files that keep their order objects from `OnOrderUpdate` never saw them. Check with a
strategy that enters long at the market with a stop loss and a profit target, exits at the market ten bars later,
then places and cancels a limit entry, and prints every order event with name, type, state and `Orders.Count`: on a
market replay of the platform (NQ, 4 sessions) and in the shim the 25 events of each session are the same (247 of the
shim's 251 sessions have this shape; the other 4 end at the stop or the target, a path the 4 replay sessions do not
contain). The events of one fill come in the platform's order (`[MANAGED-EXIT-ORDER]`, measured on a market replay
with two entries whose stops fill on one tick, a profit target that fills and market exits): the order's `Filled` and
the cancelled stop or target while `Position` still shows the position before the fill, then for an entry its stop
loss and profit target orders, then `OnExecutionUpdate` (the exit's trade is in `SystemPerformance.AllTrades` from
there), then `OnPositionUpdate` - also when only the quantity changed (Long 1 to Long 2 and back); each fill runs
through before the next one. Before, `Position` and `AllTrades` already showed the state after the fill in its
`OnOrderUpdate`, and two fills of one tick showed the final position in both. Market orders without a signal name
carry the platform's names (`[DEFAULT-ORDER-NAMES]`, measured on the same replay): `EnterLong` 'Buy', `EnterShort`
'Sell short', `ExitLong` 'Sell', `ExitShort` 'Buy to cover', for the order and its execution (before: the shim's
internal labels such as 'long_3', and 'Exit' or an empty name for exits). The quantity of a managed entry follows
`SetOrderQuantity` (`[ORDER-QUANTITY-MODE]`, measured on market replays): with `Strategy` (the shim's default, and the
value in the template of a probe that does not set it) the quantity passed, and 1 for none, 0 or a negative one in the
call's own direction (`EnterLong("D0")`, `EnterLong(0)`, `EnterShort(0)` and `EnterLongLimit(0, ...)` filled 1 with
`DefaultQuantity` 3, `EnterLong(-1)` and `EnterShort(-2)` filled 1, `EnterLong(2, ...)` 2); with `DefaultQuantity` the
strategy's `DefaultQuantity` for every entry, whatever is passed (`EnterLong("A")`, `EnterLong(2, "B")`,
`EnterLong(0, "C")` and `EnterShort()` each filled 3 with `DefaultQuantity` 3; a negative quantity is not measured in
this mode and throws). Before, the host stopped the run at an order of quantity 0, a negative one reached the engine as
the opposite order, and an entry without a quantity took `DefaultQuantity` in either mode. An unmanaged entry of
quantity 0 or below is not measured and throws (no order). An exit of quantity 0 closes the whole entry, and a managed
market exit of negative quantity submits nothing and returns null (`ExitLong(-1, "XN", "P1")` while long 2: no order,
no message, the entry stayed open; `ExitShort` is built the same way, not measured), as measured. An indicator's
`BarsRequiredToPlot` is 20 unless the script assigns it (`[BARS-REQUIRED-TO-PLOT]`, measured on a market replay: the
stock SMA and EMA, which do not assign it, read 20 in every state, made by a strategy or added with
`AddChartIndicator`); before it was 0, and an indicator guarded with `CurrentBar < BarsRequiredToPlot` read two bars
back on its second bar and threw. `BarsRequiredToTrade` keeps the value the strategy sets, and every order the
strategy places while its primary series has fewer bars is ignored (`[BARS-REQUIRED-TO-TRADE]`, measured on a market
replay: with 20, OnBarUpdate ran from bar 0, market entries and exits of bars 5 and 10 and a limit entry of bar 12 made
no order and no order event, the platform logged one line at the first of them, the entry of bar 22 filled); before,
the shim set it to 1 after the first 20 trade ticks. Check with 30 corpus files that read it: 23 unchanged; 5 lose
exactly the trades entered before it (11, 5, 3, 2 and 1; MomentumScalper sets 50), one of them also has a profit
target on a half tick one tick further (the order price rule above); in one the first entry, a limit of bar 9, is gone
and a later limit fills instead; one changes by `[CATCHUP-HOST-ANCHOR]`.
`CloseStrategy(signalName)` (`[CLOSE-STRATEGY]`) ends the strategy as measured on
market replays: inside the call its working orders are cancelled (it sees each cancellation; per position stop
CancelPending, target CancelPending, CancelSubmitted, Cancelled, then stop CancelSubmitted, Cancelled), State becomes Terminated
and the call returns with the position unchanged; no bar or other event reaches it again. Flat, nothing more happens;
with a position the platform then submits ONE market order named after the signal name for the whole position (long 3,
two entries with their stop and target: one `CS` Sell 3), which the strategy does not hear of; here it fills at the next
tick. The platform called `OnStateChange` with Terminated once more (CurrentBar -1) when the host application exited after
the replay; the shim does not. `IsEnabled` read False in every state on the market replays and changes nothing here.
An unhandled exception in one of the strategy's own handlers disables it (`[ERROR-TERMINATES]`, measured on market
replays: an exception in OnBarUpdate - also an uncaught `Close[1]` on bar 0 - moved it to Terminated in historical and
real-time runs; on the real-time route no bar and no order, execution or position event reached it again, no order was
cancelled and none closed the position (its stop loss and profit target kept working and filled, a working entry limit
filled afterwards and left a position), and an exception in OnStateChange in DataLoaded disabled it before its first
bar; in a historical run the platform ended the whole run there, so what its orders do afterwards is not observable).
Here the strategy is ended as on the real-time route; its working orders stay and fill. An indicator whose OnBarUpdate throws stops alone
(`[INDICATOR-ERROR-TERMINATES]`, measured: it computes no more, the strategy goes on, and reading the indicator throws
from the next bar). One case is left out (`[READ-BEFORE-FIRST-BAR]`): in a historical run the platform has loaded the
bars before DataLoaded, and there `Time[0]` and `Close[0]` read bar 0 (measured: CurrentBar -1, the time and close of
bar 0); the shim streams its data and has no bar yet, so a `[0]` read of a bar series in DataLoaded throws only here and
does not disable the strategy. An indicator read there (`SMA(14)[0]`, `ParabolicSAR(...)[0]`), any read in the Historical
OnStateChange and every such read on the real-time route threw on the platform too, and disable it. Check with the 46
corpus files that throw in a handler, ExceptionOrdersProbe and LookbackProbe, against the same files without the switch:
38 unchanged (4 of them read `Time[0]` in DataLoaded and stay enabled); 5 read one or two bars back on their first bars
without a guard and now stop there as on the platform (224, 3768, 776, 161 and 2 trades before, none now); one reads
ParabolicSAR in DataLoaded and ends before its first bar (no trades; its one entry, a position open at the end with 16.44, is
gone); 2 throw in OnStateChange (MNQ only; a Bid series, which is not served) and stop there instead of throwing on
every bar (no trades either way). The probes do what the platform did (the profit target and the entry limit filled
after the exception). The runtime's `TerminateOnError = false` keeps the old behaviour: log the exception and go on.
`CurrentBar` and `CurrentBars[0]` are -1 until the first bar (`[CURRENT-BAR-BEFORE-FIRST]`, measured on market
replays, historical and real-time: -1 in DataLoaded and in OnStateChange with Historical); before they were 0. Check with
the 13 corpus files that read them in OnStateChange, 120 other files that trade and the two probes: all 133 files
unchanged, the probes read -1 where the platform did.
`MasterInstrument.RoundToTickSize` (`[ROUND-TO-TICK]`) follows the platform's rule, measured on a market replay for
6 instruments with tick sizes 0.25, 0.01, 0.00005 and 0.1 (110 prices: on the grid, 0.3 and 0.5 tick either side):
the quotient price / tick in double is rounded half away from zero, and the result is exactly the double of that grid
price (696.68 for 696.68 and 696.683). A midpoint goes by that double quotient: 696.685 goes up to 696.69,
690.56499999999994 (the double of 690.565) down to 690.56. The shim gives the platform's double in 110 of 110 cases; its
old rule (`round(price / tick) * tick` in double) differed in 85, the order price rule (in decimal of the price's
15 digits) in 14, all of them prices just below a midpoint. Order prices go by the same rule: on a replay six buy
limits at a half tick plus -3e-11 .. +1e-9 (NQ) were submitted at the price `RoundToTickSize` gave in 6 of 6 cases,
two of them down although their 15 digits read as the midpoint (26674.124999999989 to 26674); all six filled at those
limits. Before, the order rule (decimal of the 15 digits) put those two one tick up.
The platform's `RoundDownToTickSize` drops a price on the
grid one tick for tick sizes 0.01, 0.1 and 0.00005 (696.68 to 696.67); no corpus file calls it, the shim does not have
it. A strategy that hosts an indicator which adds a series the strategy already has gets no third series: both see 2
in every state, as measured. The platform runs such an indicator only when the strategy reads it, then catches up its
calls on every series in time order; the shim drives it every bar on its first series only. Values agree; 2 corpus
files have such an indicator that branches on `BarsInProgress`, both need another instrument and are refused.
`[PLOT-READ-UPDATES]`: reading a plot series of an indicator brings the indicator up to date, as on the platform. A
market replay measured DM, Bollinger, MACD and WMA created first on bar 30: on that bar their plots held 32 values and
`[0]`, `[1]` and `[29]` were valid at once; indicators created in DataLoaded and read only through a plot
(`dm.DiPlus[0]`, `bb.Upper[0]`) were current on every bar. Before, the shim brought an indicator up to date only when
its own indexer was read; a plot read right after the indicator was created threw "Lookback outside the series"
(12 corpus files), and an indicator that reads another one's plot as its input saw it one bar late.
`[NESTED-CATCHUP]`: an indicator that catches up past bars and creates or reads another indicator on its own input
brings that one only up to the bar it is computing, then returns its input to that bar. Check with a strategy that
creates an indicator reading SMA, EMA and its own input in DataLoaded and the same indicator first on bar 300 through
its plot only: 301 of 301 values of bars 0-300 and then 97163 of 97163 bars equal. Check with the corpus pattern
amaDHMA (an indicator that creates `HMA(HMA(Input, 9).Value, 4)` in its OnBarUpdate) against the same chain computed
from the closes by the stock formulas: before 0 of 97443 bars equal (97437 one bar late, a lookback exception on its
first bar), now 97443 of 97443. Check with the corpus, 107 files that read plots: 12 lose their lookback exception,
10 of them keep their trades, the 2 using amaDHMA trade more (23237 to 25508, 25798 to 28855); 95 are unchanged; one
still throws later in its bar (it reads `EMA(Close, 20)[5]` on bar 4). Non-plot series of an indicator are not hooked
(not measured).
`[CATCHUP-HOST-ANCHOR]`: while an indicator computes a bar, the Open, High, Low, Close, Volume and Time series of its
bars are held at that bar, not only its input; an outer catch-up that holds them at a past bar limits an inner
indicator to that bar. Check with a strategy that makes the same indicator in DataLoaded and first on bar 300, with
the plots High - Low, CCI(14), SMA(Typical, 14) and ATR(5): before, 15, 1, 0 and 0 of the 301 values of bars 0-300
were equal, and CCI and SMA(Typical) stayed off on all 97163 later bars (the SMA's running sum kept the wrong values,
an SMA over Typical inside a CCI threw "Lookback outside the series" in 2 corpus files); now 301 of 301 and 97163 of
97163 in every plot. An indicator on another bar series (`SMA(BarsArray[3], 10)`) read that series' last close on
every bar it caught up. Check with the corpus, 107 files against the check before this change: 97 unchanged, 2
changed by `[UNREALIZED-UNITS]`, 7 create ADX, DM or ATR after the first bar and trade a little differently (e.g. 258 to
259 trades, 150 to 148), one uses `SMA(BarsArray[3], ...)` (67 to 69); of 4 more files the one whose CCI threw trades
42 times instead of 23.
`[UNREALIZED-UNITS]`: `Position.GetUnrealizedProfitLoss(unit, price)` in every unit, as measured on a market replay
(NQ, tick 0.25, point value 20): Points is the profit of one contract in price units, Ticks those points in ticks with
an exact half going down (5 of 5 halves: 0.5 to 0, -34.5 to -35, -57.5 to -58, -88.5 to -89, -90.5 to -91), Currency
the points times the point value times the quantity, Percent the points over the average price, Pips the ticks (NQ
only). A check with the replay's inputs gives its values in 7 of 7 cases (long 2 at 26684.375 marked at 26670: -14.375
points, -58 ticks, -575 currency, -0.000538704766366085 percent). Before, every unit but Currency threw; of the 6
corpus files that run and call it, 2 lost their exception and SlopeWithLowVolume, which exits on points, trades 43
times instead of 38. The overload without a price still throws (no live mark).
A filled stop or limit entry reaches the engine before the strategy hears of the fill
(`[ROUTE-ENTRY-FIRST]`): a strategy that exits at the market from `OnExecutionUpdate` reached the engine first and
showed there as a short trade. `SetParabolicStop` (`[PARABOLIC-STOP]`, `ShimParabolicStop.cs`) follows the rule measured
on a market replay with 1-minute bars and `Calculate.OnBarClose` (19 trades, 203 stop changes; the rule gives 200
exactly, the other 3 are the stop placed at the last price when it lay beyond the market): the start is the
`SetStopLoss` level, the first step uses the last price when the entry was submitted, and after each bar closes the
bar before it moves the stop; the short overload uses 0.02 / 0.2 / 0.02. With `Calculate.OnEachTick` the same rule is
used and does not fit the platform (5 trades, 55 of 61 changes differ). 26 corpus files call it and did not compile;
6 traded at once, the others also used the order flow types (`VolumetricBarsType`, `OrderFlowCumulativeDelta`, since then
in `OrderFlow.cs`) or a vendor indicator the corpus does not contain.
Check with two strategies that trail a long entry with `SetParabolicStop("PL", CalculationMode.Ticks, 200, false,
0.02, 0.2, 0.02)` and with `SetParabolicStop(CalculationMode.Ticks, 200)`: the same 251 trades in the shim, and the
event chain Submitted, Accepted at the start, then ChangePending, ChangeSubmitted, Accepted per move, Working and
Filled at the fill, as on the platform. `TradesPerformance.ProfitFactor` is 1 before the first trade and 99 while no
trade lost, as measured on the platform, else gross profit over gross loss. `ChartBars.Panel`,
`ChartScale.PanelIndex`, `ChartControl.Properties.BarDistance`, `Plot.Min` / `Max` / `DashStyleHelper` /
`IsOpacityVisible` and `Stroke.IsOpacityVisible` exist with the platform's types (an indicator that compares its panel
with the price panel dropped out of 13 corpus files' dependencies).

Pass: every file has a `result.json` with per class `ok` (trades, orders, net, equity drawdown, the strategy's own
trade count, the exceptions its event handlers raised) or an error with its stage (compile, refused, initialize,
runtime, timeout) and where it lies (`strategy`, `missing-module`, `shim`, `lean`, `data`).

## 20. Quantower strategies of a strategy corpus

Needs the futures ticks of step 19 (`lean_ticks.py --futures`) and a corpus folder of Quantower strategy files
`<sha256>.cs`. No Quantower installation is needed: the types are the shim's (`src/QuantowerShim/README.md`).

```
dotnet build tools/QuantowerCorpus -c Release
python -I tools/BotCorpus/run_qt.py --file <strategy.cs> --run-dir <empty folder> --root mes --trades
python -I tools/BotCorpus/run_corpus.py --inventory <inventory.csv> --platform quantower --corpus <folder>
       --worker tools/BotCorpus/run_qt.py --out <out> --workers 8 --timeout 1200 -- --plan <plan.csv> --trades --equity
```

`--plan` [RUN-PLAN] names per file the futures root, the bar period, the time zone and the inputs its author leaves to the
user; without it `--root`, `--bars-period`, `--time-zone` and `--param` say it. Variants of a run:
`--offset-in-price` [OFFSET-TICKS], `--default-tif GTC` [NO-TIF], `--restart-daily` [DAILY-START], `--real-ticks` (recorded
trades and quotes instead of the paths of 1-minute bars).

Checks: a file with several `Symbol` inputs gets its instruments (`symbols` in the plan); `host_end` in `result.json`
names what the strategy asked for that the run does not have (order book, longer history, threads);
`exception_samples` the first exception of each handler. Of 81 corpus files 64 compile, 2 hold no strategy, 15 do not
compile (mistakes of the file itself or packages that are not at hand). The holding times decide whether a result on
bar paths means anything: one file made 4735 trades with a median holding time of 20 seconds and a profit of 97689.50
USD, every entry and exit on one of the four points of a minute's path; on ten weeks of recorded ticks (`--real-ticks`) it
made 5932 trades and lost the whole account of 100000 USD. `--default-tif`: a strategy that places
its stop and target as orders of their own without a time in force made 6 trades with `Day`, because its position stayed open
without them after a day end, and 409 with `GTC`. `--restart-daily`: a strategy whose trade counter is never reset made 4 trades,
with it 380.

Pass: every file has a `result.json` with per class `ok` or an error with its stage and where it lies, as in step 19.

## 21. AmiBroker formulas of a strategy corpus

Needs a Lean data folder with minute quote bars of the markets to run and a corpus folder of formulas `<sha256>.afl`. No
AmiBroker installation is needed: the language and the backtest rules are the shim's (`src/AflShim/README.md`). The function test
needs no data: it compares the functions with the same thing written in elementary ones over made-up bars, and ends with
`all passed`.

```
dotnet run --project tests/AflFunctionTest -c Release
dotnet build tools/AflCorpus -c Release
python -I tools/BotCorpus/run_afl.py --file <formula.afl> --run-dir <empty folder> --markets SPY,XAUUSD --lean-data <folder> --trades
python -I tools/BotCorpus/run_corpus.py --inventory <inventory.csv> --platform afl --corpus <folder>
       --worker tools/BotCorpus/run_afl.py --out <out> --workers 8 --timeout 14400 -- --lean-data <folder> --plan <plan.csv> --trades --equity
```

`--plan` names per file the markets with their bar minutes, the session and the feeds that stand for the symbols the formula
reads (`sha256;markets;session;foreign`); without it `--markets`, `--session` and `--foreign` say it. `--volume-dir` gives the
volume per market [VOLUME-FEED], `--deps` the files a formula includes.

Checks: `platform_trades` / `platform_net` are the platform's own backtest of the same bars. A formula that decides and trades
at the close has the same number of trades in both, and a net that differs by the spread and by exits inside a bar.
`look_ahead` counts the signals that need a bar's later prices to trade at its open: such a formula wins only in the
platform's backtest.

Pass: every file has a `result.json` with per market `ok`, or an error with its stage and where it lies, as in step 19.

## 22. Sierra Chart studies of a strategy corpus

Needs `clang++` (17 or later), a Lean data folder with minute quote bars of the markets to run and a corpus folder of study
files `<sha256>.cpp`. No Sierra Chart installation and none of its headers is needed (`src/SierraShim/README.md`).

```
dotnet build tools/SierraCorpus -c Release
python -I tests/SierraShim/test_studies.py
python -I tools/BotCorpus/run_sierra.py --file <studies.cpp> --run-dir <empty folder> --markets US500:5,XAUUSD:60 --lean-data <folder> --trades
python -I tools/BotCorpus/run_corpus.py --inventory <inventory.csv> --platform sierra --corpus <folder>
       --worker tools/BotCorpus/run_sierra.py --out <out> --workers 8 --timeout 86400 -- --lean-data <folder> --plan <plan.csv> --trades --equity
```

Every study that can send an order is run on every market, class `<study>_<market>_<minutes>`. `--plan` names per file or per
study the markets with their bar minutes, the session and the settings (`sha256;study;markets;session;settings`):

- `i:0=1` sets an input; most studies have one that switches trading on.
- `s:2=ema:30` puts a stand-in where the study reads another study of the chart [OTHER-STUDY].
- `buttons=1+2` presses buttons a study waits for [BUTTONS], `attach=8/16` is the target and stop of the user's trade window
  [TRADE-WINDOW], `time-zone=America/Chicago` the clock of the author's times [CHART-ZONE].
- `calls=ends` calls the study with the open and the close of a minute only, not on its high and low [MINUTE-ENDS]; as
  `--param calls=ends` for a whole run.

`--deps` gives the files a study includes, `--volume-dir` the volume per market [VOLUME-FEED].

Checks: `test_studies.py` ends with `0 wrong`; it compares the calculations with their formulas and every order rule with the
fills it must give. In a run `refused` counts the orders the platform's rules skip, `notes` says what the study reads and does
not get, `said` has the first lines it logged.

Pass: every file has a `result.json` with per study and market `ok`, or an error with its stage and where it lies, as in step 19.

## 23. ProRealTime programs of a strategy corpus

Needs a Lean data folder with minute quote bars of the markets to run and a corpus folder of programs `<sha256>.<ext>`, plain
text. No ProRealTime installation is needed (`src/ProBuilderShim/README.md`).

```
dotnet build tools/ProBuilderCorpus -c Release
python -I tests/ProBuilderShim/test_programs.py
python -I tools/BotCorpus/run_prt.py --file <program> --run-dir <empty folder> --markets GER40:15,XAUUSD:1440 --lean-data <folder> --trades
python -I tools/BotCorpus/run_corpus.py --inventory <inventory.csv> --platform prorealtime --corpus <folder>
       --worker tools/BotCorpus/run_prt.py --out <out> --workers 8 --timeout 86400 -- --lean-data <folder> --plan <plan.csv> --trades --equity
```

Every trading program of a file is run on every market, class `Prt_<market>_<minutes>`. `--plan` names per file the markets with
their bar minutes, the session and the settings (`sha256;markets;session;settings`): `v:x=2` is the value of a variable the
program leaves to its user, `time-zone=America/New_York` the clock of its times. `--deps` gives the indicators a program calls,
`--volume-dir` the volume per market [VOLUME-FEED].

Checks: `test_programs.py` ends with `0 wrong`; it compares the language, the calculations and every order rule with values worked
out apart from the shim.

Pass: every file has a `result.json` with per program and market `ok`, `config_required` with the variables in `missing`, or an
error with its stage and where it lies, as in step 19; `no_strategy` for a file without a trading program.

## 24. MultiCharts .NET strategies of a strategy corpus

Needs a Lean data folder with ticks of SPY and QQQ or of futures contracts (`tools/BotCorpus/lean_ticks.py`) and a corpus folder of
strategies `<sha256>.cs`. No MultiCharts installation is needed (`src/MultiChartsShim/README.md`).

```
dotnet run --project tests/MultiChartsEngineTest
python -I tests/EasyLanguage/test_easylanguage.py
dotnet build tools/MultiChartsCorpus -c Debug
python -I tools/BotCorpus/run_mc.py --file <strategy.cs> --run-dir <empty folder> --lean-data <folder> --trades
python -I tools/BotCorpus/run_mc.py --file <strategy.cs> --run-dir <empty folder> --lean-data <folder> --future es --streams "2=Minute,5;3=Day,1" --deps <folder> --trades
python -I tools/BotCorpus/run_corpus.py --inventory <inventory.csv> --platform multicharts --corpus <folder>
       --worker tools/BotCorpus/run_mc.py --out <out> --workers 4 --timeout 86400 -- --lean-data <folder> --plan <plan.csv> --deps <folder> --trades --equity
```

`--plan` names per file the market, the bars, the further data series and the inputs (`stem;market;bars;streams;params`).

Checks: `MultiChartsEngineTest` ends with `OK: 7 checks`; it feeds the engine three short sessions and compares what a study reads of
a 5-minute and a daily series and of the volume profile, and its fills, with values worked out by hand. `test_easylanguage.py` ends with
`all passed`: a translated EasyLanguage strategy prints the standard functions on made-up bars, computed a second time in Python.

Pass: every file has a `result.json` with per strategy class `ok` or an error with its stage and where it lies, as in step 19.

## Reporting

Report each step as pass/fail with the actual numbers (orders, end equity, order-list hash, tick count), and for a
failure the command, the exit code and the relevant log lines.

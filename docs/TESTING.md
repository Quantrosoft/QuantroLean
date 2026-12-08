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
- `STATISTICS:: OrderListHash a25e0d233a7cd30406944c0de2d1fd69`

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
- `STATISTICS:: Total Orders 30`
- `STATISTICS:: End Equity 99643.87`
- `STATISTICS:: OrderListHash ac53bdb0d460c031f9cf264b75e3a570`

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
- all four methods (`reshuffle`, `bootstrap`, `block`, `stationary`) finish with exit code 0.

## 7. Monte Carlo, synthetic price path (needs step 4's data, no extra network)

    cd tools/MonteCarloSpp/bin/Debug
    MonteCarloSpp --data-folder <repo>/data --launcher <repo>/src/Lean/QuantroLeanLauncher/bin/Debug/QuantroLeanLauncher.exe \
                  --start-date 20240102 --end-date 20240103 --method block --iterations 30 --seed 42 --out-dir a
    MonteCarloSpp ... (identical, --out-dir b)

Expected:
- it reads 1438 EUR_USD minute bars, re-runs the backtest on 30 synthetic paths, and reports `real run: 15 trades,
  net -356.13`.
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
against the built-in catalog. Scripts published on TradingView compiled there, so every error on one of them is a gap of
the catalog or the binder. Over the two clones of step 10 and the published scripts of the large corpus (`hf.py` of
step 10 puts them into `<dir>/huggingface/mrmegatelo__PineScripts-Permissive`), after step 1:

    tests/PineCompiler.BindTest/bin/Debug/PineCompiler.BindTest --quiet <dir>/huggingface/mrmegatelo__PineScripts-Permissive
    tests/PineCompiler.BindTest/bin/Debug/PineCompiler.BindTest --quiet ../pineforge-corpus
    tests/PineCompiler.BindTest/bin/Debug/PineCompiler.BindTest --quiet --skip v5-release-notes-07.pine --skip v5-release-notes-16.pine --skip v5-release-notes-17.pine --skip v5-release-notes-19.pine --skip v5-concepts-libraries-00.pine --skip v5-writing-limitations-06.pine --skip v5-error-messages-06.pine --expect-error v5-concepts-colors-04.pine --expect-error v5-faq-programming-00.pine --expect-error v5-faq-programming-02.pine --expect-error v5-language-enums-05.pine --expect-error v5-language-loops-04.pine --expect-error v5-language-operators-00.pine --expect-error v5-language-type-system-01.pine --expect-error v5-language-type-system-03.pine --expect-error v5-language-type-system-36.pine ../OpenPineScript/examples

Expected on 08.12.2026 (exit code 0 for all three; `expressions`, `any_pct` and `ms` vary with the binder and the
machine):
- `[BINDTEST][END] files=7019 ok=5020 error=0 expected_error=0 missed_expected=0 unsupported=1999 parse_failed=0 internal=0 skipped=0 expressions=... any_pct=... inputs=72943 inputs_unfolded=3 state_slots=127909 stateful_instances=6188 ms=...`
- `[BINDTEST][END] files=320 ok=320 error=0 expected_error=0 missed_expected=0 unsupported=0 parse_failed=0 internal=0 skipped=0 expressions=... any_pct=... inputs=674 inputs_unfolded=0 state_slots=1336 stateful_instances=11 ms=...`
- `[BINDTEST][END] files=761 ok=549 error=0 expected_error=9 missed_expected=0 unsupported=203 parse_failed=0 internal=0 skipped=7 expressions=... any_pct=... inputs=348 inputs_unfolded=0 state_slots=1168 stateful_instances=63 ms=...`

`unsupported` counts the Pine v1-v4 scripts and the scripts that import a library (published: 1,216 and 783;
documentation: 193 and 10). The nine `--expect-error` files are documentation examples that TradingView shows as
compilation errors (an undeclared variable, variables used outside their scope, a `const` declaration of a series
value, an `OscType2` passed as `OscType`, a float length, a series length where a simple one is needed, a simple title
in `indicator()`); the binder must reject them, and one it accepts is counted in `missed_expected` and fails the run. The first line names the
catalog's size (`[BINDTEST] catalog: 460 functions, 486 overloads, 390 variables and constants`); the report groups the
first error of every script by its message with the names masked and prints examples (`--examples N`). Without
`--quiet` it prints one line per script, `--all` every finding of every script. `inputs` counts the entries of the
inputs manifests, `inputs_unfolded` those whose default the constant folder cannot reduce to a value (listed by
function with examples; colors and `input.time` are not counted, the generated code evaluates their defaults),
`state_slots` the state slots of all layouts and `stateful_instances` the user function instances that hold state;
`--state` prints every script's layouts and inputs.

## Reporting

Report each step as pass/fail with the actual numbers (orders, end equity, order-list hash, tick count), and for a
failure the command, the exit code and the relevant log lines.

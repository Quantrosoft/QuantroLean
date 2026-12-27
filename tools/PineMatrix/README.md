# PineMatrix

Runs many Pine strategies over many charts with the Pine engine of `src/Pine`: a whole folder of scripts, each compiled
once and run over every chart (market and timeframe). Every script ends in one JSON line per chart, the trades of all runs
in one compressed file. Made for sorting a large collection; a single strategy against a TradingView trade list is
`tests/PineCompiler.RunTest`, a single backtest with a report `tools/PineLeanHost`.

    dotnet build tools/PineMatrix/PineMatrix.csproj -c Release

    PineMatrix --bars <chart.csv>... --out <folder> [--part <name>] [--feed <bars.csv>]... [--libraries <folder>]...
               [--any-library-version] [--threads N] [--time-limit S] [--magnify | --magnify-finest] [--trail-closed] [--neutral-account]
               [--once-per-bar] [--live-requests] [--assume] [--own-symbol EXCHANGE:TICKER]... [--cuts N] [--bar-magnifier-bars N] [--limit N] <file.pine | folder | list.txt>...

| Option | Meaning |
|---|---|
| `--bars` | a chart: the bars file of the run test, with its symbol in `<chart.csv>.json` next to it (`tools/PineFeeds`) |
| `--feed` | bars every script can request from (`request.security` of another symbol or a lower timeframe); `aliases` in the JSON next to it name the tickers it stands for. The line's `feeds` names every feed a run read. A folder stands for all its `*.csv` |
| `--libraries` | folders with the sources of imported libraries; `--any-library-version` takes another version of one that is there |
| `--time-limit` | CPU seconds of one run for 50,000 bars (default 60), more on a longer chart. After a run that passed it the longer charts of that script are not run |
| `--magnify` | fills walk the lower-timeframe bars inside each chart bar (TradingView's bar magnifier) also where the script does not ask for it; the lower timeframe is TradingView's for the chart or, without a feed that builds it, the finest feed below the chart's (1 minute on a 5-minute chart); a chart bar without any lower-timeframe bar keeps its assumed path; a chart no feed is finer than runs unmagnified, named at the start. A run the magnifier refuses is made on the chart bar's assumed path (`magnified` false, the reason in `message`) |
| `--magnify-finest` | as `--magnify`, but on the finest bars the feeds hold (1 minute) on every chart, instead of the bars of TradingView's table (30 minutes on a 4 hour chart) |
| `--trail-closed` | a trailing stop with an offset follows the price at the end of each bar the fills walk, never inside one. On an assumed path a stop trails the bar's best price to the tick and fills there; when its offset is smaller than the bar, that is a price no order can count on. Use it with `--magnify-finest` |
| `--neutral-account` | no commission, no slippage, no margin limit, and a percent-of-equity size is the same share of the initial capital on every trade: the trades of all scripts can be charged with the same costs afterwards |
| `--once-per-bar` | a strategy with `calc_on_order_fills` runs once a bar, at its close. On history TradingView runs it again after every fill inside the bar with that bar's final high, low and close, which nobody knows at the time of the fill: such a backtest is better than the same script live |
| `--live-requests` | `request.security` with `lookahead_on` (the default of `security` in version 1 and 2) of a higher timeframe reads that timeframe's bar as far as it has come at the close of the chart bar: its open, the high and low so far, the current price, with the finished bars before it. That is what the same call answers in real time. On history TradingView hands out the finished bar from its first chart bar on, so a strategy that asks for the day's close knows it in the morning. An expression with an offset (`close[1]`) gives the same either way |
| `--assume` | instead of refusing a script the run goes on with a named assumption where TradingView's behaviour is not measured or a series is missing: a number pattern prints the plain number, a date beyond the year 9999 is the last one, a symbol without bars in this run answers na, and so on (`PineAssumptions`). Every assumption the run used stands in the line's `unverified` as `assumed: ...`. For sorting only: such a run says whether the script deserves a closer look |
| `--own-symbol` | with `--assume`: a ticker id an author wrote for the very symbol the strategy trades (`FTX:GSTPERP`); a request of it is answered by the chart's symbol |
| `--cuts N` | the look-ahead check (below) |
| `--bar-magnifier-bars` | the lower-timeframe bars one run may magnify (the engine's default is the number measured on TradingView) |

## Output

`<out>/<part>.jsonl`, one line per script and chart (`chart` is `*` when the script does not compile):

- `class`: `ok`, `parse`, `bind`, `unsupported` and `codegen` (the compiler), `runtime` (the script's own error), `refused`
  (the engine does not know what TradingView does there), `timeout`, `crash`; `message` has the reason.
- `closed`, `open`: the trades. `settings`: the script's own declaration (capital, size, pyramiding, commission, slippage,
  ...), as written, before `--neutral-account`.
- `offset`, `bytes`: the run's trades in `<out>/<part>.trades`, a zlib block of 36 bytes a trade, little-endian: entry bar
  and exit bar (int32, bar numbers of the chart file, exit -1 = open at the end), entry price, exit price, signed size
  (float64), commission (float32).

A script's lines are written together after its last chart. A started part continues where it ended: scripts that have
their lines are left out, and one during which the process ended twice gets the class `crash` (`<out>/<part>.begun`).
Exit code 3 means that several scripts did not come back and the process ended itself; start it again. For more than one
process give each its own `--part` and its own list of scripts; `tools/BotCorpus/run_pine.py` does that for a corpus
and starts a part again.

## Look-ahead check

A script that reads a day's close during the day trades on prices nobody has yet. `--cuts N` runs a script N times more on
a chart that is the original up to a bar one of its entries fills on, followed by 35 days with moved prices (70 % and
140 % by turns). Every trade up to that bar has to be the same: `cuts_differ` counts the runs in which one is not,
`cuts_run` the runs that came through. What a script with
`calc_on_order_fills` knows of the entry bar itself does not show here; run it with `--once-per-bar`. Feeds are moved the same way; use feeds of a timeframe below the chart's.

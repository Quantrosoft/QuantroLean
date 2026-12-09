# PineFeeds - bars feeds for the Pine run test

A Pine script that calls `request.security()` or `request.security_lower_tf()` on another timeframe or symbol needs
those bars. The run test (`tests/PineCompiler.RunTest`) takes them as feeds: `--feed <csv>` (repeatable) adds bars of
one symbol and timeframe, with the symbol in `<csv>.json` next to the CSV; the chart's own `--bars <csv>` takes the same
sidecar. A request is served by the feed of its symbol and timeframe, else built from the feed of that symbol with the
highest lower timeframe that builds it; what no feed serves is refused (`src/Pine/README.md`).

Bars from TradingView itself come from `tools/TradingViewBarDump`. This folder writes feeds from other published
exchange data; a run that read them is classed `unverified`, because TradingView may build its bars differently.

| File | What it does |
|---|---|
| `binance_klines_to_feed.py` | Binance's public monthly kline files (`data.binance.vision`, spot) of one symbol and interval -> `time,open,high,low,close,Volume` (UNIX seconds UTC of the bar's open, values as the files have them) plus the JSON sidecar (prefix, ticker, type crypto, currencies, time zone UTC, session around the clock, minimum tick, timeframe, source). Checks increasing times, the interval grid, the high/low bracket and the volume, and reports missing intervals without inventing bars; `--out-interval` builds longer bars on the UTC grid (volume summed in decimal arithmetic). Usage in its docstring. |

The sidecar keys the run test reads: `prefix`, `ticker`, `aliases`, `type`, `currency`, `basecurrency`, `description`,
`timezone`, `session`, `session_hours`, `mintick`, `pointvalue`, `mincontract`, `timeframe`, `source` (`TradingView`
for bars taken from TradingView; a feed with any other or no source makes a run that reads it `unverified`, and so does
a chart sidecar with another source; chart bars without a sidecar or without a source count as TradingView's).
`mincontract` is the symbol's lot (`syminfo.mincontract`): the broker emulator floors every order quantity to whole
lots as TradingView does; without it a strategy that sizes a fractional quantity is `unverified`.

No data is part of this repository: the kline files and the feeds stay in a working folder outside it.

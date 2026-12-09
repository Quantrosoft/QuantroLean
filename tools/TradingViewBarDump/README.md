# TradingViewBarDump - a chart's bars out of the Pine logs

TradingView's "Export chart data" (help article 43000537255) needs a paid plan. The bars a strategy ran on can still be
taken out of the chart on any plan through the Pine logs: `bar_dump.pine` is an indicator that logs every bar,
`pinelogs_collect.js` reads the lines out of the virtualized Pine logs panel, and `pinelogs_bars_to_csv.py` checks them
and writes a CSV in the shape of the chart export (`time,open,high,low,close,Volume`). The result is the chart's own
data: the same bars, with the same adjustments (dividend adjustment, extended hours, session) the strategy saw - the
input the Pine engine of `src/Pine` runs on and is verified against.

| File | What it does |
|---|---|
| `bar_dump.pine` | Pine v6 indicator: logs every bar as `time,open,high,low,close,volume;` (time = UNIX seconds UTC of the bar's open, prices up to 8 decimals, volume whole) in lines `bars k ...` of at most ~3800 characters, a line `bars-end chunks=N bars=M` and a last line `symbol prefix=...|ticker=...|...` with the chart's `syminfo` values (prefix, ticker, type, currencies, description, time zone, session, mintick, pointvalue, mincontract) and timeframe. |
| `pinelogs_collect.js` | Browser-console script: scrolls the Pine logs panel, collects every line once, re-scrolls around gaps, then offers the text as a download (`pine_logs_bars.txt`) and on the clipboard. |
| `pinelogs_bars_to_csv.py` | Checks the collected text (chunks 1..N without gap, M records, strictly increasing times, high/low bracket open/close, volume >= 0) and writes the CSV; prints bars, first and last bar (UTC) and the SHA-256 of both files; writes the `symbol` line's values into the JSON sidecar `<csv>.json` with `"source": "TradingView"` (keys it does not name, such as `session_hours`, kept from an existing sidecar); exit code 2 and no file on any failure. |

## Steps

1. Open the chart the strategy runs on - same symbol, interval and adjustment settings. In the Pine Editor create a new
   indicator, paste `bar_dump.pine`, "Add to chart". (The Basic plan allows two indicators per chart and a strategy
   counts as one; remove another indicator first if needed and add it again afterwards.)
2. Open the Pine logs: Pine Editor "..." menu, "Developer tools", "Pine logs". The panel lists the `bars k ...` lines
   and the `bars-end` and `symbol` lines.
3. Get the lines into a text file. The panel keeps only a few lines in the page at a time, so a plain select-all misses
   most of them: paste the whole of `pinelogs_collect.js` into the browser's developer-tools console (F12, Console tab)
   and wait for the yellow button at the top left to say "click to download and copy"; the click downloads
   `pine_logs_bars.txt` and copies the same text to the clipboard. The button names chunks it could not find; if any
   are missing, scroll the panel by hand around that place and run the script again.
4. Convert and check:

        python pinelogs_bars_to_csv.py [--iso] pine_logs_bars.txt bars.csv

   `--iso` writes the time as `YYYY-MM-DDTHH:MM:SSZ` instead of UNIX seconds.
5. Remove the indicator from the chart.

## Limits and facts

- The Pine logs panel keeps the most recent 10,000 lines; a line of ~3800 characters is logged in full. 8522 daily bars
  of SPY came out as 154 lines (594,414 bytes) on 08.12.2026, so a daily or hourly history fits easily; minute charts
  of many years do not (log fewer bars per run, e.g. with a date filter in the indicator).
- On a chart with a live bar the indicator logs its last chunk and the end line again on every update; the converter
  takes the last occurrence of each chunk number and the last end line.
- Prices are what the chart shows (dividend-adjusted when "Adjust data for dividends" is on), up to 8 decimals; volume
  is whole; `time` is the bar's open in UNIX seconds UTC (Pine's `time` divided by 1000).
- The CSV header imitates TradingView's chart export (`Volume` with a capital V). Whether a real export writes the time
  as UNIX seconds or in ISO-8601 is not confirmed here - the reader in `src/Pine` must accept both.
- The collector reads only the text the panel shows in your own browser; nothing is sent anywhere.

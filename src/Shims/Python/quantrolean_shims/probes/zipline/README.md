# zipline probes

The QuantroLean package `zipline` (in `src/Shims/Python/zipline`) is QuantroLean's own code. Its behaviour was
derived black-box: each probe `specNN.py` drives the public API and prints what it sees, and `compare.py` runs the
same probe on the original zipline (zipline-reloaded 3.2.1) and on the shim and diffs the outputs. The notes in the
shim's modules name the rule they implement (for example `[ZIP-TZ-DATE]`, `[ZIP-UINT32]`).

```
python compare.py --ref <site folder with zipline-reloaded 3.2.1> --ref-python <python of that site>
                  --shim <QuantroLean>/src/Shims/Python [--same-python] [--out <folder>]
python compare.py ... 05        # one probe
```

The original needs Python 3.11 (bcolz-zipline has no newer wheel). With `--same-python` the shim runs on that
interpreter too, with the original's site after the shim, so both runs share pandas and numpy.

| Probe | What it drives |
|---|---|
| spec01 | the XNYS calendar: bounds, holidays, early closes, the methods algorithms call |
| spec02, spec03 | the other calendars the corpus asks for (us_futures, CMES / CME, 24/7, 24/5, aliases) |
| spec04, spec14 | every zipline import the corpus writes, and the modules below them: imports or the error it raises |
| spec05 | one daily run: what handle_data sees and the whole performance frame |
| spec06, spec16 | how bars come back from the bundle (rounding, tiny / huge prices, missing fields), history |
| spec07 | commission and slippage models, volume limits, partial fills |
| spec08, spec13 | order types and amounts, triggers and fill prices, rounding of limit / stop prices, open orders |
| spec09 | the order of events: before_trading_start, handle_data, scheduled functions |
| spec10 | minute runs: '1m' / '1d' history, zero-volume minutes, history shapes |
| spec11 | pipelines: latest, SimpleMovingAverage, Returns, RSI, AverageDollarVolume, CustomFactor, screens |
| spec12 | the edges: unknown symbols, API calls in initialize, trading controls, benchmark, signatures |
| spec15 | date rules across week / month / year ends, the bundle registry |
| spec17 | the daily summaries of a factor (mean, stddev, max, min, median, sum, notnull_count; with a mask, with an empty mask) in expressions and as a column, a number compared with a factor, the type of a column's latest value, a continuous future of an unknown root, SingleAsset / SimpleBeta and assets alive only part of the run (NonExistentAssetInTimeFrame), `data.current` / `history` / `can_trade` / `is_stale` with a symbol string |
| spec18 | what `data.current` / `history` / `can_trade` / `is_stale` take as several assets or fields (list, tuple, numpy array, Index, Series, set, dict, generator, an iterable without len, a pipeline term, empty), and a single asset or field of a wrong type (int, None, bytes, a column): each case in its own child process, because the original ends some with an access violation |
| spec19 | per pipeline term kind (columns, latest, expressions, rank, zscore, top, quantiles, isnan, built-in and custom factors, outputs, custom filters): the class name, whether it counts as Iterable, what len() and iter() raise |

`compare.py` appends the process's exit code to its output when it is not 0 (the original ends with an access
violation, 3221225477, on `can_trade` / `is_stale` with a string; the shim ends the same way, `[ZIP-STR-CRASH]`).

Measured 20.12.2026: 18 of the 19 print the same as the original line for line (spec17 apart from two pandas
warnings the original's own bundle reader prints to stderr; spec18 since [ZIP-HIST-INDEX], spec19 since
[ZIP-TERM-SLICE]). spec02 differs in four calendars the shim does not
have (XLON, XTKS, XFRA, XETR): the shim raises InvalidCalendarName for them; the corpus asks for XTKS once.

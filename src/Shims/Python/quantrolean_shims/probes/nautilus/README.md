# nautilus_trader probes

The QuantroLean package `nautilus_trader` (in `src/Shims/Python/nautilus_trader`) is QuantroLean's own code. Its
behaviour was derived black-box: each probe `specNN.py` drives the public API and prints what it sees, and
`compare.py` runs the same probe on the original nautilus_trader (1.231.0) and on the shim and diffs the outputs.
The notes in the shim's modules name the probe that measured each rule (for example `[INDICATORS] ... (spec29)`).

```
python compare.py --ref <site-packages folder with nautilus_trader 1.231.0> --shim <QuantroLean>/src/Shims/Python
python compare.py --ref ... --shim ... 29        # one probe
```

| Probe | What it drives |
|---|---|
| spec01, spec03, spec04 | value types: expressions, mixed arithmetic, Decimal views and rounding |
| spec02 | every strategy callback of a backtest with market / limit / stop / bracket orders, a NETTING flip |
| spec05, spec06 | data objects: members, to_dict / from_dict, from_raw, calendar units |
| spec07 | the test instruments |
| spec08 | quantity rounding, internal bar aggregation with gaps, margin, status strings, ids |
| spec09, spec10 | when and at which price orders fill (inside submit, touch, marketable, stops, timer bars) |
| spec11 | the full text of every order event, order, position and account; denials, expiry, order types |
| spec12, spec14 | enums, datetime helpers, clock / timer / logger API, signatures, UUID4, messages, conditions |
| spec13 | config classes |
| spec15 | TestClock timers and alerts |
| spec16, spec17 | flips, stop() inside a handler, internal and external bars, indicators registered for bars |
| spec18 | venue defaults, trade-tick fills, stop-limit, LIT, brackets, reduce-only, margin of open orders |
| spec19, spec22, spec24, spec25 | order reprs, flags, info / to_dict, factory brackets and lists, event str / repr |
| spec20, spec23 | maintenance margin, oversize orders, fills on a trade-tick-only book (spec23: full event texts) |
| spec21 | handler order for order / position events, request_bars, signals, msgbus, exceptions in handlers |
| spec26 | cache and portfolio queries inside a run |
| spec27 | a strategy / actor before and after registration |
| spec28 | clock in on_start, orders from on_stop, cancel_all_orders / close_all_positions, end of run |
| spec29 | every indicator: 45 bars, 12 quotes, 12 trades, every public attribute after each step |
| spec30, spec31 | strategy_id and order id tag before and after add_strategy, duplicates, change_order_id_tag |
| spec32, spec33 | volume and close of internal MID / BID / ASK bars, rounding of half sizes |
| spec34 | stop() inside on_start: state, on_stop, data and order events after the stop, a second strategy, an actor |
| spec35 | composite bar types (A@B): bars built from bars, the type they carry, topics, ticks beside them |
| spec36 | customdataclass, serialization registries, spread ids, fee model configs, TestDataGenerator, is_exiting, re-exports |
| spec37, spec38 | the order book: BookOrder, OrderBookDelta(s), OrderBookDepth10, OrderBook L1 / L2 / L3, levels, prices for a size, pprint |
| spec39 | book subscriptions (deltas, depth, snapshots at an interval) and an L2 venue that fills from the book |
| spec40 | the enum modules of the Rust core (core.rust.model / .common, core.nautilus_pyo3) |
| spec41 | what the original refuses: request_* without start, order_id_tag writes, DataType checks, size precision, trailing stop without a last price |
| spec42 | timer events over a data gap: made at once up to the next data time, timers and alerts set in a callback, ties |
| spec43 | bars into the venue: which price types make a market, market and limit orders, trailing stops on bars |

A probe that prints `SAME` matches the original line for line. The remaining differences of a run are listed in the
`.diff` files `compare.py` writes.

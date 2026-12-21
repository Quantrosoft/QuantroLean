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
| spec44 | market-to-limit orders on an L1 book smaller than the order: arrival, the resting rest, cancel / modify |
| spec45 | account commissions with and without fees, frozen accounts, update_commissions, Order.apply |
| spec46 | Cache.price per price type while the engine is fed bars of one price type, with and without ticks |
| spec47 | quote-quantity orders on a cash account: events, quantities and balances per order type |
| spec48 | quote-quantity orders: which price converts the quote amount into the base quantity, and when |
| spec49 | the order in which one quote tick fills several resting orders |
| spec50 | the component state of a strategy / actor through its life; enum classes as flags |
| spec51 | risk engine on cash accounts: quote-quantity size limits, instrument notional limits, lists and brackets |
| spec52 | the matching price of orders submitted on the tick that filled a resting limit inside the spread |
| spec53 | risk engine on order lists: reused prices, free balance after a sell, reduce-only, balance_impact |
| spec54 | risk engine on sells of instruments without a base currency balance |
| spec55 | cash locks of open orders per order kind |
| spec56 | cash locks on EUR/USD: rounding per order and per sum |
| spec57 | cash locks for an equity and locks above the balance |
| spec58 | cash locks of reduce-only and contingent orders |
| spec59 | which order events append an account state before the strategy sees them |
| spec60 | the account state a strategy sees inside its order callbacks, cash and margin |
| spec61 | short selling on cash accounts per instrument kind and order kind |
| spec62 | market-to-limit orders on cash accounts: the rest after the first fill, sells above the base balance |
| spec63 | CashAccount.calculate_balance_locked and calculate_pnls |
| spec64 | accounting.error classes and what update_balances raises for a negative total |
| spec65 | the balance AccountBalanceNegative carries |
| spec66 | OptionContract: positional arguments, repr, notional, to_dict, the test kit's aapl_option |
| spec67 | OptionContract: optional positionals and validation |
| spec68 | tick schemes: built-in and custom fixed / tiered grids, the registry, round_down / round_up |
| spec69 | tiered tick lists, find_tick_index, rounding on 400 values, fixed scheme bounds |
| spec70 | the TOPIX100 tiers, tiered checks, the trimming line, instrument tick lists |
| spec71 | dispose after a streaming run, a run that raised and end(); the error a data handler logs |
| spec72 | a backtest after a cash fill drove a balance below zero: on_stop commands, timers, end time, bypassed risk |
| spec73 | balance-below-zero stops with resting orders, a bypassed risk engine, a timer |
| spec74 | risk engine on cash accounts against the free balance; submit_order with an order list |
| spec76 | a second run() without reset after a normal run, after an account-error stop, streaming |
| spec77 | a futures contract before its activation and across its expiration: rejections, cancels, the close order |
| spec78 | Order.apply of each event kind to an INITIALIZED order; OrderTriggered per order type and status |
| spec79 | margin balances of options, binary options and futures; the position seen in on_order_filled |
| spec80 | option expiration: exercise and expiry out of the money, calls and puts, long and short, cash and hedging |
| spec81 | hedging position ids, a close by position id, the account states of netting flips |
| spec82 | which orders the cache maps to a position: netting open / close / reopen, add / reduce / flip, hedging |
| spec83 | a strategy's own attributes and methods named like the base's private fields; which fields a strategy may assign, the refusal texts |
| spec84 | at which price an order fills when a bar moves through it (open, high, low, close), BID / ASK bar pairs, adaptive high / low order, quote and trade ticks of each aggressor side, the prices orders are checked against after trades, the re-match after commands, the trail update order, brackets whose entry is rejected |
| spec85 | test_kit.stubs.identifiers.TestIdStubs: every member with no argument, a counter, a wrong argument; types, repr and str of the ids |
| spec86 | model.data.OptionGreeks: construction, the type of each field, repr, equality and hash, read-only fields, the argument errors; GreeksConvention; the option greeks subscription of actors and strategies (topic, handler, unsubscribe) |
| spec87 | persistence.catalog.ParquetDataCatalog: folders and file names of write_data, the refusals (unsorted, overlapping, touching intervals, an existing file), the reads with instrument / bar type / start / end filters, the order of equal timestamps across instruments, get_intervals, list_data_types, a second catalog on the same folder |
| spec88 | trailing stops per trigger type: the risk check without a trigger price (bid / ask, last trade), the trigger the venue gives at acceptance, MID_POINT refused, the fill of a buy whose trigger is already reached |
| spec89 | the portfolio analyzer after a run: the returns series (daily balance changes, or position returns within one day), the return, pnl and general statistics, the position snapshots |
| spec90 | the account state of a margin account around fills: balances and margins in each strategy handler, partial fills, a netting flip, a partly filled order when another order is accepted |

spec18 also covers the position id of bracket children and the signatures of `BacktestEngine.add_venue`, `add_data`
and `run`.

A probe that prints `SAME` matches the original line for line. The remaining differences of a run are listed in the
`.diff` files `compare.py` writes. Known differences (run of 21.12.2026, 83 of 89 probes the same): spec05 / spec07
list members that hand data to the original's Rust core (`from_pyo3`, `to_pyo3`, `capsule_from_list`,
`base_from_dict`), two test-kit providers of inverse crypto spreads, and the wording of one argument error; spec12 /
spec14 the signatures and docstrings of compiled classes; spec71 / spec74 two traceback frames of the original's
compiled actor.

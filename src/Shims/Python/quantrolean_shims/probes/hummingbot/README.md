# hummingbot probes

The QuantroLean package `hummingbot` (in `src/Shims/Python/hummingbot`) is QuantroLean's own code. Its behaviour was
derived black-box: the probes run the same scripts on an original hummingbot build and on the shim and compare what
comes out. The notes in the shim's modules name the rule they implement (for example `[HB-NO-TRADING-RULES]`,
`[HB-WIN-LONG32]`).

The original build folder (`--ref`) holds `src`, hummingbot's source distribution (dev-2.12.0) with its Cython
modules built in place, and `site`, the libraries it installs. The shim runs with that `site` as its libraries, so
the two runs differ in hummingbot only.

```
python imports_vs_reference.py --ref <build folder> --scripts <folder of scripts> [--out <folder>]
python corpus_vs_reference.py run --ref <build folder> --scripts <folder of scripts> [--modules <folder>]
                                  [--days 7] [--out <folder>] [--jobs 2] [name ...]
python corpus_vs_reference.py compare <reference runs folder> <shim runs folder>
```

| Probe | What it compares |
|---|---|
| imports_vs_reference | every hummingbot module and name the scripts import: whether it imports, and the exception type when it does not |
| corpus_vs_reference | each script through `quantrolean_shims/run_hummingbot.py` on both engines (paper exchange, backtest clock, the corpus 1-minute bars): status, per strategy class stage, fills, trades, net, end value, equity drawdown, the error, the tick and async error counts and the kinds of tick errors with their place; `compare` does the same for two folders of finished runs |

A data feed of the original that connects to an exchange (the Binance liquidations stream, an OKX feed) tries the
network on every retry and logs the refusal, because the worker's sandbox blocks sockets; the shim's feeds are offline
and log nothing (`[HB-OFFLINE-FEEDS]`). The number of those retries depends on how long each refused name lookup takes
on the machine, so `compare` lists such a script as "equal apart from the original's network tries" when everything
else is equal (`[NETWORK-TRIES]`).

On Windows the original's C++ order type keeps the creation time of a limit order in a 32-bit `long`
(`[HB-WIN-LONG32]`): a microsecond timestamp wraps, and a script that cancels orders by their age cancels every one
in the tick it placed it. `corpus_vs_reference.py` turns the same truncation on in the shim (`QL_HB_LONG32=1`) when
this machine's C long has 32 bits; without it the shim keeps the full value, as hummingbot does on Linux and macOS.

Measured 21.12.2026 on the collected scripts: imports 153 modules and 269 names, 0 differences.

Measured 21.12.2026 on the 352 collected scripts, each run on both engines (`compare`): 346 equal, 2 equal apart from
the original's network tries, 4 different:

- three copies of one volatility screener: the original's environment pins pandas-ta 0.4.71b0, whose `bbands` names
  its columns with both standard deviations (`BBB_200_2.0_2.0`), so the script's `BBB_200_2.0` raises a KeyError on
  every refresh (28 tick errors); QuantroLean's `pandas_ta` follows the 0.3.14b0 interface and finds the column. Both
  sides make no trade.
- one cross-exchange market maker on a gateway connector: the original fails in every tick on a missing application
  warning method, the shim on the connector having no data feed in a backtest. Both sides make no trade.

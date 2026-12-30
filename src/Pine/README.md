# Pine Script on QuantroLean

TradingView Pine Script strategies compiled to C# and run as Lean algorithms: backtests on the chart data TradingView
exports, parameter optimization with the QuantroLean optimizer and walk-forward optimization through WfoCore (the
shared walk-forward orchestrator of our cTrader and NinjaTrader tools). A sub-project of QuantroLean, MIT licensed,
written from scratch: it takes ideas from the open Pine implementations named below, but no code.

## Requirements

1. MIT license - everything in this folder, and nothing copied from a GPL/AGPL or source-available project.
2. It runs on top of QuantroLean: Lean does the portfolio, the orders, the data and the results; the Pine engine sits on
   it the way the NinjaShim host (`src/NinjaHost`) sits on it for NinjaScript strategies.
3. Our optimizer and our walk-forward optimizer drive it: every `input.*()` of a script is a parameter the optimizer can
   sweep, and the engine is a WfoCore host (`backtest` children with `--report-json`, `tools/PineLeanHost`).
4. It runs on data exported from TradingView: the chart's bars (TradingView help article 43000537255, "Export chart
   data", a CSV of what the chart shows, indicator plots included) and the strategy tester's trade list (help article
   43000613680, "Download" on the "List of Trades" tab). Both exports need a paid plan; on any plan the chart's bars
   come out of the Pine logs with `tools/TradingViewBarDump` (same bars, same header, no plot columns).
5. Roslyn is the back end: the compiler emits C#, Roslyn compiles it in memory, no hand-written IL.

## What TradingView-exact means here

A Pine strategy on this engine must produce the same trades as TradingView's strategy tester on the same bars, trade for
trade (time, price, quantity, signal), and the same per-bar values for every plotted series. Where TradingView's own
numbers are available (its exports) they are the reference; the engine is wrong until it matches them, and a construct
the engine cannot execute faithfully is refused at compile time with the file, line and column, never emitted as a
silent approximation. The rules TradingView follows are documented in its Pine manual (broker emulator, execution model,
type system); the open implementations below have measured many of them against TradingView logs, and their published
findings tell us where to look.

## Ideas taken from the open implementations (no code)

| Project | License | What it is | What we take |
|---|---|---|---|
| PineTS (LuxAlgo) | AGPL-3.0 / commercial | Pine to JavaScript transpiler + runtime, 0.13.x | Hand-written lexer with INDENT/DEDENT and TradingView's 4-column wrap rule; contextual keywords (`type`, `method`, `enum` are keywords only in declaration position); `if`/`switch`/loops as expressions lowered to functions; one state object per stateful call site; a `Series` that reads `na` before the first bar |
| pineforge (engine Apache-2.0, codegen source-available, corpus Apache-2.0) | see left | Pine v6 to C++ against a generic backtest kernel; 312 public probes with TradingView trade lists (431,607 trades) | Pipeline lexer -> parser -> support check -> analyzer (type inference, scopes, per-call-site TA bookkeeping) -> codegen; located diagnostics that refuse unsupported Pine before emitting; an inputs manifest for optimizers; per-call-site TA instances, user functions instantiated per call path when they hold state; `na` preserved at every int/float boundary; parity graded by diffing TradingView's `tv_trades.csv`; the corpus itself as a test set |
| OpenPineScript | GPL-3.0 | ANTLR grammars per Pine version (v1-v6), emitters per version, one shared runtime, broker emulator as a class | The grammar as a reference of the language's shape (statement vs expression, `while` is a statement, `switch` an expression, `once` and triple-quoted strings in v6); golden harnesses whose per-bar values are captured through TradingView's Pine Logs; the list of broker rules they verified against logs (FIFO closes, `process_orders_on_close`, exits re-armed per entry, v6 margin) |
| PyneCore / pyne papers | Apache-2.0 / AGPL-3.0 | Pine runtime in Python, ANTLR grammar, ASDL AST schema, six papers | The AST as a small ASDL-like schema; `var` lowered to a guarded initializer; history reads as `na`-safe indexing; incremental TA kernels (sliding sum, Wilder RMA, monotonic deques for highest/lowest) |

## Pipeline

```
 script.pine
    |  Lexer      words, numbers, strings, colors, operators; NewLine / Indent / Dedent from the indentation
    v
 tokens
    |  Parser     recursive descent, precedence climbing; every node keeps its line and column
    v
 syntax tree (QuantroLean.Pine.Syntax)
    |  Binder     scopes and declarations, types and qualifiers (const/input/simple/series), user functions and
    |             methods, UDTs and enums, the inputs manifest, one state slot per stateful call site
    v
 bound tree
    |  CodeGen    one C# class per script: fields for var/varip state and call-site state, OnBar(), user functions
    v             as methods with explicit state records, drawings and plots as data
 C# source  (kept next to the results when asked, for reading)
    |  Roslyn     CSharpCompilation in memory -> collectible AssemblyLoadContext; cached by SHA-256 of source + compiler
    v
 PineScript instance (a fresh one per run)
    |  Host       Lean algorithm (PineScriptAlgorithm) feeds bars, runs the broker emulator, mirrors fills to Lean
    v
 Lean results + trades CSV + report JSON (WfoCore schema)
```

### Front end: lexer and parser (`PineCompiler/Syntax`)

Hand-written in C#, no parser generator: no Java in the build, MIT-clean, and Pine's indentation and line-wrapping rules
live better in code than in a grammar file. The lexer applies TradingView's line rules: a tab is four columns; a line
whose indentation is not a multiple of four continues the line above; inside `( )` and `[ ]` a line break is white
space; a line that starts with an operator that cannot start a statement (`?`, `:`, `and`, `or`, comparisons, `*`, `/`,
`%`) or that follows a line ending in an operator, `=`, `:=` or `.` continues the line above. Blank and comment-only
lines carry no structure; `//@version=N` is read; other `//@...` lines are kept as annotations of the next statement.
A single-line string literal wraps the same way (deprecated on TradingView): the break and the indentation of the
wrapped line become one space and no line terminator is added, as the Pine manual specifies (Concepts / Strings).
Empty and white-space-only lines inside such a literal are accepted, as TradingView accepts them (its own published
scripts have them in wrapped tooltip texts); the manual does not say what they add to the value, and here they fold into
the wrap's single space - to be measured on TradingView before the runtime uses such a value in script logic.
Several statements may share one line, separated by commas (`fast = 12, slow = 26`), as TradingView's documentation
examples do - also as the one-line body of a function or switch case (`1 => a := 1, b := 2`), and a trailing comma
before the line break is tolerated, as TradingView tolerates it (published scripts have it).

The parser accepts the whole language surface of Pine v6 and the older versions whose syntax is a subset of it:

- declarations `[var|varip] [const|simple|series|input] [type] name = expr`, tuples `[a, b] = expr`, reassignment `:=`
  and the compound assignments, user functions (single-line and block bodies; a parameter name may be dotted,
  `is_newbar(timeframe.period) =>`, as a published script declares one), `method`, `type` with fields, `enum`,
  `import user/library/version as alias`, `export`;
- control structures as expressions: `if / else if / else`, `for ... to ... by`, `for ... in` (with `[index, value]`;
  the loop variable may carry a type, `for int i = 0 to 9`, or `var`, `for var j = a to b`, as a published script
  writes it), `while`, `switch` with and without a subject, `once`, `break`, `continue`;
- expressions with Pine's precedence (`[]` history, unary `+ - not`, `* / %`, `+ -`, comparisons, `== !=`, `and`,
  `or`, `?:`), calls with positional and named arguments, type arguments (`array.new<float>(0)`,
  `map.new<string, int>()`), member access, tuples in argument and return position, literals (int, float, string with
  escapes and the deprecated wrapped literal, triple-quoted strings, `#RRGGBB[AA]` colors, `true`/`false`). Strings
  follow the user manual (Concepts / Strings): `\n` and `\t` are the control characters, a backslash before any other
  character leaves that character and is dropped (the manual's `"\This..."` displays `This`), a triple-quoted
  (multiline) literal keeps every line break and indentation space, takes the same escapes and ends at the first
  unescaped triple delimiter; a backslash before a line break is refused (the manual does not describe it).

Contextual words (`to`, `by`, `in`, `as`, `type`, `method`, `enum`, `once`, the qualifiers and the type names) are
identifiers everywhere except in the position that gives them a meaning, as on TradingView (`syminfo.type`,
`string method = "x"`, `color.new`); `switch` is a name where neither a subject nor the end of the line follows it
(`switch = input(false)` in scripts written before the structure existed); `var` and `varip`, which came with Pine v4,
are names in a v1 to v3 script (`var = variance(value, len)`), where they still declare when a name follows them.

### Binder (`PineCompiler/Binding`, in)

Resolves every name to its declaration (globals, function locals and parameters, loop counters, UDT fields and
methods, enum members, built-ins), gives every expression its Pine type (`int`, `float`, `bool`, `string`, `color`,
UDTs, enums, `array<T>`, `matrix<T>`, `map<K, V>`, tuples, the drawing types) and qualifier (`const` < `input` <
`simple` < `series`), and checks every call against the built-in catalog or the user function it reaches. A finding is
reported with file, line and column; an erroneous expression gets the type `any`, accepted everywhere, so one mistake is
reported once. Pine v1 to v4 scripts are upgraded first and a script's library imports are linked in (both below);
a version above v6 is reported as unsupported.

Pine v1 to v4 scripts are first rewritten into the v5 tree by `Binding/LegacyUpgrader`, keeping their meaning, with
TradingView's migration guides to v3, v4 and v5 and the v4 User Manual as the evidence: the renames into the `ta`, `math`, `request`, `ticker` and
`str` namespaces (and of v3's bare constants into `color.*`, `plot.style_*`, `hline.style_*`, `dayofweek.*`,
`timeframe.*`, `syminfo.*`), `study()` to `indicator()`, the renamed parameters, `input()` split by its `type` (or
its default's type) with v4's positional orders, `offset(x, n)` as `x[n]`, `strategy.long` / `strategy.short` of v4 and the
`barmerge` constants as the bools they were (in v1 to v3 a direction is no bool: as `when` of an order `strategy.long` lets it go
and `strategy.short` holds it back, any other use as a value is reported as unsupported), and the v4 built-ins whose meaning v5 changed as `v4.*` helpers of the
catalog and the runtime (`v4.iff` evaluates both values, `v4.rsi` keeps the float-`y` overload, `v4.session` adds v4's
default days "23456", `v4.gaps` / `v4.lookahead` take a bool). Arguments that only choose how TradingView draws and
have no v5 form (an int `style`, `linktoseries` of `strategy()`) are dropped; what has no documented value (an int
`display`, an `input.*` type constant used as a value) is reported as unsupported. Nodes keep their line and column,
so every finding points into the original source. v1 is read as v2 (the guide to v3: v2 is fully backward-compatible
with v1); a v1/v2 `security()` without `lookahead` gets `barmerge.lookahead_on`, v2's default; a v1/v2 variable that
reads itself or a later declaration through history (`s = nz(s[1]) + close`, removed in v3) is rewritten the guide's
way, `s = na` before its first read and `s := nz(s[1]) + close` in place of the declaration, while a read of such a
variable's current value is refused (what v2 gave there is not documented); a bool operand of v1/v2 arithmetic is 1.0
or 0.0 (the guide: "true values to 1.0 and false to 0.0"); and a v1-v3 `x = na` without a type takes the type of the
values later assigned to it (the guide: initializing with na works "in some cases"; one that never gets a value of a
known type is refused). In v3/v4 the length of `rma()` and `ema()`, the occurrence of `valuewhen()` and an
int `y` of `rsi()` are stateful: the value of the first call is kept for good (v4 User Manual, "Expressions,
declarations and statements"); the upgrade calls `v4.rma`, `v4.ema`, `v4.valuewhen` and `v4.rsi`, which keep it. A
finding after a construct the upgrade could not carry over, and a name that is neither declared nor a built-in of the
script's version that the upgrade knows, are reported as unsupported, not as errors of the script.

Library imports are linked by `Binding/ImportLinker` before binding. Each `import <user>/<library>/<version> [as
<alias>]` is resolved from a library folder (`<user>/<library>/<version>.pine`, or `<user>/<library>.pine` for a copy
of unknown version), parsed, linked itself (libraries import libraries; an import cycle is refused) and copied into the
script under a prefix of its own, so two libraries' names never meet. Only the exported functions, types, enums and
constants and the declarations they reach are copied, never the library's demo code (plots, drawings, orders, other
globals): TradingView's "Libraries" page says that scripts importing a library "can access only the exported
components" and that all other code "is available only to the library itself". The imports are hoisted to the first
import, an import the script never uses is not linked, `alias.f()` / `alias.T` resolve to the copies and exported
methods keep their names (they are called on values); a library uses an import also when it only calls one of its
exported methods (`Trendoscope/Zigzag/10` imports `Trendoscope/arrays/2` without an alias for `.flush()`). Names follow what TradingView compiled in published code: a
called `alias.f()` reaches the library also where a local variable has the alias's name, `T.new()` is the type's
constructor also beside a variable named `T`, a called name is a function also beside a variable of that name, an
uncalled `alias.name` is the type where a type and a method share the name, and a library's own function named like a
built-in overloads it, so its calls with other arguments reach the built-in. A library is published, and so compiled, on its own in its own
Pine version, and v6 scripts that TradingView compiles import v5 libraries: the linker records every library's version
for its file, and the binder and the code generator apply that version's rules to the library's code (division,
`and` / `or`, `for` bounds, `timeframe.period`, the catalog's version-specific signatures). A library missing from the
folder or outside v5 and v6 is unsupported; a run on a copy of unknown version is reported as unverified (the version a
script names may differ from the copy).

The built-in catalog (`PineCompiler/Builtins`) holds TradingView's built-ins: `builtins.generated.txt`, generated by
`tools/PineBuiltinCatalog` from a machine-readable Pine v6 reference, and `builtins.manual.txt`, written by hand for
what the generated file cannot express (generic signatures such as `array.get<T>`, missing overloads, parameters and
types of one script version, the types of dynamic `request.*()` calls, built-ins newer than the source); every manual
entry names its evidence, a corpus script or the reference.

Rules the corpora forced, each with its evidence in the code comment:

- Names are visible after their declaration, top-down as TradingView reads a script; a function body sees the globals
  declared before the function. User functions are bound once per combination of argument types (an instance), and a
  function no call reaches is not bound (TradingView compiled published libraries whose uncalled exports would not
  type-check).
- Overloads of a user function: the one that takes the arguments with the fewest conversions wins (an int taken as a
  float costs 1, a number taken as a bool in v5 costs 2, a qualifier below the declared one costs the distance), the
  latest declared on a tie, the first declared when an argument is a bare `na`; a user function overloads a built-in of the
  same name without hiding it. `cond ? floats : ints` is a collection of floats, `cond ? ints : floats` an error. Both, and
  what `na` does in objects, maps and text, as PyneSys measured on TradingView; `tests/PineRuntime.GateTest/Language.cs`
  checks them.
- A script TradingView does not compile is refused here too where that was seen there: reserved names (`range`, `text`, `is` ...),
  a parameter that is assigned, a called or exported method that does not use its object, a function declared more than once that
  reads a global variable other than a constant, `x == na`, `na()` of a bool and a
  comparison of collections, boxes, tables, polylines and points in v6, `[a, b] = [1, 2]`, a tuple by `?:` or kept by `var`, a
  calculated default value, an object of the script's own type named like a namespace (`label`, `size`), two functions with the
  same parameter types, a collection of ints for one of floats in v6, constants out of their range, arguments of `input()` that
  went with v4, plots and `strategy.risk.*` in a local block. `Binding/ScriptRules.cs` and the binder name the source of each,
  `tests/PineRuntime.GateTest/Rules.cs` checks them together with neighbours that compile. Taken although TradingView refuses
  them: a wrapped line that is indented by a multiple of four, mistakes in a function that is never called, a v5 request in a
  local block (published), and in v5 a method that reads its object into something nobody reads.
- A bool that an `if` with a constant condition gives is refused where TradingView gives it a value that is neither true nor
  false: in v6 `a = if false` with `true` below and no `else` (there `a ? 1 : 0` is 1 and
  `a == false` false), in v5 any constant chosen so (there `p == q` of two of them changes when the script also asks `na(p)`), `a = if true` with `false` below included, unless `a` is
  declared as `bool`. The same for a function that ends in such an `if` and is called with a constant
  (measured, helenananaa/pine-compat-runtime, "constant bool" 32 and 34; `tests/PineRuntime.GateTest/Language.cs`).
- The arguments of a built-in are evaluated in the order of its parameters, however the call names them, in v1 to v4 in the
  order of the signature of that time (measured there for `strategy.close_all()` of v4). An argument by position after one by name does not compile. Texts in the place of
  `extend.*` and `alert.freq_*`, undefined points and default sizes of a negative equity stop the script with TradingView's
  messages, as measured there (`tests/PineRuntime.GateTest/Arguments.cs`).
- A reassignment raises a variable's qualifier to that of the value and of the conditions it depends on (enclosing
  `if`, `switch` and loop heads) from that point on; a `var` / `varip` variable from its declaration on, a variable
  reassigned in a loop from the start of the loop body. The script is bound again until no qualifier rises.
- A `for` counter is `float` only when the start or the step is; a float history offset is accepted (v5 and v6
  scripts TradingView compiles use one).
- `int / int` is an `int` that may hold a fraction (migration guide to v6, "Fractional division of constants"); only two
  const ints up to v5 divide to a whole number. Where a whole number is needed (a length, a history offset, an array
  index) the runtime truncates it toward zero, as TradingView does: PyneCore, which matches TradingView bar for bar on
  the scripts it publishes as verified, truncates the same way (`hull_suite` with length 55 calls `ta.wma(src, 27.5)`).
  A `ta.*` length that is `na` or below 1 after truncation stops the script with TradingView's runtime errors RE10003
  ("It must not be na") and RE10001 ("It must be > 0."), and `leftbars`/`rightbars` of `ta.pivothigh`/`ta.pivotlow` and
  the `occurrence` of `ta.valuewhen` below 0 with RE10001 ("It must be >= 0."): the texts of TradingView's chart banners
  (pine-tools `scripts/probes/re-class-runtime-errors`), the functions and parameters PyneCore `lib/ta.py` checks. An
  `na` count of those three is not measured and refused.
  The percentile functions, `ta.median` and `ta.mode` give `na` for an `na` length (measured by PyneSys). The ceiling
  of 5000 historical candles (RE10004) is one data point and not enforced.
- An array or a matrix holds at most 100,000 elements and a map 50,000 key-value pairs (user manual v6, Writing /
  Limitations, Collections); a script that would store more stops with a runtime error, as the manual's FAQ (Alerts,
  "Debug script errors") describes (`array.new`, `matrix.new`, `matrix.mult` and `matrix.kron` check the size before
  they allocate). TradingView's message is not recorded, so the text is the engine's (`PineLimits` in
  `PineRuntime/Core/Collections.cs`).
- `request.*()` calls are dynamic in v6 unless the declaration says `dynamic_requests = false`, and in v5 when it says
  `dynamic_requests = true`; dynamic calls take series symbols, timeframes and the other parameters the reference lists.

The binder's second part (`StateAnalyzer`) numbers the state every body keeps across bars, one layout for the global
code and one per user function instance: a slot for every call of a stateful built-in (every `ta.*()` function,
`math.sum`, `fixnan`, `timeframe.change`, every `request.*()` call), for every call of a user function instance that
holds state (the call site owns one record of the instance's layout, so a function reached through two call paths
keeps two), for every variable declared `var` / `varip` or read with the history operator (with the longest constant
offset, or dynamic when an offset is not constant; `max_bars_back()` raises it), for every history read of another
expression (`(a + b)[1]`), for every built-in series read with the history operator (one per name, global) and for
every `once` block. The `expression` argument of a `request.*()` call runs in the requested context, so its slots are
nested in the request's slot. It also builds the inputs manifest: every `input*()` call in source order with a unique
key (title, else the variable it is assigned to, else `input<N>`), its type, the default, `minval`, `maxval`, `step`,
`options`, `group`, `inline`, `tooltip` and `confirm`, folded from the constant arguments by `ConstantFolder` (literals,
operators, `?:`, constants never reassigned, `math.pi/phi/rphi/e`, `math.sqrt/abs/pow/max/min`); a default it cannot fold keeps its source
text (colors made by `color.new()` and dates made by `timestamp()` are evaluated by the generated code).

### Code generation and Roslyn (`PineCompiler/CodeGen`, in)

One C# class per script, a subclass of the runtime's `PineScript` (`Declare()` for the declaration statement, `OnBar()`
for the global scope, `EndBar()` for the history of built-in variables). Pine `int` and `float` are both `double` with
`NaN` as `na` (every int TradingView produces, `time` included, is exact in a double; the int-ness is tracked statically
for division and formatting), `bool` is `bool` (`na` is false; `PineBool` with `na` in a v1-v5 script that can tell the two apart,
below), `string` is `string` and `color` the `PineColor` struct,
objects are references with `null` as `na`. Operators go through small static helpers (`Op`) so that `na` propagates the
way TradingView propagates it (`na == na` is not true). A variable whose history is read is a `Series<T>`, in which a bar
its code did not run on holds the last value before it; the history of an expression (`(a + b)[1]`) moves on with every
run of its statement, also in a branch of `?:` or right of `and` that is not taken (`CSharpEmitter.Hoist`). `var` is a
guarded initializer; `if`/`switch`/loops in expression position run before the statement and leave their value in a
temporary; every stateful built-in call
site has its own `CallState` allocated with the instance. A `once` block keeps the bar its block ran on: it runs on the
first bar its condition (default true) is true and never after, as the reference describes for closed bars; its
condition is evaluated on every bar, one that calls a function is unsupported (whether TradingView still evaluates it
after the block ran is not documented), and a true condition again on the bar the block ran on (a `once` in a loop)
refuses the run. Built-ins are static methods of `P` named after the Pine name
(`ta.sma` is `P.ta_sma`), called with the catalog's parameter names; the generator finds them by reflection and reports
a built-in without a method as unsupported. A construct the generator cannot translate as TradingView executes it is
reported as unsupported with file, line and column (for example a collection of numbers passed where one of bools is
expected, whose element conversion is not measured yet). The C# text carries `#line` directives back to the Pine
source and goes to Roslyn (`CSharpCompilation`, in memory); the assembly is loaded into a collectible
`AssemblyLoadContext` and cached by the SHA-256 of the generator version and the source, so an optimizer running
hundreds of passes compiles once (`PineScriptCompiler.Compile`, `CompiledScript.Factory` makes a fresh instance per
run). A C# error is a fault of the generator, never of the script.

`request.security()` evaluates its expression in a child context: a new instance of the script on the bars of the
requested symbol and timeframe. They come from the run's feeds (`PineFeeds`: the chart's bars and any further bars the
host adds, other timeframes of the chart's symbol or other symbols): the feed of that symbol and timeframe, else built
from the feed of that symbol with the highest lower timeframe that builds it (intraday bars into any longer period whose
length they divide, daily bars into weeks and months); what no feed serves is refused. The chart's own symbol on an
intraday timeframe that is a multiple of an intraday chart's is always built from the chart's bars: on TradingView that
context starts with the chart's first bar, while a day, a week or a month has the symbol's whole history (measured by
PyneSys, PyneCore tests `t40_security`; checked by `tests/PineRuntime.GateTest/Requests.cs`).
An expression that changes an object of the script (an array, a map, a matrix, a `chart.point`, an object of a user type) is
evaluated by the calling script as well: TradingView shows the change there on every bar, whatever the requested timeframe.
`request.security_lower_tf()`
runs the same child and returns, per chart bar, the values of the requested bars inside it; a requested bar that reaches
over the end of a chart bar (2 minutes on a chart of 5) is refused. `request.earnings()`, `request.dividends()` and
`request.splits()` of the chart's own symbol are `na` where its type has none (crypto, forex, index, futures, cfd, bond,
economic; measured), and refused for any other.

What a child computes follows the user manual (Other timeframes and data): the call "duplicates all preceding code that
determines the assigned value" and "cannot copy any subsequent code following the call" ("Declared variables"; its
example requests `var int counter` on the chart's own context before `counter += 1` and gets 0 on every bar), and a call
in a conditional structure may "activate zero, one, or several times on each script execution" ("Dynamic requests").
So every call site's expression is a computation of its own, evaluated on every bar of the requested context with only
the code before the call that it depends on, also when the requested context is the chart's own. The binder's
`RequestFlow` finds that code per call site, a backward slice that errs on the side of "may": the requested expression;
assignments of the variables it reads with the conditions they run under; whole user functions with the arguments of
the calls in the slice, and of every call of a function that holds the call site the arguments of the parameters the
slice reads; the object store and
the strategy's state as one value each; a nested `request.*()` call in the slice with its other arguments and
conditions; and of the global statements only those up to the call's one (before it, for a call site evaluated apart).
A call site in the global scope whose
expression reads only global variables and holds no block is evaluated apart: the generator emits the expression as a
method of the script and calls it before the call's statement on every bar of a child made for it (`C.Evaluates`,
`C.Record`). Any other call site evaluates its expression where its call runs; a value of a bar on which it did not run
is refused (TradingView would have one), and so is a call site whose own statement writes what its slice reads after
the call; a call site in a user function is a request instance per call of the function ("each request.*() instance in
the code", section "Dynamic requests"), so each global call that reaches it is checked with its own slice (its own
arguments) against the code after it up to the last such call. Call sites whose slices do
not disturb each other and that name no different fixed targets share a child per target (a group of the
`RequestPlan` the generator emits; a child runs the slices of all its group's members, so a group of different targets
made each of its children run all of them); when their slices
evaluate other request call sites, the members and those call sites must all name one fixed target (a string literal,
`syminfo.tickerid`, `syminfo.ticker`, `timeframe.period`, or a global variable declared with an `input.*()` call and
never assigned again), since a daily request feeding a daily member and a weekly
request feeding a weekly member in one group would request each other without end. A child runs only
the global statements of its group's slices (`C.Runs(k)`, a statement as a whole and a user function with its whole
body, so everything they read is computed as in the whole script; a runtime error there is refused, since it may come
from code TradingView does not run in that context), records each member's expression under its call site
number (`CallState.Id`, the same in every instance because the state is created in the same order), whatever timeframe
the call's arguments name there (`timeframe.period` names the child's), and returns the expression's value in the
child for a request whose value reaches no member's expression instead of requesting another context (TradingView
evaluates nested requests only where "their expression arguments depend on" them, "Nested requests"; only code
TradingView does not run there reads that value, and an `na` would stop it); the parent reads the values with the `lookahead` and
`gaps` rules. The run test's `--evaluate-all-requests` gives every call site a child of its own that runs every global
statement up to its call and every request in it, and `--fingerprints` compares the two runs (that reference grows
with every earlier request call site, since each child evaluates all of them, so it serves scripts with a few of them).
A child may request a
timeframe below its own (the chart's daily bars inside a weekly child), and children nest up to four contexts deep. A
child is run once per run, target, group and depth, whichever context requests it (what it computes depends on nothing
else). The
run test adds feeds with `--feed <csv>` (the symbol in `<csv>.json`); `tools/PineFeeds` writes such feeds from
Binance's published kline files.

`calc_bars_count` limits what a script and its requested contexts calculate (`PineRuntime/Core/RequestWindows.cs`; measured
by PyneSys, PyneCore tests `t40_security`, and in helenananaa/pine-compat-runtime, `docs/evidence`; checked by
`tests/PineRuntime.GateTest/CalcBars.cs`). In the declaration it leaves
the script the chart's last N bars, and every requested context its own last `floor(N x chart timeframe / context timeframe)`
bars, at least one. A request on the chart's own symbol and timeframe with a count limits the whole script the same way, a
strategy too, wherever the call stands and even when it never runs; the largest count wins. A call that depends on
simple conditions alone (`if input.bool(true)`) limits nothing: TradingView treats it as a dynamic request; neither does one
whose result nothing reads (`Binding/RequestUse.cs`), one under `if false` or one inside another request's expression. The calls
are taken in their order, and one without a count asks for the bars the script is known to calculate at its place: after a
limiting call it changes nothing, before one it keeps the script, or its own feed, whole. All calls on one
feed read the same bars, those of the widest request; `request.security_lower_tf()`
with a count reads the last intrabars of the chart and limits the script only on the chart's own timeframe. In a v5 script with
`dynamic_requests = true` the first request that runs fixes the bars of its feed. The compiler sorts the call sites
(`Binding/RequestReach.cs`), and the runner learns their arguments before the run by executing the script on its first bar
and, if a call is still open, on its last one. Refused: a request that is not known then, a result that only reaches variables
nothing reads, a count in a script with a nested request of another feed, on Heikin Ashi or tick bars, and a request with a
count in a script with `indicator(timeframe=...)` (not measured).

`indicator(timeframe=...)` (and v4's `study(resolution=...)`) runs the whole script on bars of that timeframe and shows
its plots on the chart (`PineRuntime/Library/ScriptTimeframe.cs`). The reference says it "adds multi-timeframe
functionality to simple scripts", that it cannot be used with drawings, and of `timeframe_gaps` that a value "only
appears on a chart bar when the higher timeframe value becomes available, otherwise na is returned"; PyneSys measured
(PyneCore tests `t90_script_timeframe`) that the body runs once per bar of the script timeframe (bar_index, history and
the `ta.*` state advance per such bar), that `timeframe.period` and `timeframe.main_period` name the script timeframe,
and that a timeframe below the chart's shows the last of its bars inside the chart bar. So the script runs as a context
of its own on the bars of its timeframe (from the feeds, as for a request, cut to the chart's span), requests inside it
see the chart's bars and feeds, and each chart bar shows the value of the last script bar closed by its close, as a
request with `lookahead_off` reads it; with `timeframe_gaps` true (the default) a chart bar that closes no new script
bar shows `na`. The chart's own timeframe ("1D" on a D chart) is the plain run. Refused: a script with drawings (the
reference), a log or `alert()` call (where TradingView places them is not measured), and a timeframe no feed serves.

### Runtime library (`PineRuntime`, in)

`Series<T>`, `na` arithmetic, the `ta.*` kernels (`sar`, `vwap` per session, Wilder RMA, ...), `math.*`, `str.*` with TradingView's number formatting, `array.*`,
`matrix.*`, `map.*`, `color.*`, time and session functions on the exchange time zone (days, weeks, months and intraday
periods are cut at the start of the symbol's session: the Monday bar of a currency pair with the hours `1700-1700` opens
on Sunday at 17:00; periods of several days, weeks or months start anew each year, those of several days are refused for
symbols of an exchange, whose holidays a run does not know), drawings (`line`, `label`, `box`,
`table`, `polyline`, `linefill`) kept as data, `log.*`, `runtime.error`, and the strategy namespace: the broker emulator.
Numbers compare with TradingView's absolute tolerance of 1e-10, as PyneSys measured (PyneCore `core/pine_compare.py`):
values closer than that are equal (`0.1 + 0.2 == 0.3`), the boundary counts as equal, ints stay exact
(`G.Lt`/`Le`/`Gt`/`Ge`/`Eq`/`Ne` in `PineRuntime/Core/Generated.cs`); `bool()` of a number that is no constant
and a number as a condition (v1-v5) are false up to that distance from zero. In v6 a comparison with `na` is false. In v1-v5 it is
`na`, as is a bool compared with an `na` bool, a cross with an `na` source, `bool(na)`, an `if` without a value and the
history before the first bar, while conditions, `and`, `or` and `not` take `na` as false and never return it (read off
TradingView's chart exports, `tests/PineCompiler.RunTest/measured/exports_v5.pine`). Only a script that compares bools,
switches on one or hands one to `na()`, `nz()`, `str.tostring()` and the like can tell `na` from false: it is generated
with the three-state `PineBool` (`CSharpEmitter.TellsNaBools`), every other one with plain bools. A `for` loop whose end is `na` does not iterate (user manual v5
and v6, Loops: "the header's final counter value is na, which prevents iteration"); as measured in PyneCore
`core/pine_range.py`, the counter is compared with the end under the tolerance and not truncated (`for i = 0.0 to 0.3
by 0.1` runs 4 times), a step of 0 or below is a runtime error, an `na` step runs one iteration; an `na` start is
refused (not measured). A number plus a sum or a difference of series is added from left to right, parentheses or not
(`x + (a - b)` and `x += a - b` are `(x + a) - b`; `x - (a - b)` and a sum of constants keep their grouping), and an `na`
history offset is the current bar. A constant float expression is computed in full when the script compiles and embedded
once with 16 decimal places, below 0.001 exactly (`2.0 / 15` is `0.1333333333333333`, the quotient of two series
`0.13333333333333333`; `ConstantFolder.Embed`; the limit and the rounding of a tie by PyneSys, PyneCore
`transformers/const_fold.py`). Two cases differ from TradingView in the last digit: a function of the script called with
constants only is computed on the bar here, and so are the constant calls the folder does not know (`math.log`,
`math.exp`, `math.sin` ...). This and every rule below or in the sources that names the repository
Tealstreet/tealscript-oracle was read off TradingView's chart exports of that repository's scripts (BINANCE:BTCUSDT, 2 and
1 minutes, October 2026; facts only, neither code nor data of it is in this repository), each rule checked on every bar
of every script that shows it.

Where the reference shows a built-in's Pine equivalent, its comparisons have the tolerance of Pine's operators: `ta.dmi`
(from those exports) and `ta.sar` (PyneCore `lib/ta.py`), whose bars before are those its call ran on. A tuple without a
value (`request.security()` before the first requested bar has closed and in the gaps of `barmerge.gaps_on`, an `if`
without `else`) is `na` in every part.

The `ta.*` kernels on `na` values, from those exports: `math.sum`, `ta.sma`, `ta.range` and `ta.stoch` answer on an `na`
bar from the values before it, `ta.wma`, `ta.dev`, `ta.cci` and `ta.cum` are `na` there; `ta.rising` and `ta.falling`
count steps, and a step to or from an `na` is none; `ta.rci` has a ring whose place an `na` bar leaves as it is.
`ta.ema` keeps the length of its first call when the script passes one that changes.
`ta.highest`, `ta.lowest`, `ta.highestbars` and `ta.lowestbars` are computed as TradingView does since December 2026
(PyneCore `lib/ta.py`, commit e6c5e7644; 4490 of 4490 values of its export are the same bits here): the window is the last
`length` values that are not `na` which the call site received, of equal extremes the newest counts, and on an `na` bar
the window answers as it stands. TradingView changed this: in the exports of October 2026 the oldest of equal extremes
counts and an `na` empties the window, so six scripts of the oracle differ here on purpose.

`session.isfirstbar` and `session.islastbar` are true on the bar that holds the session's open or close: a day whose bar
there is missing has none, and the chart's first and last bar are nothing special (a US stock, BINANCE:BTCUSDT and
CAPITALCOM:EURUSD). A day that ends early is known only when the bars file names it (`early_closes` in its sidecar).

`math.sum`, `ta.sma`, `variance`, `stdev`, `vwma`, `cci`, `cmo`, `mfi` and `bb` share one rolling compensated sum, as
PyneSys describes TradingView's since October 2026 (PyneCore `core/rolling_sum.py`); the older exports differ from it in the last
digits. `linreg`, `alma` and `swma` give the same bits as every export.

Colors are four bytes (red, green, blue, opacity): the transparency reads back as a whole number, `color.new()` and
`color.rgb()` of constants cut their arguments otherwise than those of series, and `==` depends on the script's version
and on where a color comes from (`PineColor` in `PineRuntime/Core/Values.cs`). `math.random()` with a seed draws the
numbers of `java.util.Random`, every call its own sequence. The fraction of a drawing's x coordinate is cut, a vertical
line has no price, two lines have one linefill, and a position holds one table: another one made or moved there replaces
it, and its id is `na` from then on. A drawing over the script's limit stays until more than five
are over it, then all of them are deleted. The eigenvalues and eigenvectors of a matrix are calculated in the order and
with the signs of TradingView's (`PineRuntime/Library/Eigen.cs`: Householder reduction and implicit QL for a symmetric
matrix, Hessenberg reduction and QR for another one; of a complex pair the real part stands for both values and the two
vectors are the real and the imaginary part), the inverse and the pseudo-inverse in `PineRuntime/Library/MatrixInverse.cs`
(LU decomposition, singular values); all 28 matrices of eigenvalues and 35 of pseudo-inverses PyneSys measured on TradingView
(PyneCore `t08_matrix`) come out with every digit. `matrix.inv()` of a singular matrix stops the script, as do the
eigenvalues of an empty matrix or of one with an `na` element. `math.log`, `math.log10`, `math.pow`, `math.tan` and
`math.atan` are .NET's: their last binary digit can differ from TradingView's, which come from Java's.

A `ta.*` variable (`ta.obv`, `ta.vwap`, ...) is one series of the script, whatever branch reads it. In a function `ta.vwap`
and `ta.accdist` have a state per call site instead, and so has every such variable in an exported function (PyneSys,
BINANCE:BTCUSDT 30, PyneCore `t20_ta` tests 367 and 368): called on every bar it shows the script's series, otherwise
what its own calls have fed. Refused, as the values are not measured: the other variables (`ta.nvi`, `ta.obv`, `ta.pvi`,
`ta.pvt`, `ta.wad`) in an exported function that skips bars, and the history of a variable with such a state.

The `ta.*` kernels follow PyneSys' measurements where PyneCore `lib/ta.py` cites them
(`tests/PineRuntime.GateTest/Windows.cs`):
`crossover` and `crossunder` keep the relation of the last bar where both sources were defined, `cross` the last
relation that was not equal (all three exact, without the tolerance); `linreg` with a length that is no series keeps a
ring of length + 1 places by chart bar, with a series length the values of all bars, so the two differ in a branch that
skips bars; `rising`, `falling`, `cmo`, `mfi` and `rsi` apply the tolerance (an `rsi` side
within it is zero and saturates the result; an `mfi` change within it counts on neither side, an `na` change on both);
`ema` and `rma` skip an `na` bar whole; `variance`, `stdev` and `correlation` use the measured formulas with their
clamps at zero; `rci` ranks values within 1e-10 of a tie group's smallest member alike and correlates the ranks with
the bar offsets; `percentrank` counts a previous value within the tolerance above the current one;
`percentile_nearest_rank` and `percentile_linear_interpolation` keep the measured rolling machine (window and tolerant
rank order with `na` slots, an underfull window topped up from the source's history, one step per execution of the
call site, an `na` length gives `na`, the linear position `length * percentage / 100 + 0.5`). `math.round` and
`math.round_to_mintick` follow PyneCore `lib/math.py`: a precision of 0 or below rounds to an integer, a positive one
rounds only the fraction, a near tie is decided on the exact product with the tolerance, a mintick below 1 rounds the
fraction likewise and one from 1 up the whole number by `pricescale` and `minmove`; a fractional or `na` precision is refused (TradingView takes 10^-precision from its own
runtime's `pow`, which matched .NET's at every integral precision and differed at one of 1601 fractional ones in a
local JVM check). The `array.*` functions follow PyneCore `lib/array.py`: an `na` index reads `na` (`get`), changes
nothing (`set`, `remove` on a number array) or appends (`insert`); `remove` with an `na` index on a string or
user-defined-type array removes the head, on other element types it is refused; `slice` and `fill` take `na` bounds
as the array's ends and halt on bounds outside it (an inverted slice with TradingView's RE10044 text); a slice is a view
of its source over its index range as the user manual describes and its v6 table shows ("Slicing arrays"): its element
`i` is the source's element `from + i` whatever the source does, its changes are written into the source and an
insertion or removal widens or narrows the range; two `var` or `varip` variables or object fields that take one array share it
on that bar only and have one each from the next bar on (`PineOwners`, measured; a matrix or a map that two of them
took and that changes on a later bar is refused); in a v6 script a source that no longer covers the range
shows the elements it still has there and fills the slice again as it grows, while such a source in a v1 to v5 script
(the v5 manual describes an error) and an insertion into such a slice are refused at the slice's next use (not
measured); `sort` and `sort_indices` take an `na` number as the largest value (last ascending, first descending) and an
`na` string as `""`, the smallest; `binary_search_leftmost` of a value below every element is 0;
`includes`/`indexof`/`lastindexof` compare with the tolerance (an `na` or an infinity is never found); `percentrank` and `covariance` follow the measured rules. `ta.bbw` follows the reference of the script's version: in percent from v6 on (the v6
reference multiplies by 100, the v5 reference does not; PyneCore multiplies), `na` for a zero basis. The casts `int()`,
`float()`, `bool()` and `string()` take the types of the v6 reference (`int(true)` and `string(42)` are TradingView's
CE10123, as the pine-tools regression tests probed on TradingView record); a field declared twice in a `type` is
CE10186. An `na` literal whose type nothing determines (`matrix.trace(na)`, `array.from(na, na)` outside a place that
asks for numbers (`array.standardize(array.from(na, na, na))` has three `na` elements, measured), an argument of
`str.format`), a field given twice to `new()`, and a `str.match` pattern .NET cannot parse are refused
(not measured). An argument given twice (by position and by name, or twice by name) with two
different values is refused as well, except in a v5 `strategy()` given an argument twice by name: it takes the last
value (PyneSys' "Pyne in the Wild" report verified two such strategies trade by trade and bit-exact against TradingView,
"AI Volume Supertrend - Strategy [presentTrading]" and "Double AI Super Trend Trading - Strategy [PresentTrading]",
which pass `default_qty_type = strategy.cash` and then `default_qty_type = strategy.percent_of_equity`).
The v6 names newer than the generated catalog bind as the reference types them:
`aggressor_side` is `na` (refused on a tick chart, where TradingView knows the aggressor), `syminfo.main_tickerid` is
the chart's ticker also inside a requested context, `syminfo.current_contract` is `na` (refused on a continuous
futures symbol), `strategy.closedtrades.first_index` is 0 below the manual's trade limit of 9000 and a closed trade
that limit may have trimmed is refused (whether open trades count is not measured); `syminfo.isin`,
`runtime.calculation.mode` and every volume footprint call (`request.footprint()`, `footprint.*`, `volume_row.*`, also
called as methods, as the User Manual's "Methods" page lists them) are refused when they run, since no bars file carries
their data; a second `request.footprint()` call site is an error, as the reference allows one per script. `timestamp(dateString)` reads the reference's RFC 2822 and ISO 8601 forms and the readings PyneSys measured on TradingView (comments of PyneCore
`core/datetime.py`): month words by their first three letters ("Sept", "Janv"), leading words skipped, RFC 2822 zone
names in any case, an ISO time after a colon ("2021-01-13:05:00"), year and year-month, numeric dates month first
("03-04-2023" is 4 March), a zone ignored after a month name without a time; other forms are refused
(`PineRuntime/Library/DateString.cs`). The na string is `""`, as PyneSys measured on TradingView (PyneCore
`types/na.py`, `lib/string.py`): `na("")` is true, `na == ""`, and the `str.*` functions read an na argument as `""`
(`str.contains("abc", na)` is true); `str.substring`, `str.replace` and `str.split` follow the cases
measured there. Dates follow the measurements of the same source (`PineRuntime/Library/Dates.cs`): `timestamp()` has no
bound on the year, reads dates before 15 October 1582 in the Julian calendar and an `na` part as 0; the calendar fields
of an `na` time are those of the epoch (`year(na)` is 1970 in UTC), as `str.format_time(na)` is; `str.format_time()`
takes the letters and the zone names of Java's `SimpleDateFormat` and stops the script at any other unquoted letter;
`str.format()` writes dates in UTC, as the User Manual says. Refused, because not measured: a date before the change of
the calendar in a zone other than UTC or a fixed offset, the calendar fields of such a time, the name of a zone
missing in the measured list, and a time zone the system does not know. 

**`time()` and `time_close()`** `[TRADING-CALENDAR]`, `[SESSION-BARS]` (`PineRuntime/Core/Calendar.cs`,
`PineRuntime/Library/Sessions.cs`; measured on TradingView by PyneSys, PyneCore `tests/t01_lib/t02_session` and `t03_time`, and
by the author of pine-compat-runtime, `docs/evidence/strategy-library-20261010`; 231 of those calls are checked by
`tests/PineRuntime.GateTest/Sessions.cs`):

- A bar of a higher timeframe is one of the symbol's schedule, not of the run's bars: a day opens and closes with the
  symbol's session, on the day the clocks change after 23 or 25 hours; 4-hour bars count from the day's open by the time that
  passed and end with the day. A week or a month opens with its first weekday (a cryptocurrency's with its first day), bar or
  no bar; on a symbol of an exchange (every feed but CAPITALCOM, currency pairs, CFDs and cryptocurrencies, and those whose
  sidecar says `"holidays": false`) with its first day that has a bar. It closes on an intraday chart when the next one opens (EURUSD: Sunday 17:00), on a chart of days, weeks or
  months with its last session (Friday 17:00; a cryptocurrency's week on Sunday). `time_close` of a timeframe below the
  chart's is that bar's close (`"1"` on a 5-minute chart: one minute after the open), and on a chart of days, weeks or months
  any intraday timeframe answers for the first day of the chart bar.
- `bars_back` evaluates the call on the chart bar that many bars back, `na` while the chart has none there; a future one
  (-500 to -1) follows the schedule, over weekends but not over holidays. `timeframe_bars_back` then counts bars of the
  timeframe over the schedule, with TradingView's own landings at the turn of the year. Refused: several days back across the
  turn of the year, and on a symbol of an exchange a count of days over one without a bar (a holiday). Such a count beyond the
  run's bars is named among the run's unverified points, since the bars file knows no holidays.
- A session string does not pick bars of the timeframe, it replaces them. The chart bar is in the session when its open is.
  Intraday bars count from the session's open and the last one ends with it (`"0930-1600"` with `"60"`: 09:30, 10:30 ... 15:30 to
  16:00). `"D"` goes from the first open to the last close of the day, so `time("D", "0400-1900")` is 04:00 and never the chart bar's
  `time`; `"W"` and `"M"` open with their first session and are never `na`. Offsets count the session's bars; outside the
  session they start at the last bar of the session that closed, or at the first one of the next. Several days, weeks or
  months of a session are refused (not measured).
- The strings: sections joined by `|`, each `range[,range...][:days]`; a lone range runs every day (in v4 on weekdays), a section
  without days on the weekdays no other section names; endpoints are minute counts modulo a day; a run past midnight
  belongs to the day of its last minute; a malformed string stops the script. A string that does not start with a digit
  (`""`, `"regular"`, a time zone name) is the symbol's own session, its hours read in the time zone argument. `"extended"` on a
  chart of the regular hours is refused: the bars file does not carry them.
- In the nights the clocks change a session follows the readings measured there (`PineSessions.Run`).

Numbers become text as
TradingView's two formatters do (PyneCore `lib/string.py` and its tests `t05_string` 012, 013 and 018, measured by
PyneSys; `PineRuntime/Library/NumberText.cs`): both start from the shortest decimal that reads back as the same double,
never from 15 significant digits (`0.1 + 0.2` under twenty places is `0.30000000000000004`). `str.tostring` without a
format has ten optional decimals and is exponential from 1e21 on and up to 1e-21 (`1E21`, `1.2345678901E-25`); with a
mask it rounds those digits half up and never signs a zero result (`-0.001` with `#.##` is `0`; `#.0` drops a zero
integer part, `.5`); `format.mintick` rounds to whole ticks half away from zero, `format.percent` adds two decimals
and `%`, `format.volume` picks K, M, B or T; an array prints its elements with the same format, a matrix one line per
row. `str.format` and `log.*` read their pattern as Java's MessageFormat (quotes, nested braces, `{1}` written as it is
without an argument, an error for a placeholder whose number is not plain digits, as `{{0}}`); numbers are Java's
DecimalFormat: `{0}` and `{0,number}` are `#,##0.###`, ties are decided on the double's
exact value and go to the even digit (`2.675` with `#.##` is `2.67`), the sign stays on a zero result (`-0`); its
percent style is DecimalFormat's `#,##0%`, which multiplies by 100 (`1234.5` is `123,450%`, measured), and so an
unquoted `%` in a pattern multiplies the same way (`#.##%` of `0.125` is `12.5%`); the pattern keeps its leading space
(`{0, number, #.#}` prints one). An array argument prints as Java's list: a float element as Java's
`Double.toString` (`1.0`, `1.0E21`, `5.0E-4`, `-0.0`, `NaN`), an element of an `array<int>` as its digits, by the
argument's type (PyneCore `t05_string` test 018, measured; the generator marks an `array<int>` argument, since both are
doubles at run time). Refused, as not measured: `format.price` and `format.inherit` of a finite number, a mask mixing
required and optional decimals or ending in a bare point for `str.tostring`, `%` in a `str.tostring` mask, two `%` or
one only in the negative subpattern, `‰`, `¤` or an exponent in a pattern, a negative amount in the currency style, and
in an array argument of `str.format` an infinite or subnormal float element (TradingView's older Java prints other
digits for some subnormals) or an `na` int element. Every such case is checked by
`tests/PineCompiler.RunTest/measured/measured.pine` (`docs/TESTING.md`, step 12) or `tests/PineRuntime.GateTest`
(`Values.cs`, `Dates.cs`).

The emulator applies TradingView's rules, not Lean's fill models: a market order placed on bar N fills at bar N+1's open
(at bar N's close with `process_orders_on_close`), stop and limit orders are matched on the OHLC path of the bar (not on
the placing bar), gaps fill at the open, slippage in ticks, commission per order / per contract / percent,
`pyramiding`, OCA groups, FIFO closes, margin checks, the risk rules below and `calc_on_order_fills`, the script run
again after the fills inside a bar (below; `calc_on_every_tick` acts on realtime bars only). The rules PyneSys measured on TradingView (PyneCore `lib/strategy`, read for the rules only) are followed
where they apply: order prices go onto the tick grid (`_price_round`: a buy limit down, a buy stop up, an exit's target
away from the position and its stop toward it, a level within 1e-4 tick counting as on the tick), `trail_offset` is
truncated to whole ticks; `default_qty_type` cash / percent of equity sizes a market order at placement from the equity
at the close and the close pushed by the slippage, a stop or limit order at its fill from the money frozen at placement
(at the placement price when the open gapped through it): the money, rounded half up to 10 significant digits, less a
commission per order, divided by the cost of one contract, floored to whole lots of
`syminfo.root` (the bars sidecar's `root`, the ticker without it), `syminfo.mincontract` (its `mincontract`; without it a fractional quantity makes the run `unverified`).
The cost of one contract is the price on the tick grid times the point value; for percent-of-equity sizing a percent
commission comes on it, the sum rounded to 10 significant digits, or a commission per contract, unrounded. The rule is
the same for every account size (PyneSys: 39997 of 39997 entries within a unit of a lot boundary on CAPITALCOM:EURUSD
and BINANCE:BTCUSDT, 9e5 to 1.3e8 of equity). That the price is put on the tick grid is measured on charts whose prices
lie on it; on a chart whose prices do not (dividend-adjusted stocks) it follows from the emulator reading the bars on
the grid, which the fills there show. The exits (`Core/StrategyExits.cs`)
follow the order book PyneSys measured in 2026 (PyneCore's tests of `lib/strategy`; our own case of each rule is in
`tests/PineRuntime.GateTest/Fills.cs`): with the default `close_entries_rule="FIFO"` every closing order takes the oldest
trades, whichever entry it names, while its quantity comes off the entry it stands on; `strategy.exit` places one order
per filled entry (or one that waits for the pending entry), its `profit`, `loss` and `trail_points` counted from that
entry's own fill, and an entry that adds to the position gets its own from every call on its id; a call without
`from_entry` stands for every entry that fills until the position is flat or turns over. The exits of one entry take
first-come shares of its filled quantity (`qty_percent` floored to the lot, at least one lot; an exit without `qty` or
`qty_percent` takes the rest; an exit without a price holds its share and never fills), and an exit that has filled is
not placed again for that entry. A call that repeats price and quantity keeps the order's place in the queue, any other
goes to the back. The orders a price triggers together fill as one moment: at an open the market orders first, then
stops, then limits, each from the level nearest the open; an exit stop triggered with the stop of an entry closes what
that order left and opens the rest the other way under its own id. `strategy.close` is sized when it is called; in v6 the
closes of different statements add up, before it one per id stands. A limit order fills only where the price went
`backtest_fill_limits_assumption` ticks past it. Measured on the
pineforge corpus's TradingView lists (the probe named in each comment of `PineRuntime/Core/Strategy.cs`): a buy stop
on the open fills before a sell stop there; the walk goes on from the level an order triggered at, the slippage only
moves the fill; a stop-limit whose limit is marketable at its trigger fills at the trigger level without slippage; a
trail whose activation the issuing bar's close reached is armed there, and with offset 0 fills at the next open;
`strategy.close(immediately=true)` fills after the script at the close pushed by the slippage (the script reads the
position before it for the rest of the bar, PyneCore `settle_immediate_closes`); `strategy.close_all` closes the size it
saw when placed and places nothing while flat; an OCA group is the pair of name and type, and an `oca.reduce` fill
takes its quantity off the group's other orders; a stop or limit entry against the position reverses the size frozen
at placement (also when a market entry earlier on the bar made it nonzero); with `process_orders_on_close` the bar's
orders fill in a pass after the script, which does not see them on that bar (PyneCore `process_orders_at_close`; probe
cap-gatekeeper-intraday-risk-01: a stop exit placed once the position is open first acts on the bar after the entry's):
the market orders at the close pushed by the slippage, in the order placed, then the stop and limit entries the close
reached on their placing bar together with the stops, trailing stops and limits of the `strategy.exit` calls of the bar
that the close reached; `line`, `label` and `box` `delete()` only
removes the drawing from the chart; an explicit entry quantity below one lot is zero lots and still closes an
opposite position. When an entry or `strategy.order` turns over a short that opened at the same moment and price and
both waited together, the record names the long order as the entry whichever was placed first.

Margin (`Core/StrategyMargin.cs`; measured by PyneSys on TradingView in 2026, PyneCore's tests of `lib/strategy`
`t21_margin`; the recorded attempts and our own case of each rule are in `tests/PineRuntime.GateTest/MarginRules.cs`):
a `strategy.entry` is refused when it is placed if its quantity, with the position it adds to, cannot be margined at the
bar's close (a market entry's close pushed by the slippage) with the equity at the close, also when its fill price would
fit; a refused market entry against the position still closes it. From an equity of 1e9 ticks on (1e7 USD where the tick
is a cent, 1e4 USD where it is 0.00001) the check works on amounts of 10 significant digits: the raw equity must reach
the margin at the close rounded half up, and the position value at the execution price, moved by half of that price's own
ten-digit unit per contract (up when the price is not the double its whole ticks times the tick size give, down when it
is), floored, half a unit added, times the margin ratio (4697 of 4697 attempts on six markets). An entry filling at the
open (a market order or one the open gapped through) or at the close is rejected whole when the position it leaves
cannot be margined at its fill price, unless it reverses the bar-start position after a close earlier in the batch or
fits against the bar-start position; an add is judged against the account of its placement (the equity and the held
margin at that close, its own margin at the fill price; 16320 of 16320), and on a large account the equity rounded half
up is compared with the margin floored. `strategy.order` is judged at any fill that opens exposure. A market entry
against the position an earlier entry of the same open opened needs the margin of both. An entry refused at the open
against the position takes the market closes placed beside it with it and withdraws the position's exits: they do nothing
until the script calls them again or a margin call changes the position, where a stop already passed fills at once.
A position the equity no longer margins is cut by a margin call at the open, at both extremes and at the close: four
times the shortfall in lots, at the checkpoint's price pushed by the slippage (one contract when the shortfall is below a
lot), a one-lot call at the bar's first extreme deferred to the close when the close is short of margin too (stopping the
bar's walk), and a second stage at the bar's next checkpoint. On a large account the call fires once the equity is below
the margin rounded half up to 10 digits, and from a margin of 1e10 ticks the shortfall is that rounded margin less the
equity truncated to a tick; below it the requirement is rounded so only when one lot is worth less than one unit of the
currency (pineforge engine `source_margin_money`; it reproduces the margin call of the probe
anomaly-equity-mirror-strategy-equity-01, a long of all the equity 0.00013 above its margin). By default a margin call
takes the oldest trades; under `close_entries_rule="ANY"` its quantity comes off every open trade, and off every trade
the position opens later at that trade's first checkpoint. Refused, because it is not measured: a stop or limit entry
against the position that the check of a large account refuses to open, one that resolves to no quantity at its fill, a
margin call on a lower-timeframe bar of the bar magnifier or with `calc_on_order_fills`, and a deferred call while a
trailing exit is placed (TradingView still fills the trail on the closing leg).

A number setting of `strategy()` given as `na` (`pyramiding`, `default_qty_value`, `initial_capital`, `slippage`,
`commission_value`, `backtest_fill_limits_assumption`) is refused: TradingView's handling is not measured, and the
pineforge probe `control_na_declarations` carries only that engine's own expectation. A default-sized stop or limit
order whose `oca.reduce` reductions exceed its money-sized part has the rest taken off the reversal it froze (PyneSys
measured on BINANCE:ETHUSDT.P 15m).

Risk rules (PyneCore `lib/strategy`, checked on the pineforge lists named in `Strategy.cs`): `strategy.risk.max_position_size` cuts an entry or `strategy.order` at its fill
to the room left and drops it when there is none (cutting an order against the position is refused);
`strategy.risk.max_intraday_filled_orders` counts the filled orders of the exchange's calendar day of the bar's open (a
reversal is one order): the fill that reaches the limit cancels every order, closes the position at its own price (as
a separate trade, "Close Position (Max number of filled orders in one day)") and no order is placed or filled for the
rest of the day (385 of 385 capped days of cap-max-intraday-filled-orders-isolate-01; a session over midnight and the
bar magnifier with it are refused); `strategy.risk.max_drawdown` (below the realized peak),
`strategy.risk.max_intraday_loss` (below the equity at the previous day's last close, the day's anchor) and
`strategy.risk.max_cons_loss_days` (days whose equity at the last close is below the previous day's) are refused at the
first point where a wider test than TradingView's can reach the limit (their halts are not implemented): before every
close of trades, after every fill and at every bar's end, with the position marked at the bar's worse extreme, so a run
that never reaches them is exact; a limit of zero or below and, for the two daily rules, a session over midnight are
refused. `strategy.equity`,
`strategy.netprofit`, `strategy.closedtrades.*` and the rest are read from the emulator's ledgers, kept as PyneSys
measured them: every booked fill price is on the tick grid (`floor(price / mintick + 0.5) * mintick`); a commission is
booked once per order over the order's quantity and rounded half up to ten significant digits (a percent rate is the
exact decimal price times the percent), an order of several fills (a reversal, an exit of several trades) splits it by
the fills' exact lot counts, a partial close realizes its share of the entry fee on the same grid
(`PineRuntime/Core/Cash.cs`), and a closed trade's two fees come off its gross result one at a time; `netprofit` is the
closed gross profit less the gross loss and the open trades' entry fees, `openprofit` the position marked at the close
on the tick grid against `position_avg_price` (the open trades' cost over the position size); `max_drawdown` runs from
the highest realized equity (at least the initial capital) down to the realized equity with every open trade marked
at the bar's adverse extreme against the average price, `max_runup` from the lowest equity at an entry fill up to the
favorable marks, each percent of the excursion's higher end; a closed trade's percentages are of its entry cost
including the entry fee. Turn of the Month on TradingView's BATS:SPY 1D (405 trades) reproduces every trade and all
42 lines of its Pine logs (net profit, maximum drawdown and sums of squares of the daily results to the last
digit). The pineforge
corpus's TradingView trade lists check the emulator trade for trade (`tools/PineParity/pineforge_parity.py`,
`docs/TESTING.md`, step 12).

`strategy(calc_on_order_fills=true)` runs the script again after the fills inside a bar, as PyneSys measured it
(PyneCore `core/script_runner` `_coof_loop`, `lib/strategy` `process_orders`; `PineRunner.Execute`,
`StrategyEngine.ProcessPass`). The bar's path has four points: the open, the extreme nearer to it, the other extreme
and the close. When the walk from the open fills something, it stops at the point of that fill and the script runs
there, from its state at the bar's start, seeing the whole bar's open, high, low, close and volume (TradingView's
measured behaviour, PyneCore `compatibility.md`), while the strategy marks its position at that point
(`strategy.openprofit`, `strategy.equity`, and the sizing and margin check of an order the run places; PyneCore
`_mark_to_last_fill`); its market orders fill at that point, and the walk goes on from there and stops again at the next
point that fills. Each further run stands at least one point further on, and a fill on the leg to the close runs
nothing more, so a bar runs at most four times. Before the bar's definitive run the script's state goes back to the
bar's start: every `var` variable, call-site state and history value, every drawing and `alertcondition()` hit of the
repeated runs (`PineRuntime/Core/StateSnapshot.cs`); a `varip` variable or field keeps what each run wrote. The
broker emulator keeps what the repeated runs did. Checked: TradingView's 270 trades of PyneCore's probe of this walk
(CAPITALCOM:BTCUSD 30, PyneCore `tests/data/coof_stepwise_*`) and the 541 of the pineforge probe
bracket-rivet-calc-on-fill-01 are reproduced trade for trade, and PyneCore's checks of the rollback (var and varip,
drawings), of a reversal the fill's own run places (a short round trip) and of a partial close hold
(`tests/PineCompiler.RunTest/measured/order_fills.pine`, `docs/TESTING.md`, step 12). Refused, since not measured: the
bar magnifier with it, a margin call or its deferral, `log.*()` and `math.random()` in a repeated run, a fill in a
requested context; an `alert()` of a repeated run (TradingView fires no alert on a historical bar) is kept in the
run's record and marked.

The bar magnifier (`strategy(use_bar_magnifier=true)`, `PineRuntime/Core/Magnifier.cs`) walks each chart bar's bars of
the lower timeframe from TradingView's Help Center table ("What is bar magnifier backtesting mode": 15 to 29 minutes
use 2 minutes, 60 uses 10, 1D uses 60, ...), built from a feed of the chart's symbol and refused without one. A
lower-timeframe bar belongs to the chart bar its last instant falls into (TradingView's list of the pineforge probe
barstate-isconfirmed-magnifier-on-01a: the excursions of 867 of 876 trades are the extremes of the 2-minute bars
assigned that way, the other 9 one cent wider, against 717 by the first minute). A chart bar is walked as: the market
orders, the margin check and the gaps at the chart bar's open, as without the magnifier; then the stop, limit and
trailing orders on each lower-timeframe bar along its own assumed path, a stop or limit beyond its open filling there
(PyneCore's leg start clamp); last the chart bar's close as a point, a stop or limit beyond it filling at the close (a
bar opening on the hour or the half hour ends a minute after its last 2-minute bar). The five magnified probes of the
corpus pair every trade exactly. A requested context runs the strategy without the magnifier and a strategy value read
there is refused (whether TradingView magnifies a requested context is not measured). A margin call on a
lower-timeframe bar is refused (not measured), and so is a run of
more lower-timeframe bars than TradingView is measured to magnify (286,500: the probes prove the magnifier from the
chart bar of 2025-04-01 02:15 UTC to the end of their lists; the Help Center names a cap of 200,000). PineMatrix's
`--magnify`, and `--assume` for a script that asks for the magnifier itself, use a coarse one: without bars of the
table's timeframe the finest feed below the chart's, and the assumed path for a chart bar that has none.

### Lean host (`PineHost`, `PineLauncher`)

`PineScriptAlgorithm : QCAlgorithm` (`src/Pine/PineHost`), configured like the NinjaShim host through Lean's
`parameters`: `script`, `bars` (the chart's bars; the symbol from the sidecar JSON, else `ticker` and `prefix`),
`feeds` and `libraries` (separated by `;`), `any-library-version`, `start` and `end` (`yyyy-MM-dd`, a window of the
chart's bars, as for the windows of an optimization or walk-forward), `time-limit` (seconds of CPU time of the run's
thread), `sizes-proportional` (whether the
script's order sizes grow with the equity, which decides Calmar's drawdown: on the start balance in percent, else in
currency; default `true` for `default_qty_type=strategy.percent_of_equity`) and `input:<key>` for each input (the
inputs manifest's key: an unknown key stops the run; a value of the wrong type stops it, one outside the input's range
or options is logged as `[UNVERIFIED]`) or `input-<N>` (the N-th input in source order: a name without `:`, `,` or
spaces, which Lean's `--parameters` option splits on, `Configuration/ApplicationParser.cs`, so the optimizer passes
inputs this way; an input set both ways stops the run), and `report-json`, a file the run's result is written to as
Quantrosoft's backtest report (`PineHost/PineReport.cs`: `main`, `tradeStatistics` with `equityRatios`, `equity` with
the drawdowns and the equity per bar, `parameters` as `input-<N>`, `history.items` with every closed trade,
`positions`; with TdsCommons also the daily equity P&L `equityRatios.periods.daily`), the report WfoCore reads from a
walk-forward child. Initialize compiles the script and runs it with TradingView's
broker emulator over the chart's bars; Lean then gets the same bars as custom data (`TradingViewBar`, a point-in-time
value at the bar's close with the open time as a property: Lean rounds the time of a bar with a span down to the span in the
exchange time zone, `Engine/DataFeeds/SubscriptionData.cs` in Lean 2.5.18356, which shifts session bars) and, at the
end of each bar, every fill the emulator made in it as a market order tagged `pine-fill <n>` (Lean's lot size is
10^-s, s the most decimals of a fill's quantity, so Lean takes every quantity whole). A mirror fill model fills
it at the emulator's price and a mirror fee model charges the emulator's commission, so Lean's portfolio, cash, equity
curve, orders and statistics are the emulator's (Lean's buying power and margin calls are switched off: the emulator
applies TradingView's own margin rules). After every bar the host checks the bar index, the bar's times, Lean's
position against the emulator's and Lean's equity against the emulator's equity at the close (relative tolerance
1e-6); a difference stops the run. The equity drawdown is measured by the host on the emulator's intrabar path (open,
the nearer extreme, the other extreme, close: `StrategyEngine.EquityPath`), in account currency, in % of the high and
in % of the start equity, and the emulator's trade list is written next to Lean's results as
`<script>-<ticker>-trades.csv` (with the entry and exit comments). `src/Pine/PineLauncher` is the Lean launcher
(`QuantroLeanLauncher.Pine`) with `config.json` set to the example `src/Pine/examples/sma_cross.pine` on a chart
exported with `tools/TradingViewBarDump` into `data/tradingview/` (data, not committed); Lean reads its market-hours
and symbol-properties databases from the same `data/` folder, put there once by `tools/SampleData`.

Calmar, Sharpe and Sortino are computed by CoFu and the goal fitness by QuantroFitness, from Quantrosoft's TdsCommons
library (`CoFu.Ratios.cs`, `EquityDrawdownWatermark.cs`, `EquityDrawdownWatermark.Ratios.cs`, `QuantroFitness.cs`):
the host does not reimplement them. Those files are in this repository at `src/Lib/TdsCommons` (MIT);
`PineHost.csproj` links them at build time from the MSBuild property `TdsCommonsDir` (default `src/Lib/TdsCommons/`
of this repository) and the build prints whether it found them. The equity samples are the emulator's intrabar path; Calmar is the net profit
per year over the equity drawdown on the start balance, Sharpe and Sortino come from the daily equity P&L (Monday to
Friday, cuts at 17:00 New York, a year of 260.89 trading days), and the goal fitness is the evenness of the closed
trades' balance curve (Pearson r against time, the better of linear and logarithmic) plus smaller, saturating terms
for Calmar and the winning trades per month (`QuantroFitness.GoalFitness`). They are logged and set as Lean summary
statistics `CoFu Calmar`, `CoFu Sharpe`, `CoFu Sortino`, `Evenness`, `Winners Per Month` and `Goal Fitness`; a run
with fewer than one closed trade per month of its trading days gets no goal fitness (left out, so an optimizer does
not rank it), and a value that is not defined is left out rather than set. Without TdsCommons the host builds and runs the same and logs that these figures are not available.

QuantroLean's optimizer drives the Pine launcher like any Lean launcher: `src/Pine/examples/optimizer/config.json`
searches the two inputs of `sma_cross.pine` (`input-1`, `input-2`) for the highest `Statistics.Goal Fitness`, two
backtests at a time; run the optimizer from that folder (it reads `config.json` from the current folder):

    cd src/Pine/examples/optimizer
    ../../../Lean/QuantroLeanOptimizer/bin/Debug/QuantConnect.Optimizer.Launcher

A target or constraint names its statistic with the full path `Statistics.<name>`: Lean reads the criterion from the
configuration through `Objective`'s parameterless constructor, which does not add the `Statistics.` prefix (Lean
2.5.18356), so `Goal Fitness` alone is looked up at the top of the result, never found, and the optimization ends
with "Result was not reached". Next for the host: `calc_on_every_tick` with intrabar data.

### TradingView data

The chart export (`time, open, high, low, close, Volume` and one column per plotted series) becomes a Lean custom data
type read bar by bar, values untouched (no scaling, no rounding), with the chart's time zone given on the command line
or in a sidecar JSON; the extra plot columns are not data for the strategy but the reference for the per-bar
verification. The trade list export is the reference for the trade-by-trade verification. Lean's own data (Dukascopy
ticks, the sample data, our downloaders) can feed the same engine, with the per-bar values then unverified against
TradingView. Without the paid export, `tools/TradingViewBarDump` delivers the same bars through the Pine logs (`time`
as UNIX seconds UTC; the reader accepts the ISO-8601 form of the export as well), and the per-bar reference comes from
golden Pine-logs captures of the script's own values instead of the export's plot columns.

### Optimizer and walk-forward (`tools/PineLeanHost`)

`tools/PineLeanHost` (its `README.md` has every option) is a console host with two commands.
`PineLeanHost backtest --script=<file.pine> --bars=<chart.csv> [--input-<N>=<value> ...] --start=<day> --end=<day>
--report-json=<file>` runs one backtest through the Pine launcher: the launcher's `config.json` with this run's
parameters and its own results folder (`<report>.lean`), so backtests run side by side, and the host's report as the
result. `PineLeanHost wfo` is WfoCore's walk-forward with the tool as its `IWfoHost`: identity keys `script` and
`bars`, the parameters `input-<N>` with the defaults of the inputs manifest as base values, the equity drawdown read
from the report (no print log), and every pass a `backtest` child (`--opt-engine=backtest`: WfoCore's own grid or
genetic optimizer searches the `--opt` space), so it runs the same walk-forward as `ctrader-cli wfo` and `Nt8Cli wfo`.
WfoCore is Quantrosoft's walk-forward library, in this repository at `src/Lib/WfoCore` (MIT): `PineLeanHost.csproj`
references it at build time (`WfoCoreDir`, default `src/Lib/WfoCore/`), else `wfo` reports that it is not available.
Each window's chosen set becomes a file (`IWfoConfigWriter`, `PineWfoHost.ConfigWriter.cs`): the launcher's
`config.json` with that set and absolute paths, `w<NN>_winner.json`, runnable from any folder with
`QuantroLeanLauncher.Pine --config <file>`, next to WfoCore's provenance sidecar. Built with Quantrosoft's TdsCommons
(`TdsCommonsDir`, default `src/Lib/TdsCommons/`, linked, never copied), the host keeps the trial ledger (`IWfoTrialLedger`, `PineWfoHost.Ledger.cs`,
TdsCommons `OosTrialLedger`): every evaluated set and the stitched test path are rows of the script's ledger, and
`wfo_summary.json` gets `overfit` from TdsCommons CoFu (trials, Sharpe variance, expected maximum Sharpe, probabilistic
and Deflated Sharpe ratio, minimum track record length; the probability of backtest overfitting is not computed).

Runtime errors: where TradingView stops a script, the run stops on the same bar with TradingView's text. Read off the
scripts of Tealstreet/tealscript-oracle that ended in one, and checked case by case by `tests/PineRuntime.GateTest`
(`Stops.cs`): a history offset below 0 or above 10,000 (a fraction is cut first; v5 and v6), an x coordinate of a drawing
more than 500 bars after the chart's last bar or more than 10,000 bars before the current one (`xloc.bar_index`), a
percentile's percentage outside 0 to 100 (from the first bar on, also while the window fills), a negative table size,
label size or `str.repeat` count, a table cell outside the table, merged cells from the lower right corner, an unclosed
placeholder of `str.format`, a number format for a collection, a negative array index up to v5, `array.covariance` of
arrays of different sizes, an unknown type of `ta.pivot_point_levels`, a map of more than 50,000 pairs, `bars_back`
outside -500 to 5000, and a change of an array the script got with the history operator (`a[1]`; a copy can be changed).

The history of a collection or an object (measured on TradingView by PyneSys, CAPITALCOM:EURUSD 1D, PyneCore
`test_182_collection_series_history`; checked by `tests/PineRuntime.GateTest/History.cs`): `x[1]` of an array, a matrix or
a map is the collection as it was when the previous bar closed, a shallow copy whose elements stay shared, also for an
alias taken before the bar's last change, a function's result (`f()[1]`) and a function's parameter. The history of an
object of a user-defined type is the object itself with the fields it has now, that of a drawing the drawing, as published
scripts use it (`(line[1]).delete()`). An array got from the history cannot be changed (above); whether a matrix or a map
can is not measured, and here it can. Refused: a state older than the last 20 million elements the copies of one variable
hold, and the state on a bar on which the code that sets the variable did not run while the collection changed.

## Verification

1. Parser: every `.pine` file of the pineforge corpus (320 files) and every TradingView documentation example that is
   Pine code (761 of the 768 collected by OpenPineScript) parses (`tests/PineCompiler.ParseTest`); a parse error names
   file, line and column. On top, every script `tools/PineCorpus` collects (published TradingView scripts, Hugging Face
   datasets, public GitHub repositories) is parsed and reported per source; a failure in a published script is a parser
   gap and gets fixed.
2. Binder: every published TradingView script, every pineforge strategy and every documentation example binds without
   an error, except the documentation examples that TradingView shows as compilation errors, which must be rejected
   (`tests/PineCompiler.BindTest`, `--expect-error`). These scripts compiled on TradingView, so an error on one of them
   is a gap of the catalog or the binder and gets fixed, with the script as the evidence in the code comment.
3. Per-bar values: a script's plots against the plot columns of TradingView's chart export, bar by bar, with an absolute
   and a relative tolerance, failing when fewer bars were compared than the chart has.
4. Trades: the trade list against TradingView's "List of Trades" export, trade by trade (number, type, time, signal,
   price, quantity, net P&L, commission).
5. Regression: the pineforge corpus probes (strategy, inputs, TradingView trade list on the corpus feed) as a batch.
6. Indicators: golden per-bar logs of the `ta.*` functions captured through TradingView's Pine Logs.

Every statistic the host reports carries Calmar, Sharpe and Sortino on the equity including open positions.

## Layout

| Path | Content |
|---|---|
| `src/Pine/README.md` | this document |
| `src/Pine/PineCompiler` | `QuantroLean.Pine.Compiler`: lexer, parser, syntax tree, built-in catalog, binder with state layouts and inputs manifest, C# code generator and Roslyn driver (`CodeGen`) |
| `src/Pine/PineRuntime` | `QuantroLean.Pine.Runtime`: values and series, bars and context, built-ins (`Library/`), broker emulator, script runner and `request.security` contexts |
| `src/Pine/PineHost` | `QuantroLean.Pine.Host`: the Lean algorithm (`PineScriptAlgorithm`) and the TradingView bar type |
| `src/Pine/PineLauncher` | `QuantroLeanLauncher.Pine`: the Lean launcher for the host, with its `config.json` |
| `src/Pine/examples` | example strategies for the host |
| `tools/PineLeanHost` | console host: a backtest with Quantrosoft's report, and the walk-forward (WfoCore `IWfoHost`) |
| `tools/PineFeeds` | bars feeds for the run test and the host from published exchange data (Binance klines), with the symbol in a JSON next to the CSV |
| `tools/TradingViewBarDump` | a chart's bars out of the Pine logs on any TradingView plan: indicator, panel collector, CSV converter |
| `tools/PineCorpus` | collects every freely obtainable Pine script (GitHub, Hugging Face) into a working folder, de-duplicates it and reports the parse test per source |
| `tools/PineMatrix` | many scripts over many charts: one compile per script, one JSON line per run, compressed trades, a look-ahead check |
| `tools/PineBuiltinCatalog` | generates the binder's built-in catalog from a machine-readable Pine v6 reference and compares it with a newer one |
| `tests/PineCompiler.ParseTest` | parses every `.pine` file under the given paths; exit code 0 = all parsed |
| `tests/PineCompiler.BindTest` | parses and binds every `.pine` file under the given paths and groups the findings; exit code 0 = no unexpected error |
| `tests/PineCompiler.RunTest` | compiles every `.pine` file under the given paths with Roslyn and runs it on a bar CSV; groups the findings per class; exit code 0 = no generator fault and no crash |
| `tests/PineRuntime.GateTest` | checks the broker emulator's sizing and margin rules, exits and fills and the rules of the language against what PyneSys measured on TradingView, `time()` and `time_close()` with sessions and offsets against values measured there, and the trading days of sessions over midnight against the user manual; exit code 0 = every case as measured |

## Status

- Front end: lexer, parser and syntax tree are in. `tests/PineCompiler.ParseTest` parses all 320 strategies of the
  pineforge corpus and 761 of the 768 TradingView documentation examples collected by OpenPineScript; the 7 remaining
  files are documentation extracts that are not complete Pine code and are skipped by name (command, names and expected
  output in `docs/TESTING.md`, step 10).
- Corpus (08.12.2026, `tools/PineCorpus`): 13,624 unique scripts from five Hugging Face datasets and the two corpora
  above, 13,602 parse; all 7,013 published TradingView scripts of `mrmegatelo/PineScripts-Permissive` parse. The 22
  others are not valid Pine: 19 synthetic training scripts (among them prose, `class`, `import` of file paths, template
  variables, `a = B = expr`), one documentation text and two v1 scripts whose line breaks were lost in the scrape
  (OpenPineScript records TradingView refusing one of them). The public GitHub repositories are being added.
- First chart data set in hand: 8522 daily SPY bars (1993-01-29 to 2026-12-07, dividend-adjusted) taken out of the
  Pine logs with `tools/TradingViewBarDump` on 08.12.2026, with the strategy's own trades and daily equity captured the
  same way; kept outside the repository (test data is never committed).
- Binder, first part (08.12.2026): names, types, qualifiers and calls are checked against the catalog (460 functions,
  486 overloads, 390 variables and constants). `tests/PineCompiler.BindTest` binds without an error 5,020 of the 7,019
  files of `mrmegatelo/PineScripts-Permissive` - every one in Pine v5/v6 without a library import; of the other 1,999,
  1,216 are v1-v4 and 783 import a library, which the binder did not support then (third part below) - all 320 pineforge strategies, and
  549 of the 558 v5/v6 documentation examples without a library import; the other 9 are the examples TradingView's
  documentation shows as compilation errors, and the binder rejects them (commands and expected output in
  `docs/TESTING.md`, step 11).
- Binder, second part (08.12.2026): state layouts and inputs manifest. Over the same three corpora the bind test finds
  72,943 / 674 / 348 inputs, of which 3 published ones have a default the folder cannot reduce (`math.round(20, 0)`
  twice, `string("COINBASE:BTCUSD")`; colors and `input.time` not counted), and 127,909 / 1,336 / 1,168 state slots
  (`--state` prints them per script).
- Runtime library (08.12.2026, `src/Pine/PineRuntime`): values, `Series<T>`,
  bars and timeframes, the context with every built-in variable, `math.*`, `str.*`, `color.*`, time functions, `ta.*`
  functions and variables, `array.*`, `map.*`, `matrix.*`, drawings, plots, the declaration statements, the
  `strategy.*` namespace with the broker emulator, the script runner, `request.security()` and
  `request.security_lower_tf()` on the run's feeds (the chart's bars and further feeds of other timeframes or symbols,
  higher timeframes built from them, Heikin Ashi, the whole script run in a child context). Every semantic
  that is not documented in the reference
  manual names its evidence or says it is not measured yet; data a run does not have (a symbol or lower timeframe
  without a feed, fundamentals) is refused, never approximated.
- Binder, third part (09.12.2026; numbers of 12.12.2026): Pine v1-v4 scripts are upgraded to v5 and library imports
  linked (above), with the library versions the scripts name fetched from TradingView (`tools/PineCorpus/facade.py`).
  `tests/PineCompiler.BindTest` binds 6,998 of the 7,019 published scripts without a finding and 1 more with a
  library copy of unknown version; 20 are unsupported (libraries TradingView does not serve, and Pine v4 constructs
  it does not document), none is an error. All 320 pineforge strategies bind, and 747 of the 761 documentation
  examples; 4 import libraries that are not published, and the ten examples TradingView shows as compilation errors
  are rejected as expected (`docs/TESTING.md`, step 11).
- Code generator, Roslyn and run test (numbers of 12.12.2026): every script that binds is translated to C#, compiled
  with Roslyn and run on TradingView's 8522 daily SPY bars (`tests/PineCompiler.RunTest`). Of the 7,019 published
  scripts 5,468 run over every bar and 1 more with a library copy of unknown version (961 strategies with 207,151
  trades); 1,462 are refused for data this run does not have (another symbol 837, a lower timeframe 366, financial
  and other non-price data 113) or a setting whose effect is not measured on TradingView yet (146); 51 stop on a Pine
  runtime error, 34 of them the script's or its library's own `runtime.error()`, 17 an error of a built-in (a length
  of 0 or na, an array index, TradingView's collection limit, ...); 37 are unsupported (libraries TradingView does
  not serve, an argument given twice with different values, Pine v4 corners); none passes the time limit. pineforge
  on the same bars: 297 of 320 run (85,542 trades); the 23 refused need bars of a lower timeframe this run does not
  have (16 `request.security` on a lower timeframe, 5 the bar magnifier, 2 `request.security_lower_tf`).
  Documentation examples: 653 of 761 run; the one past the time limit is TradingView's own example of a loop that
  runs too long. No script ends in a generator fault or a crash. Before a change of the generator or the runtime is
  committed, every script's outputs are compared with the previous build's (`--fingerprints`; `docs/TESTING.md`,
  step 12). On the bars of their own TradingView export
  the pineforge probes are checked trade for trade against TradingView's lists: 308 exact, 1 differs, 3
  skipped (`docs/TESTING.md`, step 12).
- Lean host (numbers of 12.12.2026): `src/Pine/examples/sma_cross.pine` on TradingView's 8522 daily SPY bars runs
  through Lean with exit code 0: 141 trades, 282 fills mirrored, Lean's equity equal to the emulator's on every bar
  (largest difference 3.6e-12 USD), equity drawdown 80.09 USD measured on the intrabar path (`docs/TESTING.md`, step
  13). Quantrosoft's Turn of the Month strategy on the same bars: 406 trades, 812 fills mirrored, largest difference
  5.5e-11 USD, goal fitness 0.9987.
- Optimizer (12.12.2026): QuantroLean's optimizer searches `sma_cross.pine`'s two inputs for the highest goal
  fitness, 9 of 9 backtests (`docs/TESTING.md`, step 14).
- Walk-forward (12.12.2026, `tools/PineLeanHost`): `sma_cross.pine` on the daily SPY bars, 01/01/2016 to 31/12/2019,
  2 years in-sample, 6 months test, 9 sets per window ranked by the goal fitness, and a last window without a test: 5
  windows, 54 backtest children, exit code 0, walk-forward efficiency 0.51, Deflated Sharpe ratio 0.83 of the stitched
  test path (one procedure, 520 daily periods); the last window's file runs from another folder with the chosen set
  over all 8522 bars, exit code 0 (`docs/TESTING.md`, step 15).
- Against TradingView itself: the pineforge probes trade for trade (above), and Quantrosoft's Turn of the Month
  strategy on TradingView's BATS:SPY 1D chart, whose 405 trades and the 42 lines of its Pine log (net profit
  21314.83528, max drawdown 2375.966635, the sums of squares of its daily results) are identical to TradingView's
  (09.12.2026). The per-bar check of plots against TradingView's chart export is design only (this document).

## License

MIT, Copyright (c) 2025 Quantrosoft Pte. Ltd. Test inputs that are not ours (the pineforge corpus, Apache-2.0;
TradingView's documentation examples, copyright TradingView) stay outside the repository and are referenced by path.

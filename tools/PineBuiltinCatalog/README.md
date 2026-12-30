# PineBuiltinCatalog - the Pine built-ins the binder checks against

The Pine compiler's binder (`src/Pine/PineCompiler/Binding`) checks every call, variable and constant against a catalog
of TradingView's built-ins: functions with their overloads, parameter names, types and qualifiers, the variables and
constants, the functions callable as methods and the built-in types. The catalog is two text files embedded in the
compiler (`src/Pine/PineCompiler/Builtins/`), read by `BuiltinCatalog.cs`, whose summary is the grammar:

| File | Written by | Content |
|---|---|---|
| `builtins.generated.txt` | `make_catalog.py` (never by hand) | names, parameters, types and overloads of TradingView's Pine v6 reference as data |
| `builtins.manual.txt` | hand | what the generated file cannot express or has wrong: generic signatures (`array.get<T>`), missing overloads, parameters of one version only (`param@5 strategy.entry.when`, `param@5+ plot.force_overlay`), types of one version (`retype@6 label.new.size`), the types of dynamic `request.*()` calls (`dynamic request.security.symbol`), built-ins newer than the generated source |

A manual `fn` entry replaces every generated overload of the same name; the other manual directives amend the generated
entries. Every manual entry names its evidence in the comment above it: "corpus" (published TradingView scripts that
call it this way - they compiled on TradingView - or TradingView's documentation examples) or "reference" (TradingView's
Pine reference manual or release notes).

## Generate

The source is `Pine_Script_Documentation/pineDocs.json` of the MIT-licensed VS Code extension
[frizLabz-FFriZz/PineScript-v6-vscode](https://github.com/frizLabz-FFriZz/PineScript-v6-vscode) (Copyright (c) 2023
FFriZz at frizLabz); the generated file's header names its SHA-256. Only names, parameter names, types and overload lines
are taken, no descriptions or examples. Python 3.10 or newer, run with `-I` (isolated mode), the input outside the
repository:

    python -I tools/PineBuiltinCatalog/make_catalog.py <pineDocs.json> src/Pine/PineCompiler/Builtins/builtins.generated.txt

The docstring of `make_catalog.py` says how the merged overloads of the source are rebuilt and how type spellings are
normalised. After a regeneration: build, then the bind test (`docs/TESTING.md`, step 11) over the corpora.

## Compare with a newer reference

The generated source is from April 2025 and misses what TradingView added later. `compare_reference.py` lists what a
newer reference has and the catalog lacks: functions, parameters, constants, parameter types the catalog does not
cover, and parameters that take a wider qualifier there (`input bool` where the catalog wants `const bool`). It reads the Pine v6 reference as data of the MIT-licensed VS Code extension
[folknor/pinescript-vscode-extension](https://github.com/folknor/pinescript-vscode-extension) ("pine-tools", Copyright
(c) 2024 Jaroslav Pantsjoha and Contributors, (c) 2025 folknor and Contributors), files
`pine-data/raw/v6/complete-v6-details.json` and `pine-data/raw/v6/v6-language-constructs.json`:

    python -I tools/PineBuiltinCatalog/compare_reference.py <complete-v6-details.json> <v6-language-constructs.json> src/Pine/PineCompiler/Builtins/builtins.generated.txt src/Pine/PineCompiler/Builtins/builtins.manual.txt

Each finding is a candidate, not an entry: whether it exists in v5 too (`param@5+`) or only in v6 (`param@6`) is taken
from TradingView's release notes or a corpus script, and the manual entry names that evidence. The reference is not
always right either: it says `array.some()` and `array.every()` take arrays of numbers, but TradingView's v6 compiler
refuses them (CE10123). On 30.12.2026 the comparison against pine-tools 27df063 ends with 12 findings: 5 artefacts of
the scrape (generic spellings `array.new<type>`, `map.new<type,type>`, `matrix.new<type>`, and two `ticker.kagi`
parameters it could not type) and 7 parameters the compiler does not have yet: `sort_field` of the sort and binary
search functions (6) and `strategy(calc_on_every_history_tick)`.

## License

MIT, Copyright (c) 2025 Quantrosoft Pte. Ltd. The generated catalog is data derived from the frizLabz reference (MIT,
credited in `LICENSE.txt`); the references themselves stay outside the repository.

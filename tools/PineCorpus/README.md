# PineCorpus - every Pine script we can get, as test input for the Pine compiler and runtime

The Pine sub-project (`src/Pine`) is tested on as many real scripts as can be obtained freely: published TradingView
scripts, GitHub repositories and Hugging Face datasets. These tools collect them into one working folder, de-duplicate
them, run the parse test over all of them and report the result per source. The scripts are not ours and their licenses
differ, so nothing of the collected data goes into this repository: every tool writes to the folder given with `--out`.

## Pipeline

Python 3.10 or newer; `hf.py` also needs `pandas` and `pyarrow`; `discover.py` needs the GitHub CLI (`gh`, logged in);
`fetch.py` needs `git`; `facade.py` needs network access to TradingView. Run the Python tools with `-I` (isolated
mode): they read files that are not ours.

    python -I discover.py --out <dir> [--skip-repo-search] [--skip-code-search] [--skip-trees]
    python -I fetch.py    --out <dir> [--min-pine 1] [--include-txt --txt-min 3] [--include-forks]
    python -I hf.py       --out <dir> mrmegatelo/PineScripts-Permissive anthonym21/pinescript-v5-instructions \
                          themastermindpt/pinescript-financial-training suneetk/tradingview_indicators \
                          suneetk/tradingview-indicators-instruct
    python -I index.py    --out <dir> --exclude-file exclude.txt <dir>/github <dir>/huggingface
    tests/PineCompiler.ParseTest/bin/Debug/PineCompiler.ParseTest --quiet <dir>/flat > <dir>/parse.log
    python -I report.py   --out <dir> <dir>/parse.log
    python -I libraries.py --data <dir>/huggingface/mrmegatelo__PineScripts-Permissive/data/train-00000-of-00001.parquet \
                          --vendored <dir>/github/folknor__pine-tools/vendor \
                          --vendored <dir>/github/theonetrade__pynecore-strategies/assets/lib --out <dir>/libraries
    python -I facade.py   --libraries <dir>/libraries --out <dir>/facade <dir>/flat
    python -I libraries.py --data <dir>/huggingface/mrmegatelo__PineScripts-Permissive/data/train-00000-of-00001.parquet \
                          --vendored <dir>/github/folknor__pine-tools/vendor \
                          --vendored <dir>/github/theonetrade__pynecore-strategies/assets/lib \
                          --vendored <dir>/facade --out <dir>/libraries

The second `libraries.py` run rebuilds the library folder with the libraries `facade.py` fetched from TradingView.

| Tool | Does | Writes into `<dir>` |
|---|---|---|
| `discover.py` | GitHub repository search (topics, name and description keywords, sliced past the API's 1000-result window), code search for `.pine` / `.pinescript` / `.pn` files, then the git tree of every candidate (Pine file counts and paths). Paced to the API's rate limits; a re-run resumes. | `repos.json`, `repos.csv` |
| `fetch.py` | shallow clones (`--depth 1`, large blobs filtered) of the non-fork repositories with Pine files | `github/<owner>__<repo>/`, `fetch_selection.csv`, `fetch_failures.txt` |
| `hf.py` | downloads the data files of the given Hugging Face datasets and takes the Pine code out of every cell (fenced blocks, whole scripts, or the text from the `//@version` line on) | `huggingface/<owner>__<name>/{data,scripts,manifest.json}` |
| `index.py` | every file that is Pine (`//@version=N` in the first 4 KB, or a first code line calling `study(`, `strategy(`, `indicator(` or `library(`), de-duplicated by SHA-256 of the LF-normalised text; paths matching a line of `exclude.txt` are left out | `flat/<sha12>.pine`, `index.csv` |
| `report.py` | joins the parse log with `index.csv`: parse rate per origin, Pine version, declaration kind and source, and the failure classes with an example each | `parse_report.md` |
| `libraries.py` | the folder the compiler resolves `import <user>/<library>/<version>` from. Exact versions from the folders given with `--vendored`, laid out as `<user>/<library>/[v]<version>.pine` by repositories that fetched each library at the version its import names (folknor/pine-tools `vendor/`, theonetrade/pynecore-strategies `assets/lib/`) and by `facade.py` (`facade/`; a file counts only when its `library()` title is the folder's name): `<user>/<library>/<version>.pine`. Copies of unknown version from a dataset that keeps each script's author (`author`, `source` columns): `<user>/<title>.pine`, served for any version and reported as unverified (`--any-library-version`); a library whose `// ©` line names another user than the dataset's author (an account renamed after publishing: HeWhoMustNotBeNamed is now Trendoscope, and scripts import the old name) is also written under that user, and when at least two libraries of an author name the same such user and that user authors no row of the dataset, the author's other libraries are too (`rename_aliases`) | `libraries/<user>/<library>/<version>.pine`, `libraries/<user>/<library>.pine`, `libraries/manifest.json` |
| `facade.py` | every `import <user>/<library>/<version>` of the scripts (and of the libraries it fetches) that the library folder does not hold as that exact version, fetched from TradingView's pine-facade service, which TradingView's editor reads published libraries from: `lib_list` finds the publication whose id is the import's user and library (an import under another name, such as a renamed account's earlier name the id does not keep, is reported, not matched by guess), `get` returns the source of that version as TradingView serves it; open-source libraries only (`open_no_auth`), and only a source whose `library()` title is the import's name. Paced to one request per second (`--delay`); a library already fetched is kept | `facade/<user>/<library>/<version>.pine`, `facade/manifest.json` |

`exclude.txt` names what is not meant to parse: OpenPineScript's intentional parse-error cases and broken examples, and
the seven TradingView documentation extracts that are not complete Pine code.

## Sources and licenses (as of 08.12.2026)

| Source | License | Scripts (unique) | What it is |
|---|---|---:|---|
| Hugging Face `mrmegatelo/PineScripts-Permissive` | Apache-2.0 | 7013 | published TradingView scripts whose authors chose a permissive license |
| Hugging Face `anthonym21/pinescript-v5-instructions` | none on the card | 4819 | instruction pairs with Pine v5 code |
| Hugging Face `themastermindpt/pinescript-financial-training` | Apache-2.0 | 609 | synthetic training data; many of its scripts are not valid Pine |
| Hugging Face `suneetk/tradingview_indicators`, `suneetk/tradingview-indicators-instruct` | CC-BY-4.0 / none | 1 | indicator documentation; one code extract |
| GitHub `pineforge-4pass/pineforge-corpus` | Apache-2.0 | 320 | Pine v6 strategies with TradingView trade lists |
| GitHub `be-thomas/OpenPineScript` | GPL-3.0 | 862 | conformance corpus v1-v6 and the TradingView documentation examples |
| GitHub repositories found by `discover.py` | per repository (`repos.csv`) | see `parse_report.md` | everything else public on GitHub |

A dataset without a license is read as test input only; nothing of any source is copied into this repository, and no
code of the open Pine implementations is used (ideas only, see `src/Pine/README.md`).

## Sources with expected output (for the runtime)

- pineforge corpus: each strategy with TradingView's trade list on the corpus feed - the trade-for-trade test.
- OpenPineScript `conformance/v5/golden`: TradingView Pine Logs of harness scripts, one line per bar with the bar's
  OHLCV and the script's values - the per-bar test of the built-ins; `conformance/v5/parity`: TradingView CSV exports
  of further harness scripts.
- Our own TradingView captures (`tools/TradingViewBarDump`): the bars, trades and daily equity of a strategy taken out
  of the Pine logs.

## Result

`report.py` prints `[REPORT][END] files=... parsed=... failed=...`; the numbers of the current corpus and the command
are in `docs/TESTING.md`, step 10. A failure in a published script is a parser gap and gets fixed; a failure in
synthetic or damaged input is listed with its reason in `parse_report.md`.

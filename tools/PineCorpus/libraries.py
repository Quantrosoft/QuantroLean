# MIT License
# Copyright (c) 2025 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Write the published Pine libraries of the collected corpora as a library folder for the compiler's imports.

A script imports a library as `import <user>/<library>/<version>`, where <user> is the TradingView user who published
it and <library> the title of its `library()` declaration. The compiler's PineLibraryFolder reads
<out>/<user>/<library>/<version>.pine as exactly that version, and <out>/<user>/<library>.pine as a copy of unknown
version (with --any-library-version; a script bound that way is reported as unverified). Two kinds of source:

- `--vendored <dir>` (repeatable): a folder laid out as <user>/<library>/<version>.pine or <user>/<library>/v<version>.pine,
  kept by a repository that fetched each library at the version its import names. Two such repositories are in the
  corpus, each documenting its layout: folknor/pine-tools, `vendor/` ("fetch:library ... Downloads a published
  library's source from TV pine-facade into vendor/<Author>/<Lib>/<Major>.pine", AGENTS.md), and
  theonetrade/pynecore-strategies, `assets/lib/` ("Libraries keep the path of their Pine import ... `import
  Trading-IQ/ICTlibrary/1` is assets/lib/Trading-IQ/ICTlibrary/v1.pine", README.md; the sources "byte-identical to what
  TradingView's Source code tab shows", assets/README.md). The folder facade.py writes has the same layout: each library
  fetched from TradingView at the version its import names. A file is taken only when its `library()` title is the
  folder's library name; it is written as <out>/<user>/<library>/<version>.pine, an exact version.
- `--data <file>`: a dataset collected from TradingView's script pages (the Hugging Face dataset
  mrmegatelo/PineScripts-Permissive, fetched by hf.py) that keeps each script's author and source, but not the
  version. Every row whose source declares a library is written as <out>/<author>/<title>.pine, a copy of unknown
  version. TradingView users can rename their account, and published scripts keep importing a library under the name
  its publisher had then: the dataset names HeWhoMustNotBeNamed's libraries with the account's later name Trendoscope,
  while the scripts import `HeWhoMustNotBeNamed/...` and the libraries' own `// (c)` line (the copyright sign)
  names HeWhoMustNotBeNamed. So a library whose copyright line names another user than the dataset's author is also
  written under that user, unless a dataset row of that user has the same title. Not every library of a renamed
  account names the earlier user: DrawingTypes of Trendoscope names "Trendoscope Pty Ltd", and 16 scripts of the
  dataset import it as `HeWhoMustNotBeNamed/DrawingTypes/2`. So when the copyright lines of at least two libraries of
  one author name the same other user and that user authors no row of the dataset (the account no longer has that
  name), the author's other libraries are written under that user as well (`rename_aliases` in the manifest).

A title that is not a valid import name (letters, digits and underscores, not starting with a digit) cannot be
imported and is skipped; so is a second source of the same user, title and version (case-insensitive, as TradingView
compares them), which is reported. The folder is rebuilt on every run; manifest.json records every source file with its
SHA-256 and every library written with its origin and SHA-256.

    python libraries.py [--data <dataset file>] [--vendored <dir>]... --out <folder> [--author-column author] [--source-column source]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

LIBRARY_RE = re.compile(r"^[ \t]*library[ \t]*\([ \t]*(?:title[ \t]*=[ \t]*)?(\"|')((?:\\.|(?!\1).)*)\1", re.MULTILINE)
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# `// © user` near the top of a published script (TradingView's template line)
COPYRIGHT_RE = re.compile(r"^[ \t]*//[^\n]*?©[ \t]*([A-Za-z0-9_.\-]+)", re.MULTILINE)
VERSION_RE = re.compile(r"^v?([0-9]+)$")


def read_table(path: Path):
    import pandas as pd

    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    if path.suffix == ".csv":
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    return pd.read_json(path, lines=True)


def importable(user: str, title: str) -> bool:
    return bool(NAME_RE.match(title)) and bool(NAME_RE.match(user.replace(".", "_").replace("-", "_")))


def normalized(source: str) -> str:
    text = source.replace("\r\n", "\n").replace("\r", "\n")
    return text if text.endswith("\n") else text + "\n"


def write(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", help="a dataset file (.parquet, .csv, .jsonl) with author and source columns")
    ap.add_argument("--vendored", action="append", default=[], help="a folder of <user>/<library>/[v]<version>.pine")
    ap.add_argument("--out", required=True, help="the library folder to (re)build")
    ap.add_argument("--author-column", default="author")
    ap.add_argument("--source-column", default="source")
    args = ap.parse_args()
    if args.data is None and not args.vendored:
        print("give --data and/or --vendored", file=sys.stderr)
        return 2
    out = Path(args.out)
    for root in args.vendored:
        if not Path(root).is_dir():
            print(f"no folder {root}", file=sys.stderr)
            return 2
    table = None
    if args.data is not None:
        table = read_table(Path(args.data))
        for column in (args.author_column, args.source_column):
            if column not in table.columns:
                print(f"no column '{column}' in {args.data} (columns: {', '.join(map(str, table.columns))})", file=sys.stderr)
                return 2
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    # exact versions from vendored folders
    exact: dict[str, dict] = {}
    exact_skipped, exact_duplicates = [], []
    for root in map(Path, args.vendored):
        for path in sorted(root.glob("*/*/*.pine")):
            user, library = path.parent.parent.name, path.parent.name
            v = VERSION_RE.match(path.stem)
            text = normalized(path.read_text(encoding="utf-8", errors="replace"))
            m = LIBRARY_RE.search(text)
            if v is None or m is None or m.group(2).lower() != library.lower() or not importable(user, library):
                exact_skipped.append({"path": str(path), "reason": "not <user>/<library>/[v]<version>.pine of a library with that title"})
                continue
            version = int(v.group(1))
            key = f"{user.lower()}/{library.lower()}/{version}"
            sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
            # the two repositories differ in trailing empty lines only; compared without them
            body = hashlib.sha256(text.rstrip("\n").encode("utf-8")).hexdigest()
            if key in exact:
                exact_duplicates.append({"path": str(path), "kept": exact[key]["path"], "same_content": exact[key]["body"] == body})
                continue
            write(out / user / library / f"{version}.pine", text)
            exact[key] = {"path": str(path), "user": user, "library": library, "version": version, "sha256": sha, "body": body}

    # copies of unknown version from a dataset
    written: dict[str, dict] = {}
    texts: dict[str, str] = {}
    aliases: dict[str, dict] = {}
    renames: dict[str, dict] = {}
    duplicates, bad_names, no_author, alias_skipped = [], [], 0, []
    if table is not None:
        candidates = []
        for row, (author, source) in enumerate(zip(table[args.author_column].tolist(), table[args.source_column].tolist())):
            if not isinstance(source, str):
                continue
            m = LIBRARY_RE.search(source)
            if m is None:
                continue
            title = m.group(2)
            if not isinstance(author, str) or not author.strip():
                no_author += 1
                continue
            author = author.strip()
            if not importable(author, title):
                bad_names.append({"row": row, "author": author, "title": title})
                continue
            key = f"{author.lower()}/{title.lower()}"
            if key in written:
                duplicates.append({"row": row, "author": author, "title": title, "kept_row": written[key]["row"]})
                continue
            text = normalized(source)
            written[key] = {"row": row, "author": author, "title": title, "sha256": write(out / author / f"{title}.pine", text)}
            texts[key] = text
            c = COPYRIGHT_RE.search("\n".join(text.split("\n")[:40]))
            if c is not None and c.group(1).lower() != author.lower():
                candidates.append((row, c.group(1), title, author, text))
        for row, user, title, author, text in candidates:
            key = f"{user.lower()}/{title.lower()}"
            if not importable(user, title) or key in written or key in aliases:
                alias_skipped.append({"row": row, "user": user, "title": title, "author": author})
                continue
            aliases[key] = {"row": row, "user": user, "title": title, "author": author,
                            "sha256": write(out / user / f"{title}.pine", text)}
        # account renames: an earlier user named in the copyright line of at least two libraries of one author, and
        # author of no row of the dataset (the account no longer has that name); every other library of the author is
        # written under the earlier user too
        row_authors = {a.strip().lower() for a in table[args.author_column].tolist() if isinstance(a, str) and a.strip()}
        named: dict[tuple[str, str], int] = {}
        for a in aliases.values():
            named[(a["user"], a["author"])] = named.get((a["user"], a["author"]), 0) + 1
        earlier: dict[str, list[str]] = {}
        for (user, author), n in named.items():
            if n >= 2 and user.lower() not in row_authors:
                earlier.setdefault(author.lower(), []).append(user)
        for key, entry in list(written.items()):
            for user in earlier.get(entry["author"].lower(), []):
                alias = f"{user.lower()}/{entry['title'].lower()}"
                if alias in written or alias in aliases or alias in renames:
                    continue
                renames[alias] = {"row": entry["row"], "user": user, "title": entry["title"], "author": entry["author"],
                                  "sha256": write(out / user / f"{entry['title']}.pine", texts[key])}

    manifest = {
        "vendored": [{"root": r} for r in args.vendored],
        "exact": sorted(exact.values(), key=lambda e: (e["user"].lower(), e["library"].lower(), e["version"])),
        "exact_skipped": exact_skipped, "exact_duplicates": exact_duplicates,
        "data": args.data, "data_sha256": hashlib.sha256(Path(args.data).read_bytes()).hexdigest() if args.data else None,
        "rows": int(len(table)) if table is not None else 0,
        "libraries": sorted(written.values(), key=lambda e: (e["author"].lower(), e["title"].lower())),
        "copyright_aliases": sorted(aliases.values(), key=lambda e: (e["user"].lower(), e["title"].lower())),
        "copyright_aliases_skipped": alias_skipped,
        "rename_aliases": sorted(renames.values(), key=lambda e: (e["user"].lower(), e["title"].lower())),
        "duplicates": duplicates, "not_importable_names": bad_names, "rows_without_author": no_author,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"exact={len(exact)} exact_skipped={len(exact_skipped)} exact_duplicates={len(exact_duplicates)} "
          f"libraries={len(written)} copyright_aliases={len(aliases)} rename_aliases={len(renames)} duplicates={len(duplicates)} "
          f"not_importable_names={len(bad_names)} rows_without_author={no_author} -> {out}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

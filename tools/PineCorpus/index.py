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
"""Index the Pine scripts of the fetched corpus into one flat, de-duplicated folder for the parse test.

Walks every folder given as a source (the clones of fetch.py, the dataset folders of hf.py, other corpora), takes every
file up to --max-bytes with an extension in EXTENSIONS (or none) whose path does not contain a fragment of --exclude-file
(exclude.txt next to this script names the corpora's intentional parse errors and documentation extracts), reads it as
UTF-8 (a BOM is dropped; a file that is not UTF-8 is counted and skipped)
and keeps it when it is Pine: a `//@version=N` annotation in its first 4 KB, or a first code line that calls study(,
strategy(, indicator( or library(. Line ends become LF, trailing white space on the last line is kept as is, and the text
is hashed (SHA-256): the first file with a hash is copied to <out>/flat/<sha12>.pine (flat/ is emptied first, it is
derived), later ones count as duplicates.

Output in <out>: flat/ and index.csv (sha12, version, kind, bytes, lines, first_path, repository folder, license and
stars from repos.json when the folder is a clone or the license from the folder's manifest.json when hf.py wrote it,
duplicates). A line per source folder summarises files seen, Pine files, unique scripts, non-UTF-8 files.

    python index.py --out <folder> [--exclude-file exclude.txt] <source folder>...
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

EXTENSIONS = {".pine", ".pinescript", ".pn", ".ps", ".tv", ".txt", ".pinev5", ".pine5", ".pine6", ".script", ""}
VERSION_RE = re.compile(r"^[ \t]*//@version[ \t]*=[ \t]*(\d+)", re.MULTILINE)
DECL_RE = re.compile(r"^[ \t]*(study|strategy|indicator|library)[ \t]*\(")


def classify(text: str) -> tuple[int, str] | None:
    head = text[:4096]
    m = VERSION_RE.search(head)
    version = int(m.group(1)) if m else 0
    kind = ""
    for line in text.splitlines()[:200]:
        s = line.strip()
        if not s or s.startswith("//"):
            continue
        d = DECL_RE.match(line)
        if d:
            kind = d.group(1)
        break
    if m or kind:
        return version, kind
    return None


def manifest_meta(folder: Path, cache: dict[Path, dict]) -> dict:
    """License of a folder that is not a GitHub clone but carries a manifest.json (hf.py writes one per dataset)."""
    if folder not in cache:
        meta: dict = {}
        manifest = folder / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                meta = {"license": data.get("license") or "", "stars": ""}
            except (OSError, json.JSONDecodeError):
                meta = {}
        cache[folder] = meta
    return cache[folder]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-bytes", type=int, default=1_000_000)
    ap.add_argument("--exclude-file", help="text file with one path fragment per line (# comments); files whose path "
                                           "under the source folder contains one are not indexed")
    ap.add_argument("sources", nargs="+")
    args = ap.parse_args()
    out = Path(args.out)
    excludes: list[str] = []
    if args.exclude_file:
        for line in Path(args.exclude_file).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                excludes.append(line.replace("\\", "/"))
    flat = out / "flat"
    flat.mkdir(parents=True, exist_ok=True)
    for old in flat.glob("*.pine"):  # flat/ is derived from the sources: rebuilt on every run
        old.unlink()
    repos: dict[str, dict] = {}
    if (out / "repos.json").exists():
        for r in json.loads((out / "repos.json").read_text(encoding="utf-8")):
            owner, name = r["full_name"].split("/", 1)
            repos[f"{owner}__{name}"] = r
    manifests: dict[Path, dict] = {}

    seen: dict[str, dict] = {}
    totals = {"files": 0, "pine": 0, "unique": 0, "not_utf8": 0}
    for source in args.sources:
        root = Path(source)
        counts = {"files": 0, "pine": 0, "unique": 0, "not_utf8": 0, "excluded": 0}
        for path in root.rglob("*"):
            if not path.is_file() or ".git" in path.parts:
                continue
            if path.suffix.lower() not in EXTENSIONS:
                continue
            rel_posix = path.relative_to(root).as_posix()
            if any(x in rel_posix for x in excludes):
                counts["excluded"] += 1
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size == 0 or size > args.max_bytes:
                continue
            counts["files"] += 1
            raw = path.read_bytes()
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                counts["not_utf8"] += 1
                continue
            cls = classify(text)
            if cls is None:
                continue
            counts["pine"] += 1
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            sha = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
            rel = path.relative_to(root)
            repo_folder = rel.parts[0] if len(rel.parts) > 1 else root.name
            if sha in seen:
                seen[sha]["duplicates"] += 1
                continue
            counts["unique"] += 1
            meta = repos.get(repo_folder)
            if meta is None:
                meta = manifest_meta(root / repo_folder, manifests)
            seen[sha] = {
                "sha12": sha, "version": cls[0], "kind": cls[1], "bytes": len(text.encode("utf-8")),
                "lines": text.count("\n") + (0 if text.endswith("\n") else 1), "first_path": str(path),
                "repository": repo_folder, "license": meta.get("license", ""), "stars": meta.get("stars", ""),
                "duplicates": 0,
            }
            (flat / f"{sha}.pine").write_text(text, encoding="utf-8", newline="\n")
        for k in totals:
            totals[k] += counts[k]
        print(f"{root}: files={counts['files']} pine={counts['pine']} unique={counts['unique']} not_utf8={counts['not_utf8']} "
              f"excluded={counts['excluded']}", flush=True)

    columns = ["sha12", "version", "kind", "bytes", "lines", "first_path", "repository", "license", "stars", "duplicates"]
    with open(out / "index.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for rec in sorted(seen.values(), key=lambda r: r["first_path"]):
            w.writerow([rec[c] for c in columns])
    by_version: dict[int, int] = {}
    for rec in seen.values():
        by_version[rec["version"]] = by_version.get(rec["version"], 0) + 1
    print(f"[INDEX][END] files={totals['files']} pine={totals['pine']} unique={len(seen)} not_utf8={totals['not_utf8']} "
          f"by_version={json.dumps(dict(sorted(by_version.items())))}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

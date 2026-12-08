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
"""Fetch the Pine scripts held in Hugging Face datasets and write them as files for index.py.

For every dataset id given (owner/name) the script asks the Hub API for the dataset card (license, gated, private) and
the file tree, downloads the data files (.parquet, .csv, .jsonl, .json, each at most --max-mb) into
<out>/huggingface/<owner>__<name>/data/, reads them with pandas and scans every string of every row (nested lists and
dicts included, so chat-style "messages" columns work) for Pine code. A cell with fenced code blocks (``` ... ```)
yields every block that classifies as Pine (a `//@version=N` line, or a first code line calling study(, strategy(,
indicator( or library(; the same test as index.py); a cell without fences yields itself when it begins like a script (a
comment or a declaration call first), otherwise the text from its `//@version` line to the end (instruction datasets
put prose before the code). Each distinct script (SHA-256 of the LF-normalised text) is written to
<out>/huggingface/<owner>__<name>/scripts/<sha12>.pine (the folder is rebuilt on every run); manifest.json next to it
records the card (license), the files with size and SHA-256, the columns that held Pine and the counts, so index.py can
carry the license into index.csv. A gated or private dataset is reported and skipped; a file that is already on disk is
not downloaded again.

    python hf.py --out <folder> [--max-mb 200] owner/name...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from index import classify  # noqa: E402  (same folder; the insert keeps this working under python -I)

API = "https://huggingface.co/api/datasets/"
RESOLVE = "https://huggingface.co/datasets/{id}/resolve/main/{path}"
DATA_EXT = {".parquet", ".csv", ".jsonl", ".json"}
FENCE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
LEADING_RE = re.compile(r"^[ \t]*(//|(study|strategy|indicator|library)[ \t]*\()")
VERSION_LINE_RE = re.compile(r"^[ \t]*//@version[ \t]*=", re.MULTILINE)
HEADERS = {"User-Agent": "pine-corpus-fetch/1.0"}


def get_json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r:
        return json.load(r)


def download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=120) as r, open(tmp, "wb") as f:
        while True:
            block = r.read(1 << 20)
            if not block:
                break
            f.write(block)
    tmp.replace(dest)


def strings_of(value):
    """Yield every string inside a cell value: str, list/tuple/ndarray, dict, recursively."""
    if isinstance(value, str):
        yield value
        return
    if isinstance(value, dict):
        for v in value.values():
            yield from strings_of(v)
        return
    if hasattr(value, "tolist") and not isinstance(value, (bytes, bytearray)):
        value = value.tolist()
    if isinstance(value, (list, tuple)):
        for v in value:
            yield from strings_of(v)


def scripts_in(text: str) -> list[str]:
    """The Pine scripts in one cell: the fenced code blocks that are Pine when the cell has fences; without fences the
    whole cell when it begins like a script (a comment or a declaration call first), otherwise the cell from its
    `//@version` line to the end (instruction datasets put prose before the code)."""
    fenced = [m.group(1) for m in FENCE_RE.finditer(text)]
    if fenced:
        return [b for b in fenced if classify(b) is not None]
    if classify(text) is None:
        return []
    first = next((line for line in text.splitlines() if line.strip()), "")
    if LEADING_RE.match(first):
        return [text]
    m = VERSION_LINE_RE.search(text)
    return [text[m.start():]] if m else []


def read_table(path: Path):
    import pandas as pd

    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    if path.suffix == ".csv":
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    if path.suffix == ".jsonl":
        return pd.read_json(path, lines=True)
    return pd.read_json(path)


def process(dataset: str, out: Path, max_mb: int) -> dict:
    owner, name = dataset.split("/", 1)
    folder = out / "huggingface" / f"{owner}__{name}"
    (folder / "data").mkdir(parents=True, exist_ok=True)
    (folder / "scripts").mkdir(parents=True, exist_ok=True)
    for old in (folder / "scripts").glob("*.pine"):  # scripts/ is derived from data/: rebuilt on every run
        old.unlink()
    card = get_json(API + dataset)
    manifest = {
        "dataset": dataset, "url": f"https://huggingface.co/datasets/{dataset}",
        "license": (card.get("cardData") or {}).get("license"), "gated": card.get("gated"),
        "private": card.get("private"), "last_modified": card.get("lastModified"), "files": [], "columns_with_pine": {},
        "rows": 0, "scripts": 0, "duplicates": 0,
    }
    if card.get("gated") or card.get("private"):
        manifest["skipped"] = "gated or private"
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        print(f"{dataset}: skipped (gated={card.get('gated')} private={card.get('private')})", flush=True)
        return manifest
    tree = get_json(API + dataset + "/tree/main?recursive=true")
    files = [t for t in tree if t.get("type") == "file" and Path(t["path"]).suffix.lower() in DATA_EXT]
    seen: set[str] = set()
    for t in files:
        rel, size = t["path"], t.get("size", 0)
        dest = folder / "data" / Path(rel).name
        if size > max_mb * 1024 * 1024:
            manifest["files"].append({"path": rel, "size": size, "skipped": f"over {max_mb} MB"})
            print(f"{dataset}: {rel} skipped ({size} bytes)", flush=True)
            continue
        if not dest.exists():
            download(RESOLVE.format(id=dataset, path=rel), dest)
        sha = hashlib.sha256(dest.read_bytes()).hexdigest()
        entry = {"path": rel, "size": dest.stat().st_size, "sha256": sha}
        try:
            table = read_table(dest)
        except Exception as e:  # noqa: BLE001 - a file we cannot read is reported, the others are still used
            entry["error"] = str(e)[:200]
            manifest["files"].append(entry)
            print(f"{dataset}: {rel} not readable: {e}", flush=True)
            continue
        entry["rows"] = int(len(table))
        entry["columns"] = [str(c) for c in table.columns]
        manifest["rows"] += int(len(table))
        for column in table.columns:
            hits = 0
            for value in table[column].tolist():
                for text in strings_of(value):
                    for script in scripts_in(text):
                        hits += 1
                        norm = script.replace("\r\n", "\n").replace("\r", "\n")
                        if not norm.endswith("\n"):
                            norm += "\n"
                        sha12 = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]
                        if sha12 in seen:
                            manifest["duplicates"] += 1
                            continue
                        seen.add(sha12)
                        (folder / "scripts" / f"{sha12}.pine").write_text(norm, encoding="utf-8", newline="\n")
            if hits:
                key = f"{Path(rel).name}:{column}"
                manifest["columns_with_pine"][key] = hits
        manifest["files"].append(entry)
    manifest["scripts"] = len(seen)
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"{dataset}: license={manifest['license']} rows={manifest['rows']} scripts={manifest['scripts']} "
          f"duplicates={manifest['duplicates']} columns={manifest['columns_with_pine']}", flush=True)
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-mb", type=int, default=200)
    ap.add_argument("datasets", nargs="+")
    args = ap.parse_args()
    out = Path(args.out)
    total = 0
    for dataset in args.datasets:
        try:
            total += process(dataset, out, args.max_mb).get("scripts", 0)
        except Exception as e:  # noqa: BLE001 - one failing dataset must not stop the others
            print(f"{dataset}: FAILED {e}", flush=True)
    print(f"[HF][END] datasets={len(args.datasets)} scripts={total}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

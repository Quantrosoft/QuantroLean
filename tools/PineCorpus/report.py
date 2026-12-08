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
"""Join a parse-test log with index.csv: parse rate per source, per Pine version and per kind, and the failure classes.

Reads <out>/index.csv (written by index.py) and the log of `PineCompiler.ParseTest --quiet <out>/flat` (one line per
failure, `<file>(<line>,<column>): error: <detail>` or `<file>: INTERNAL <type>: <message>`, then the test's own
"failures by detail" block and the `[PARSETEST][END]` line). Writes <out>/parse_report.md with: the totals; a table per
source folder (the clone or dataset folder each script came from, with license and the first file path), sorted by
failures; a table per Pine version and per declaration kind; the failure details with counts and one example file each;
and prints the totals.

    python report.py --out <folder> <parse log> [--top 40]
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

FAIL_RE = re.compile(r"^(?P<file>.+?)\((?P<line>\d+),(?P<col>\d+)\): error: (?P<detail>.*)$")
INTERNAL_RE = re.compile(r"^(?P<file>.+?): INTERNAL (?P<detail>.*)$")
END_RE = re.compile(r"^\[PARSETEST\]\[END\] files=(\d+) parsed=(\d+) failed=(\d+) skipped=(\d+) ms=(\d+)")


def origin_of(first_path: str) -> str:
    low = first_path.replace("\\", "/").lower()
    for label in ("github", "huggingface"):
        if label in low.split("/")[:-1]:
            return label
    return "other"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("log")
    args = ap.parse_args()
    out = Path(args.out)

    index: dict[str, dict] = {}
    with open(out / "index.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            index[row["sha12"]] = row

    failures: dict[str, str] = {}
    end = None
    for line in Path(args.log).read_text(encoding="utf-8", errors="replace").splitlines():
        m = FAIL_RE.match(line) or INTERNAL_RE.match(line)
        if m:
            sha = Path(m.group("file")).stem
            failures[sha] = m.group("detail")
            continue
        e = END_RE.match(line)
        if e:
            end = tuple(int(x) for x in e.groups())
    if end is None:
        print("no [PARSETEST][END] line in the log", file=sys.stderr)
        return 2
    files, parsed, failed, skipped, ms = end

    per_source: dict[str, Counter] = defaultdict(Counter)
    per_version: dict[str, Counter] = defaultdict(Counter)
    per_kind: dict[str, Counter] = defaultdict(Counter)
    per_origin: dict[str, Counter] = defaultdict(Counter)
    detail_count: Counter = Counter()
    detail_example: dict[str, str] = {}
    source_meta: dict[str, dict] = {}
    for sha, row in index.items():
        src = row["repository"]
        source_meta.setdefault(src, {"license": row["license"], "stars": row["stars"], "origin": origin_of(row["first_path"])})
        is_fail = sha in failures
        for table, key in ((per_source, src), (per_version, row["version"] or "0"), (per_kind, row["kind"] or "(none)"),
                           (per_origin, origin_of(row["first_path"]))):
            table[key]["files"] += 1
            if is_fail:
                table[key]["failed"] += 1
        if is_fail:
            detail = failures[sha]
            detail_count[detail] += 1
            detail_example.setdefault(detail, row["first_path"])
    unknown = [sha for sha in failures if sha not in index]

    lines = [f"# Parse report ({Path(args.log).name})", ""]
    lines.append(f"files={files} parsed={parsed} failed={failed} skipped={skipped} ms={ms}; "
                 f"{len(index)} scripts in index.csv, {len(unknown)} failing files not in the index.")
    lines += ["", "## Per origin", "", "| origin | scripts | failed | parse rate |", "|---|---:|---:|---:|"]
    for key, c in sorted(per_origin.items()):
        lines.append(f"| {key} | {c['files']} | {c['failed']} | {100 * (c['files'] - c['failed']) / c['files']:.1f} % |")
    lines += ["", "## Per Pine version (0 = no //@version line)", "", "| version | scripts | failed | parse rate |", "|---|---:|---:|---:|"]
    for key, c in sorted(per_version.items(), key=lambda kv: int(kv[0])):
        lines.append(f"| {key} | {c['files']} | {c['failed']} | {100 * (c['files'] - c['failed']) / c['files']:.1f} % |")
    lines += ["", "## Per declaration kind", "", "| kind | scripts | failed | parse rate |", "|---|---:|---:|---:|"]
    for key, c in sorted(per_kind.items()):
        lines.append(f"| {key} | {c['files']} | {c['failed']} | {100 * (c['files'] - c['failed']) / c['files']:.1f} % |")
    lines += ["", "## Per source folder (sorted by failures, then scripts)", "",
              "| source | origin | license | scripts | failed | parse rate |", "|---|---|---|---:|---:|---:|"]
    for key, c in sorted(per_source.items(), key=lambda kv: (-kv[1]["failed"], -kv[1]["files"], kv[0])):
        meta = source_meta[key]
        lines.append(f"| {key} | {meta['origin']} | {meta['license']} | {c['files']} | {c['failed']} | "
                     f"{100 * (c['files'] - c['failed']) / c['files']:.1f} % |")
    lines += ["", f"## Failure details (top {args.top} of {len(detail_count)})", "", "| count | detail | example |", "|---:|---|---|"]
    for detail, n in detail_count.most_common(args.top):
        lines.append(f"| {n} | {detail.replace('|', '/')} | {detail_example[detail]} |")
    (out / "parse_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[REPORT][END] files={files} parsed={parsed} failed={failed} sources={len(per_source)} details={len(detail_count)} "
          f"-> {out / 'parse_report.md'}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

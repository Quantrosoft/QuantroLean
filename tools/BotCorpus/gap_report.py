# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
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
"""Aggregate the result.json files of a run_corpus.py run into a gap list.

Every failure (a whole file, or one strategy class of it) is keyed by stage, exception type, the message with numbers
and long hex runs blanked, and where the innermost frame lies (shim / strategy / library). The groups are listed by
size with one example each, so the first lines name the shim gaps that stop the most bots.

    python -I gap_report.py --out <run_corpus out dir> [--top 80]

Writes <out>/gaps.md and <out>/rows.csv (one line per file and class)."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path


def norm(msg: str) -> str:
    m = re.sub(r"[0-9a-f]{16,}", "<hex>", msg or "")
    m = re.sub(r"\d+(\.\d+)?", "#", m)
    m = re.sub(r"\s+", " ", m).strip()
    return m[:160]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", type=int, default=80)
    args = ap.parse_args()
    out = Path(args.out)
    files = sorted(out.glob("*/result.json"))
    rows = []
    file_status = Counter()
    class_status = Counter()
    groups = defaultdict(list)
    trades = Counter()
    for f in files:
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            file_status["unreadable"] += 1
            continue
        sha = f.parent.name
        res = j.get("results", [])
        if not res:
            e = j.get("error", {}) or {}
            st = j.get("stage", "") or "no-class"
            key = (st, e.get("type", ""), norm(e.get("msg", "")), e.get("where", ""))
            groups[key].append((sha, "", e.get("strategy_line", ""), e.get("inner", "")))
            file_status["file-error"] += 1
            rows.append([sha, "", "error", st, e.get("type", ""), e.get("msg", "")[:200], e.get("where", ""), ""])
            continue
        oks = sum(1 for r in res if r.get("status") == "ok")
        file_status["all-ok" if oks == len(res) else ("partly-ok" if oks else "all-classes-error")] += 1
        for r in res:
            class_status[r.get("status", "?")] += 1
            if r.get("status") == "ok":
                trades["with trades" if (r.get("trades") or 0) > 0 else "no trades"] += 1
                rows.append([sha, r.get("class", ""), "ok", "", "", "", "", r.get("trades", 0)])
                continue
            e = r.get("error", {}) or {}
            key = (r.get("stage", ""), e.get("type", ""), norm(e.get("msg", "")), e.get("where", ""))
            groups[key].append((sha, r.get("class", ""), e.get("strategy_line", ""), e.get("inner", "")))
            rows.append([sha, r.get("class", ""), "error", r.get("stage", ""), e.get("type", ""),
                         e.get("msg", "")[:200], e.get("where", ""), ""])
    with open(out / "rows.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["sha12", "class", "status", "stage", "type", "msg", "where", "trades"])
        w.writerows(rows)
    by_where = Counter()
    for k, v in groups.items():
        by_where[k[3] or "-"] += len(v)
    lines = [f"# Gap list: {out.name}", "",
             f"Files: {len(files)}; " + ", ".join(f"{k} {v}" for k, v in file_status.most_common()),
             f"Classes: " + ", ".join(f"{k} {v}" for k, v in class_status.most_common())
             + "; ok classes " + ", ".join(f"{k} {v}" for k, v in trades.most_common()),
             "Failures by place of the innermost frame: " + ", ".join(f"{k} {v}" for k, v in by_where.most_common()),
             "", "| # | stage | type | message | where | example (sha12 class) | strategy line |",
             "|---:|---|---|---|---|---|---|"]
    for (st, ty, msg, wh), v in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:args.top]:
        sha, cls, sl, inner = v[0]
        cell = lambda s: (s or "").replace("|", "/").replace("\n", " ")[:120]  # noqa: E731
        lines.append(f"| {len(v)} | {st} | {ty} | {cell(msg)} | {wh} | {sha} {cls} | {cell(sl)} |")
    (out / "gaps.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")     # strategy text may hold any character
    print("\n".join(lines[:6 + min(args.top, 40)]))


if __name__ == "__main__":
    main()

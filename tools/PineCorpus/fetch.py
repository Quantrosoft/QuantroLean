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
"""Clone the repositories of discover.py's repos.json that hold Pine scripts.

Every selected repository is cloned into <out>/github/<owner>__<repo> with `git clone --depth 1 --no-tags
--filter=blob:limit=<bytes>`: one commit, and blobs above the limit are not fetched (the scripts are small; the videos
and images many of these repositories carry are not). Selected are repositories with at least --min-pine Pine-like files
in their tree listing (.pine, .pinescript, .pn), or any code-search hit, or --txt-min .txt files when --include-txt is
given; forks are skipped unless --include-forks. Existing clones are kept, so a re-run resumes. A line per repository goes
to the console, failures to <out>/fetch_failures.txt, the selection to <out>/fetch_selection.csv.

    python fetch.py --out <folder> [--min-pine 1] [--include-txt --txt-min 3] [--include-forks] [--blob-limit 400000]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def pine_like(r: dict) -> int:
    return r.get("pine_files", 0) + r.get("pinescript_files", 0) + r.get("pn_files", 0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-pine", type=int, default=1)
    ap.add_argument("--include-txt", action="store_true")
    ap.add_argument("--txt-min", type=int, default=3)
    ap.add_argument("--include-forks", action="store_true")
    ap.add_argument("--blob-limit", type=int, default=400_000)
    ap.add_argument("--timeout", type=int, default=600)
    args = ap.parse_args()
    out = Path(args.out)
    repos = json.loads((out / "repos.json").read_text(encoding="utf-8"))

    selected = []
    for r in repos:
        if r.get("fork") and not args.include_forks:
            continue
        if r.get("tree_truncated") == "repository gone":
            continue
        why = ""
        if pine_like(r) >= args.min_pine:
            why = f"{pine_like(r)} pine files"
        elif r.get("code_hits", 0) > 0:
            why = f"{r['code_hits']} code hits"
        elif args.include_txt and r.get("txt_files", 0) >= args.txt_min:
            why = f"{r['txt_files']} txt files"
        if why:
            selected.append((r, why))
    with open(out / "fetch_selection.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["full_name", "why", "stars", "license", "size_kb"])
        for r, why in selected:
            w.writerow([r["full_name"], why, r.get("stars", ""), r.get("license", ""), r.get("size_kb", "")])
    print(f"{len(selected)} of {len(repos)} repositories selected", flush=True)

    dest_root = out / "github"
    dest_root.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1")
    failures = open(out / "fetch_failures.txt", "a", encoding="utf-8")
    done = skipped = failed = 0
    t0 = time.monotonic()
    for i, (r, why) in enumerate(selected, 1):
        owner, name = r["full_name"].split("/", 1)
        dest = dest_root / f"{owner}__{name}"
        if (dest / ".git").exists():
            skipped += 1
            continue
        url = f"https://github.com/{r['full_name']}.git"
        cmd = ["git", "clone", "--depth", "1", "--no-tags", "--quiet", f"--filter=blob:limit={args.blob_limit}", url, str(dest)]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                               timeout=args.timeout)
            ok = p.returncode == 0
            err = p.stderr.strip()
        except subprocess.TimeoutExpired:
            ok, err = False, "timeout"
        if ok:
            done += 1
            print(f"{i}/{len(selected)} {r['full_name']} ({why}) ok", flush=True)
        else:
            failed += 1
            failures.write(f"{r['full_name']}\t{err.splitlines()[-1][:200] if err else 'failed'}\n")
            failures.flush()
            print(f"{i}/{len(selected)} {r['full_name']} FAILED: {err.splitlines()[-1][:120] if err else ''}", flush=True)
    failures.close()
    print(f"[FETCH][END] selected={len(selected)} cloned={done} kept={skipped} failed={failed} s={time.monotonic() - t0:.0f}",
          flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

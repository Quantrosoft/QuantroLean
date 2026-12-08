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
"""Discover the GitHub repositories that hold Pine Script files - the test corpus of the Pine compiler and runtime.

Needs the GitHub CLI (`gh`, logged in); every request goes through `gh api`. Three routes, in this order, each written
to <out>/repos.json as soon as it is complete so that fetch.py can start on a partial list:

 1. repository search - topics and name/description keywords (REPO_QUERIES); a query with more than the API's window
    of 1000 results is sliced by stars, then by creation year;
 2. code search - files with the extensions .pine, .pinescript and .pn that contain one of the keywords in
    CODE_KEYWORDS (the API needs a search term; "version" is in every script from Pine v2 on, "study" catches the v1
    scripts); a slice with more than 1000 files is split by file size until it fits;
 3. the git tree of every candidate repository (default branch, recursive) - counts the Pine-like files (.pine,
    .pinescript, .pn), the .txt files (many authors store scripts as text) and records whether the listing was
    truncated; repositories that only the code search found get their metadata (stars, license, fork, size) first.

Output in <out>: repos.json (one record per repository: full_name, html_url, stars, license, fork, archived, pushed_at,
default_branch, size_kb, topics, description, sources, code_hits, pine_files, pinescript_files, pn_files, txt_files,
tree_truncated, pine_paths) and repos.csv (the same without the paths, sorted by Pine file count). Rate limits are
respected by pacing (search 30/min, code search 10/min, core 5000/h) and by waiting when the API answers 403/429.

    python discover.py --out <folder> [--skip-repo-search] [--skip-code-search] [--skip-trees] [--max-tree-size-kb N]

Re-running resumes: repositories already listed in repos.json keep their tree counts; --skip-repo-search then adds only
the code search (route 2) and the trees of the repositories it finds."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from pathlib import Path

REPO_QUERIES = [
    "topic:pinescript", "topic:pine-script", "topic:pine-script-v6", "topic:pine-script-v5", "topic:pinescript-v5",
    "topic:pinescript-indicators", "topic:pine-script-indicators", "topic:tradingview-indicators",
    "topic:tradingview-strategies", "topic:tradingview-pinescript", "topic:tradingview",
    "pinescript in:name,description", "pine-script in:name,description", '"pine script" in:name,description',
    "tradingview indicator in:name,description", "tradingview strategy in:name,description",
    "tradingview indicators in:name,description", "tradingview strategies in:name,description",
]
CODE_KEYWORDS = ["version", "study"]
CODE_EXTENSIONS = ["pine", "pinescript", "pn"]
STAR_SLICES = ["stars:>=200", "stars:50..199", "stars:10..49", "stars:3..9", "stars:1..2", "stars:0"]
YEAR_SLICES = [f"created:{y}-01-01..{y}-12-31" for y in range(2011, 2028)]
PINE_EXT = {".pine": "pine_files", ".pinescript": "pinescript_files", ".pn": "pn_files", ".txt": "txt_files"}


class Api:
    """GitHub REST through `gh api`, paced per rate-limit class, waiting when the API asks for it."""

    def __init__(self) -> None:
        self.last = {"search": 0.0, "code": 0.0, "core": 0.0}
        self.gap = {"search": 2.2, "code": 6.5, "core": 0.8}
        self.calls = 0

    def get(self, path: str, params: dict[str, str] | None = None, kind: str = "core") -> dict:
        wait = self.gap[kind] - (time.monotonic() - self.last[kind])
        if wait > 0:
            time.sleep(wait)
        cmd = ["gh", "api", "-X", "GET", path]
        for k, v in (params or {}).items():
            cmd += ["-f", f"{k}={v}"]
        for attempt in range(8):
            self.last[kind] = time.monotonic()
            self.calls += 1
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if p.returncode == 0:
                try:
                    data = json.loads(p.stdout)
                except json.JSONDecodeError:
                    return {}
                return data if isinstance(data, dict) else {"items": data}
            err = (p.stderr or p.stdout).strip()
            low = err.lower()
            if "rate limit" in low or "abuse" in low or "secondary" in low or "HTTP 403" in err or "HTTP 429" in err:
                pause = 70 * (attempt + 1)
                print(f"  rate limited on {path}: waiting {pause} s", flush=True)
                time.sleep(pause)
                continue
            if any(code in err for code in ("HTTP 404", "HTTP 409", "HTTP 451", "HTTP 422")):
                print(f"  {err.splitlines()[0][:160]} on {path} {params or ''}", flush=True)
                return {}
            print(f"  error on {path} (attempt {attempt + 1}): {err[:200]}", flush=True)
            time.sleep(15)
        raise SystemExit(f"giving up on {path}")


def meta_from_repo(item: dict) -> dict:
    return {
        "html_url": item.get("html_url"),
        "stars": item.get("stargazers_count", 0),
        "license": (item.get("license") or {}).get("spdx_id"),
        "fork": item.get("fork", False),
        "archived": item.get("archived", False),
        "pushed_at": item.get("pushed_at"),
        "default_branch": item.get("default_branch"),
        "size_kb": item.get("size", 0),
        "topics": item.get("topics", []),
        "description": (item.get("description") or "")[:200],
    }


def note_source(rec: dict, label: str) -> None:
    rec.setdefault("sources", [])
    if label not in rec["sources"]:
        rec["sources"].append(label)


def search_repos(api: Api, q: str, found: dict[str, dict], label: str) -> None:
    total = api.get("search/repositories", {"q": q, "per_page": "1"}, "search").get("total_count", 0)
    print(f"repos: {q} -> {total}", flush=True)
    if total == 0:
        return
    if total > 1000:
        if "stars:" not in q:
            for s in STAR_SLICES:
                search_repos(api, f"{q} {s}", found, label)
            return
        if "created:" not in q:
            for y in YEAR_SLICES:
                search_repos(api, f"{q} {y}", found, label)
            return
        print(f"  slice still over the window ({total}), taking its first 1000", flush=True)
    pages = (min(total, 1000) + 99) // 100
    for page in range(1, pages + 1):
        data = api.get("search/repositories", {"q": q, "per_page": "100", "page": str(page)}, "search")
        items = data.get("items", [])
        for item in items:
            rec = found.setdefault(item["full_name"], {"full_name": item["full_name"]})
            rec.update(meta_from_repo(item))
            note_source(rec, label)
        if len(items) < 100:
            break


def search_code(api: Api, q: str, lo: int, hi: int | None, found: dict[str, dict], label: str) -> None:
    sq = f"{q} size:{lo}..{hi}" if hi is not None else f"{q} size:>={lo}"
    total = api.get("search/code", {"q": sq, "per_page": "1"}, "code").get("total_count", 0)
    print(f"code: {sq} -> {total}", flush=True)
    if total == 0:
        return
    if total > 1000:
        if hi is None:
            search_code(api, q, lo, lo * 2, found, label)
            search_code(api, q, lo * 2 + 1, None, found, label)
            return
        if hi > lo:
            mid = (lo + hi) // 2
            search_code(api, q, lo, mid, found, label)
            search_code(api, q, mid + 1, hi, found, label)
            return
        print(f"  one size still over the window ({total}), taking its first 1000", flush=True)
    pages = (min(total, 1000) + 99) // 100
    for page in range(1, pages + 1):
        data = api.get("search/code", {"q": sq, "per_page": "100", "page": str(page)}, "code")
        items = data.get("items", [])
        for item in items:
            repo = item.get("repository") or {}
            full = repo.get("full_name")
            if not full:
                continue
            rec = found.setdefault(full, {"full_name": full})
            rec["code_hits"] = rec.get("code_hits", 0) + 1
            rec.setdefault("html_url", repo.get("html_url"))
            rec.setdefault("fork", repo.get("fork", False))
            rec.setdefault("description", (repo.get("description") or "")[:200])
            note_source(rec, label)
        if len(items) < 100:
            break


def list_tree(api: Api, rec: dict, max_size_kb: int) -> None:
    if rec.get("size_kb", 0) > max_size_kb:
        rec["tree_truncated"] = "skipped (repository too large)"
        return
    branch = rec.get("default_branch") or "HEAD"
    data = api.get(f"repos/{rec['full_name']}/git/trees/{branch}", {"recursive": "1"}, "core")
    counts = {v: 0 for v in PINE_EXT.values()}
    paths: list[str] = []
    for entry in data.get("tree", []):
        if entry.get("type") != "blob":
            continue
        path = entry.get("path", "")
        dot = path.rfind(".")
        ext = path[dot:].lower() if dot >= 0 else ""
        key = PINE_EXT.get(ext)
        if key:
            counts[key] += 1
            if key != "txt_files" and len(paths) < 2000:
                paths.append(path)
    rec.update(counts)
    rec["tree_truncated"] = bool(data.get("truncated", False)) if data else "no tree"
    rec["pine_paths"] = paths


def save(out: Path, found: dict[str, dict]) -> None:
    recs = sorted(found.values(), key=lambda r: -(r.get("pine_files", 0) + r.get("pinescript_files", 0) + r.get("pn_files", 0)))
    (out / "repos.json").write_text(json.dumps(recs, indent=1), encoding="utf-8")
    columns = ["full_name", "stars", "license", "fork", "archived", "pushed_at", "size_kb", "code_hits", "pine_files",
               "pinescript_files", "pn_files", "txt_files", "tree_truncated", "sources", "description"]
    with open(out / "repos.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for r in recs:
            w.writerow(["|".join(r[c]) if c == "sources" else r.get(c, "") for c in columns])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--skip-repo-search", action="store_true")
    ap.add_argument("--skip-code-search", action="store_true")
    ap.add_argument("--skip-trees", action="store_true")
    ap.add_argument("--max-tree-size-kb", type=int, default=2_000_000)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    found: dict[str, dict] = {}
    if (out / "repos.json").exists():
        found = {r["full_name"]: r for r in json.loads((out / "repos.json").read_text(encoding="utf-8"))}
        print(f"resuming with {len(found)} repositories from repos.json", flush=True)
    api = Api()
    t0 = time.monotonic()

    for q in ([] if args.skip_repo_search else REPO_QUERIES):
        search_repos(api, q, found, q)
    save(out, found)
    print(f"after repository search: {len(found)} repositories, {api.calls} calls, {time.monotonic() - t0:.0f} s", flush=True)

    if not args.skip_code_search:
        for ext in CODE_EXTENSIONS:
            for kw in CODE_KEYWORDS:
                search_code(api, f"{kw} extension:{ext}", 0, None, found, f"code:{kw}:{ext}")
            save(out, found)
        print(f"after code search: {len(found)} repositories, {api.calls} calls, {time.monotonic() - t0:.0f} s", flush=True)

    if not args.skip_trees:
        todo = [r for r in found.values() if "pine_paths" not in r]
        todo.sort(key=lambda r: -r.get("code_hits", 0))
        print(f"listing the trees of {len(todo)} repositories", flush=True)
        for i, rec in enumerate(todo, 1):
            if "stars" not in rec:
                meta = api.get(f"repos/{rec['full_name']}", None, "core")
                if meta:
                    rec.update(meta_from_repo(meta))
                else:
                    rec["tree_truncated"] = "repository gone"
                    rec["pine_paths"] = []
                    continue
            list_tree(api, rec, args.max_tree_size_kb)
            if i % 100 == 0:
                save(out, found)
                print(f"  {i}/{len(todo)} trees, {api.calls} calls, {time.monotonic() - t0:.0f} s", flush=True)
        save(out, found)

    with_pine = sum(1 for r in found.values() if r.get("pine_files", 0) + r.get("pinescript_files", 0) + r.get("pn_files", 0) > 0)
    files = sum(r.get("pine_files", 0) + r.get("pinescript_files", 0) + r.get("pn_files", 0) for r in found.values())
    print(f"[DISCOVER][END] repositories={len(found)} with_pine_files={with_pine} pine_files={files} calls={api.calls} "
          f"s={time.monotonic() - t0:.0f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

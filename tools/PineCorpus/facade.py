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
"""Fetch the published Pine libraries the scripts import, at the version they import, from TradingView.

Every `import <user>/<library>/<version>` of the given scripts (and, in turn, of every library fetched) that the library
folder given with `--libraries` does not hold as that exact version (<libraries>/<user>/<library>/[v]<version>.pine; a
copy of unknown version does not count) is fetched from TradingView's pine-facade service, the service TradingView's
own editor reads published libraries from, in two requests:

- `lib_list/?lib_id_prefix=<user>/<library>&ignore_case=true` lists the published libraries whose id starts with that
  prefix; each row has the id `<user>/<library>/<latest version>` (`libId`) and the publication (`scriptIdPart`). Only a
  row whose id is the import's user and library (case-insensitive, as TradingView compares them) is taken; a library
  whose account was renamed after publishing keeps the earlier user in its id (HeWhoMustNotBeNamed/DrawingTypes/2 of
  the user Trendoscope), one published after the rename has the new user only, and an import under another name than
  the id is reported as not found, never matched by guess.
- `get/<scriptIdPart>/<version>?no_4xx=true` returns that version's source as TradingView serves it today (`source`)
  with its access (`scriptAccess`). Only open-source libraries (`open_no_auth`) are readable without an account; any
  other access is reported. The source is taken only when its `library()` title is the import's library name.

Each library is written as <out>/<user>/<library>/<version>.pine with the user and library of the id, the source as
served (UTF-8), so `libraries.py --vendored <out>` takes it as an exact version. <out>/manifest.json records every
library with its request, publication, served version, dates and SHA-256, and every import not fetched with the reason.
A library already in <out> is not fetched again (delete it to refresh it). Requests are paced (`--delay`, default
1 s) and retried after a pause on HTTP 429 and 5xx. An import TradingView does not serve (no library with that id, a
later version than published, not open source, another title) is recorded with the reason; a request that fails
otherwise is recorded too and makes the exit code 1.

    python -I facade.py --libraries <folder> --out <folder> [--delay 1.0] [--dry-run] <file-or-directory>...
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://pine-facade.tradingview.com/pine-facade"
USER_AGENT = "QuantroLean PineCorpus library fetcher"
# `import user/library/version`: names as the compiler's parser reads them (identifiers joined by '-')
PART = r"[A-Za-z_][A-Za-z0-9_]*(?:[ \t]*-[ \t]*[A-Za-z0-9_]+)*"
# an import line may hold several imports separated by commas (published: `import PineCoders/Time/3 as pct, import
# kaigouthro/hsvColor/15 as kai, ...`)
IMPORT_LINE_RE = re.compile(r"^[ \t]*import[ \t].*$", re.MULTILINE)
IMPORT_RE = re.compile(rf"(?:^|,)[ \t]*import[ \t]+({PART})[ \t]*/[ \t]*({PART})[ \t]*/[ \t]*([0-9]+)\b")
LIBRARY_RE = re.compile(r"^[ \t]*library[ \t]*\([ \t]*(?:title[ \t]*=[ \t]*)?(\"|')((?:\\.|(?!\1).)*)\1", re.MULTILINE)
RETRIES = 6


def imports(text: str) -> list[tuple[str, str, int]]:
    return [(re.sub(r"[ \t]", "", m.group(1)), re.sub(r"[ \t]", "", m.group(2)), int(m.group(3)))
            for line in IMPORT_LINE_RE.finditer(text) for m in IMPORT_RE.finditer(line.group(0))]


def scripts(paths: list[str]):
    for p in map(Path, paths):
        if p.is_dir():
            yield from sorted(p.rglob("*.pine"))
        elif p.is_file():
            yield p
        else:
            raise SystemExit(f"no file or folder {p}")


def held(folder: Path, user: str, library: str, version: int) -> Path | None:
    for name in (f"{version}.pine", f"v{version}.pine"):
        path = folder / user / library / name
        if path.is_file():
            return path
    return None


class Facade:
    def __init__(self, delay: float):
        self.delay = delay
        self.last = 0.0
        self.requests = 0

    def get(self, path: str):
        url = f"{BASE}/{path}"
        for attempt in range(RETRIES):
            wait = self.last + self.delay - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            self.requests += 1
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
                    return url, json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500:
                    raise RuntimeError(f"HTTP {e.code}") from None
                pause = 30 * 2 ** attempt
            except (urllib.error.URLError, TimeoutError) as e:
                pause = 30 * 2 ** attempt
                if attempt == RETRIES - 1:
                    raise RuntimeError(f"no answer ({e})") from None
            print(f"[FACADE] {url}: retry in {pause} s", flush=True)
            time.sleep(pause)
        raise RuntimeError(f"no answer after {RETRIES} attempts")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--libraries", required=True, help="the library folder of libraries.py (exact versions held there are not fetched)")
    ap.add_argument("--out", required=True, help="the folder the fetched libraries go to")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between two requests")
    ap.add_argument("--dry-run", action="store_true", help="list the imports to fetch, fetch nothing")
    ap.add_argument("paths", nargs="+", help="scripts or folders of scripts")
    args = ap.parse_args()
    libraries, out = Path(args.libraries), Path(args.out)
    if not libraries.is_dir():
        print(f"no folder {libraries}", file=sys.stderr)
        return 2

    # the imports of the scripts, by user/library/version as TradingView compares them (case-insensitive)
    wanted: dict[str, dict] = {}
    files = 0
    for path in scripts(args.paths):
        files += 1
        for user, library, version in imports(path.read_text(encoding="utf-8", errors="replace")):
            key = f"{user.lower()}/{library.lower()}/{version}"
            entry = wanted.setdefault(key, {"user": user, "library": library, "version": version, "scripts": 0, "first": str(path)})
            entry["scripts"] += 1
    print(f"[FACADE] {files} scripts, {len(wanted)} distinct imports", flush=True)

    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {"libraries": {}}
    fetched: dict[str, dict] = manifest["libraries"]
    missing: dict[str, dict] = {}
    queue = sorted(wanted)
    in_folder = errors = 0
    facade = Facade(args.delay)
    lists: dict[str, tuple[str, list]] = {}
    while queue:
        key = queue.pop(0)
        entry = wanted[key]
        user, library, version = entry["user"], entry["library"], entry["version"]
        if held(libraries, user, library, version) is not None:
            in_folder += 1
            continue
        if key in fetched and held(out, fetched[key]["user"], fetched[key]["library"], version) is not None:
            continue
        if args.dry_run:
            missing[key] = {**entry, "reason": "not fetched (dry run)"}
            continue
        try:
            prefix = f"{user}/{library}".lower()
            if prefix not in lists:
                lists[prefix] = facade.get(f"lib_list/?lib_id_prefix={urllib.parse.quote(f'{user}/{library}', safe='')}&ignore_case=true")
            list_url, rows = lists[prefix]
            row = next((r for r in rows if isinstance(r, dict) and str(r.get("libId", "")).lower().rsplit("/", 1)[0] == prefix), None)
            if row is None or not row.get("scriptIdPart"):
                raise LookupError("no published library has this id")
            id_user, id_library, latest = str(row["libId"]).split("/")
            if version > int(latest):
                raise LookupError(f"the latest version is {latest}")
            get_url, payload = facade.get(f"get/{urllib.parse.quote(row['scriptIdPart'], safe='')}/{version}?no_4xx=true")
            if not isinstance(payload, dict) or not isinstance(payload.get("source"), str):
                raise LookupError(f"no source served ({json.dumps(payload)[:200]})")
            if payload.get("scriptAccess") != "open_no_auth":
                raise LookupError(f"access {payload.get('scriptAccess')}")
            source = payload["source"]
            title = LIBRARY_RE.search(source)
            if title is None or title.group(2).lower() != library.lower():
                raise LookupError(f"the source's library() title is {title.group(2) if title else 'missing'}")
        except (LookupError, RuntimeError) as e:
            missing[key] = {**entry, "reason": str(e)}
            errors += isinstance(e, RuntimeError)
            print(f"[FACADE] {user}/{library}/{version}: {e}", flush=True)
            continue
        path = out / id_user / id_library / f"{version}.pine"
        path.parent.mkdir(parents=True, exist_ok=True)
        data = source.encode("utf-8")
        path.write_bytes(data)
        fetched[key] = {
            "import": f"{user}/{library}/{version}", "user": id_user, "library": id_library, "version": version,
            "lib_id": row["libId"], "publication": row["scriptIdPart"], "served_version": payload.get("version"),
            "created": payload.get("created"), "updated": payload.get("updated"), "access": payload.get("scriptAccess"),
            "list_url": list_url, "get_url": get_url, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "fetched_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        print(f"[FACADE] {user}/{library}/{version} -> {path} ({len(data)} bytes)", flush=True)
        # the library's own imports
        for u, lib, v in imports(source):
            k = f"{u.lower()}/{lib.lower()}/{v}"
            if k not in wanted:
                wanted[k] = {"user": u, "library": lib, "version": v, "scripts": 0, "first": str(path)}
                queue.append(k)

    if not args.dry_run:
        out.mkdir(parents=True, exist_ok=True)
        manifest["libraries"] = dict(sorted(fetched.items()))
        manifest["not_fetched"] = dict(sorted(missing.items()))
        manifest["imports"] = len(wanted)
        manifest_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    else:
        for key, entry in sorted(missing.items(), key=lambda kv: -kv[1]["scripts"]):
            print(f"  {entry['scripts']:5d}  {entry['user']}/{entry['library']}/{entry['version']}")
    print(f"[FACADE][END] imports={len(wanted)} in_folder={in_folder} fetched={len(fetched)} "
          f"not_fetched={len(missing)} errors={errors} requests={facade.requests}", flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

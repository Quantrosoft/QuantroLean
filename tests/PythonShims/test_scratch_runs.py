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
"""[SCRATCH] run_corpus.py --scratch: a bot runs in the scratch folder and its results come to the same place as without it.

    python -I tests/PythonShims/test_scratch_runs.py"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKER = '''import json, sys, time
from pathlib import Path
a = sys.argv[1:]
rd, src = Path(a[a.index("--run-dir") + 1]), Path(a[a.index("--file") + 1])
what = src.read_text()
(rd / "where.txt").write_text(str(rd))
(rd / "equity_x.csv").write_text("1")
(rd / "sub" / "_disk").mkdir(parents=True, exist_ok=True)
(rd / "sub" / "_disk" / "log.txt").write_text("the author's own")
(rd / "sub" / "kept.txt").write_text("kept")
if what == "crash":
    sys.exit("no result")
if what == "hangs":
    while True:
        pass
ok = what == "ok" or "--modules" not in a
out = {"status": "ok" if ok else "error", "repo_modules": "--modules" in a, "n": 1}
if not ok:
    out["error"] = {"type": "ImportError", "msg": "a module of the repository"}
(rd / "sub" / "result.json").write_text("the program's own file of that name")
(rd / "result.json").write_text(json.dumps(out))
'''


def pool(work, out, *more):
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "BotCorpus" / "run_corpus.py"), "--inventory", str(work / "inventory.csv"), "--platform", "x",
                        "--corpus", str(work / "corpus"), "--worker", str(work / "worker.py"), "--out", str(out), "--workers", "2", "--timeout", "4", "--resume",
                        *more, "--", "--modules", "none"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads((out / "done.txt").read_text())


def files(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def main():
    work = Path(tempfile.mkdtemp(prefix="scratch_runs_"))
    try:
        (work / "corpus").mkdir()
        rows = []
        for i, what in enumerate(("ok", "modules", "crash", "hangs")):
            sha = f"{i}" * 64
            (work / "corpus" / f"{sha}.txt").write_text(what)
            rows.append(f"x;{sha};txt;bot")
        (work / "inventory.csv").write_text("platform;sha256;ext;kind\n" + "\n".join(rows) + "\n")
        (work / "worker.py").write_text(WORKER)
        plain, scratch = pool(work, work / "plain"), pool(work, work / "out", "--scratch", str(work / "fast"))
        assert plain == scratch == {"ok": 2, "error": 2, "skipped": 0, "other": 0}, (plain, scratch)
        for i in range(4):
            a, b = work / "plain" / (f"{i}" * 12), work / "out" / (f"{i}" * 12)
            x, y = (json.loads((d / "result.json").read_text()) for d in (a, b))
            x.pop("seconds", None), y.pop("seconds", None)
            assert x == y, (x, y)
            assert files(b) == [f for f in files(a) if "_disk" not in f], (files(a), files(b))
            assert (b / "where.txt").read_text().startswith(str(work / "fast")), "it ran elsewhere"
        assert json.loads((work / "out" / ("1" * 12) / "result.json").read_text())["modules_fallback"]["type"] == "ImportError"
        assert not [p for p in (work / "fast").rglob("*") if p.is_file()], "something is left in the scratch folder"

        # a pool that was ended: a torn run in both places is made again, a finished one stays
        torn, left = work / "out" / ("0" * 12), next((work / "fast").iterdir()) / ("0" * 12)
        (torn / "result.json").unlink()
        (torn / "old.txt").write_text("of the run before")
        left.mkdir()
        (left / "old.txt").write_text("of the run before")
        again = pool(work, work / "out", "--scratch", str(work / "fast"))
        assert again == {"ok": 1, "error": 0, "skipped": 3, "other": 0}, again
        assert (torn / "result.json").exists() and not (torn / "old.txt").exists() and not left.exists()
        print("scratch runs: all checks passed")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()

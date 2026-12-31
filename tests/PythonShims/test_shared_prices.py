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
"""[SHARED-PRICES] one file per content, written once, read by Node with its rights, forgotten when no run asks for it any more.

    python -I tests/PythonShims/test_shared_prices.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "Shims" / "Python"))
WORK = Path(tempfile.mkdtemp(prefix="shared_prices_"))
os.environ["LOCALAPPDATA"] = str(WORK)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import jsrun, shared_prices  # noqa: E402


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name, flush=True)
    return ok


def main():
    good, where = [], shared_prices.folder()
    good.append(check("the folder lies beside the bars", where == WORK / "Quantrosoft" / "BotCorpus" / "price_files"))
    a = np.arange(5000.0)
    one = shared_prices.lay([a, a + 1])
    good.append(check("the columns stand one behind the other", np.array_equal(np.fromfile(one), np.concatenate([a, a + 1]))))
    os.utime(one, (time.time() - 3 * 86400,) * 2)
    written = one.stat().st_ctime_ns, one.read_bytes()
    two = shared_prices.lay([a, a + 1])
    good.append(check("the same numbers are the same file", two == one and len(list(where.iterdir())) == 1 and one.read_bytes() == written[1]))
    good.append(check("a file that is asked for counts as new", time.time() - one.stat().st_mtime < 60))
    other = shared_prices.lay([a, a + 1.0000000001])
    good.append(check("one number apart is another file", other != one and len(list(where.iterdir())) == 2))
    one.write_bytes(b"torn")
    good.append(check("a file of the wrong size is written again", shared_prices.lay([a, a + 1]) == one and one.stat().st_size == 80000))
    code = ("import sys, numpy as np; sys.path.insert(0, sys.argv[1]); from quantrolean_shims import shared_prices as s; a = np.arange(5000.0);"
            "print(s.lay([a + 3]), flush=True); print(s.lay([a + 4]), flush=True); sys.stdin.readline()")
    run = subprocess.Popen([sys.executable, "-c", code, str(ROOT / "src" / "Shims" / "Python")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    theirs = [Path(run.stdout.readline().strip()) for _ in range(2)]
    long_ago = (time.time() - shared_prices.KEPT_MINUTES * 60 - 60,) * 2
    loose = where / ("0" * 32 + ".f64")
    loose.write_bytes(bytes(8))
    for p in (one, other, loose, *theirs):
        os.utime(p, long_ago)
    third = shared_prices.lay([a + 7])
    good.append(check("a file nobody holds and nobody asked for is removed", not loose.exists() and third.exists()))
    good.append(check("the files of this run and of another one that lives stay", one.exists() and other.exists() and all(p.exists() for p in theirs)))
    run.communicate("end")
    for p in theirs:
        os.utime(p, long_ago)
    shared_prices.lay([a + 8])
    good.append(check("when that run has ended its files go", not any(p.exists() for p in theirs)))
    code = ("import sys, time, numpy as np; sys.path.insert(0, sys.argv[1]); from quantrolean_shims import shared_prices as s; n = 0" + chr(10) +
            "for k in range(60):" + chr(10) + "    while time.time() < float(sys.argv[2]) + k * 0.05: pass" + chr(10) +
            "    n += s.lay([np.arange(3000.0) - k]).stat().st_size == 24000" + chr(10) + "print(n)")
    start = str(time.time() + 4)
    runs = [subprocess.Popen([sys.executable, "-c", code, str(ROOT / "src" / "Shims" / "Python"), start], stdout=subprocess.PIPE, text=True) for _ in range(6)]
    laid = [p.communicate()[0].strip() for p in runs]
    good.append(check(f"six runs that lay the same files at the same moment all get them {laid}", laid == ["60"] * 6))
    good.append(check("no part of a file is left", not list(where.glob("*.part"))))

    t = pd.date_range("2026-01-05", periods=300, freq="min", tz="UTC")
    c = 100 + np.sin(np.arange(300) / 7)
    chart = jsrun.columns(pd.DataFrame({"date": t, "open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1.0}))
    good.append(check("a chart names the shared file and its length", Path(chart["file"]).parent == where and chart["n"] == 300))
    if shutil.which("node"):
        host = WORK / "js"
        host.mkdir()
        (host / "read.js").write_text("const fs = require('fs'), job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')); let refused = 0;"
                                      "try { fs.writeFileSync(job.chart.file, 'x'); } catch (e) { refused = 1; }"
                                      "fs.writeFileSync(job.out, JSON.stringify({ bytes: fs.readFileSync(job.chart.file).length, refused }));", encoding="utf-8")
        jsrun.JS, run = host, WORK / "run"
        run.mkdir()
        said = jsrun.call({"chart": chart}, run, 30, {}, host="read.js")
        good.append(check(f"Node reads the shared file and may not write it {json.dumps(said)[:200]}", said == {"bytes": 300 * 6 * 8, "refused": 1}))
        good.append(check("nothing of the prices lies in the run folder", not list(run.glob("*.f64"))))
    print(f"{sum(good)} of {len(good)}")
    return 0 if all(good) else 1


if __name__ == "__main__":
    code = main()
    shutil.rmtree(WORK, ignore_errors=True)
    sys.exit(code)

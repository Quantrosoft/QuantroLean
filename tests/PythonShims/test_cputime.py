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
"""quantrolean_shims/cputime.py: a limit in processor time - a busy child is ended at it, an idle one after a while, a held one is not ended.
run_mt5_python.Run.finish: whoever comes second waits until the result is written [ONE-END].

    python tests/PythonShims/test_cputime.py"""
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SHIMS = Path(__file__).resolve().parents[2] / "src/Shims/Python"
sys.path.insert(0, str(SHIMS))
from quantrolean_shims import cputime  # noqa: E402

PY = [sys.executable, "-I", "-c"]
BUSY = "import time; t = time.process_time()@while time.process_time() - t < {}: pass@print('done')".replace("@", chr(10))
# two threads come to the end of one run, the first of them needs a second to write
RACE = """import json, os, sys, threading, time
sys.path.insert(0, sys.argv[1])
sys.argv = ["x", "--file", "x", "--run-dir", sys.argv[2], "--quotes", "x"]
from quantrolean_shims import run_mt5_python as host
r = host.Run.__new__(host.Run)
r.run_dir, r.wrote, r.end, r.clock = sys.argv[4], "", threading.RLock(), None
def write():
    with open(os.path.join(r.run_dir, "result.json"), "w") as f:
        f.write('{"status": ')
        f.flush()
        time.sleep(1)
        f.write('"ok"}')
r.write = write
threading.Thread(target=r.finish).start()
time.sleep(0.3)
r.finish()
"""


def ended(command, limit) -> float:
    t = time.time()
    try:
        cputime.run(command, limit, capture=True)
    except subprocess.TimeoutExpired:
        return time.time() - t
    raise AssertionError("not ended")


def main():
    before = cputime.spent()
    sum(range(3_000_000))
    assert cputime.spent() > before
    p = cputime.run(PY + ["print('done')"], 30, capture=True)
    assert p.returncode == 0 and p.stdout.strip() == "done", p
    ended(PY + [BUSY.format(60)], 2)
    cputime.QUIET = 4
    assert ended(PY + ["import time; time.sleep(90)"], 30) < 60
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([sys.executable, "-c", RACE, str(SHIMS), d], timeout=120, stdin=subprocess.DEVNULL)
        assert json.loads(Path(d, "result.json").read_text()) == {"status": "ok"}
    try:
        import psutil
    except ImportError:
        print("test_cputime: passed (no psutil: a held child is not known)")
        return
    # held for twice as long as an idle child may live, then let go
    found, done = [], []

    def hold():
        while not found:
            found.extend(c for c in psutil.Process().children() if "process_time" in " ".join(c.cmdline()))
            time.sleep(0.1)
        found[0].suspend()
        time.sleep(9)
        done.append(1)
        found[0].resume()

    threading.Thread(target=hold).start()
    p = cputime.run(PY + [BUSY.format(3)], 20, capture=True)
    assert done and p.stdout.strip() == "done", p
    print("test_cputime: passed")


if __name__ == "__main__":
    main()

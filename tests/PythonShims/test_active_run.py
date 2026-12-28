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
"""tools/BotCorpus/active_run.py: a child that finishes, one that runs too long [ACTIVE-TIMEOUT], one that reserves too much [MEMORY-LIMIT].

    python tests/PythonShims/test_active_run.py"""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/BotCorpus"))
import active_run  # noqa: E402

PY = [sys.executable, "-I", "-c"]
# reserves 3 GB without touching them, in a child of its own
BIG = "import subprocess, sys; subprocess.run([sys.executable, '-I', '-c', 'import time; m = bytearray(3 << 30); time.sleep(60)'])"


def main():
    r = active_run.run(PY + ["print('done')"], timeout=60, capture_output=True, text=True, poll=.5, memory_gb=2)
    assert r.returncode == 0 and r.stdout.strip() == "done", r
    t = time.time()
    try:
        active_run.run(PY + ["import time; time.sleep(60)"], timeout=2, poll=.5, memory_gb=2)
        raise AssertionError("no timeout")
    except subprocess.TimeoutExpired as e:
        assert not isinstance(e, active_run.OverMemory) and time.time() - t < 30, e
    if active_run.psutil is None:
        print("test_active_run: passed (no psutil: no memory limit)")
        return
    # [CPU-LIMIT] two busy seconds of processor time: not ended at 5, ended at 1
    busy = "import time; t = time.process_time()" + chr(10) + "while time.process_time() - t < 2: pass"
    assert active_run.run(PY + [busy], timeout=5, poll=.5).returncode == 0
    try:
        active_run.run(PY + [busy], timeout=1, poll=.2)
        raise AssertionError("no timeout")
    except subprocess.TimeoutExpired:
        pass
    # held for longer than its timeout, then let go
    before = {c.pid for c in active_run.psutil.Process().children()}      # the child of the run before may still be listed
    def hold():
        while True:
            try:
                child = next(c for c in active_run.psutil.Process().children() if c.pid not in before and "process_time" in " ".join(c.cmdline()))
                child.suspend()
                break
            except (StopIteration, active_run.psutil.Error):
                time.sleep(.1)
        time.sleep(8)
        child.resume()

    threading.Thread(target=hold).start()
    t = time.time()
    assert active_run.run(PY + [busy], timeout=5, poll=.5).returncode == 0 and time.time() - t > 8
    t = time.time()
    try:
        active_run.run(PY + [BIG], timeout=60, poll=.5, memory_gb=2)
        raise AssertionError("no memory limit")
    except active_run.OverMemory:
        assert time.time() - t < 30
    # [WRITE-LIMIT] a file written anew again and again: small on the disk, much in all
    with tempfile.TemporaryDirectory() as d:
        try:
            active_run.run(PY + ["import sys, time" + chr(10) + "while True: open(sys.argv[1], 'wb').write(bytes(20 << 20)); time.sleep(.05)", d + "/table.csv"], timeout=60, poll=.5, write_gb=.2)
            raise AssertionError("no limit of what is written")
        except active_run.OverWritten:
            assert time.time() - t < 60
        assert active_run.run(PY + ["import sys; open(sys.argv[1], 'wb').write(bytes(20 << 20))", d + "/once.csv"], timeout=60, poll=.5, write_gb=.2).returncode == 0
    print("test_active_run: passed")


if __name__ == "__main__":
    main()

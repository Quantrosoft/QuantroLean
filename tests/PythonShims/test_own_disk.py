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
"""[OWN-DISK], [OWN-FOLDERS], [LOOP-SOCKETS] and [NO-SHELL]: what a script writes outside its run folder.

  python -I -B test_own_disk.py

Runs itself once more as the "script": a process of its own with the sandbox on, because audit hooks and the replaced
functions stay for the life of a process."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))


def refused(call, *args):
    try:
        call(*args)
    except PermissionError:
        return True
    return False


def script(run: Path, out: Path):
    """what a corpus file might do; out is a folder outside the run folder that holds real.txt"""
    import asyncio
    import glob
    import logging
    import shutil
    import sqlite3
    import urllib.request

    import pandas as pd
    from quantrolean_shims import owndisk, sandbox
    os.chdir(run)
    sandbox.install(str(run))
    logs = out / "logs" / "a"
    os.makedirs(logs, exist_ok=True)
    os.makedirs(logs, exist_ok=True)
    assert logs.exists() and os.path.isdir(logs) and logs.is_dir()
    try:
        os.mkdir(logs)
        raise AssertionError("a folder made twice")
    except FileExistsError:
        pass
    try:
        os.mkdir(out)
        raise AssertionError("a real folder made again")
    except FileExistsError:
        pass
    logging.basicConfig(filename=str(logs / "x.log"), level=logging.INFO)
    logging.info("line")
    assert "line" in (logs / "x.log").read_text()
    df = pd.DataFrame({"close": [1.0, 2.0]})
    df.to_csv(out / "results" / "r.csv")                    # a folder nobody made
    assert list(pd.read_csv(out / "results" / "r.csv")["close"]) == [1.0, 2.0]
    df.to_csv("reports/r.csv")                              # inside the run folder
    assert (run / "reports" / "r.csv").exists()
    with open(out / "real.txt", "a") as f:                  # a real file: its content comes along, itself stays
        f.write("+mine")
    assert open(out / "real.txt").read() == "real+mine"
    assert sorted(os.listdir(out)) == ["logs", "real.txt", "real2.txt", "results"]
    assert sorted(os.path.basename(p) for p in glob.glob(str(out / "*.txt"))) == ["real.txt", "real2.txt"]
    assert sorted(p.name for p in out.iterdir()) == ["logs", "real.txt", "real2.txt", "results"]
    os.replace(out / "results" / "r.csv", out / "results" / "s.csv")
    assert not (out / "results" / "r.csv").exists() and (out / "results" / "s.csv").exists()
    for where in (run, out / "state"):                      # [RENAME-REPLACES]
        where.mkdir(exist_ok=True)
        for k in range(3):
            (where / "state.tmp").write_text(str(k))
            (where / "state.tmp").rename(where / "state.json")
        assert (where / "state.json").read_text() == "2" and not (where / "state.tmp").exists()
    shutil.rmtree(out / "state")
    shutil.rmtree(out / "results")
    assert not (out / "results").exists()
    assert refused(os.remove, out / "real2.txt") and refused(os.rename, out / "real2.txt", out / "moved.txt")
    shutil.copy2(out / "real2.txt", out / "logs")           # a real source, a folder of the second place
    shutil.copy(out / "real2.txt", out / "copy.txt")
    shutil.copytree(out / "logs", out / "logs2")
    shutil.move(out / "copy.txt", out / "logs2" / "moved.txt")
    assert (out / "logs" / "real2.txt").read_text() == (out / "logs2" / "moved.txt").read_text() == "real2"
    assert (out / "logs2" / "real2.txt").exists() and not (out / "copy.txt").exists()
    con = sqlite3.connect(out / "db" / "x.sqlite")
    con.execute("create table t (a int)")
    con.commit()
    con.close()
    for name in (str(out / "one.db"), (out / "the second.db").as_uri() + "?mode=rwc", "file::memory:?cache=shared"):       # [BY-ADDRESS]
        con = sqlite3.connect(name, uri=True)
        con.execute("create table t (a int)")
        con.execute("insert into t values (7)")
        con.commit()
        con.close()
    for name in ("one.db", "the second.db"):
        con = sqlite3.connect((out / name).as_uri() + "?mode=ro", uri=True)
        assert con.execute("select a from t").fetchone() == (7,)
        con.close()
    with tempfile.NamedTemporaryFile("w+") as f:
        f.write("x")
    os.chdir("/home/author/project")                        # the author's folder, not here
    Path("y.txt").write_text("y")
    assert Path("y.txt").read_text() == "y"
    os.chdir(run)

    async def main():
        await asyncio.sleep(0)
        return 5
    assert asyncio.run(main()) == 5                         # [LOOP-SOCKETS]
    assert os.system("cls") == 1                             # [NO-SHELL]
    assert refused(urllib.request.urlopen, "http://127.0.0.1:9/")
    import socket
    s = socket.socket()
    assert refused(s.bind, ("127.0.0.1", 0)) and refused(s.connect, ("127.0.0.1", 9))
    s.close()
    assert owndisk.made() and any("own disk" in e for e in sandbox.events())
    logging.shutdown()
    sandbox.suspend()
    assert not logs.exists()                                # the engine's own view: the real disk
    print("SCRIPT OK")


def main():
    with tempfile.TemporaryDirectory() as t:
        t = Path(os.path.realpath(t))
        run, out = t / "run", t / "author"
        run.mkdir()
        out.mkdir()
        (out / "real.txt").write_text("real")
        (out / "real2.txt").write_text("real2")
        r = subprocess.run([sys.executable, "-I", "-B", os.path.abspath(__file__), str(run), str(out)], capture_output=True, text=True)
        assert r.returncode == 0 and "SCRIPT OK" in r.stdout, r.stdout + r.stderr
        assert sorted(p.name for p in out.iterdir()) == ["real.txt", "real2.txt"]
        assert (out / "real.txt").read_text() == "real" and (out / "real2.txt").read_text() == "real2"
        assert not Path("/home/author").exists()
        assert (run / "_disk").is_dir()
    print("own disk: all checks passed")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        script(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        main()

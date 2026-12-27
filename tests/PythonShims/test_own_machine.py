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
"""[OWN-MACHINE], [LEAVES] and [NO-FLUSH]: what a program sees of its computer, and how it ends.

  python -I -B test_own_machine.py

Nothing here asks to end a process but the test's own child: were the layer broken, the test would fail and no program of this
computer would notice."""
import importlib.util
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def raises(kind, call, *args):
    try:
        call(*args)
    except kind:
        return True
    return False


def script(run: str, parent: int):
    """a program with the sandbox on; parent: a process that is there and that it must not see"""
    import sqlite3
    import psutil
    from quantrolean_shims import machine, sandbox
    from quantrolean_shims.runner_common import install_missing_finder
    assert psutil.pid_exists(parent)
    was = psutil.Process().nice()
    terminal = machine.beside("terminal64.exe", "C:/MetaTrader 5/terminal64.exe")
    sandbox.install(run)
    install_missing_finder(os.path.abspath(__file__))
    me = os.getpid()
    seen = list(psutil.process_iter(["pid", "name", "cmdline", "exe", "memory_info", "status", "create_time", "username"]))
    assert len(seen) == 2 and seen[0].info["pid"] == me and seen[1] is terminal and terminal.info["name"] == "terminal64.exe", seen
    assert psutil.pids() == [me, terminal.pid] and not psutil.pid_exists(parent) and raises(psutil.NoSuchProcess, psutil.Process, parent)
    assert raises(ValueError, terminal.as_dict, ["nonsense"]) and psutil.net_connections() == [] and list(psutil.win_service_iter() if os.name == "nt" else ()) == []
    own = psutil.Process()
    assert psutil.Process(me) == own and own.children(recursive=True) == [] and own.parent() is None and own.memory_info().rss > 0
    own.nice(psutil.HIGH_PRIORITY_CLASS if os.name == "nt" else was)
    assert own.nice() == was                                # it stays what the runner gave it
    # the terminal it ends is the made-up one
    assert type(terminal) is machine.Beside and psutil.Process(terminal.pid) is terminal
    terminal.terminate()
    assert psutil.wait_procs([terminal], timeout=3) and not psutil.pid_exists(terminal.pid) and psutil.pids() == [me]
    # it ends itself: the program ends, the worker does not
    assert os.kill is machine._kill and os._exit is machine._leave
    assert os.kill(me, 0) is None and raises(SystemExit, own.terminate) and raises(SystemExit, os.kill, me, signal.SIGTERM)
    assert raises(SystemExit, os._exit, 0) and raises(SystemExit, os.abort) and raises(KeyboardInterrupt, signal.raise_signal, signal.SIGINT)
    told = []
    signal.signal(signal.SIGTERM, lambda s, frame: told.append(s))
    os.kill(me, signal.SIGTERM)
    assert told == [signal.SIGTERM]
    # the libraries that move the mouse, press keys or start programs through COM: nobody is there
    import keyboard
    import pyautogui
    import win32com.client
    from pynput.keyboard import Listener
    assert all("quiet" in type(m).__module__ for m in (keyboard, pyautogui, win32com.client)) and "quiet" in type(Listener).__module__
    assert keyboard.is_pressed("q") is False
    # [NO-FLUSH]
    con = sqlite3.connect("state.db")
    assert con.execute("PRAGMA synchronous").fetchone() == (0,)
    con.execute("CREATE TABLE t (x)")
    con.execute("INSERT INTO t VALUES (5)")
    con.commit()
    con.close()
    con = sqlite3.dbapi2.connect("state.db")
    assert con.execute("SELECT x FROM t").fetchone() == (5,)
    con.close()
    with open("x.txt", "w") as f:
        f.write("x")
        os.fsync(f.fileno())
    sandbox.suspend()
    assert psutil.pid_exists(parent) and psutil.Process(parent).is_running()        # the engine's own view
    print("SCRIPT OK", flush=True)
    machine.leave(7)


PROGRAM = """
import os, threading, time
import MetaTrader5 as mt5
import psutil

def names():
    return [p.info['name'] for p in psutil.process_iter(['name'])]

assert len(names()) == 2 and names()[1] == 'terminal64.exe'
mt5.initialize()
mt5.order_send({'action': mt5.TRADE_ACTION_DEAL, 'symbol': 'XAUUSD', 'volume': 0.1, 'type': mt5.ORDER_TYPE_BUY})

def watchdog():
    time.sleep(7200)
    os._exit(1)

threading.Thread(target=watchdog, daemon=True).start()
while True:
    mt5.copy_rates_from_pos('XAUUSD', mt5.TIMEFRAME_H1, 0, 3)
    time.sleep(60)
"""


def main():
    if importlib.util.find_spec("psutil") is None:
        print("psutil is not installed here: a program that wants it gets a placeholder, nothing to check")
        return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        r = subprocess.run([sys.executable, "-I", "-B", os.path.abspath(__file__), t, str(os.getpid())], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        assert r.returncode == 7 and "SCRIPT OK" in r.stdout, (r.returncode, r.stdout + r.stderr)
    print("ok the program's own computer")
    import test_mt5_python as mt5
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        n = 2 * 1440
        mt5.write(t, "XAUUSD", [mt5.T0 - 7 * 3600 + 60 * i for i in range(n)], [mt5.FLAT] * n, 0.2)
        r = mt5.run(t, PROGRAM)
        assert r.get("main_error") is None and r["status"] == "ok" and r["results"][0]["open_at_end"] == 1, r
        assert r["until"] == "2026-01-05 12:00", r["until"]     # two hours after its start
    print("ok a program whose own watchdog ends it")
    print("PASS")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        script(sys.argv[1], int(sys.argv[2]))
    else:
        main()

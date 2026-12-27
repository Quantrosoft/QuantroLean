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
"""Starting Node.js for the workers of JavaScript strategies: bars as files of numbers, js/host.js with a job, its answer."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

from quantrolean_shims import cputime, shared_prices

JS = Path(__file__).resolve().parent / "js"


def node() -> list:
    """the command with the rights it leaves: reading the shims, the shared prices and the run folder, writing the run folder"""
    exe = shutil.which("node")
    if exe is None:
        raise SystemExit("Node.js is not installed")
    v = tuple(int(x) for x in subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")[:2])
    if v < (20, 0):
        raise SystemExit(f"Node.js {v} is too old: its permission model came with 20")
    return [exe, "--permission" if v >= (23, 5) or (22, 13) <= v < (23, 0) else "--experimental-permission", "--no-warnings", "--max-old-space-size=3000"]


def epoch_ms(frame) -> np.ndarray:
    return frame["date"].dt.tz_localize(None).dt.as_unit("s").astype("int64").to_numpy(dtype=float) * 1000


def columns(frame) -> dict:
    """time o h l c v one behind the other, as host.js reads them [SHARED-PRICES]"""
    path = shared_prices.lay([epoch_ms(frame), *(frame[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume"))])
    return {"file": str(path), "n": len(frame)}


def call(job: dict, run_dir: Path, seconds: float, notes: dict, host: str = "host.js", folders=()) -> dict:
    """what js/<host> wrote for the job (it may read the shared prices and `folders` too), or {"error": ...}; a start that Node refused by mistake is noted and tried again"""
    out, written = run_dir / "host.json", run_dir / "job.json"
    out.unlink(missing_ok=True)
    written.write_text(json.dumps(job | {"out": str(out)}), encoding="utf-8")
    command = [*node(), f"--allow-fs-read={JS}{os.sep}*", f"--allow-fs-read={run_dir}{os.sep}*", *(f"--allow-fs-read={f}{os.sep}*" for f in (shared_prices.folder(), *folders)), f"--allow-fs-write={run_dir}{os.sep}*", str(JS / host), str(written)]
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP", "HOME")}
    try:
        for again in range(1, 7):
            p = cputime.run(command, seconds, capture=True, cwd=run_dir, env=env)
            if "ERR_ACCESS_DENIED" not in p.stderr or not ("job.json" in p.stderr or ".f64" in p.stderr):
                break
            notes["node_refused"] = again      # seen in 4 of 700 starts: the rights were given, the same command runs a moment later
            time.sleep(0.5 * again)
        return json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"error": {"type": "NodeError", "msg": p.stderr[-500:]}}
    except subprocess.TimeoutExpired:
        return {"error": {"type": "hangs", "msg": f"no end after {seconds:.0f} s of processor time"}}
    finally:
        written.unlink(missing_ok=True)
        out.unlink(missing_ok=True)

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
"""run_mt5_present.py: run_mt5_python.py with pandas on the simulated clock as well (present.py) - the same arguments, the same result.json.

Without it Timestamp.now(), "today" and a bare "09:15" are of the day the run is made on: a program that asks pandas for the last week's bars or for the
hours of its session gets none of them. The clock is laid first, pandas' present right behind it."""
import runpy
import sys
from pathlib import Path

import pandas as pd  # noqa: F401 - before the clock (simclock.install)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from quantrolean_shims import present, simclock  # noqa: E402

lay = simclock.install


def install(clock) -> None:
    lay(clock)
    present.install()


if __name__ == "__main__":
    simclock.install = install
    runpy.run_path(str(HERE / "run_mt5_python.py"), run_name="__main__")

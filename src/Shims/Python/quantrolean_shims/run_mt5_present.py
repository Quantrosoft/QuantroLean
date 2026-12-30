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
hours of its session gets none of them. The clock is laid first, pandas' present right behind it.

A program's database (databases.py) and its class of settings (setting_classes.py) are there before it starts; one that
waits for a command line gets the command that trades (commands.py [SUBCOMMANDS], [COMMAND-LINE]). A name its author struck out with his keys,
or an import that is missing in the file, is there (surroundings.py [KEYS-TAKEN-OUT], [FORGOTTEN-IMPORTS])."""
import os
import re
import runpy
import sys
from pathlib import Path

import pandas as pd  # noqa: F401 - before the clock (simclock.install)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from quantrolean_shims import commands, compat, databases, linux, present, setting_classes, simclock, surroundings, webprogs  # noqa: E402

lay, serve = simclock.install, webprogs.install
CLICKS = [False]


def install(clock) -> None:
    lay(clock)
    present.install()
    linux.signals()
    known = webprogs.ASKED[0]
    commands.install(known, sys.modules["__main__"].SWITCHES, CLICKS[0])
    text = Path(sys.argv[0]).read_text(encoding="utf-8-sig", errors="replace")
    if len(sys.argv) == 1:
        sys.argv += commands.line_of(text, known)
    surroundings.lay_unnamed(text)


def with_texts(text: str) -> None:
    """the runner's one call that has the program and its modules, before the sandbox is laid"""
    databases.install(text, os.getcwd())
    if "BaseSettings" in text:
        setting_classes.install(lambda name: webprogs.ASKED[0](name))
    if "rich.prompt" in text:
        commands.rich_asks()
    compat.old_styles(text)
    CLICKS[0] = bool(re.search("^[ ]*(?:import|from) (?:click|typer)[^a-z_]", text, re.M))
    serve(text)


if __name__ == "__main__":
    simclock.install, webprogs.install = install, with_texts
    runpy.run_path(str(HERE / "run_mt5_python.py"), run_name="__main__")

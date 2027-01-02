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
or an import that is missing in the file, is there (surroundings.py [KEYS-TAKEN-OUT], [FORGOTTEN-IMPORTS]).

A settings file of the program's repository answers wherever the program looks for it (lacking.py [KEPT-ELSEWHERE]); one the repository does not
hold is not made up. Packages that are not installed and do nothing of a strategy are there (small_packages.py, asked.py [SMALL-PACKAGES],
outside.py [ASKS-OUTSIDE], calendars.py), and a server a program keeps beside its rounds waits without a port (ports.py)."""
import importlib.machinery
import importlib.util
import os
import re
import runpy
import sys
from pathlib import Path

import pandas as pd  # noqa: F401 - before the clock (simclock.install)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from quantrolean_shims import asked, calendars, commands, compat, databases, lacking, linux, outside, ports, present, setting_classes, simclock, small_packages, surroundings, webprogs  # noqa: E402

lay, serve = simclock.install, webprogs.install
CLICKS = [False]
SERVERS = re.compile(r"^[ \t]*(?:import|from)[ ]+(?:http\.server|socketserver|waitress|gunicorn|gevent|eventlet|aiohttp)\b", re.M)


class Nobody:
    """prices of somebody else than the program's own terminal"""

    def rest(self, *args, **options):
        raise outside.NoNet("no net here: prices")

    candles = rest


def lay_packages() -> None:
    """a module of the program's own repository goes before a package of that name"""
    main = sys.modules["__main__"]
    folder = main.repo_modules(main.ARGS.modules, main.ARGS.file)
    own = {name.partition(".")[0] for name in os.listdir(folder)} if folder else set()
    for name, m in (outside.modules(Nobody()) | calendars.modules() | asked.packages() | small_packages.modules() | ports.modules()).items():
        root = name.partition(".")[0]
        if name not in sys.modules and root not in own and (root != name or importlib.util.find_spec(name) is None):
            sys.modules[name] = m


def long_keys() -> None:
    """[ASKED-ENV]"""
    main = sys.modules["__main__"]
    fill = main.fill_environment

    def filled(texts, given=()):
        names = fill(texts, given)
        for name in names:
            if os.environ.get(name) == "demo" and lacking.SIGNS.search(name):
                os.environ[name] = lacking.signing_key(name, texts)
        return sorted({*names, *surroundings.lenient(texts)})
    main.fill_environment = filled


def keep_files() -> None:
    """[KEPT-ELSEWHERE]"""
    kind = sys.modules["__main__"].Run
    settings = kind.settings

    def kept(self, file, modules):
        given = settings(self, file, modules)
        lacking.keep(given + [(name, b"MZ", []) for name in ("terminal64.exe", "terminal.exe")])       # the terminal it looks for before it asks it
        return given
    kind.settings = kept


def looked_for() -> None:
    """[LOOKED-FOR] the terminal's package is one that importlib.util.find_spec finds: a program that runs itself again under another
    Python where it does not find it stopped there"""
    kind = sys.modules["__main__"].Run
    connect = kind.connect

    def connected(self, begin):
        modules = connect(self, begin)
        for name, m in modules.items():
            m.__spec__ = m.__spec__ or importlib.machinery.ModuleSpec(name, None)
        return modules
    kind.connect = connected


def ask_again(text) -> None:
    """[ASKED-NAME]"""
    kind = sys.modules["__main__"].Run
    once = kind.once

    def again(self, code, own, modules):
        def named(error) -> bool:
            names = [] if self.term.asked or self.clock.now > self.clock.start + 600 or self.clock.waiting else lacking.answer_name(error, [text], webprogs.ASKED[0], modules)
            self.out.setdefault("environment", []).extend(names)
            return bool(names)
        lacking.hear()
        while True:
            try:
                space = once(self, code, own, modules)
                if not named(SystemExit()):
                    return space
            except (Exception, SystemExit) as e:
                if not named(e):
                    raise
    kind.once = again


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
    if SERVERS.search(text):
        ports.install()
    lay_packages()
    keep_files()
    looked_for()
    long_keys()
    ask_again(text)
    CLICKS[0] = bool(re.search("^[ ]*(?:import|from) (?:click|typer)[^a-z_]", text, re.M))
    serve(text)


if __name__ == "__main__":
    simclock.install, webprogs.install = install, with_texts
    runpy.run_path(str(HERE / "run_mt5_python.py"), run_name="__main__")

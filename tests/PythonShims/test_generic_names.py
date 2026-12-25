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
"""[GENERIC-NAMES] lib, scripts, tests ... are the repository's own folders, not what installed packages left behind.

  python -I -B test_generic_names.py

Puts stray folders of these names on the search path as installed packages do (a namespace folder lib, a real package
tests), lays out a repository module folder, and checks that preload leaves the names alone and that a file gets the
modules of its repository; a name the repository lacks still comes from the installed package."""
import importlib.util
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
from quantrolean_shims.runner_common import (add_repo_modules, install_missing_finder, installed_imports,  # noqa: E402
                                             preload, repo_modules, source_spec)

STRAY = {"lib/other.py": "", "tests/__init__.py": "WHERE = 'installed'\n", "server/__init__.py": "WHERE = 'installed'\n"}
FILES = {"lib/__init__.py": "", "lib/base.py": "from scripts.names import NAME\nVALUE = 'base+' + NAME\n",
         "scripts/names.py": "NAME = 'names'\n", "tests/__init__.py": "WHERE = 'repository'\n"}
BOT = "import json\nfrom lib.base import VALUE\nfrom tests import WHERE\nimport server\n"


def lay_out(folder, files):
    for name, text in files.items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="ascii")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        lay_out(root / "stray", STRAY)
        lay_out(root / "modules" / "bot", FILES)
        sys.path.insert(0, str(root / "stray"))
        bot = root / "bot.py"
        bot.write_text(BOT, encoding="ascii")
        assert installed_imports(BOT, ()) == ["json"], installed_imports(BOT, ())
        preload(BOT, ())
        assert "lib" not in sys.modules and "tests" not in sys.modules
        finder = install_missing_finder(str(bot))
        assert add_repo_modules(repo_modules(str(root / "modules"), str(bot)), finder)
        spec = source_spec("__main__", str(bot))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert (mod.VALUE, mod.WHERE, mod.server.WHERE) == ("base+names", "repository", "installed"), vars(mod)
        assert not finder.used, finder.used
    print("generic names: all checks passed")


if __name__ == "__main__":
    main()

# MIT License
#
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
"""[RELATIVE-IMPORTS] A corpus file that imports relative to its own folder finds its repository's modules.

  python -I -B test_relative_imports.py

Lays out a repository module folder as --modules expects it, runs a file the way the workers do and checks what it got:
from .x, from . import x, from ..pkg.y, from ...z, a module that itself goes one folder up, and modules nobody has
(placeholders: the import passes, using them raises)."""
import importlib.util
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
from quantrolean_shims.runner_common import (MissingModuleError, add_repo_modules, install_missing_finder,  # noqa: E402
                                             own_package, relative_levels, repo_modules, source_spec)

FILES = {"near.py": "from ..core.schema import NAME\nVALUE = 'near+' + NAME\n",
         "beside.py": "VALUE = 'beside'\n",
         "_ql_up1/core/__init__.py": "",
         "_ql_up1/core/schema.py": "from ...top import WORD\nNAME = 'schema+' + WORD\n",
         "_ql_up2/top.py": "WORD = 'top'\n"}
BOT = ("from .near import VALUE\nfrom . import beside\nfrom ..core.schema import NAME\nfrom ...top import WORD\n"
       "from .nowhere import thing\nfrom ....far import other\n")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, text in FILES.items():
            p = root / "modules" / "bot" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="ascii")
        bot = root / "bot.py"
        bot.write_text(BOT, encoding="ascii")
        folder = repo_modules(str(root / "modules"), str(bot))
        finder = install_missing_finder(str(bot))
        assert add_repo_modules(folder, finder)
        assert relative_levels(BOT) == 4 and relative_levels("import os\n") == 0 and relative_levels("def (") == 0
        spec = source_spec("__main__", str(bot))
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = own_package(folder, relative_levels(BOT))
        spec.loader.exec_module(mod)
        assert mod.VALUE == "near+schema+top", mod.VALUE
        assert (mod.beside.VALUE, mod.NAME, mod.WORD) == ("beside", "schema+top", "top")
        assert finder.used == ["_ql_file0._ql_file1._ql_file2._ql_file3.nowhere", "_ql_file0.far"], finder.used
        for x in (mod.thing, mod.other):
            try:
                x()
            except MissingModuleError:
                continue
            raise AssertionError("a placeholder that can be called")
    print("relative imports: all checks passed")


if __name__ == "__main__":
    main()

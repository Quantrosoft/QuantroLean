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
"""[REPO-BASE] tools/BotCorpus/run_lean.py finds the algorithm classes of a Python file, also those whose base class lies
in a module of their repository.

  python -I -B test_lean_classes.py"""
import ast
import importlib.util
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_lean", REPO / "tools" / "BotCorpus" / "run_lean.py")
run_lean = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_lean)

OWN = "class A(QCAlgorithm): pass\nclass B(A): pass\nclass Model(AlphaModel): pass\n"
BOT = "from base import Base\nimport core\nclass Bot(Base): pass\nclass Other(core.Far): pass\nclass Plain(core.Thing): pass\n"
MODULES = {"base.py": "from pack.root import Root\nclass Base(Root): pass\n",
           "pack/root.py": "class Root(QCAlgorithm):\n    def note(self):\n        print 'python 2'\n",
           "core.py": "class Thing: pass\nclass Far(QCAlgorithm): pass\n", "broken.py": "def ("}


def main():
    find = run_lean.python_classes
    assert find(ast.parse(OWN)) == ["B", "A"], find(ast.parse(OWN))
    assert find(ast.parse(BOT)) == []
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in MODULES.items():
            p = Path(tmp) / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="ascii")
        readable = run_lean.load_readable(str(REPO / "src" / "Shims" / "Python")).readable
        assert find(ast.parse(BOT), Path(tmp), readable) == ["Bot", "Other"], find(ast.parse(BOT), Path(tmp), readable)
        assert find(ast.parse(OWN), Path(tmp), readable) == ["B", "A"]
    print("lean classes: all checks passed")


if __name__ == "__main__":
    main()

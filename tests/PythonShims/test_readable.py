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
"""[READABLE-SOURCE]: corpus files that do not parse although their strategy is whole.

  python -I -B test_readable.py"""
import ast
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
from quantrolean_shims.readable import lean_slips, readable, readable_modules, use_readable  # noqa: E402

CODE = '''import pandas as pd


class Cross(Strategy):
    n = 5

    def next(self):
        if self.a[-1] > self.b[-1]:
            self.buy()
'''
FILLER = "".join(f"x{i} = {i}\n" for i in range(12))


def line_of(text: str, part: str) -> int:
    return next(i for i, x in enumerate(text.split("\n")) if part in x)


def main():
    same, steps = readable(CODE)
    assert same == CODE and steps == []

    chat = "Here's the code:\n\n```python\n" + CODE + "```\n\nIt buys a cross. Don't trade it.\n"
    text, steps = readable(chat)
    assert steps == ["fence"] and "buys a cross" not in text and line_of(text, "class Cross") == line_of(chat, "class Cross")

    above = chr(0x8BE5) + chr(0x7B56) + "!\n\n" + chr(0x539F) + "\n" + CODE       # a site's words above the code
    text, steps = readable(above)
    assert steps == ["preface"] and line_of(text, "class Cross") == line_of(above, "class Cross")

    two = "Setup:\n```\npip install backtesting\n```\n```python\nimport os\n```\nthen\n```python\n" + CODE + "```\n"
    text, steps = readable(two)
    assert steps == ["fence"] and "class Cross" in text and "import os" not in text        # the longest one

    shell = "kubectl -n bots exec -it pod/a-1 -- cat /x/A.py\n" + CODE + "\nz = -1cat: B.py: No such file or directory\n"
    text, steps = readable(shell)
    assert steps == ["shell"] and text.endswith("z = -1\n") and line_of(text, "class Cross") == line_of(shell, "class Cross")
    text, steps = readable("%matplotlib inline\n!pip install ta\n" + CODE)
    assert steps == ["shell"] and "matplotlib" not in text

    text, steps = readable("class A:\n    def f(self):\n        self.SetStartDate(2013, 01, 07)  # from 01\n        x = 0.05 + 100 + 007\n")
    assert steps == ["zeros"] and "(2013, 1, 7)" in text and "0.05 + 100 + 7" in text, text

    old = ("import os\ndef f(a):\n    try:\n        print 'a', a  # shown\n        if a <> 1: print \"no; %s\" % a\n        print\n"
           "    except (ValueError, KeyError), e:\n        raise ValueError, 'bad'\n    return xrange(3)\n")
    text, steps = readable(old)
    assert steps == ["python2"], (steps, text)
    names = {n.id for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Name)}
    assert "xrange" in names and "print('a', a)" in text and "as e:" in text and "raise ValueError('bad')" in text, text

    text, steps = readable(CODE.replace("Cross", "05_Cross") + "\nr = run(05_Cross)\n")
    assert steps == ["digit"] and "class S05_Cross(Strategy)" in text and "run(S05_Cross)" in text

    text, steps = readable(CODE + FILLER + "bt = Backtest(data, Cro")
    assert steps == ["end"] and text.endswith("x11 = 11") and "Backtest" not in text
    text, steps = readable("```python\n" + CODE + FILLER + 'print("Resu')
    assert steps == ["fence", "end"] and "class Cross" in text

    for broken in (CODE + "\n" * 20 + "    def init(self):\n        self.a = self.I(sma, self.da",        # cut inside the class
                   FILLER + FILLER + CODE.replace("        if", "if").replace("            self.buy", "    self.buy") + "        return 1\n",
                   "<<<<<<< HEAD\n" + CODE + "=======\n" + CODE + ">>>>>>> b\n",
                   "just a text about trading, it's not code\n"):
        assert readable(broken) == (None, []), broken

    two = "import json\ndef f():\n    try:\n        return 1\n    except json.JSONDecodeError, TypeError:  # both\n        return 2\n"
    assert readable(two) == (two.replace("json.JSONDecodeError, TypeError", "(json.JSONDecodeError, TypeError)"), ["excepts"])
    assert readable(two.replace("TypeError", "e"))[1] == readable(two.replace("TypeError", "E"))[1] == ["python2"]
    keys = 'A = {\n    "KEY": "abc"",   # mine\n    "OTHER": "d",\n}\nB = "x""\n'
    assert readable(keys) == (keys.replace('""', '"'), ["quote"])

    with tempfile.TemporaryDirectory() as tmp:
        a = Path(tmp) / "abc.txt"
        a.write_text(CODE, encoding="utf-8")
        assert use_readable(str(a), tmp + "/run") == (str(a), [])
        a.write_text(old, encoding="utf-8")
        path, steps = use_readable(str(a), tmp + "/run")
        assert Path(path) == Path(tmp).resolve() / "run" / "abc.py" or Path(path).samefile(Path(tmp) / "run" / "abc.py")
        assert steps == ["python2"] and __builtins__.xrange is range

        mods = Path(tmp) / "mods"       # the modules of its repository
        (mods / "pack").mkdir(parents=True)
        (mods / "ql_t_shell.py").write_text("kubectl -n bots exec -it pod/a-1 -- cat /x/B.py\nVALUE = 7\n", encoding="utf-8")
        (mods / "ql_t_fine.py").write_text("VALUE = 8\n", encoding="utf-8")
        (mods / "ql_t_cut.py").write_text("def f(:\n", encoding="utf-8")
        (mods / "pack" / "__init__.py").write_text("NAME = 1; print 'pack'\n", encoding="utf-8")
        (mods / "pack" / "old.py").write_text("from pack import __name__ as n\nVALUE = 9 if 1 <> 2 else 0\nprint n\n", encoding="utf-8")
        sys.path.append(str(mods))
        readable_modules(str(mods))
        import ql_t_shell, ql_t_fine, pack.old      # noqa: E401
        assert (ql_t_shell.VALUE, ql_t_fine.VALUE, pack.old.VALUE) == (7, 8, 9)
        try:
            import ql_t_cut
            raise AssertionError("a module that is cut off must not load")
        except SyntaxError:
            pass

    lean = ("class A(QCAlgorithm):\n    def initialize(self):\n        \"\"\"\u20ac\"\"\"\n"        # [AUTHOR-SLIPS]
            "        self.set_brokerage_model(BrokerageName.PAPER_BROKERAGE, AccountType.CASH); x = '\u20ac', self.rsi(s, 14, Resolution.DAILY)\n"
            "        self.m = self.MACD(s, 12, 26, 9,\n                           Resolution.Daily, Field.Close)\n"
            "        self.b = self.bb(s, 20, 2, MovingAverageType.SIMPLE, Resolution.DAILY)\n"
            "        self.e = self.ema(s, 20, Resolution.DAILY)\n        self.a = self.atr(s, 14, resolution=Resolution.DAILY)\n"
            "        self.SetBrokerageModel(BrokerageModel.QuantConnectBrokerage)\n        y = BrokerageName.INTERACTIVE_BROKERS_BROKERAGE\n")
    text, steps = lean_slips(lean)
    assert steps == ["brokerage", "resolution"] and text == (
        lean.replace("PAPER_BROKERAGE", "DEFAULT").replace("14, Resolution", "14, resolution=Resolution")
        .replace(" Resolution.Daily, Field", " resolution=Resolution.Daily, selector=Field")
        .replace("BrokerageModel.QuantConnectBrokerage", "BrokerageName.Default")), text
    assert lean_slips(text) == (text, []) and lean_slips("def f(:") == ("def f(:", [])
    print("readable source: all checks passed")


if __name__ == "__main__":
    main()

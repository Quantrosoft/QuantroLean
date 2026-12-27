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
"""[PAGE-PYTHON2] What a source written for Python 2 means, for a file that Python 3 reads but runs differently.

- zip, map, filter and the keys, values and items of a dictionary are lists (keys and items keep the set operations a
  Python 3 file uses, positions.keys() - longs); iteritems, iterkeys, itervalues and has_key
  of a dictionary exist; itertools has izip, imap and ifilter; x.next() is
  next(x) where x has no method of that name.
- Two whole numbers divide to a whole number - only in a file that shows it was written for Python 2 (print statements,
  xrange, iteritems, has_key ...) and does not import division from __future__.
- [NONE-FIRST] None is smaller than every number, where Python 3 raises (price > None and state == "long").

tree(text) -> the file's syntax tree with these calls put through the functions of names(); line numbers stay."""
from __future__ import annotations

import ast
import itertools
import operator
import re
import warnings

MARKS = re.compile(r"\.(?:iteritems|iterkeys|itervalues|has_key)\(|\bxrange\(|\bunicode\(|\bbasestring\b")
FUTURE = re.compile(r"^from\s+__future__\s+import\s+.*\bdivision\b", re.M)
VIEWS = (type({}.keys()), type({}.values()), type({}.items()), zip, map, filter)
ORDER = {ast.Lt: "lt", ast.LtE: "le", ast.Gt: "gt", ast.GtE: "ge"}
OLD = {"iteritems": "items", "iterkeys": "keys", "itervalues": "values"}


class Listed(list):
    """the keys or items of a dictionary: a list with the set operations of a view"""

    def __sub__(self, other):
        return set(self).difference(other)

    def __rsub__(self, other):
        return set(other).difference(self)

    def __and__(self, other):
        return set(self).intersection(other)

    def __or__(self, other):
        return set(self).union(other)

    def __xor__(self, other):
        return set(self).symmetric_difference(other)
    __rand__, __ror__, __rxor__ = __and__, __or__, __xor__


def listed(value):
    return Listed(value) if isinstance(value, (VIEWS[0], VIEWS[2])) else list(value) if isinstance(value, VIEWS) else value


def divided(a, b):
    return a // b if type(a) is int and type(b) is int else a / b


def ordered(a, how, b):
    """a < b (how "lt") and its like; None before everything"""
    try:
        return getattr(operator, how)(a, b)
    except TypeError:
        if a is not None and b is not None:
            raise
        return getattr(operator, how)(a is not None, b is not None)


def called(obj, name, *args):
    """obj.iteritems(), obj.has_key(k): of a dictionary, else the object's own"""
    if name == "has_key":
        return args[0] in obj
    if name == "decode" and isinstance(obj, str):       # a text of Python 2 is bytes
        return obj
    own = getattr(obj, name, None)
    if name == "decode":
        return own(*args)
    if name == "next":
        return own() if own is not None else next(obj)
    return listed(own(*args) if own is not None and not isinstance(obj, dict) else getattr(obj, OLD[name])(*args))


def names() -> dict:
    for old, new in (("izip", zip), ("imap", map), ("ifilter", filter), ("izip_longest", itertools.zip_longest),
                     ("ifilterfalse", itertools.filterfalse)):
        if not hasattr(itertools, old):
            setattr(itertools, old, new)
    return {"_ql_listed": listed, "_ql_divided": divided, "_ql_called": called, "_ql_ordered": ordered}


class _Tree(ast.NodeTransformer):
    def __init__(self, whole: bool, order: bool = True):
        self.whole, self.order = whole, order

    def _call(self, node, name, args):
        return ast.copy_location(ast.Call(ast.copy_location(ast.Name(name, ast.Load()), node), args, []), node)

    def visit_Call(self, node):
        self.generic_visit(node)
        f = node.func
        if isinstance(f, ast.Name) and f.id in ("zip", "map", "filter") and node.args:
            return self._call(node, "_ql_listed", [node])
        if isinstance(f, ast.Attribute) and not node.keywords:
            if f.attr in ("keys", "values", "items") and not node.args:
                return self._call(node, "_ql_listed", [node])
            if (f.attr in OLD or f.attr == "next") and not node.args or f.attr in ("has_key", "decode") and len(node.args) == 1:
                return self._call(node, "_ql_called", [f.value, ast.copy_location(ast.Constant(f.attr), node), *node.args])
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        how = ORDER.get(type(node.ops[0])) if len(node.ops) == 1 and self.order else None
        return self._call(node, "_ql_ordered", [node.left, ast.copy_location(ast.Constant(how), node), node.comparators[0]]) if how else node

    def visit_BinOp(self, node):
        self.generic_visit(node)
        return self._call(node, "_ql_divided", [node.left, node.right]) if self.whole and isinstance(node.op, ast.Div) else node


def tree(text: str, python2: bool = False) -> ast.Module:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = ast.parse(text)
    whole = (python2 or bool(MARKS.search(text))) and not FUTURE.search(text)
    return ast.fix_missing_locations(_Tree(whole, "None" in text and "TypeError" not in text).visit(parsed))


def execute(spec, module, text: str, python2: bool = False) -> None:
    """spec's file as module, through tree()"""
    vars(module).update(names())
    exec(compile(tree(text, python2), spec.origin, "exec"), vars(module))  # noqa: S102 - the corpus file, inside of the sandbox

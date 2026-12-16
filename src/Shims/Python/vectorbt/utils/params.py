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
"""vbt.utils.params: parameter grids as lists of columns (one list per parameter, one entry per combination)

create_param_product([a, b]) - every combination of the values, the first parameter changing slowest.
create_param_combs((func, x, (func2, y, ...), ...)) - a tree of generators: the first element of a tuple is called
with the others, a nested tuple that starts with a callable being built the same way first; the combinations the
top call yields are split into columns, nested tuples into one column per member, e.g.
(product, (combinations, [0, 1, 2], 2), [4, 5]) gives [[0, 0, 0, 0, 1, 1], [1, 1, 2, 2, 2, 2], [4, 5, 4, 5, 4, 5]].
broadcast_params(lists, to_n) - lists of one value repeated to to_n (default: the longest)."""
import itertools


def create_param_product(param_list):
    return [list(col) for col in zip(*itertools.product(*param_list))]


def flatten_param_tuples(param_tuples):
    rows = list(param_tuples)
    width = min((len(r) for r in rows), default=0)
    out = []
    for i in range(width):
        col = [r[i] for r in rows]
        if isinstance(col[0], tuple):
            out.extend(flatten_param_tuples(col))
        else:
            out.append(col)
    return out


def _build(tree):
    if not isinstance(tree, tuple) or not tree or not callable(tree[0]):
        raise TypeError("an operation tree is a tuple that starts with a callable")
    args = [_build(x) if isinstance(x, tuple) and x and callable(x[0]) else x for x in tree[1:]]
    return list(tree[0](*args))


def create_param_combs(op_tree, depth=0):
    rows = _build(op_tree)
    return flatten_param_tuples(rows) if depth == 0 else rows


def broadcast_params(param_list, to_n=None):
    if to_n is None:
        to_n = max(len(p) for p in param_list)
    out = []
    for i, p in enumerate(param_list):
        if len(p) not in (1, to_n):
            raise ValueError(f"Parameters at index {i} have length {len(p)} that cannot be broadcast to {to_n}")
        out.append(list(p) * to_n if len(p) == 1 else list(p))
    return out

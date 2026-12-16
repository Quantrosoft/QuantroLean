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
"""vbt.utils: the helpers scripts reach for (Config, a parameter grid); the rest of vectorbt's utilities is not
part of QuantroLean's vectorbt."""
import itertools

from ._settings import Config  # noqa: F401


class params:  # noqa: N801 - module-like namespace as in vectorbt
    @staticmethod
    def create_param_product(param_list):
        prod = list(itertools.product(*param_list))
        return [list(x) for x in zip(*prod)] if prod else [[] for _ in param_list]

    @staticmethod
    def create_param_combs(op_tree, depth=0):
        return params.create_param_product(op_tree)


class config:  # noqa: N801
    Config = Config


def get_dict_attr(obj, attr):
    return getattr(obj, attr)

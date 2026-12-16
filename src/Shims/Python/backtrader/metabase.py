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
"""Owner lookup and the parameter machinery under their old module name."""
from ._core import MetaBase, MetaParams, ParamsBase as AutoInfoClass, _Ctx  # noqa: F401


def findowner(owned, cls, startlevel=2, skip=None):
    for o in reversed(_Ctx.owners):
        if o is not owned and o is not skip and isinstance(o, cls):
            return o
    return None


class OwnerContext:
    pass


def findbases(kls, topclass):
    return [b for b in kls.__mro__[1:] if issubclass(b, topclass)]
ParamsBase = MetaBase  # a class with params (MetaParams), as backtrader.metabase names it

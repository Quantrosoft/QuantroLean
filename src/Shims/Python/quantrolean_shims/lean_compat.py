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
"""Names of older Lean versions, for Python algorithms written against them (run inside Lean's Python runtime).

Lean moved the QuantLib option price models from OptionPriceModels into its nested class OptionPriceModels.QuantLib
(OptionPriceModels keeps only BlackScholes, BinomialCoxRossRubinstein, ForwardTree and Null). An algorithm of an
older version calls OptionPriceModels.CrankNicolsonFD() or OptionPriceModels.crank_nicolson_fd() and fails with
"type object 'OptionPriceModels' has no attribute ...". install() gives OptionPriceModels every model of
OptionPriceModels.QuantLib that it does not have itself, under the same name (PascalCase and snake_case) - the same
factory methods, so the models are Lean's own; nothing that OptionPriceModels already has is replaced.

    from quantrolean_shims import lean_compat
    lean_compat.install()        # after "from AlgorithmImports import *"; returns the names it added

[ORDER-TAG-POSITION] LEAN v17282 (QuantConnect announcement "Faster Orders in Live Trading", September 2025) put an
`asynchronous` flag into every order method in front of `tag`, and named the break itself: an algorithm that passed
the tag by position (self.limit_order("AAPL", 100, 700.25, "Order information")) now hands a string to the bool
`asynchronous` and fails. with_order_tags(cls) returns a subclass of the algorithm class whose methods of the same
names move a string found in an `asynchronous` position of the method to the keyword tag and call Lean's own method; a
call without such a string goes through unchanged, and a method the class defines itself is left alone. (pythonnet
does not let a Python class derived from QCAlgorithm take new attributes that shadow Lean members - "attribute is
read-only" - so the methods sit in the class body of the subclass.) Liquidate stays out: one of its overloads is
virtual, so a Python method of that name would become a .NET override, and Lean's own call through it would come
back to the override.

    AlgorithmClass = lean_compat.with_order_tags(AlgorithmClass)   # the subclass, or the class itself"""
from __future__ import annotations

# the order methods of the v17282 announcement, PascalCase and snake_case (MarketOrder had the flag before); without
# Liquidate (see above)
ORDER_METHODS = ("MarketOnOpenOrder", "MarketOnCloseOrder", "LimitOrder", "StopMarketOrder", "TrailingStopOrder",
                 "StopLimitOrder", "LimitIfTouchedOrder", "ComboLegLimitOrder", "ComboLimitOrder", "SetHoldings")


def _snake(name: str) -> str:
    return "".join("_" + c.lower() if c.isupper() and i else c.lower() for i, c in enumerate(name))


def _async_positions(clr_type, name: str) -> set:
    """the 0-based positions (self not counted) of the parameter `asynchronous` in the overloads of a method"""
    out = set()
    for m in clr_type.GetMethods():
        if m.Name != name:
            continue
        for i, p in enumerate(m.GetParameters()):
            if p.Name == "asynchronous":
                out.add(i)
    return out


def _tag_wrapper(base, positions: set):
    def call(self, *args, **kwargs):
        if "tag" not in kwargs:
            hit = [i for i in sorted(positions) if i < len(args) and isinstance(args[i], str)]
            if len(hit) == 1:
                i = hit[0]
                kwargs["tag"] = args[i]
                args = args[:i] + args[i + 1:]
        return base(self, *args, **kwargs)
    return call


def with_order_tags(cls):
    """The algorithm class with the order methods of the v17282 announcement wrapped (see the module text): a subclass
    of the same name and module, or cls itself when nothing is to wrap."""
    import sys

    imports = sys.modules.get("AlgorithmImports")
    qc = getattr(imports, "QCAlgorithm", None) if imports is not None else None
    if cls is None or qc is None or not isinstance(cls, type) or not issubclass(cls, qc):
        return cls
    import clr
    clr_type = clr.GetClrType(qc)
    own = set()
    for k in cls.__mro__:
        if k is qc:
            break
        own.update(vars(k))
    body = {}
    for name in ORDER_METHODS:
        positions = _async_positions(clr_type, name)
        if not positions:
            continue
        for attr in (name, _snake(name)):
            base = getattr(qc, attr, None)
            if base is None or attr in own:
                continue
            body[attr] = _tag_wrapper(base, positions)
    if not body:
        return cls
    body["__module__"] = cls.__module__
    body["__qualname__"] = cls.__qualname__
    body["ql_order_tag_methods"] = tuple(sorted(body))
    return type(cls)(cls.__name__, (cls,), body)


def install() -> list:
    """Add the old names; returns them (empty when OptionPriceModels is not loaded or already complete)."""
    import sys

    added = []
    imports = sys.modules.get("AlgorithmImports")
    models = getattr(imports, "OptionPriceModels", None) if imports is not None else None
    quantlib = getattr(models, "QuantLib", None) if models is not None else None
    if quantlib is None:
        return added
    for name in dir(quantlib):
        # the object members (Equals, get_type ...) OptionPriceModels has itself; Create is QuantLib's generic factory
        if name.startswith("_") or name in ("Create", "create") or hasattr(models, name):
            continue
        member = getattr(quantlib, name)
        if callable(member):
            setattr(models, name, member)
            added.append(name)
    return added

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
    lean_compat.install()        # after "from AlgorithmImports import *"; returns the names it added"""
from __future__ import annotations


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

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
"""[CY-NAME] measured (spec01, spec44): a missing attribute of one of the original's own classes names the class with
its module path - "'nautilus_trader.model.objects.Quantity' object has no attribute 'x'"; a Python subclass from
elsewhere (a strategy) keeps its short name ("'MyStrategy' object has no attribute 'x'")"""


class CyNamed:
    """mix-in for the package's value, data and order classes"""
    __slots__ = ()

    def __getattr__(self, name):
        cls = type(self)
        mod = cls.__module__
        shown = f"{mod}.{cls.__qualname__}" if mod.startswith("nautilus_trader.") else cls.__name__
        raise AttributeError(f"'{shown}' object has no attribute '{name}'", name=name, obj=self)

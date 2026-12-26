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
"""nautilus_trader.core.data: the Data base class. A subclass provides ts_event and ts_init (the base properties raise
NotImplementedError "abstract property must be implemented", as in the original)"""


from nautilus_trader.core._cyname import CyNamed


class Data(CyNamed):
    """the base of everything the engine streams in time order"""

    def __new__(cls, *args, **kwargs):      # measured: a class without an __init__ of its own takes any arguments and keeps none
        return CyNamed.__new__(cls)

    @property
    def ts_event(self) -> int:
        raise NotImplementedError("abstract property must be implemented")

    @property
    def ts_init(self) -> int:
        raise NotImplementedError("abstract property must be implemented")

    @classmethod
    def fully_qualified_name(cls) -> str:
        return f"{cls.__module__}:{cls.__qualname__}"

    @classmethod
    def is_signal(cls, name: str = "") -> bool:
        return cls.__name__.startswith("Signal") if not name else cls.__name__ == f"Signal{name.title()}"

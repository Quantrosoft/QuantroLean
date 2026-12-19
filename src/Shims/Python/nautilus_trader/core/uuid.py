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
"""nautilus_trader.core.uuid: UUID4 (random by default; from_str checks the text)"""
import uuid as _uuid


class UUID4:
    __slots__ = ("_value",)

    def __init__(self):
        self._value = str(_uuid.uuid4())

    @property
    def value(self) -> str:
        return self._value

    @staticmethod
    def from_str(value: str) -> "UUID4":
        obj = UUID4.__new__(UUID4)
        obj._value = str(_uuid.UUID(value))
        return obj

    def __eq__(self, other):
        if not isinstance(other, UUID4):
            raise TypeError(f"Argument 'other' has incorrect type (expected nautilus_trader.core.uuid.UUID4, "
                            f"got {type(other).__name__})")
        return int(self._value == other._value)

    def __hash__(self):
        return hash(self._value)

    def __str__(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return f"UUID4('{self._value}')"

    def __reduce__(self):
        return UUID4.from_str, (self._value,)

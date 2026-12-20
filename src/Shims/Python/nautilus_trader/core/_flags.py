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
"""[ENUM-FLAG] measured (spec12, spec50): every int enumeration of nautilus_trader 1.231 (model, common, indicators) is an
IntFlag whose class keeps unknown bits (boundary keep): OrderSide(7) and OrderSide(-1) give pseudo members instead of a
ValueError, | gives a member, ~ inverts within the class's bits, `in` tests bits, a member iterates over its bits; the
class itself iterates over ALL its members in definition order (also 0 and multi-bit values, which a plain IntFlag
would skip), and len() counts them all"""
import enum


class NautFlag(enum.IntFlag, boundary=enum.KEEP):
    """the base of the int enumerations; call all_members(globals()) at the end of a module that defines some"""


def all_members(namespace: dict) -> None:
    """iteration and len() over every canonical member, as the original's enumerations do"""
    for v in list(namespace.values()):
        if isinstance(v, type) and issubclass(v, NautFlag) and v is not NautFlag:
            v._member_names_ = [n for n, m in v.__members__.items() if m._name_ == n]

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
"""nautilus_trader.serialization.base: register_serializable_type [SERIALIZABLE-TYPES] - measured on the original
(19.12.2026): returns None; a class registered twice raises KeyError, a cls that is no type raises TypeError. A
backtest never serializes, so the registry only answers what it holds.
[SERIALIZER] Serializer, measured on the original (20.12.2026): the base class of the serializers, constructible;
serialize / deserialize raise NotImplementedError "method `<name>` must be implemented in the subclass"."""

_OBJECT_TO_DICT_MAP = {}


class Serializer:
    """The base class for all serializers."""

    def serialize(self, obj) -> bytes:
        raise NotImplementedError("method `serialize` must be implemented in the subclass")

    def deserialize(self, obj_bytes):
        raise NotImplementedError("method `deserialize` must be implemented in the subclass")
_OBJECT_FROM_DICT_MAP = {}


def register_serializable_type(cls, to_dict, from_dict) -> None:
    if not isinstance(cls, type):
        raise TypeError(f"Argument 'cls' has incorrect type (expected type, got {type(cls).__name__})")
    if cls.__name__ in _OBJECT_TO_DICT_MAP:
        raise KeyError(f"'cls.__name__' {cls.__name__} already contained in '_OBJECT_TO_DICT_MAP' collection")
    _OBJECT_TO_DICT_MAP[cls.__name__] = to_dict
    _OBJECT_FROM_DICT_MAP[cls.__name__] = from_dict

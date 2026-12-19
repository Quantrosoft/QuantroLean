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
"""nautilus_trader.core.correctness: PyCondition (argument checks with the measured messages)"""


def _raise(default, ex_type, msg):
    raise (ex_type or default)(msg)


class PyCondition:
    @staticmethod
    def is_true(predicate, fail_msg, ex_type=None):
        if not predicate:
            _raise(ValueError, ex_type, fail_msg)

    @staticmethod
    def is_false(predicate, fail_msg, ex_type=None):
        if predicate:
            _raise(ValueError, ex_type, fail_msg)

    @staticmethod
    def none(argument, param, ex_type=None):
        if argument is not None:
            _raise(TypeError, ex_type, f"'{param}' argument was not `None`")

    @staticmethod
    def not_none(argument, param, ex_type=None):
        if argument is None:
            _raise(TypeError, ex_type, f"'{param}' argument was `None`")

    @staticmethod
    def type(argument, expected, param, ex_type=None):  # noqa: A003
        if not isinstance(argument, expected):
            _raise(TypeError, ex_type, f"'{param}' argument not of type {expected}, was {type(argument)}")

    @staticmethod
    def type_or_none(argument, expected, param, ex_type=None):
        if argument is not None and not isinstance(argument, expected):
            _raise(TypeError, ex_type, f"'{param}' argument not of type {expected}, was {type(argument)}")

    @staticmethod
    def callable(argument, param, ex_type=None):  # noqa: A003
        if not callable(argument):
            _raise(TypeError, ex_type, f"'{param}' object was not callable")

    @staticmethod
    def callable_or_none(argument, param, ex_type=None):
        if argument is not None and not callable(argument):
            _raise(TypeError, ex_type, f"'{param}' object was not callable or `None`")

    @staticmethod
    def equal(argument1, argument2, param1, param2, ex_type=None):
        if argument1 != argument2:
            _raise(ValueError, ex_type, f"'{param1}' {type(argument1)} of {argument1} was not equal to "
                                        f"'{param2}' {type(argument2)} of {argument2}")

    @staticmethod
    def not_equal(argument1, argument2, param1, param2, ex_type=None):
        if argument1 == argument2:
            _raise(ValueError, ex_type, f"'{param1}' {type(argument1)} of {argument1} was equal to "
                                        f"'{param2}' {type(argument2)} of {argument2}")

    @staticmethod
    def list_type(argument, expected_type, param, ex_type=None):
        for v in argument:
            if not isinstance(v, expected_type):
                _raise(TypeError, ex_type, f"'{param}' collection contained an element with type other than "
                                           f"{expected_type}, was {type(v)}")

    @staticmethod
    def dict_types(argument, key_type, value_type, param, ex_type=None):
        for k, v in argument.items():
            if not isinstance(k, key_type) or not isinstance(v, value_type):
                _raise(TypeError, ex_type, f"'{param}' dict contained a key or value of the wrong type")

    @staticmethod
    def is_in(element, collection, param1, param2, ex_type=None):
        if element not in collection:
            _raise(KeyError, ex_type, f"The '{param1}' {element} was not contained in the {param2} collection")

    @staticmethod
    def not_in(element, collection, param1, param2, ex_type=None):
        if element in collection:
            _raise(KeyError, ex_type, f"The '{param1}' {element} was already contained in the {param2} "
                                      f"collection")

    @staticmethod
    def not_empty(argument, param, ex_type=None):
        if not argument:
            _raise(ValueError, ex_type, f"'{param}' collection was empty")

    @staticmethod
    def empty(argument, param, ex_type=None):
        if argument:
            _raise(ValueError, ex_type, f"'{param}' collection was not empty")

    @staticmethod
    def positive(value, param, ex_type=None):
        if value <= 0:
            _raise(ValueError, ex_type, f"'{param}' not a positive real, was {float(value)}")

    @staticmethod
    def positive_int(value, param, ex_type=None):
        if value <= 0:
            _raise(ValueError, ex_type, f"'{param}' not a positive integer, was {value}")

    @staticmethod
    def not_negative(value, param, ex_type=None):
        if value < 0:
            _raise(ValueError, ex_type, f"'{param}' not greater than or equal to zero (>= 0), was {float(value)}")

    @staticmethod
    def not_negative_int(value, param, ex_type=None):
        if value < 0:
            _raise(ValueError, ex_type, f"'{param}' not greater than or equal to zero (>= 0), was {value}")

    @staticmethod
    def in_range(value, start, end, param, ex_type=None):
        if not start <= value <= end:
            _raise(ValueError, ex_type, f"'{param}' out of range [{float(start)}, {float(end)}], was {float(value)}")

    @staticmethod
    def in_range_int(value, start, end, param, ex_type=None):
        if not start <= value <= end:
            _raise(ValueError, ex_type, f"'{param}' out of range [{start}, {end}], was {value}")

    @staticmethod
    def valid_string(argument, param, ex_type=None):
        if not isinstance(argument, str) or not argument or argument.isspace():
            _raise(ValueError, ex_type, f"'{param}' string was invalid, was '{argument}'")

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
"""zipline.utils.sharedoc"""
from textwrap import dedent

PIPELINE_DOWNSAMPLING_FREQUENCY_DOC = "frequency"
PIPELINE_ALIAS_NAME_DOC = "name"


def pad_lines_after_first(prefix, s):
    return ("\n" + prefix).join(s.splitlines())


def format_docstring(owner_name, docstring, formatters):
    return dedent(docstring or "")


def templated_docstring(**docs):
    def decorator(f):
        return f
    return decorator


def copydoc(from_):
    def decorator(to):
        to.__doc__ = from_.__doc__
        return to
    return decorator

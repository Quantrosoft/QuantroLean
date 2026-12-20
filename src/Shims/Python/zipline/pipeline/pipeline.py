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
"""zipline.pipeline.pipeline: a named set of terms with an optional screen."""
from .term import Filter, Term


def _validate_column(name, term):
    """[ZIP-ONE-COLUMN] a term with one value per day (a factor's mean() ...) is no pipeline column (probe 17:
    UnsupportedPipelineOutput from Pipeline(columns=...) and from add)"""
    if getattr(term, "ndim", 2) == 1:
        from ..errors import UnsupportedPipelineOutput
        raise UnsupportedPipelineOutput(column_name=name, term=term)


class Pipeline:
    """columns (name -> term) and a screen filter"""

    __slots__ = ("_columns", "_screen", "_domain", "__weakref__")

    def __init__(self, columns=None, screen=None, domain=None):
        if columns is None:
            columns = {}
        for name, term in columns.items():
            if not isinstance(term, Term):
                raise TypeError("Column %r contains an invalid pipeline term (%r). Did you mean to append "
                                "'.latest'?" % (name, term))
            _validate_column(name, term)
        if screen is not None and not isinstance(screen, Filter):
            raise TypeError("Pipeline() expected a value of type Filter for argument 'screen', but got %s instead."
                            % type(screen).__name__)
        self._columns = dict(columns)
        self._screen = screen
        self._domain = domain

    @property
    def columns(self):
        return self._columns

    @property
    def screen(self):
        return self._screen

    @property
    def domain(self):
        return self._domain

    def add(self, term, name, overwrite=False):
        if not isinstance(term, Term):
            raise TypeError("%r is not a valid pipeline column. Did you mean to append '.latest'?" % (term,))
        _validate_column(name, term)
        columns = self.columns
        if name in columns:
            if overwrite:
                self.remove(name)
            else:
                raise KeyError("Column '{}' already exists.".format(name))
        self._columns[name] = term

    def remove(self, name):
        return self._columns.pop(name)

    def set_screen(self, screen, overwrite=False):
        if self._screen is not None and not overwrite:
            raise ValueError("set_screen() called with overwrite=False and screen already set.\nIf you want to "
                             "apply multiple filters as a screen use set_screen(filter1 & filter2 & ...).\nIf you "
                             "want to replace the previous screen with a new one, use set_screen(new_filter, "
                             "overwrite=True).")
        self._screen = screen

    def __repr__(self):
        return "Pipeline(columns=%r, screen=%r)" % (self._columns, self._screen)

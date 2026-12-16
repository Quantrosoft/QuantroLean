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
"""Writers: QuantroLean writes no run reports through them; the classes exist so scripts that add one run, and a
WriterFile opens its out file as in backtrader."""


class WriterBase:
    params = ()

    def __init__(self, *args, **kwargs):
        self.kwargs = kwargs

    def start(self):
        pass

    def stop(self):
        pass

    def next(self):
        pass

    def addheaders(self, headers):
        pass

    def addvalues(self, values):
        pass

    def writedict(self, dct, level=0, recurse=False):
        pass

    def writeline(self, line):
        pass

    def writelines(self, lines):
        pass

    def writelineseparator(self, level=0):
        pass


class WriterFile(WriterBase):
    """opens its `out` file when the run starts, as backtrader does (a path that cannot be written fails the same
    way); QuantroLean writes no lines into it"""

    def start(self):
        out = self.kwargs.get("out")
        self.close_out = isinstance(out, str)
        self.out = open(out, "w") if self.close_out else out

    def stop(self):
        if getattr(self, "close_out", False):
            self.out.close()


class WriterStringIO(WriterFile):
    pass

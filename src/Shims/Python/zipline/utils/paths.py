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
"""zipline.utils.paths: where zipline keeps its data (ZIPLINE_ROOT, else ~/.zipline)."""
import os
from pathlib import Path


def hidden(path):
    return os.path.split(path)[1].startswith(".")


def ensure_directory(path):
    os.makedirs(path, exist_ok=True)


def ensure_directory_containing(path):
    ensure_directory(os.path.dirname(path))


def ensure_file(path):
    ensure_directory_containing(path)
    Path(path).touch(exist_ok=True)


def zipline_root(environ=None):
    if environ is None:
        environ = os.environ
    root = environ.get("ZIPLINE_ROOT", None)
    if root is None:
        root = os.path.expanduser("~/.zipline")
    return root


def zipline_path(paths, environ=None):
    return os.path.join(zipline_root(environ=environ), *paths)


def default_extension(environ=None):
    return zipline_path(["extension.py"], environ=environ)


def data_root(environ=None):
    return zipline_path(["data"], environ=environ)


def data_path(paths, environ=None):
    return zipline_path(["data"] + list(paths), environ=environ)


def cache_root(environ=None):
    return zipline_path(["cache"], environ=environ)


def ensure_data_root(environ=None):
    ensure_directory(data_root(environ=environ))


def cache_path(paths, environ=None):
    return zipline_path(["cache"] + list(paths), environ=environ)

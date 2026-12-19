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
"""nautilus_trader.core.message: Command, Document, Event, Request, Response"""
from typing import Any, Callable  # noqa: F401

from .uuid import UUID4


class Command:
    def __init__(self, command_id: UUID4, ts_init: int, correlation_id: UUID4 | None = None):
        self._id = command_id
        self._ts_init = ts_init
        self._correlation_id = correlation_id

    @property
    def id(self):
        return self._id

    @property
    def ts_init(self) -> int:
        return self._ts_init

    @property
    def correlation_id(self):
        return self._correlation_id

    def __eq__(self, other):
        return isinstance(other, Command) and self._id == other._id

    def __hash__(self):
        return hash(self._id)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self._id}, ts_init={self._ts_init})"


class Document:
    def __init__(self, document_id: UUID4, ts_init: int):
        self._id = document_id
        self._ts_init = ts_init

    @property
    def id(self):
        return self._id

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def __eq__(self, other):
        return isinstance(other, Document) and self._id == other._id

    def __hash__(self):
        return hash(self._id)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self._id}, ts_init={self._ts_init})"


class Event:
    """the base of every event; id / ts_event / ts_init are abstract"""

    @property
    def id(self):
        raise NotImplementedError("abstract property must be implemented")

    @property
    def ts_event(self) -> int:
        raise NotImplementedError("abstract property must be implemented")

    @property
    def ts_init(self) -> int:
        raise NotImplementedError("abstract property must be implemented")


class Request:
    def __init__(self, callback, request_id: UUID4, ts_init: int, correlation_id: UUID4 | None = None):
        self._callback = callback
        self._id = request_id
        self._ts_init = ts_init
        self._correlation_id = correlation_id

    @property
    def callback(self):
        return self._callback

    @property
    def id(self):
        return self._id

    @property
    def ts_init(self) -> int:
        return self._ts_init

    @property
    def correlation_id(self):
        return self._correlation_id

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self._id}, ts_init={self._ts_init})"


class Response:
    def __init__(self, correlation_id: UUID4, response_id: UUID4, ts_init: int):
        self._correlation_id = correlation_id
        self._id = response_id
        self._ts_init = ts_init

    @property
    def id(self):
        return self._id

    @property
    def ts_init(self) -> int:
        return self._ts_init

    @property
    def correlation_id(self):
        return self._correlation_id

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self._id}, correlation_id={self._correlation_id}, ts_init={self._ts_init})"

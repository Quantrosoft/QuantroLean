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
"""EventListener: what PubSub calls. The engine calls c_call(), which calls the listener object."""


class EventListener:
    def __init__(self):
        self._current_event_tag = 0
        self._current_event_caller = None

    def __call__(self, arg):
        raise NotImplementedError

    @property
    def current_event_tag(self) -> int:
        return self._current_event_tag

    @property
    def current_event_caller(self):
        return self._current_event_caller

    def c_set_event_info(self, current_event_tag: int, current_event_caller):
        self._current_event_tag = current_event_tag
        self._current_event_caller = current_event_caller

    def c_call(self, arg):
        self(arg)

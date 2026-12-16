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
"""Store base: a store is the one connection a live data feed and broker share. QuantroLean runs on its own data, so a
store here only keeps its parameters and notifications; getdata / getbroker hand out the classes a subclass names."""
from __future__ import annotations

import collections

from ._core import MetaParams
from .utils.py3 import with_metaclass


class MetaSingleton(MetaParams):
    """one instance per class: calling the class again returns the first instance"""

    def __init__(cls, name, bases, dct):
        super().__init__(name, bases, dct)
        cls._singleton = None

    def __call__(cls, *args, **kwargs):
        if cls._singleton is None:
            cls._singleton = super().__call__(*args, **kwargs)
        return cls._singleton


class Store(with_metaclass(MetaSingleton, object)):
    BrokerCls = None
    DataCls = None
    params = ()

    def __init__(self, *args, **kwargs):
        self._started = False
        self.datas, self.broker, self.env = [], None, None
        self.notifs = collections.deque()

    @classmethod
    def getdata(cls, *args, **kwargs):
        data = cls.DataCls(*args, **kwargs)
        data._store = cls
        return data

    @classmethod
    def getbroker(cls, *args, **kwargs):
        broker = cls.BrokerCls(*args, **kwargs)
        broker._store = cls
        return broker

    def start(self, data=None, broker=None):
        if not self._started:
            self._started = True
            self.notifs = collections.deque()
            self.datas, self.broker = [], None
        if data is not None:
            self.datas.append(data)
        elif broker is not None:
            self.broker = broker

    def stop(self):
        pass

    def put_notification(self, msg, *args, **kwargs):
        self.notifs.append((msg, args, kwargs))

    def get_notifications(self):
        self.notifs.append(None)
        return [x for x in iter(self.notifs.popleft, None)]

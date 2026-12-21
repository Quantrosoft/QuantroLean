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
"""EventLogger: keeps the events of a connector - every OrderFilledEvent, the last 50 others - and lets a coroutine
wait for an event type."""
import asyncio
from collections import deque
from typing import List, Optional

from hummingbot.core.event.event_listener import EventListener
from hummingbot.core.event.events import OrderFilledEvent


class EventLogger(EventListener):
    def __init__(self, event_source: Optional[str] = None):
        super().__init__()
        self._event_source = event_source
        self._generic_logged_events = deque(maxlen=50)
        self._order_filled_logged_events = deque()
        self._logged_events = {OrderFilledEvent: self._order_filled_logged_events}
        self._waiting = {}
        self._wait_returns = {}

    @property
    def event_log(self) -> List:
        """the kept events: the others first, then the fills"""
        return list(self._generic_logged_events) + list(self._order_filled_logged_events)

    @property
    def event_source(self) -> str:
        return self._event_source

    def clear(self):
        self._generic_logged_events.clear()
        self._order_filled_logged_events.clear()

    async def wait_for(self, event_type, timeout_seconds: float = 180):
        notifier = asyncio.Event()
        self._waiting[notifier] = event_type
        try:
            await asyncio.wait_for(notifier.wait(), timeout_seconds)
        finally:
            del self._waiting[notifier]
        return self._wait_returns.pop(notifier, None)

    def __call__(self, event_object):
        self.c_call(event_object)

    def c_call(self, event_object):
        self._logged_events.get(type(event_object), self._generic_logged_events).append(event_object)
        kind = type(event_object)
        ready = []
        for notifier, wanted in self._waiting.items():
            if kind is wanted:
                ready.append(notifier)
                self._wait_returns[notifier] = event_object
        for notifier in ready:
            notifier.set()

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
"""PubSub: listeners per event tag, held by weak reference.

Measured on hummingbot dev-2.12.0 (probe pubsub_order): listeners of one tag are called in the order they were
added (2-5 listeners, the counts a connector and a strategy register; beyond that the original's hash set may
reorder them), a removed and re-added listener comes last, a listener nobody else references is gone. An exception
in a listener is logged (with the traceback) and the next listener is called."""
import logging
import random
import weakref
from enum import Enum
from typing import List

class_logger = None


class PubSub:
    ADD_LISTENER_GC_PROBABILITY = 0.005

    @classmethod
    def logger(cls):
        global class_logger
        if class_logger is None:
            class_logger = logging.getLogger(__name__)
        return class_logger

    def __init__(self):
        self._events = {}   # tag value -> {id(listener): weakref}

    # the enum forms strategies call
    def add_listener(self, event_tag: Enum, listener):
        self.c_add_listener(event_tag.value, listener)

    def remove_listener(self, event_tag: Enum, listener):
        self.c_remove_listener(event_tag.value, listener)

    def get_listeners(self, event_tag: Enum) -> List:
        return self.c_get_listeners(event_tag.value)

    def trigger_event(self, event_tag: Enum, message):
        self.c_trigger_event(event_tag.value, message)

    # the integer forms the engine calls
    def c_add_listener(self, event_tag: int, listener):
        listeners = self._events.setdefault(int(event_tag), {})
        key = id(listener)
        if key not in listeners or listeners[key]() is None:
            listeners.pop(key, None)
            listeners[key] = weakref.ref(listener)
        # [ADD-GC-DRAW] every add draws one number from the shared random stream (and now and then sweeps dead
        # listeners), like the original: order ids drawn from the same stream later stay identical
        if random.random() < PubSub.ADD_LISTENER_GC_PROBABILITY:
            self.c_remove_dead_listeners(event_tag)

    def c_remove_listener(self, event_tag: int, listener):
        listeners = self._events.get(int(event_tag))
        if listeners is None:
            return
        ref = listeners.get(id(listener))
        if ref is not None and ref() is listener:
            del listeners[id(listener)]
        self.c_remove_dead_listeners(event_tag)

    def c_remove_dead_listeners(self, event_tag: int):
        listeners = self._events.get(int(event_tag))
        if listeners is None:
            return
        for key in [k for k, ref in listeners.items() if ref() is None]:
            del listeners[key]
        if not listeners:
            del self._events[int(event_tag)]

    def c_get_listeners(self, event_tag: int) -> List:
        self.c_remove_dead_listeners(event_tag)
        listeners = self._events.get(int(event_tag))
        if listeners is None:
            return []
        return [ref() for ref in listeners.values()]

    def c_log_exception(self, event_tag: int, arg):
        self.logger().error(f"Unexpected error while processing event {event_tag}.", exc_info=True)

    def c_trigger_event(self, event_tag: int, arg):
        self.c_remove_dead_listeners(event_tag)
        listeners = self._events.get(int(event_tag))
        if listeners is None:
            return
        for ref in list(listeners.values()):
            listener = ref()
            if listener is None:
                continue
            try:
                listener.c_set_event_info(int(event_tag), self)
                listener.c_call(arg)
            except Exception:
                self.c_log_exception(event_tag, arg)
            finally:
                listener.c_set_event_info(0, None)

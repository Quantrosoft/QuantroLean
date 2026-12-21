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
"""EventReporter: logs every event of a connector as a dict at the EVENT_LOG level."""
import dataclasses
import logging
from typing import Optional

from hummingbot.core.event.event_listener import EventListener

er_logger = None


class EventReporter(EventListener):
    def __init__(self, event_source: Optional[str] = None):
        super().__init__()
        self.event_source = event_source

    @classmethod
    def logger(cls):
        global er_logger
        if er_logger is None:
            er_logger = logging.getLogger(__name__)
        return er_logger

    def __call__(self, event_object):
        self.c_call(event_object)

    def c_call(self, event_object):
        try:
            if dataclasses.is_dataclass(event_object):
                event_dict = dataclasses.asdict(event_object)
            else:
                event_dict = event_object._asdict()
            event_dict.update({"event_name": event_object.__class__.__name__, "event_source": self.event_source})
            self.logger().event_log(event_dict)
        except Exception:
            self.logger().error("Error logging events.", exc_info=True)

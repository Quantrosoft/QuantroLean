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
"""StructLogger: event_log(dict) logs a dict at the EVENT_LOG level; StructLogRecord prints such a dict as JSON."""
import json
import logging

from hummingbot.logger import HummingbotLogger, log_encoder

EVENT_LOG_LEVEL = 15
METRICS_LOG_LEVEL = 14
logging.addLevelName(EVENT_LOG_LEVEL, "EVENT_LOG")
logging.addLevelName(METRICS_LOG_LEVEL, "METRIC_LOG")


class StructLogRecord(logging.LogRecord):
    def getMessage(self):
        msg = self.__dict__.get("dict_msg")
        if isinstance(msg, dict):
            return json.dumps(msg, default=log_encoder)
        return super().getMessage()


class StructLogger(HummingbotLogger):
    def event_log(self, dict_msg, *args, **kwargs):
        if not self.isEnabledFor(EVENT_LOG_LEVEL):
            return
        if not isinstance(dict_msg, dict):
            self._log(logging.ERROR, "event_log message must be of type dict.", extra={"do_not_send": True})
            return
        extra = {"dict_msg": dict_msg, "message_type": "event"}
        if "extra" in kwargs:
            kwargs["extra"].update(extra)
        else:
            kwargs["extra"] = extra
        self._log(EVENT_LOG_LEVEL, "", args, **kwargs)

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
"""NotifierBase: a queue of messages that a task sends one per second through _send_message."""
import asyncio
import logging
from typing import Optional

from hummingbot.core.utils.async_utils import safe_ensure_future


class NotifierBase:
    _logger = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self):
        self._started = False
        self._message_queue: asyncio.Queue = asyncio.Queue()
        self._send_message_task: Optional[asyncio.Task] = None

    def add_message_to_queue(self, message: str):
        self._message_queue.put_nowait(message)

    def start(self):
        if self._send_message_task is None:
            self._send_message_task = safe_ensure_future(self.send_message_from_queue())

    def stop(self):
        if self._send_message_task:
            self._send_message_task.cancel()
            self._send_message_task = None

    async def send_message_from_queue(self):
        while True:
            try:
                message = await self._message_queue.get()
                if isinstance(message, str) and len(message) > 0:
                    await self._send_message(message)
            except Exception as e:
                self.logger().error(str(e))
            await self._sleep(1.0)

    async def _sleep(self, seconds: float):
        await asyncio.sleep(seconds)

    async def _send_message(self, message: str):
        raise NotImplementedError

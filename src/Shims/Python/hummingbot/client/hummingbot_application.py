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
"""HummingbotApplication: the client application a strategy notifies. The shim has no terminal interface: notify
logs the message, stop does nothing; a backtest engine may put its own object in _main_app."""
import logging
import time
from collections import deque
from typing import Optional

s_logger = None


class HummingbotApplication:
    KILL_TIMEOUT = 20.0
    APP_WARNING_EXPIRY_DURATION = 3600.0
    APP_WARNING_STATUS_LIMIT = 6
    _main_app: Optional["HummingbotApplication"] = None

    @classmethod
    def logger(cls):
        global s_logger
        if s_logger is None:
            s_logger = logging.getLogger(__name__)
        return s_logger

    @classmethod
    def main_application(cls, client_config_map=None, **options) -> "HummingbotApplication":
        if cls._main_app is None:
            cls._main_app = HummingbotApplication(client_config_map=client_config_map, **options)
        return cls._main_app

    def __init__(self, client_config_map=None, **options):   # options: the client's display settings (no client here)
        if client_config_map is None:
            from hummingbot.client.config.client_config_map import ClientConfigMap
            from hummingbot.client.config.config_helpers import ClientConfigAdapter
            client_config_map = ClientConfigAdapter(ClientConfigMap())
        self.client_config_map = client_config_map
        self.init_time: float = time.time()
        self.placeholder_mode = False
        self._app_warnings = deque()
        self._mqtt = None
        self.script_config: Optional[str] = None
        self.strategy_file_name: Optional[str] = None
        self.strategy_name: Optional[str] = None
        self.markets = {}
        self.strategy = None

    @property
    def instance_id(self) -> str:
        return self.client_config_map.instance_id

    def notify(self, msg: str):
        self.logger().info(msg)

    def stop(self, *args, **kwargs):
        pass

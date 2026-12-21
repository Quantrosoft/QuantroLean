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
"""Metrics collectors. A backtest reports nothing anywhere: the trade volume collector keeps the fills it sees
and never sends them."""
import logging
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import List, Tuple

from hummingbot.core.event.event_forwarder import EventForwarder
from hummingbot.core.event.events import MarketEvent, OrderFilledEvent
from hummingbot.core.py_time_iterator import PyTimeIterator


class MetricsCollector(PyTimeIterator, ABC):
    DEFAULT_METRICS_SERVER_URL = ""

    @abstractmethod
    def start(self):
        raise NotImplementedError

    @abstractmethod
    def stop(self):
        raise NotImplementedError

    def tick(self, timestamp: float):
        pass


class DummyMetricsCollector(MetricsCollector):
    def start(self):
        pass

    def stop(self):
        pass


class TradeVolumeMetricCollector(MetricsCollector):
    _logger = None
    METRIC_NAME = "filled_usdt_volume"

    def __init__(self, connector, activation_interval: Decimal, rate_provider, instance_id: str,
                 valuation_token: str = "USDT"):
        super().__init__()
        self._connector = connector
        self._activation_interval = activation_interval
        self._rate_provider = rate_provider
        self._instance_id = instance_id
        self._valuation_token = valuation_token
        self._last_process_tick_timestamp = 0
        self._collected_events: List[OrderFilledEvent] = []
        self._fill_event_forwarder = EventForwarder(self._register_fill_event)
        self._event_pairs: List[Tuple[MarketEvent, EventForwarder]] = [
            (MarketEvent.OrderFilled, self._fill_event_forwarder)]

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def start(self):
        for tag, forwarder in self._event_pairs:
            self._connector.add_listener(tag, forwarder)

    def stop(self):
        for tag, forwarder in self._event_pairs:
            self._connector.remove_listener(tag, forwarder)

    def _register_fill_event(self, event: OrderFilledEvent):
        self._collected_events.append(event)

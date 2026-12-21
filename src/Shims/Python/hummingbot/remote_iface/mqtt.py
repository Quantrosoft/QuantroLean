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
"""[HB-NO-MQTT] hummingbot's MQTT bridge talks to a broker through the bot's gateway node. A QuantroLean backtest
starts no gateway: MQTTGateway.main() is None, so every listener, queue and publisher fails as hummingbot does
when its gateway is not running ('MQTT Gateway not yet initialized', 'MQTTGateway is offline!')."""
import functools
from collections import deque
from typing import Any, Callable, Dict, Optional

from hummingbot.notifier.notifier_base import NotifierBase


class CommandTopicSpecs:
    START: str = '/start'
    STOP: str = '/stop'
    CONFIG: str = '/config'
    IMPORT: str = '/import'
    STATUS: str = '/status'
    HISTORY: str = '/history'
    BALANCE_LIMIT: str = '/balance/limit'
    BALANCE_PAPER: str = '/balance/paper'


class TopicSpecs:
    PREFIX: str = '{namespace}/{instance_id}'
    COMMANDS: CommandTopicSpecs = CommandTopicSpecs()
    LOGS: str = '/log'
    INTERNAL_EVENTS: str = '/events'
    NOTIFICATIONS: str = '/notify'
    STATUS_UPDATES: str = '/status_updates'
    HEARTBEATS: str = '/hb'
    EXTERNAL_EVENTS: str = '/external/event/*'


NOT_INITIALIZED = 'MQTT Gateway not yet initialized'
OFFLINE = 'MQTTGateway is offline!'


class MQTTGateway:
    """the bot's MQTT node; a backtest has none"""
    _instance: Optional["MQTTGateway"] = None

    @classmethod
    def main(cls) -> Optional["MQTTGateway"]:
        return cls._instance


class MQTTNotifier(NotifierBase):
    def __init__(self, hb_app=None, *args, **kwargs):
        super().__init__()
        self._hb_app = hb_app

    async def _send_message(self, message: str):
        pass


def _gateway_or_raise(text: str) -> MQTTGateway:
    gw = MQTTGateway.main()
    if gw is None:
        raise Exception(text)
    return gw


class ETopicListener:
    def __init__(self, topic: str, on_message: Callable[[Dict[str, Any], str], None],
                 use_bot_prefix: Optional[bool] = True):
        self._node = _gateway_or_raise(NOT_INITIALIZED)

    def stop(self):
        pass


class EEventQueueFactory:
    @classmethod
    def create(cls, event_name: str, queue_size: Optional[int] = 1000) -> deque:
        _gateway_or_raise(OFFLINE)
        return deque(maxlen=queue_size)

    @classmethod
    def _on_event(cls, queue: deque, msg: Dict[str, Any], name):
        queue.append((name, msg))


class EEventListenerFactory:
    @classmethod
    def create(cls, event_name: str, callback: Callable[[Dict[str, Any], str], None]) -> None:
        _gateway_or_raise(OFFLINE)

    @classmethod
    def remove(cls, event_name: str, callback: Callable[[Dict[str, Any], str], None]) -> None:
        _gateway_or_raise(OFFLINE)


class ETopicListenerFactory:
    @classmethod
    def create(cls, topic: str, callback: Callable[[Dict[str, Any], str], None],
               use_bot_prefix: Optional[bool] = True) -> ETopicListener:
        return ETopicListener(topic=topic, on_message=callback, use_bot_prefix=use_bot_prefix)

    @classmethod
    def remove(cls, listener):
        listener.stop()


class ETopicQueueFactory:
    @classmethod
    def create(cls, topic: str, queue_size: Optional[int] = 1000, use_bot_prefix: Optional[bool] = True) -> deque:
        queue = deque(maxlen=queue_size)
        ETopicListener(topic=topic, on_message=functools.partial(cls._on_message, queue),
                       use_bot_prefix=use_bot_prefix)
        return queue

    @classmethod
    def _on_message(cls, queue: deque, msg: Dict[str, Any], topic: str):
        queue.append((topic, msg))


class ExternalEventFactory:
    @classmethod
    def create_queue(cls, event_name: str, queue_size: Optional[int] = 1000) -> deque:
        return EEventQueueFactory.create(event_name, queue_size)

    @classmethod
    def create_async(cls, event_name: str, callback: Callable[[Dict[str, Any], str], None]) -> None:
        return EEventListenerFactory.create(event_name, callback)

    @classmethod
    def remove_listener(cls, event_name: str, callback: Callable[[Dict[str, Any], str], None]) -> None:
        EEventListenerFactory.remove(event_name, callback)


class ExternalTopicFactory:
    @classmethod
    def create_queue(cls, topic: str, queue_size: Optional[int] = 1000, use_bot_prefix: Optional[bool] = True) -> deque:
        return ETopicQueueFactory.create(topic, queue_size, use_bot_prefix)

    @classmethod
    def create_async(cls, topic: str, callback: Callable[[Dict[str, Any], str], None],
                     use_bot_prefix: Optional[bool] = True) -> ETopicListener:
        return ETopicListenerFactory.create(topic, callback, use_bot_prefix)

    @classmethod
    def remove_listener(cls, listener):
        return ETopicListenerFactory.remove(listener)


class ETopicPublisher:
    def __init__(self, topic: str, use_bot_prefix: Optional[bool] = False):
        self._node = _gateway_or_raise(NOT_INITIALIZED)

    def send(self, msg: Dict[str, Any]):
        pass

    def __call__(self, msg: Dict[str, Any]):
        self.send(msg)


class EMTopicPublisher:
    def __init__(self, use_bot_prefix: Optional[bool] = False):
        self._node = _gateway_or_raise(NOT_INITIALIZED)

    def send(self, topic: str, msg: Dict[str, Any]):
        pass

    def __call__(self, topic: str, msg: Dict[str, Any]):
        self.send(topic, msg)

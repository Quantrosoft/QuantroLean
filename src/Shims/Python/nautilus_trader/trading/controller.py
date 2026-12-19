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
"""nautilus_trader.trading.controller: an actor that may add and remove strategies and actors of its trader at run time."""
from nautilus_trader.common.actor import Actor


class Controller(Actor):
    def __init__(self, trader, config=None):
        super().__init__(config)
        self._trader = trader

    def create_actor(self, actor, start=True):
        self._trader.add_actor(actor)
        if start:
            actor.start()

    def create_strategy(self, strategy, start=True):
        self._trader.add_strategy(strategy)
        if start:
            strategy.start()

    def start_actor(self, actor):
        actor.start()

    def start_strategy(self, strategy):
        strategy.start()

    def stop_actor(self, actor):
        actor.stop()

    def stop_strategy(self, strategy):
        strategy.stop()

    def remove_actor(self, actor):
        self._trader.remove_actor(actor.id)

    def remove_strategy(self, strategy):
        self._trader.remove_strategy(strategy.id)

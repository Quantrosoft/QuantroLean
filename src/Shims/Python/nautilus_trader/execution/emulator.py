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
"""nautilus_trader.execution.emulator: the order emulator component.

[ORDER-EMULATOR] measured (rerun probe, spec76): the original kernel holds a component 'OrderEmulator' that a run
starts after the execution engine (READY -> RUNNING), the run's end stops (STOPPED) and dispose disposes; a second
run that starts the components again logs its invalid START like the engines. This package emulates no orders here
(emulation_trigger is handled where the order is submitted); the class follows only that lifecycle."""
from nautilus_trader.common.component import Component
from nautilus_trader.common.enums import ComponentState


class OrderEmulator(Component):
    """OrderEmulator(PortfolioFacade portfolio, MessageBus msgbus, Cache cache, Clock clock, config: OrderEmulatorConfig | None = None)

    the lifecycle of the original's component only ([ORDER-EMULATOR])"""

    def __init__(self, portfolio, msgbus, cache, clock, config=None):
        super().__init__(clock=clock, component_id="OrderEmulator", msgbus=msgbus, config=config)
        self.portfolio = portfolio
        self.cache = cache
        self.config = config
        self.debug = bool(getattr(config, "debug", False)) if config is not None else False
        self.command_count = 0
        self.event_count = 0
        self._ql_state = ComponentState.READY

    @property
    def clock(self):
        return self._ql_clock

    @property
    def msgbus(self):
        return self._ql_msgbus

    @property
    def log(self):
        return self._ql_log

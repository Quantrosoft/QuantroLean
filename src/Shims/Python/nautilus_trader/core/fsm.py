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
"""nautilus_trader.core.fsm: a finite state machine over a transition table, and its error"""
from typing import Callable  # noqa: F401


class InvalidStateTrigger(Exception):
    """a trigger the current state has no transition for ('A -> B')"""


class FiniteStateMachine:
    """state_transition_table: {(state, trigger): next state}; trigger_parser / state_parser give the names"""

    def __init__(self, state_transition_table: dict, initial_state, trigger_parser=str, state_parser=str):
        self._table = dict(state_transition_table)
        self.state = initial_state
        self._trigger_parser = trigger_parser
        self._state_parser = state_parser

    @property
    def state_string(self) -> str:
        return self._state_parser(self.state)

    def trigger(self, trigger):
        nxt = self._table.get((self.state, trigger))
        if nxt is None:
            raise InvalidStateTrigger(f"{self._state_parser(self.state)} -> {self._trigger_parser(trigger)}")
        self.state = nxt


__all__ = ["Callable", "FiniteStateMachine", "InvalidStateTrigger"]

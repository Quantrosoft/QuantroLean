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
"""nautilus_trader.system.config: NautilusKernelConfig"""
from ..common import Environment
from ..common.config import NautilusConfig


class NautilusKernelConfig(NautilusConfig, frozen=True):
    environment: Environment
    trader_id: str
    instance_id: str | None = None
    cache: object = None
    message_bus: object = None
    data_engine: object = None
    risk_engine: object = None
    exec_engine: object = None
    portfolio: object = None
    emulator: object = None
    streaming: object = None
    catalogs: list = []
    actors: list = []
    strategies: list = []
    exec_algorithms: list = []
    controller: object = None
    load_state: bool = False
    save_state: bool = False
    loop_debug: bool = False
    logging: object = None
    timeout_connection: float = 60.0
    timeout_reconciliation: float = 30.0
    timeout_portfolio: float = 10.0
    timeout_disconnection: float = 10.0
    timeout_post_stop: float = 10.0
    timeout_shutdown: float = 5.0

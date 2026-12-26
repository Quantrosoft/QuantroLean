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
"""nautilus_trader.common: Environment, the component, clock, logging and config pieces"""
from nautilus_trader._second import flat
from enum import Enum, unique


@unique
class Environment(Enum):
    BACKTEST = "backtest"
    SANDBOX = "sandbox"
    LIVE = "live"


__getattr__ = flat(__name__, "nautilus_trader.common.enums", "nautilus_trader.common.config", "nautilus_trader.common.component", "nautilus_trader.common.factories", DataActor="nautilus_trader.common.actor:Actor", Actor="nautilus_trader.common.actor:Actor",
                   DataActorConfig="nautilus_trader._second:DataActorConfig", LoggerConfig="nautilus_trader.common.config:LoggingConfig", Cache="nautilus_trader.cache.cache:Cache", CacheConfig="nautilus_trader.cache.config:CacheConfig")

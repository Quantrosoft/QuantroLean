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
"""jesse.services.exchange_service: one simulated account per considering exchange, by its simulation model."""
from jesse.config import config
from jesse.exceptions import InvalidConfig
from jesse.models.FuturesExchange import FuturesExchange
from jesse.models.MarginExchange import MarginExchange
from jesse.models.SpotExchange import SpotExchange
from jesse.modes.utils import get_simulation_model
from jesse.services.simulation_assumptions import SimulationModel
from jesse.store import store


def initialize_exchanges_state() -> None:
    for name in config['app']['considering_exchanges']:
        c = config['env']['exchanges'][name]
        model = get_simulation_model(name)
        if model is SimulationModel.SPOT:
            store.exchanges.storage[name] = SpotExchange(name, c['balance'], c['fee'])
        elif model is SimulationModel.PERPETUAL_FUTURES:
            store.exchanges.storage[name] = FuturesExchange(name, c['balance'], c['fee'],
                                                            futures_leverage_mode=c['futures_leverage_mode'],
                                                            futures_leverage=c['futures_leverage'])
        elif model is SimulationModel.MARGIN:
            store.exchanges.storage[name] = MarginExchange(name, c['balance'], c['fee'],
                                                           leverage_cap=c['futures_leverage'])
        else:
            raise InvalidConfig(f'Unsupported simulation model: {model.value}')

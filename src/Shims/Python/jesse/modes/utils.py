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
"""jesse.modes.utils: exchange type lookup and the daily portfolio balance samples."""
import jesse.helpers as jh
from jesse.services.simulation_assumptions import SimulationModel, simulation_model_from_legacy_type


def get_exchange_type(exchange_name: str) -> str:
    return jh.get_config(f'env.exchanges.{exchange_name}.type')


def get_simulation_model(exchange_name: str) -> SimulationModel:
    value = jh.get_config(f'env.exchanges.{exchange_name}.simulation_model')
    if value is not None:
        return SimulationModel(value)
    return simulation_model_from_legacy_type(get_exchange_type(exchange_name))


def save_daily_portfolio_balance(is_initial=False) -> None:
    """one balance sample at store.app.time: futures / margin = wallet + open PNL, spot = the portfolio value; a
    second sample at the same time replaces the first"""
    from jesse.services import logger
    from jesse.store import store
    if is_initial:
        logger.reset()
    try:
        e, = store.exchanges.storage.values()
    except ValueError:
        raise ValueError('Multiple exchange support is not supported at the moment')
    if e.type in ('futures', 'margin') and not (e.type == 'margin' and jh.is_livetrading()):
        total = e.assets[jh.app_currency()]
        for pos in store.positions.storage.values():
            if pos.is_open:
                total += pos.pnl
    elif e.type == 'margin':
        total = e.wallet_balance
    else:
        total = 0
        for pos in store.positions.storage.values():
            total = pos.strategy.portfolio_value
            break
    ts = int(store.app.time)
    app = store.app
    if app.daily_balance_timestamps and app.daily_balance_timestamps[-1] == ts:
        app.daily_balance[-1] = total
    else:
        app.daily_balance.append(total)
        app.daily_balance_timestamps.append(ts)
    if not jh.is_livetrading():
        logger.info(f'Saved daily portfolio balance: {round(total, 2)}')

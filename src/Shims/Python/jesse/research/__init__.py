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
"""jesse.research: the isolated backtest jesse offers for research, and its candle helpers.

backtest() validates the 1-minute rows, resets every process-wide state (config, routes, store, API drivers), sets
the formatted config, routes and accounts, stores the warm-up candles as available at the latest first row of all
instruments, runs the simulator and resets everything again. jesse's database helpers (get_candles, store_candles)
need a jesse project with its database; in the shim, as in jesse outside such a project, they raise."""
import sys
from typing import Dict, List, Tuple, Union

import numpy as np

import jesse.helpers as jh
from jesse import factories
from jesse.config import config as jesse_config, reset_config, set_config
from jesse.routes import router
from jesse.services import candle_service, exchange_service, order_service, position_service
from jesse.services.simulation_assumptions import (legacy_type_from_simulation_model, resolve_annualization,
                                                   resolve_simulation_model)
from jesse.services.validators import validate_routes
from jesse.store import store

_NO_PROJECT = ('Invalid directory: ".env" file not found. To use Jesse inside notebooks, create notebooks inside the '
               'root of a Jesse project.')


def get_candles(exchange: str, symbol: str, timeframe: str, start_date_timestamp: int, finish_date_timestamp: int,
                warmup_candles_num: int = 0, caching: bool = False,
                is_for_jesse: bool = False) -> Tuple[np.ndarray, np.ndarray]:
    raise FileNotFoundError(_NO_PROJECT)


def store_candles(candles: np.ndarray, exchange: str, symbol: str) -> None:
    raise FileNotFoundError(_NO_PROJECT)


def fake_candle(attributes: dict = None, reset: bool = False) -> np.ndarray:
    return factories.fake_candle(attributes, reset)


def fake_range_candles(count: int) -> np.ndarray:
    return factories.range_candles(count)


def candles_from_close_prices(prices: Union[list, range]) -> np.ndarray:
    return factories.candles_from_close_prices(prices)


def _validate_observed_one_minute_candles(candles: dict) -> None:
    if not candles:
        raise ValueError('At least one observed candle series is required.')
    for d in candles.values():
        candle_service.validate_observed_one_minute_candles(d['candles'], d['exchange'], d['symbol'])


def _reset_research_runtime_state() -> None:
    reset_config()
    router._reset()
    store.reset()
    api_module = sys.modules.get('jesse.services.api')
    if api_module is not None:
        api_module.api.reset_drivers()


def backtest(config: dict, routes: List[Dict[str, str]], data_routes: List[Dict[str, str]], candles: dict,
             warmup_candles: dict = None, generate_hyperparameters: bool = False, generate_equity_curve: bool = False,
             benchmark: bool = False, generate_csv: bool = False, generate_json: bool = False,
             generate_logs: bool = False, hyperparameters: dict = None, fast_mode: bool = False,
             candles_pipeline_class=None, candles_pipeline_kwargs: dict = None,
             generate_charts: bool = False) -> dict:
    _validate_observed_one_minute_candles(candles)
    _reset_research_runtime_state()
    try:
        return _execute_isolated_backtest(config, routes, data_routes, candles, warmup_candles,
                                          hyperparameters=hyperparameters,
                                          generate_hyperparameters=generate_hyperparameters,
                                          generate_logs=generate_logs, fast_mode=fast_mode,
                                          candles_pipeline_class=candles_pipeline_class,
                                          candles_pipeline_kwargs=candles_pipeline_kwargs)
    finally:
        _reset_research_runtime_state()


def _execute_isolated_backtest(config, routes, data_routes, candles, warmup_candles, hyperparameters=None,
                               generate_hyperparameters=False, generate_logs=False, fast_mode=False,
                               candles_pipeline_class=None, candles_pipeline_kwargs=None) -> dict:
    from jesse.modes.backtest_mode import simulator

    jesse_config['app']['trading_mode'] = 'backtest'
    set_config(_format_config(config))
    router.initiate(routes, data_routes)
    store.reset()
    validate_routes(router)
    store.candles.init_storage(5000)
    store.candles.enforce_warmup = jesse_config['env']['data']['warmup_candles_num'] > 0
    exchange_service.initialize_exchanges_state()
    order_service.initialize_orders_state()
    position_service.initialize_positions_state()
    trading = {k: {**v, 'candles': np.copy(v['candles'])} for k, v in candles.items()}
    warm = {k: {**v, 'candles': np.copy(v['candles'])} for k, v in warmup_candles.items()} if warmup_candles else {}
    if warmup_candles:
        start = max(int(d['candles'][0, 0]) for d in trading.values())
        for c in jesse_config['app']['considering_candles']:
            candle_service.inject_warmup_candles_to_store(warm[jh.key(c[0], c[1])]['candles'], c[0], c[1],
                                                          available_at=start)
    out = simulator(trading, True, hyperparameters=hyperparameters, generate_hyperparameters=generate_hyperparameters,
                    generate_logs=generate_logs, fast_mode=fast_mode, candles_pipeline_class=candles_pipeline_class,
                    candles_pipeline_kwargs=candles_pipeline_kwargs)
    empty = {'total': 0, 'win_rate': 0, 'net_profit_percentage': 0,
             'annualization': int(resolve_annualization(config))}
    result = {'metrics': empty if out['metrics'] is None else out['metrics'], 'logs': None}
    if generate_hyperparameters:
        result['hyperparameters'] = out['hyperparameters']
    if 'trades' in out:
        result['trades'] = out['trades']
    return result


def _format_config(config):
    model = resolve_simulation_model(config, config.get('type', 'futures'))
    kind = legacy_type_from_simulation_model(model)
    ex = {'balance': config['starting_balance'], 'fee': config['fee'], 'type': kind,
          'simulation_model': model.value, 'annualization': int(resolve_annualization(config)),
          'name': config['exchange']}
    if kind == 'futures':
        ex['futures_leverage'] = config['futures_leverage']
        ex['futures_leverage_mode'] = config['futures_leverage_mode']
    elif kind == 'margin':
        ex['futures_leverage'] = config.get('futures_leverage', 1)
        ex['futures_leverage_mode'] = 'cross'
    return {'exchanges': {config['exchange']: ex},
            'logging': {'balance_update': True, 'order_cancellation': True, 'order_execution': True,
                        'order_submission': True, 'position_closed': True, 'position_increased': True,
                        'position_opened': True, 'position_reduced': True, 'shorter_period_candles': False,
                        'trading_candles': True},
            'warm_up_candles': config['warm_up_candles']}

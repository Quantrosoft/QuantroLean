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
"""jesse.config: the runtime configuration dict, set_config (backtest path) and reset_config.

reset_config keeps the dict's identity (modules hold a reference to it) and restores the defaults."""
from copy import deepcopy

import jesse.helpers as jh
from jesse.enums import exchanges
from jesse.info import exchange_info
from jesse.services.simulation_assumptions import (legacy_type_from_simulation_model, resolve_annualization,
                                                   resolve_simulation_model)

_LOGGING = {k: True for k in ('strategy_execution', 'order_submission', 'order_cancellation', 'order_execution',
                              'position_opened', 'position_increased', 'position_reduced', 'position_closed',
                              'trading_candles', 'balance_update', 'exchange_ws_reconnection')}
_LOGGING['shorter_period_candles'] = False

config = {
    'env': {
        'caching': {'driver': 'pickle'},
        'logging': _LOGGING,
        'exchanges': {
            exchanges.SANDBOX: {'fee': 0, 'type': 'futures', 'annualization': 365, 'futures_leverage_mode': 'cross',
                                'futures_leverage': 1, 'balance': 10_000},
        },
        'optimization': {'objective_function': 'sharpe', 'trials': 200, 'best_candidates_count': 20},
        'data': {'warmup_candles_num': 240, 'generate_candles_from_1m': False, 'persistency': True,
                 'order_backup_check_seconds': 10, 'candle_backup_refresh_seconds': None},
        'metrics': {'annualization': 365},
    },
    'app': {
        'considering_symbols': [], 'trading_symbols': [],
        'considering_timeframes': [], 'trading_timeframes': [],
        'considering_exchanges': [], 'trading_exchanges': [],
        'considering_candles': [],
        'live_drivers': {},
        'trading_mode': '',
        'debug_mode': False,
        'is_unit_testing': False,
    },
}

for _name, _info in exchange_info.items():
    config['env']['exchanges'][_name] = {'fee': _info['fee'], 'type': _info['type'],
                                         'annualization': resolve_annualization(_info),
                                         'futures_leverage_mode': 'cross', 'futures_leverage': 1, 'balance': 10_000}


def set_config(conf: dict) -> None:
    if config['app']['trading_mode'] in ('monte-carlo', 'significance-test'):
        config['env']['data']['warmup_candles_num'] = int(conf['warm_up_candles'])

    if jh.is_optimizing():
        if 'objective_function' in conf:
            config['env']['optimization']['objective_function'] = conf['objective_function']
        config['env']['data']['warmup_candles_num'] = int(conf['warm_up_candles'])
        config['env']['optimization']['trials'] = int(conf['trials'])
        if 'best_candidates_count' in conf:
            config['env']['optimization']['best_candidates_count'] = int(conf['best_candidates_count'])

    if jh.is_backtesting() or jh.is_live():
        config['env']['data']['warmup_candles_num'] = int(conf['warm_up_candles'])
        config['env']['logging'] = conf['logging']
        chosen = None
        for key, e in conf['exchanges'].items():
            name = e.get('name') or key
            default_type = exchange_info.get(name, {}).get(
                'type', config['env']['exchanges'].get(name, {}).get('type', 'futures'))
            model = resolve_simulation_model(e, default_type)
            annual = resolve_annualization(e)
            ex_type = legacy_type_from_simulation_model(model)
            if chosen is not None and chosen != annual:
                raise ValueError('All exchanges in one run must use the same annualization assumption')
            chosen = annual
            entry = {'fee': float(e['fee']), 'type': ex_type, 'simulation_model': model.value,
                     'annualization': int(annual), 'balance': float(e['balance'])}
            if ex_type == 'futures':
                entry['futures_leverage'] = int(e.get('futures_leverage', 1))
                entry['futures_leverage_mode'] = e.get('futures_leverage_mode', 'cross')
            elif ex_type == 'margin':
                entry['futures_leverage'] = max(1, int(e.get('futures_leverage', 1)))
                entry['futures_leverage_mode'] = 'cross'
            config['env']['exchanges'][name] = entry
        if chosen is not None:
            config['env']['metrics']['annualization'] = int(chosen)

    config['env']['identifier'] = 'main'


def reset_config() -> None:
    config.clear()
    config.update(deepcopy(backup_config))
    jh.clear_config_caches()


backup_config = deepcopy(config)

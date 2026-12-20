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
"""jesse.services.simulation_assumptions: account model (spot / perpetual_futures / margin) and annualization."""
from enum import Enum, IntEnum
from typing import Any, Mapping

from jesse.exceptions import InvalidConfig


class SimulationModel(str, Enum):
    SPOT = 'spot'
    PERPETUAL_FUTURES = 'perpetual_futures'
    MARGIN = 'margin'


class Annualization(IntEnum):
    TRADING_252 = 252
    CALENDAR_365 = 365


_FROM_LEGACY = {'spot': SimulationModel.SPOT, 'futures': SimulationModel.PERPETUAL_FUTURES,
                'margin': SimulationModel.MARGIN}
_TO_LEGACY = {m: t for t, m in _FROM_LEGACY.items()}


def _model(value) -> SimulationModel:
    if isinstance(value, SimulationModel):
        return value
    try:
        return SimulationModel(value)
    except ValueError as exc:
        names = ', '.join(m.value for m in SimulationModel)
        raise InvalidConfig(f'Unsupported simulation model {value!r}. Supported values: {names}') from exc


def simulation_model_from_legacy_type(value: str) -> SimulationModel:
    try:
        return _FROM_LEGACY[value]
    except KeyError as exc:
        raise InvalidConfig(f'Unsupported legacy exchange type: {value!r}') from exc


def legacy_type_from_simulation_model(value) -> str:
    return _TO_LEGACY[_model(value)]


def resolve_simulation_model(values: Mapping[str, Any], default_legacy_type: str) -> SimulationModel:
    given = []
    if values.get('simulation_model') not in (None, ''):
        given.append(('simulation_model', _model(values['simulation_model'])))
    for field in ('market_type', 'type'):
        if values.get(field) not in (None, ''):
            given.append((field, simulation_model_from_legacy_type(str(values[field]))))
    if not given:
        return simulation_model_from_legacy_type(default_legacy_type)
    model = given[0][1]
    if any(m != model for _, m in given[1:]):
        fields = ', '.join(f'{n}={m.value!r}' for n, m in given)
        raise InvalidConfig(f'Conflicting simulation model fields: {fields}')
    return model


def resolve_annualization(values: Mapping[str, Any], default: int = Annualization.CALENDAR_365) -> Annualization:
    value = values.get('annualization', default)
    bad = InvalidConfig('Annualization must be either 252 or 365')
    if isinstance(value, bool):
        raise bad
    if isinstance(value, str):
        if value not in ('252', '365'):
            raise bad
        value = int(value)
    if not isinstance(value, int):
        raise bad
    try:
        return Annualization(value)
    except (TypeError, ValueError) as exc:
        raise bad from exc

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
"""Validators of configuration input: each takes the value and returns None if it is valid, else the message."""
import re
import time
from datetime import datetime
from decimal import Decimal
from typing import Optional


def validate_exchange(value: str) -> Optional[str]:
    from hummingbot.client.settings import AllConnectorSettings
    if value not in AllConnectorSettings.get_exchange_names():
        return f"Invalid exchange, please choose value from {AllConnectorSettings.get_exchange_names()}"


def validate_derivative(value: str) -> Optional[str]:
    from hummingbot.client.settings import AllConnectorSettings
    if value not in AllConnectorSettings.get_derivative_names():
        return f"Invalid derivative, please choose value from {AllConnectorSettings.get_derivative_names()}"


def validate_connector(value: str) -> Optional[str]:
    from hummingbot.client.settings import GATEWAY_CONNECTORS, AllConnectorSettings
    valid = set(AllConnectorSettings.get_connector_settings().keys())
    valid.update(AllConnectorSettings.paper_trade_connectors_names)
    valid.update(GATEWAY_CONNECTORS)
    if value not in valid:
        return f"Invalid connector, please choose value from {sorted(valid)}"


def validate_strategy(value: str) -> Optional[str]:
    from hummingbot.client.settings import STRATEGIES
    if value not in STRATEGIES:
        return f"Invalid strategy, please choose value from {STRATEGIES}"


def _check_range(v, min_value, max_value, inclusive: bool, conv) -> Optional[str]:
    lo = None if min_value is None else conv(min_value)
    hi = None if max_value is None else conv(max_value)
    if inclusive:
        if lo is not None and hi is not None:
            if not (lo <= v <= hi):
                return f"Value must be between {min_value} and {max_value}."
        elif lo is not None and not v >= lo:
            return f"Value cannot be less than {min_value}."
        elif hi is not None and not v <= hi:
            return f"Value cannot be more than {max_value}."
    else:
        if lo is not None and hi is not None:
            if not (lo < v < hi):
                return f"Value must be between {min_value} and {max_value} (exclusive)."
        elif lo is not None and not v > lo:
            return f"Value must be more than {min_value}."
        elif hi is not None and not v < hi:
            return f"Value must be less than {max_value}."


def validate_decimal(value: str, min_value: Decimal = None, max_value: Decimal = None, inclusive=True) -> Optional[str]:
    try:
        v = Decimal(value)
    except Exception:
        return f"{value} is not in decimal format."
    return _check_range(v, min_value, max_value, inclusive, lambda x: Decimal(str(x)))


def validate_market_trading_pair(market: str, value: str) -> Optional[str]:
    """no trading pair list without an exchange connection: every pair passes, as hummingbot does when the list is
    not ready"""
    return None


def validate_bool(value: str) -> Optional[str]:
    valid_values = ('true', 'yes', 'y', 'false', 'no', 'n')
    if value.lower() not in valid_values:
        return f"Invalid value, please choose value from {valid_values}"


def validate_int(value: str, min_value: int = None, max_value: int = None, inclusive=True) -> Optional[str]:
    try:
        v = int(value)
    except Exception:
        return f"{value} is not in integer format."
    return _check_range(v, min_value, max_value, inclusive, lambda x: x)


def validate_float(value: str, min_value: float = None, max_value: float = None, inclusive=True) -> Optional[str]:
    try:
        v = float(value)
    except Exception:
        return f"{value} is not in integer format."
    return _check_range(v, min_value, max_value, inclusive, lambda x: x)


def validate_datetime_iso_string(value: str) -> Optional[str]:
    try:
        datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
    except ValueError:
        return "Incorrect date time format (expected is YYYY-MM-DD HH:MM:SS)"


def validate_time_iso_string(value: str) -> Optional[str]:
    try:
        time.strptime(value, '%H:%M:%S')
    except ValueError:
        return "Incorrect time format (expected is HH:MM:SS)"


def validate_with_regex(value: str, pattern: str, error_message: str) -> Optional[str]:
    if not re.match(pattern, value):
        return error_message

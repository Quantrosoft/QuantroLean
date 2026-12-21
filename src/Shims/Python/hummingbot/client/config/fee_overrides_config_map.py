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
"""Fee override settings per connector (percent fee token, maker and taker percent, buy fee from returns, flat
fees). Without a configuration file they have no value, so the connectors' default fees apply."""
from typing import Dict

from hummingbot.client.config.config_methods import new_fee_config_var
from hummingbot.client.config.config_var import ConfigVar
from hummingbot.client.settings import AllConnectorSettings

fee_overrides_config_map: Dict[str, ConfigVar] = {}

_KINDS = (("percent_fee_token", "str"), ("maker_percent_fee", "decimal"), ("taker_percent_fee", "decimal"),
          ("buy_percent_fee_deducted_from_returns", "bool"), ("maker_fixed_fees", "list"),
          ("taker_fixed_fees", "list"))


def fee_overrides_dict() -> Dict[str, ConfigVar]:
    configs: Dict[str, ConfigVar] = {}
    for name in AllConnectorSettings.get_connector_settings().keys():
        for suffix, type_str in _KINDS:
            key = f"{name}_{suffix}"
            configs[key] = new_fee_config_var(key, type_str=type_str)
    return configs


def init_fee_overrides_config():
    fee_overrides_config_map.clear()
    fee_overrides_config_map.update(fee_overrides_dict())


init_fee_overrides_config()

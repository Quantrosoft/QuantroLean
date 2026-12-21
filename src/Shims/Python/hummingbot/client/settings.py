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
"""Client settings: the folder constants and AllConnectorSettings, the connectors with their fee schemas.

hummingbot builds the connector list by importing every connector package; the shim has no connector packages, so
it builds the same list from the measured table in connector_table (names, types, example pairs, default fees).
Connectors registered at run time (the paper exchange of a backtest) are added to the same dict."""
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, NamedTuple, Optional, Set, Union

from hummingbot import get_strategy_list, root_path
from hummingbot.client.connector_table import CONNECTORS, STRATEGIES as _TABLE_STRATEGIES
from hummingbot.core.data_type.trade_fee import TokenAmount, TradeFeeSchema

if TYPE_CHECKING:
    from hummingbot.client.config.config_data_types import BaseConnectorConfigMap

required_exchanges: Set[str] = set()
requried_connector_trading_pairs: Dict[str, List[str]] = {}
required_rate_oracle: bool = False
rate_oracle_pairs: List[str] = []

KEYFILE_PREFIX = "key_file_"
KEYFILE_POSTFIX = ".yml"
ENCYPTED_CONF_POSTFIX = ".json"
DEFAULT_LOG_FILE_PATH = root_path() / "logs"
TEMPLATE_PATH = root_path() / "hummingbot" / "templates"
CONF_DIR_PATH = root_path() / "conf"
CLIENT_CONFIG_PATH = CONF_DIR_PATH / "conf_client.yml"
TRADE_FEES_CONFIG_PATH = CONF_DIR_PATH / "conf_fee_overrides.yml"
STRATEGIES_CONF_DIR_PATH = CONF_DIR_PATH / "strategies"
CONNECTORS_CONF_DIR_PATH = CONF_DIR_PATH / "connectors"
SCRIPT_STRATEGY_CONF_DIR_PATH = CONF_DIR_PATH / "scripts"
CONTROLLERS_CONF_DIR_PATH = CONF_DIR_PATH / "controllers"
CONF_PREFIX = "conf_"
CONF_POSTFIX = "_strategy"
SCRIPT_STRATEGIES_MODULE = "scripts"
SCRIPT_STRATEGIES_PATH = root_path() / SCRIPT_STRATEGIES_MODULE
CONTROLLERS_MODULE = "controllers"
CONTROLLERS_PATH = root_path() / CONTROLLERS_MODULE
DEFAULT_GATEWAY_CERTS_PATH = root_path() / "certs"
GATEWAY_SSL_CONF_FILE = root_path() / "gateway" / "conf" / "ssl.yml"
GATEAWAY_CA_CERT_PATH = DEFAULT_GATEWAY_CERTS_PATH / "ca_cert.pem"
GATEAWAY_CLIENT_CERT_PATH = DEFAULT_GATEWAY_CERTS_PATH / "client_cert.pem"
GATEAWAY_CLIENT_KEY_PATH = DEFAULT_GATEWAY_CERTS_PATH / "client_key.pem"
CONNECTOR_SUBMODULES_THAT_ARE_NOT_CEX_TYPES = ["test_support", "utilities", "gateway"]


class ConnectorType(Enum):
    GATEWAY_DEX = "GATEWAY_DEX"
    CLOB_SPOT = "CLOB_SPOT"
    CLOB_PERP = "CLOB_PERP"
    Connector = "connector"
    Exchange = "exchange"
    Derivative = "derivative"


class ConnectorSetting(NamedTuple):
    name: str
    type: ConnectorType
    example_pair: str
    centralised: bool
    use_ethereum_wallet: bool
    trade_fee_schema: TradeFeeSchema
    config_keys: Optional["BaseConnectorConfigMap"]
    is_sub_domain: bool
    parent_name: Optional[str]
    domain_parameter: Optional[str]
    use_eth_gas_lookup: bool

    def uses_gateway_generic_connector(self) -> bool:
        return self.type not in (ConnectorType.Exchange, ConnectorType.Derivative, ConnectorType.Connector)

    def connector_connected(self) -> str:
        """no connector configuration files in a backtest"""
        return False

    def uses_clob_connector(self) -> bool:
        return self.type in (ConnectorType.CLOB_SPOT, ConnectorType.CLOB_PERP)

    def module_name(self) -> str:
        if self.uses_gateway_generic_connector():
            return "gateway.gateway_swap"
        return f"{self.base_name()}_{self._get_module_package()}"

    def module_path(self) -> str:
        if self.uses_gateway_generic_connector():
            return f"hummingbot.connector.{self.module_name()}"
        return f"hummingbot.connector.{self._get_module_package()}.{self.base_name()}.{self.module_name()}"

    def class_name(self) -> str:
        name = self.module_name().split(".")[-1]
        return "".join(part.capitalize() for part in name.split("_"))

    def get_api_data_source_module_name(self) -> str:
        if not self.uses_clob_connector():
            return ""
        if self.type == ConnectorType.CLOB_PERP:
            return f"{self.name.rsplit(sep='_', maxsplit=2)[0]}_api_data_source"
        return f"{self.name.split('_')[0]}_api_data_source"

    def get_api_data_source_class_name(self) -> str:
        if not self.uses_clob_connector():
            return ""
        if self.type == ConnectorType.CLOB_PERP:
            return f"{self.name.split('_')[0].capitalize()}PerpetualAPIDataSource"
        return f"{self.name.split('_')[0].capitalize()}APIDataSource"

    def conn_init_parameters(self, trading_pairs: Optional[List[str]] = None, trading_required: bool = False,
                             api_keys: Optional[Dict[str, Any]] = None,
                             balance_asset_limit: Optional[Dict[str, Dict[str, Decimal]]] = None,
                             rate_limits_share_pct: Decimal = Decimal("100"), gateway_config=None) -> Dict[str, Any]:
        api_keys = api_keys or {}
        if self.uses_gateway_generic_connector():
            params = {}
            params.update(connector_name=self.name)
            params.update(gateway_config=gateway_config)
        elif not self.is_sub_domain:
            params = api_keys
        else:
            params = {k.replace(self.name, self.parent_name): v for k, v in api_keys.items()}
            params["domain"] = self.domain_parameter
            params["rate_limits_share_pct"] = rate_limits_share_pct
        params["trading_pairs"] = trading_pairs or []
        params["trading_required"] = trading_required
        params["balance_asset_limit"] = balance_asset_limit
        return params

    def add_domain_parameter(self, params: Dict[str, Any]) -> Dict[str, Any]:
        if self.is_sub_domain:
            params["domain"] = self.domain_parameter
        return params

    def base_name(self) -> str:
        return self.parent_name if self.is_sub_domain else self.name

    def non_trading_connector_instance_with_default_configuration(self, trading_pairs: Optional[List[str]] = None):
        """a live exchange connector; the shim has none"""
        raise ModuleNotFoundError(f"No module named '{self.module_path()}'")

    def _get_module_package(self) -> str:
        return self.type.name.lower()


def _schema_of(fee) -> TradeFeeSchema:
    token, maker, taker, deducted, maker_flat, taker_flat = fee
    return TradeFeeSchema(percent_fee_token=token, maker_percent_fee_decimal=Decimal(maker),
                          taker_percent_fee_decimal=Decimal(taker), buy_percent_fee_deducted_from_returns=deducted,
                          maker_fixed_fees=[TokenAmount(t, Decimal(a)) for t, a in maker_flat],
                          taker_fixed_fees=[TokenAmount(t, Decimal(a)) for t, a in taker_flat])


class AllConnectorSettings:
    paper_trade_connectors_names: List[str] = []
    all_connector_settings: Dict[str, ConnectorSetting] = {}

    @classmethod
    def create_connector_settings(cls):
        cls.all_connector_settings = {}
        for (name, kind, pair, central, eth_wallet, sub, parent, domain, gas, fee, _keys) in CONNECTORS:
            cls.all_connector_settings[name] = ConnectorSetting(
                name=name, type=ConnectorType[kind], example_pair=pair, centralised=central,
                use_ethereum_wallet=eth_wallet, trade_fee_schema=_schema_of(fee), config_keys=None,
                is_sub_domain=sub, parent_name=parent, domain_parameter=domain, use_eth_gas_lookup=gas)
        return cls.all_connector_settings

    @classmethod
    def initialize_paper_trade_settings(cls, paper_trade_exchanges: List[str]):
        cls.paper_trade_connectors_names = paper_trade_exchanges
        for e in paper_trade_exchanges:
            base = cls.all_connector_settings.get(e, None)
            if base:
                cls.all_connector_settings[f"{e}_paper_trade"] = ConnectorSetting(
                    name=f"{e}_paper_trade", type=base.type, centralised=base.centralised,
                    example_pair=base.example_pair, use_ethereum_wallet=base.use_ethereum_wallet,
                    trade_fee_schema=base.trade_fee_schema, config_keys=base.config_keys, is_sub_domain=False,
                    parent_name=base.name, domain_parameter=None, use_eth_gas_lookup=base.use_eth_gas_lookup)

    @classmethod
    def get_connector_settings(cls) -> Dict[str, ConnectorSetting]:
        if len(cls.all_connector_settings) == 0:
            cls.all_connector_settings = cls.create_connector_settings()
        return cls.all_connector_settings

    @classmethod
    def get_connector_config_keys(cls, connector: str):
        return cls.get_connector_settings()[connector].config_keys

    @classmethod
    def reset_connector_config_keys(cls, connector: str):
        keys = cls.get_connector_settings()[connector].config_keys
        cls.update_connector_config_keys(keys if keys is None else keys.__class__.model_construct())

    @classmethod
    def update_connector_config_keys(cls, new_config_keys):
        current = cls.get_connector_settings()[new_config_keys.connector]
        values = current._asdict()
        values["config_keys"] = new_config_keys
        cls.get_connector_settings()[new_config_keys.connector] = ConnectorSetting(**values)

    @classmethod
    def get_exchange_names(cls) -> Set[str]:
        kinds = (ConnectorType.Exchange, ConnectorType.CLOB_SPOT, ConnectorType.CLOB_PERP)
        names = {cs.name for cs in cls.get_connector_settings().values() if cs.type in kinds}
        return names.union(set(cls.paper_trade_connectors_names))

    @classmethod
    def get_derivative_names(cls) -> Set[str]:
        return {cs.name for cs in cls.all_connector_settings.values()
                if cs.type in (ConnectorType.Derivative, ConnectorType.CLOB_PERP)}

    @classmethod
    def get_other_connector_names(cls) -> Set[str]:
        return {cs.name for cs in cls.all_connector_settings.values() if cs.type is ConnectorType.Connector}

    @classmethod
    def get_eth_wallet_connector_names(cls) -> Set[str]:
        return {cs.name for cs in cls.all_connector_settings.values() if cs.use_ethereum_wallet}

    @classmethod
    def get_gateway_amm_connector_names(cls) -> Set[str]:
        return set(GATEWAY_CONNECTORS)

    @classmethod
    def get_gateway_ethereum_connector_names(cls) -> Set[str]:
        return set(GATEWAY_ETH_CONNECTORS)

    @classmethod
    def get_example_pairs(cls) -> Dict[str, str]:
        return {name: cs.example_pair for name, cs in cls.get_connector_settings().items()}

    @classmethod
    def get_example_assets(cls) -> Dict[str, str]:
        return {name: cs.example_pair.split("-")[0] for name, cs in cls.get_connector_settings().items()}

    @staticmethod
    def _validate_trade_fee_schema(exchange_name: str,
                                   trade_fee_schema: Optional[Union[TradeFeeSchema, List[float]]]) -> TradeFeeSchema:
        """a [maker %, taker %] list becomes a schema"""
        if isinstance(trade_fee_schema, TradeFeeSchema):
            return trade_fee_schema
        maker = Decimal(str(trade_fee_schema[0])) / Decimal("100") if trade_fee_schema is not None else Decimal("0")
        taker = Decimal(str(trade_fee_schema[1])) / Decimal("100") if trade_fee_schema is not None else Decimal("0")
        return TradeFeeSchema(maker_percent_fee_decimal=maker, taker_percent_fee_decimal=taker)


def gateway_connector_trading_pairs(connector: str) -> List[str]:
    pairs = []
    for conn, conn_pairs in requried_connector_trading_pairs.items():
        if AllConnectorSettings.get_connector_settings()[conn].uses_gateway_generic_connector() and conn == connector:
            pairs += conn_pairs
    return pairs


MAXIMUM_OUTPUT_PANE_LINE_COUNT = 1000
MAXIMUM_LOG_PANE_LINE_COUNT = 1000
MAXIMUM_TRADE_FILLS_DISPLAY_OUTPUT = 100

# the strategy folders of a hummingbot installation (measured); the shim has none of its own
STRATEGIES: List[str] = get_strategy_list() or list(_TABLE_STRATEGIES)
GATEWAY_CONNECTORS: List[str] = []
GATEWAY_ETH_CONNECTORS: List[str] = []
GATEWAY_NAMESPACES: List[str] = []
GATEWAY_CHAINS: List[str] = []

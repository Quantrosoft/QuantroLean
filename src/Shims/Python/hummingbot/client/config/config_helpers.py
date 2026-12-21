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
"""Config helpers: ClientConfigAdapter wraps a configuration model (attribute access, nested models wrapped too,
assignment validated); the strategy starter of a legacy strategy; small file helpers."""
import logging
from pathlib import Path
from typing import Any, Callable, Dict, Generator, Optional

import yaml
from pydantic import ValidationError
from pydantic_core import PydanticUndefinedType

from hummingbot.client.config.config_data_types import BaseClientModel


class ConfigValidationError(Exception):
    pass


def retrieve_validation_error_msg(e: ValidationError) -> str:
    return e.errors().pop()["msg"]


class ClientConfigAdapter:
    def __init__(self, hb_config: BaseClientModel):
        self._hb_config = hb_config

    def __getattr__(self, item):
        value = getattr(self._hb_config, item)
        if isinstance(value, BaseClientModel):
            value = ClientConfigAdapter(value)
        return value

    def __setattr__(self, key, value):
        if key == "_hb_config":
            super().__setattr__(key, value)
        else:
            try:
                self._hb_config.__setattr__(key, value)
            except ValidationError as e:
                raise ConfigValidationError(retrieve_validation_error_msg(e))

    def __repr__(self):
        return f"{self.__class__.__name__}.{self._hb_config.__repr__()}"

    def __eq__(self, other):
        if isinstance(other, ClientConfigAdapter):
            return self._hb_config.__eq__(other._hb_config)
        return super().__eq__(other)

    @property
    def hb_config(self) -> BaseClientModel:
        return self._hb_config

    @property
    def title(self) -> str:
        return self._hb_config.model_config["title"]

    def is_required(self, attr: str) -> bool:
        return self._hb_config.is_required(attr)

    def keys(self) -> Generator[str, None, None]:
        return self._hb_config.__class__.model_fields.keys()

    def get_default(self, attr_name: str) -> Any:
        default = self._hb_config.__class__.model_fields[attr_name].default
        if isinstance(default, type(Ellipsis)) or isinstance(default, PydanticUndefinedType):
            default = None
        return default

    def full_copy(self):
        return self.__class__(hb_config=self._hb_config.model_copy(deep=True))


class ReadOnlyClientConfigAdapter(ClientConfigAdapter):
    def __setattr__(self, key, value):
        if key == "_hb_config":
            super().__setattr__(key, value)
        else:
            raise AttributeError("Cannot set an attribute on a read-only client adapter")

    @classmethod
    def lock_config(cls, config_map: ClientConfigAdapter):
        return cls(config_map._hb_config)


def get_strategy_starter_file(strategy: str) -> Optional[Callable]:
    """the start function of hummingbot/strategy/<name>/start.py; the shim has no legacy strategy packages, so it
    logs the import error and returns None, as hummingbot does for an unknown name"""
    if strategy is None:
        return lambda: None
    try:
        module = __import__(f"hummingbot.strategy.{strategy}.start", fromlist=[f"hummingbot.strategy.{strategy}"])
        return getattr(module, "start")
    except Exception as e:
        logging.getLogger().error(e, exc_info=True)


def read_yml_file(yml_path: Path) -> Dict[str, Any]:
    with open(yml_path, "r", encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}
    return dict(data)


def short_strategy_name(strategy: str) -> str:
    if strategy == "pure_market_making":
        return "pure_mm"
    if strategy == "cross_exchange_market_making":
        return "xemm"
    if strategy == "arbitrage":
        return "arb"
    return strategy


def format_config_file_name(file_name):
    if "." not in file_name:
        return file_name + ".yml"
    return file_name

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
"""BaseClientModel: the pydantic base of every hummingbot configuration (validated on assignment, unknown fields
rejected); ClientFieldData: the prompt data of a field."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Callable, ClassVar, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.json_schema import DEFAULT_REF_TEMPLATE, GenerateJsonSchema, JsonSchemaMode, model_json_schema

from hummingbot.client.config.config_validators import validate_connector


class ClientConfigEnum(Enum):
    def __str__(self):
        return self.value


@dataclass()
class ClientFieldData:
    prompt: Optional[Callable[['BaseClientModel'], str]] = None
    prompt_on_new: bool = False
    is_secure: bool = False
    is_connect_key: bool = False
    is_updatable: bool = False


class ClientModelMeta(type(BaseModel)):
    """[PYDANTIC-1] hummingbot's models were pydantic 1 models until 2025. There a subclass gives an inherited setting a new
    value without repeating its type, and any plain value of the class is readable: both are kept for files of that time, as
    are settings written with pydantic.v1's Field."""

    def __new__(mcs, name, bases, namespace, **kwargs):
        types = namespace.setdefault("__annotations__", {})
        inherited = {}
        for base in reversed(bases):
            inherited.update(getattr(base, "model_fields", None) or {})
        for key, value in list(namespace.items()):
            if type(value).__module__ == "pydantic.v1.fields" and type(value).__name__ == "FieldInfo":
                extra = dict(value.extra)
                extra = {"json_schema_extra": extra} if extra else {}
                made = value.default_factory
                namespace[key] = value = Field(default_factory=made, **extra) if made else Field(
                    default=... if repr(value.default) in ("PydanticUndefined", "Ellipsis") else value.default, **extra)
            if key.startswith("_") or key == "model_config" or key in types:
                continue
            if key in inherited:
                types[key] = inherited[key].annotation
            elif isinstance(value, (bool, int, float, str, dict, list, tuple, set, Decimal)):
                types[key] = ClassVar[Any]
        return super().__new__(mcs, name, bases, namespace, **kwargs)


class BaseClientModel(BaseModel, metaclass=ClientModelMeta):
    model_config = ConfigDict(validate_assignment=True, title=None, extra="forbid", json_encoders={
        datetime: lambda dt: dt.strftime("%Y-%m-%d %H:%M:%S"),
    })

    @classmethod
    def _clear_schema_cache(cls):
        cls.__schema_cache__ = {}

    @classmethod
    def model_json_schema(cls, by_alias: bool = True, ref_template: str = DEFAULT_REF_TEMPLATE,
                          schema_generator: type[GenerateJsonSchema] = GenerateJsonSchema,
                          mode: JsonSchemaMode = 'validation') -> dict[str, Any]:
        """a prompt given as a function of the class is evaluated first, so the schema can be serialized"""
        for key, value in cls.model_fields.items():
            if callable(value.json_schema_extra["prompt"]):
                value.json_schema_extra["prompt"] = value.json_schema_extra["prompt"](cls)
        return model_json_schema(cls, by_alias=by_alias, ref_template=ref_template,
                                 schema_generator=schema_generator, mode=mode)

    def is_required(self, attr: str) -> bool:
        field = self.__class__.model_fields[attr]
        default = field.default
        return bool(hasattr(field.annotation, "_name") and field.annotation._name != "Optional"
                    and (default is None or default == Ellipsis))


class BaseConnectorConfigMap(BaseClientModel):
    connector: str = Field(default=..., json_schema_extra={"prompt": "What is your connector?",
                                                           "prompt_on_new": True})

    @field_validator("connector", mode="before")
    @classmethod
    def validate_connector(cls, v: str):
        ret = validate_connector(v)
        if ret is not None:
            raise ValueError(ret)
        return v

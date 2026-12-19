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
"""nautilus_trader.common.config: NautilusConfig and the common configs.
[CONFIG-JSON] json() is compact JSON of the fields in order (no spaces); identifiers, bar types, prices and other
value objects as their text, Decimal as its text, enums by value; id is the SHA-256 hex of json()."""
import enum
import hashlib
import importlib
import json as _json
from decimal import Decimal
from typing import Annotated, Any

from ._struct import NODEFAULT, Factory, Struct, StructMeta, field  # noqa: F401


class _Meta:
    """a constraint attached to an annotation"""

    def __init__(self, **kw):
        self.kw = kw

    def __repr__(self) -> str:
        return "msgspec.Meta(" + ", ".join(f"{k}={v!r}" for k, v in self.kw.items()) + ")"


PositiveInt = Annotated[int, _Meta(gt=0)]
PositiveFloat = Annotated[float, _Meta(gt=0.0)]
NonNegativeInt = Annotated[int, _Meta(ge=0)]
NonNegativeFloat = Annotated[float, _Meta(ge=0.0)]


class InvalidConfiguration(RuntimeError):
    pass


def msgspec_encoding_hook(obj) -> Any:
    """[CONFIG-JSON] a value as a JSON primitive"""
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, enum.Enum):
        return obj.value
    if isinstance(obj, type):
        return f"{obj.__module__}:{obj.__qualname__}"
    if isinstance(obj, Struct):
        return {n: msgspec_encoding_hook(getattr(obj, n)) for n in type(obj).__struct_fields__}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [msgspec_encoding_hook(v) for v in obj]
    if isinstance(obj, dict):
        return {str(msgspec_encoding_hook(k)): msgspec_encoding_hook(v) for k, v in obj.items()}
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return str(obj)


def msgspec_decoding_hook(obj_type, obj):
    return obj_type(obj) if obj is not None else obj


def resolve_path(path: str):
    module, cls = path.rsplit(":", 1)
    return getattr(importlib.import_module(module), cls)


def resolve_config_path(path: str):
    return resolve_path(path)


def tokenize_config(obj: dict) -> str:
    return hashlib.sha256(_json.dumps(obj, separators=(",", ":"), default=str).encode()).hexdigest()


def pyo3_config_json(config) -> str:
    return config.json().decode()


class NautilusConfig(Struct, kw_only=True, frozen=True):
    """the base of every config"""

    @classmethod
    def fully_qualified_name(cls) -> str:
        return f"{cls.__module__}:{cls.__qualname__}"

    @property
    def id(self) -> str:
        return hashlib.sha256(self.json()).hexdigest()

    def dict(self) -> dict:
        return {n: getattr(self, n) for n in type(self).__struct_fields__}

    def json_primitives(self) -> dict:
        return {n: msgspec_encoding_hook(getattr(self, n)) for n in type(self).__struct_fields__}

    def json(self) -> bytes:
        return _json.dumps(self.json_primitives(), separators=(",", ":"), ensure_ascii=False).encode()

    @classmethod
    def json_schema(cls) -> dict:
        return {"title": cls.__name__, "type": "object",
                "properties": {n: {} for n in cls.__struct_fields__}}

    @classmethod
    def parse(cls, raw):
        """[CONFIG-PARSE] from JSON; a text value whose field is annotated with an identifier or value class (the
        first class of the annotation that the defining module knows) becomes that class, an enum value its enum"""
        data = _json.loads(raw) if isinstance(raw, (str, bytes, bytearray)) else dict(raw)
        return cls(**{k: _decode_field(cls, k, v) for k, v in data.items()})

    def validate(self) -> bool:
        return True


def _annotation_of(cls, name: str):
    for k in cls.__mro__:
        ann = vars(k).get("__annotations__", {})
        if name in ann:
            return ann[name], vars(importlib.import_module(k.__module__))
    return None, {}


def _decode_field(cls, name: str, value):
    ann, scope = _annotation_of(cls, name)
    if ann is None or value is None:
        return value
    text = ann if isinstance(ann, str) else getattr(ann, "__name__", str(ann))
    first = text.split("|")[0].strip()
    if "[" in first:
        return value
    target = scope.get(first)
    if not isinstance(target, type):
        return value
    if isinstance(target, type) and issubclass(target, enum.Enum):
        return target(value)
    if isinstance(value, str) and target is not str:
        maker = getattr(target, "from_str", None)
        return maker(value) if maker is not None else target(value)
    return value


class LoggingConfig(NautilusConfig, frozen=True):
    log_level: str = "INFO"
    log_level_file: str | None = None
    log_directory: str | None = None
    log_file_name: str | None = None
    log_file_format: str | None = None
    log_file_max_size: int | None = None
    log_file_max_backup_count: int = 5
    log_colors: bool = True
    log_component_levels: dict | None = None
    log_components_only: bool = False
    bypass_logging: bool = False
    print_config: bool = False
    use_tracing: bool = False
    use_pyo3: bool = False
    clear_log_file: bool = False
    fileout_sync_on_flush: bool = True
    buffered_stdout: bool = False


class ActorConfig(NautilusConfig, kw_only=True, frozen=True):
    component_id: str | None = None
    log_events: bool = True
    log_commands: bool = True


class ImportableConfig(NautilusConfig, frozen=True):
    pass


class ImportableActorConfig(ImportableConfig, frozen=True):
    actor_path: str
    config_path: str
    config: dict


class ActorFactory:
    @staticmethod
    def create(config: ImportableActorConfig):
        actor_cls = resolve_path(config.actor_path)
        config_cls = resolve_path(config.config_path)
        cfg = config.config if isinstance(config.config, config_cls) else config_cls(**config.config)
        return actor_cls(cfg)


class ImportableFactoryConfig(NautilusConfig, frozen=True):
    path: str

    def create(self):
        return resolve_path(self.path)()


class DatabaseConfig(NautilusConfig, frozen=True):
    type: str = "redis"  # noqa: A003
    host: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None
    ssl: bool = False
    connection_timeout: int = 20
    response_timeout: int = 20
    number_of_retries: int = 100
    exponent_base: int = 2
    max_delay: int = 1000
    factor: int = 2


class MessageBusConfig(NautilusConfig, frozen=True):
    database: DatabaseConfig | None = None
    encoding: str = "json"
    timestamps_as_iso8601: bool = False
    buffer_interval_ms: int | None = None
    autotrim_mins: int | None = None
    use_trader_prefix: bool = True
    use_trader_id: bool = True
    use_instance_id: bool = False
    streams_prefix: str = "stream"
    stream_per_topic: bool = True
    external_streams: list | None = None
    types_filter: list | None = None
    heartbeat_interval_secs: int | None = None


class InstrumentProviderConfig(NautilusConfig, frozen=True):
    load_all: bool = False
    load_ids: frozenset | None = None
    filters: dict | None = None
    filter_callable: str | None = None
    log_warnings: bool = True
    use_gamma_markets: bool = False

    def __eq__(self, other):
        return isinstance(other, InstrumentProviderConfig) and self.load_all == other.load_all and \
            self.load_ids == other.load_ids and self.filters == other.filters

    def __hash__(self):
        return hash((self.load_all, self.load_ids, str(self.filters)))


class OrderEmulatorConfig(NautilusConfig, frozen=True):
    debug: bool = False


__all__ = ["NautilusConfig", "LoggingConfig", "ActorConfig", "ImportableConfig", "ImportableActorConfig",
           "ActorFactory", "ImportableFactoryConfig", "DatabaseConfig", "MessageBusConfig",
           "InstrumentProviderConfig", "OrderEmulatorConfig", "InvalidConfiguration", "PositiveInt", "PositiveFloat",
           "NonNegativeInt", "NonNegativeFloat", "msgspec_encoding_hook", "msgspec_decoding_hook", "resolve_path",
           "resolve_config_path", "tokenize_config", "pyo3_config_json", "NODEFAULT", "Factory", "StructMeta"]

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
"""The struct the configs are built on, in plain Python (the original builds them on msgspec, which this package does
not need). Measured rules:
- fields come from the class annotations (ClassVar excluded; an unannotated class attribute stays a class attribute);
  a subclass's fields follow its bases'; every keyword-only field (kw_only=True, inherited per class) goes after all
  positional ones; positional arguments fill the positional fields only;
- a required positional field after a defaulted one fails at class creation; an empty list / dict / set default is
  copied per instance, a non-empty one fails;
- construction does no type checks; messages: "Extra positional arguments provided", "Argument 'a' given by name and
  position", "Missing required argument 'a'", "Unexpected keyword argument 'a'";
- frozen (inherited): setting an attribute raises AttributeError "immutable type: '<Class>'";
- repr / str "<Class>(a=1, b='x')"; == only between the same class; __post_init__ runs after construction."""
import copy as _copy
import typing

__all__ = ["NODEFAULT", "Factory", "StructMeta", "Struct", "field", "replace", "asdict", "astuple", "fields"]


class NoDefaultType:
    """[NODEFAULT-TYPE] named as msgspec names it (msgspec._core.NoDefaultType): code that tells a required field
    from a default by the type name (the corpus runner, struct_fields) sees the same in both"""
    __slots__ = ()

    def __repr__(self) -> str:
        return "NODEFAULT"

    def __reduce__(self):
        return "NODEFAULT"


NODEFAULT = NoDefaultType()


class Factory:
    """a default made per instance"""
    __slots__ = ("factory",)

    def __init__(self, factory):
        self.factory = factory

    def __repr__(self) -> str:
        return f"<factory>"


class _Field:
    __slots__ = ("default", "default_factory", "name")

    def __init__(self, default=NODEFAULT, default_factory=NODEFAULT, name=None):
        self.default = default
        self.default_factory = default_factory
        self.name = name


def field(*, default=NODEFAULT, default_factory=NODEFAULT, name=None):
    return _Field(default, default_factory, name)


class StructConfig:
    __slots__ = ("array_like", "cache_hash", "dict", "eq", "forbid_unknown_fields", "frozen", "gc", "omit_defaults",
                 "order", "repr_omit_defaults", "tag", "tag_field", "weakref")

    def __init__(self, frozen: bool):
        self.array_like = False
        self.cache_hash = False
        self.dict = False
        self.eq = True
        self.forbid_unknown_fields = True
        self.frozen = frozen
        self.gc = True
        self.omit_defaults = False
        self.order = False
        self.repr_omit_defaults = False
        self.tag = None
        self.tag_field = None
        self.weakref = False

    def __repr__(self) -> str:
        return "StructConfig(" + ", ".join(f"{k}={getattr(self, k)!r}" for k in self.__slots__) + ")"


def _is_classvar(ann) -> bool:
    if isinstance(ann, str):
        return ann.replace("typing.", "").startswith("ClassVar")
    return ann is typing.ClassVar or typing.get_origin(ann) is typing.ClassVar


def _default_of(value):
    """(default or Factory) of a class-level value"""
    if isinstance(value, _Field):
        if value.default_factory is not NODEFAULT:
            return Factory(value.default_factory)
        return value.default
    if isinstance(value, (list, dict, set, bytearray)):
        if value:
            raise TypeError(f"Using a non-empty mutable collection ({value!r}) as a default value is unsafe. "
                            f"Instead configure a `default_factory` for this field.")
        return Factory(type(value))
    return value


class StructMeta(type):
    """collects the fields, orders them, writes __struct_fields__ / __struct_defaults__"""

    def __new__(mcls, name, bases, ns, frozen=None, kw_only=False, **options):
        other = next((b._ql_open for b in bases if "_ql_open" in vars(b)), None) if "__init__" in ns or "__new__" in ns else None
        if other is not None:                       # [SECOND-EDITION] a config with an __init__ of its own
            return type(name, tuple(other() if "_ql_open" in vars(b) else b for b in bases), ns)
        own = []                                   # (name, default, kw_only)
        anns = ns.get("__annotations__", {})
        for fname, ann in anns.items():
            if _is_classvar(ann):
                continue
            if fname in ns:
                default = _default_of(ns.pop(fname))
            else:
                default = NODEFAULT
            own.append((fname, default, bool(kw_only)))
        cls = super().__new__(mcls, name, bases, ns)
        inherited = {}
        frozen_inherited = False
        for base in reversed(cls.__mro__[1:]):
            info = base.__dict__.get("_struct_fields_info")
            if info is not None:
                for fname, default, kw in info:
                    inherited[fname] = (default, kw)
                frozen_inherited = frozen_inherited or base.__dict__.get("_struct_frozen", False)
        merged = dict(inherited)
        for fname, default, kw in own:
            merged[fname] = (default, kw)
        info = [(n, d, k) for n, (d, k) in merged.items()]
        positional = [x for x in info if not x[2]]
        keyword = [x for x in info if x[2]]
        seen_default = False
        for fname, default, _ in positional:
            if default is NODEFAULT and seen_default:
                raise TypeError(f"Required field '{fname}' cannot follow optional fields. Either reorder the struct "
                                f"fields, or set `kw_only=True` in the struct definition.")
            if default is not NODEFAULT:
                seen_default = True
        ordered = positional + keyword
        cls._struct_fields_info = ordered
        cls._struct_frozen = frozen_inherited if frozen is None else bool(frozen)
        cls._struct_n_positional = len(positional)
        cls.__struct_fields__ = tuple(n for n, _, _ in ordered)
        cls.__struct_encode_fields__ = cls.__struct_fields__
        defaults = [d for _, d, _ in ordered]
        first = 0
        while first < len(defaults) and defaults[first] is NODEFAULT:
            first += 1
        cls.__struct_defaults__ = tuple(defaults[first:])
        cls.__struct_config__ = StructConfig(cls._struct_frozen)
        cls.__match_args__ = tuple(n for n, _, _ in positional)
        return cls

    def __init__(cls, name, bases, ns, **kwargs):
        super().__init__(name, bases, ns)


class Struct(metaclass=StructMeta):
    """the base of every config"""

    def __init__(self, *args, **kwargs):
        info = type(self)._struct_fields_info
        n_pos = type(self)._struct_n_positional
        if len(args) > n_pos:
            raise TypeError("Extra positional arguments provided")
        values = {}
        for i, a in enumerate(args):
            values[info[i][0]] = a
        names = set()
        for fname, default, _ in info:
            names.add(fname)
            if fname in kwargs:
                if fname in values:
                    raise TypeError(f"Argument '{fname}' given by name and position")
                values[fname] = kwargs[fname]
            elif fname not in values:
                if default is NODEFAULT:
                    raise TypeError(f"Missing required argument '{fname}'")
                values[fname] = default.factory() if isinstance(default, Factory) else default
        for k in kwargs:
            if k not in names:
                raise TypeError(f"Unexpected keyword argument '{k}'")
        d = object.__getattribute__(self, "__dict__")
        for fname, _, _ in info:
            d[fname] = values[fname]
        post = getattr(self, "__post_init__", None)
        if post is not None:
            post()

    def __setattr__(self, key, value):
        if type(self)._struct_frozen:
            raise AttributeError(f"immutable type: '{type(self).__name__}'")
        object.__setattr__(self, key, value)

    def __delattr__(self, key):
        if type(self)._struct_frozen:
            raise AttributeError(f"immutable type: '{type(self).__name__}'")
        object.__delattr__(self, key)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(" + ", ".join(f"{n}={getattr(self, n)!r}"
                                                     for n in type(self).__struct_fields__) + ")"

    __str__ = __repr__

    def __eq__(self, other):
        if type(other) is not type(self):
            return NotImplemented if not isinstance(other, Struct) else False
        return all(getattr(self, n) == getattr(other, n) for n in type(self).__struct_fields__)

    def __ne__(self, other):
        r = self.__eq__(other)
        return r if r is NotImplemented else not r

    def __hash__(self):
        if not type(self)._struct_frozen:
            raise TypeError(f"unhashable type: '{type(self).__name__}'")
        return hash((type(self),) + tuple(getattr(self, n) for n in type(self).__struct_fields__))

    def __copy__(self):
        new = object.__new__(type(self))
        object.__getattribute__(new, "__dict__").update(object.__getattribute__(self, "__dict__"))
        return new

    def __deepcopy__(self, memo):
        new = object.__new__(type(self))
        d = object.__getattribute__(new, "__dict__")
        for k, v in object.__getattribute__(self, "__dict__").items():
            d[k] = _copy.deepcopy(v, memo)
        return new

    def __reduce__(self):
        return _rebuild, (type(self), {n: getattr(self, n) for n in type(self).__struct_fields__})

    def __rich_repr__(self):
        for n in type(self).__struct_fields__:
            yield n, getattr(self, n)


def _rebuild(cls, values: dict):
    obj = object.__new__(cls)
    object.__getattribute__(obj, "__dict__").update(values)
    return obj


def replace(obj, **changes):
    values = {n: getattr(obj, n) for n in type(obj).__struct_fields__}
    values.update(changes)
    return type(obj)(**values)


def asdict(obj) -> dict:
    return {n: getattr(obj, n) for n in type(obj).__struct_fields__}


def astuple(obj) -> tuple:
    return tuple(getattr(obj, n) for n in type(obj).__struct_fields__)


def fields(obj) -> tuple:
    return type(obj).__struct_fields__ if not isinstance(obj, type) else obj.__struct_fields__

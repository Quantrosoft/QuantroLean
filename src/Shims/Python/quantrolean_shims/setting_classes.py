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
"""[SETTING-CLASSES] A program whose settings are a class of pydantic does not start when one of them is not as the class wants it.

Its author's environment was. What a class refuses here gets the class's own default, or a value by the setting's name and kind; names in a .env that
the class does not know are left out. A class that finds everything it asks for is as it was."""
import enum
import re
import typing


def options_of(kind) -> list:
    """the values an annotation allows: Literal, an enumeration, one of a union"""
    if typing.get_origin(kind) is typing.Literal:
        return list(typing.get_args(kind))
    if isinstance(kind, type) and issubclass(kind, enum.Enum):
        return list(kind)
    return next((o for part in typing.get_args(kind) if (o := options_of(part))), []) if typing.get_origin(kind) not in (list, dict, set, tuple) else []


def value_for(name: str, kind, words):
    """words(name) -> text or None: what the runner says of such a name"""
    allowed = options_of(kind)
    if allowed:
        return next((v for v in allowed if re.search(r"paper|demo|test|sim", str(v), re.I)), allowed[0])
    said, shape = words(name), str(kind).lower()
    number = said if said and re.fullmatch(r"-?[0-9.]+", said) else None
    if re.search(r"\b(?:list|sequence|set|tuple)\b", shape):
        return [value_for(name, int if "int" in shape else float if "float" in shape else str, words)]
    if re.search(r"\b(?:dict|mapping)\b", shape):
        return {}
    if "bool" in shape:
        return True
    if re.search(r"\bint", shape):
        return int(float(number or 1))
    if re.search(r"float|decimal", shape):
        return float(number or 1)
    if "url" in shape or "dsn" in shape:
        return said if said and "://" in said else "http://localhost:8000"
    return said or "demo"


def helped(cls, error, given: dict, words, asked: set) -> bool:
    """what the class refused gets a value; False: nothing more to do"""
    fields, before, renew = cls.model_fields, dict(given), False
    for e in error.errors():
        name = str(e["loc"][0]) if e["loc"] else ""
        long = re.search(r"at least (\d+) char", e["msg"])
        if long:       # SECRET_KEY must be at least 32 characters
            for key in [name] if name else [k for k in fields if re.search(rf"(?<!\w){k}(?!\w)", e["msg"], re.I)]:
                given[key] = ("demo-of-a-long-word-" * int(long[1]))[:int(long[1])]
            continue
        if not name and re.search(r"must|requir|missing|not set|need", e["msg"], re.I):       # "API_KEY and API_SECRET must be set"
            for key, f in fields.items():
                if key not in given and re.search(rf"(?<!\w){key}(?!\w)", e["msg"], re.I):
                    given[key] = value_for(key, f.annotation, words)
        if e["type"] == "extra_forbidden":
            renew = renew or cls.model_config.get("extra") != "ignore"
            cls.model_config["extra"] = "ignore"
            continue
        key = next((k for k, f in fields.items() if name.lower() in {str(x).lower() for x in (k, f.alias, f.validation_alias) if isinstance(x, str)}
                    or name.lower() in {str(x).lower() for x in getattr(f.validation_alias, "choices", ())}), None)
        if key is None or name in asked:
            continue
        f = fields[key]
        usual = None if f.is_required() else f.get_default(call_default_factory=True)
        if f.is_required() or name in given or usual is None and not re.search("None|Optional", str(f.annotation)):
            asked.add(name)       # its default is nothing either
            usual = value_for(key, f.annotation, words)
        given[name] = usual
    if renew:
        cls.model_rebuild(force=True)
    return renew or given != before


def install(words) -> bool:
    try:
        import pydantic
        import pydantic_settings
    except ImportError:
        return False
    base = pydantic_settings.BaseSettings
    pydantic.BaseSettings = base       # version 1 had it there
    begin = getattr(base.__init__, "begin", base.__init__)       # the last one that installs says the words

    def __init__(__pydantic_self__, **values):       # noqa: N805 - a setting may be called self
        try:
            return begin(__pydantic_self__, **values)
        except pydantic.ValidationError as first:
            error, given, asked = first, dict(values), set()
            for _ in range(4):
                if not helped(type(__pydantic_self__), error, given, words, asked):
                    raise first
                try:
                    return begin(__pydantic_self__, **given)
                except pydantic.ValidationError as again:
                    error = again
            raise first
    __init__.begin, base.__init__ = begin, __init__
    return True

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
"""[SMALL-PACKAGES] a few more packages that programs lean on and that do nothing of their strategy, after their public documentation: toml (Python's
own tomllib reads it), environs (the environment by type), decorator, resource (the limits of a process under Linux), requests_cache (a session that
asks every time), streamlit_autorefresh and argon2 (nothing to see, nobody to let in), aiocache (nothing is kept)."""
from __future__ import annotations

import functools
import importlib.util
import json
import os
import sys
import tomllib
import types

try:
    from . import quiet
except ImportError:
    import quiet


# ---- toml
def _value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{json.dumps(str(k))} = {_value(x)}" for k, x in v.items()) + "}"
    return repr(v) if isinstance(v, (int, float)) else v.isoformat() if hasattr(v, "isoformat") else json.dumps(str(v))


def dumps(table, encoder=None, above="") -> str:
    own = "".join(f"{k} = {_value(v)}\n" for k, v in table.items() if not isinstance(v, dict) and v is not None)
    return own + "".join(f"\n[{above}{k}]\n" + dumps(v, None, f"{above}{k}.") for k, v in table.items() if isinstance(v, dict))


def toml() -> types.ModuleType:
    m = types.ModuleType("toml")

    def load(f, _dict=dict, decoder=None):
        if hasattr(f, "read"):
            said = f.read()
        elif isinstance(f, (list, tuple)):
            return {k: v for x in f if os.path.exists(x) for k, v in load(x).items()}
        else:
            with open(f, encoding="utf-8") as h:
                said = h.read()
        return m.loads(said.decode("utf-8") if isinstance(said, bytes) else said)

    def dump(table, f, encoder=None):
        f.write(dumps(table))
        return dumps(table)
    m.load, m.dump, m.dumps, m.TomlDecodeError = load, dump, dumps, tomllib.TOMLDecodeError
    m.loads = lambda s, _dict=dict, decoder=None: tomllib.loads(s)
    return m


# ---- environs
class EnvError(ValueError):
    pass


class Env:
    """env.str("KEY"), env.int("N", 5), env.list("PAIRS"), env("KEY"), with env.prefixed("BOT_"): ..."""

    def __init__(self, *, eager=True, expand_vars=False, prefix=None):
        self._prefix = prefix or ""

    @staticmethod
    def read_env(path=None, *a, **k) -> bool:
        try:
            import dotenv
            dotenv.load_dotenv(path, override=bool(k.get("override")))
        except (ImportError, OSError):
            pass
        return True

    def _get(self, make, name, default, k):
        said = os.environ.get(self._prefix + name)
        if said is None:
            if default is ...:
                raise EnvError(f'Environment variable "{self._prefix + name}" not set')
            return default
        try:
            return make(said, k)
        except (ValueError, ArithmeticError) as e:
            raise EnvError(f'Environment variable "{self._prefix + name}" invalid: {e}') from e

    def __call__(self, name, default=..., **k):
        return self._get(lambda s, k: s, name, default, k)

    def prefixed(self, prefix):
        env = self

        class Within:
            def __enter__(self):
                self.before, env._prefix = env._prefix, env._prefix + prefix
                return env

            def __exit__(self, *exc):
                env._prefix = self.before
                return False
        return Within()

    def seal(self):
        pass

    def dump(self):
        return dict(os.environ)


def _yes(s, k):
    if s.strip().lower() in ("1", "true", "t", "yes", "y", "on"):
        return True
    if s.strip().lower() in ("0", "false", "f", "no", "n", "off", ""):
        return False
    raise ValueError("Not a valid boolean.")


def _several(s, k):
    make = k.get("subcast") or str
    return [make(x.strip()) for x in s.split(k.get("delimiter") or ",") if x.strip()]


def _pairs(s, k):
    make = k.get("subcast_values") or k.get("subcast") or str
    return {a.strip(): make(b.strip()) for a, _, b in (x.partition("=") for x in s.split(k.get("delimiter") or ",") if x.strip())}


def _way(make):
    def read(self, name, default=..., **k):
        return self._get(make, name, default, k)
    return read


def _decimal(s, k):
    import decimal
    return decimal.Decimal(s)


for _name, _make in {"str": lambda s, k: s, "int": lambda s, k: int(s), "float": lambda s, k: float(s), "bool": _yes, "decimal": _decimal, "list": _several, "dict": _pairs,
                     "json": lambda s, k: json.loads(s), "url": lambda s, k: s, "path": lambda s, k: __import__("pathlib").Path(s),
                     "log_level": lambda s, k: getattr(__import__("logging"), s.upper(), 20) if not s.isdigit() else int(s)}.items():
    setattr(Env, _name, _way(_make))


# ---- decorator
def decorator(caller, _func=None):
    """@decorator def logged(f, *args, **kwargs): ... becomes a decorator; with values of its own @retry(times=3)"""
    def wrap(f, *given, **words):
        @functools.wraps(f)
        def called(*a, **k):
            return caller(f, *given, *a, **words, **k)
        return called
    if _func is not None:
        return wrap(_func)

    @functools.wraps(caller)
    def made(*a, **k):
        return wrap(a[0]) if len(a) == 1 and callable(a[0]) and not k else lambda f: wrap(f, *a, **k)
    return made


def modules() -> dict:
    """those that are not installed"""
    out = {}

    def module(name, m=None, **names):
        if not importlib.util.find_spec(name):
            out[name] = m or types.ModuleType(name)
            out[name].__dict__.update(names)

    module("toml", toml())
    module("environs", Env=Env, EnvError=EnvError, EnvValidationError=EnvError, env=Env())
    module("decorator", decorator=decorator, decorate=lambda f, caller, extras=(): decorator(caller, f))
    if sys.platform == "win32":
        limits = {n: i for i, n in enumerate(("RLIMIT_CPU", "RLIMIT_FSIZE", "RLIMIT_DATA", "RLIMIT_STACK", "RLIMIT_CORE", "RLIMIT_RSS", "RLIMIT_NPROC", "RLIMIT_NOFILE", "RLIMIT_MEMLOCK", "RLIMIT_AS"))}
        used = types.SimpleNamespace(ru_utime=0.0, ru_stime=0.0, ru_maxrss=100_000, ru_minflt=0, ru_majflt=0, ru_nvcsw=0, ru_nivcsw=0)
        module("resource", RLIM_INFINITY=-1, RUSAGE_SELF=0, RUSAGE_CHILDREN=-1, error=OSError, getrlimit=lambda which: (65536, 65536), setrlimit=lambda which, limits: None,
               getrusage=lambda who: used, getpagesize=lambda: 4096, **limits)
    for name in ("streamlit_autorefresh", "argon2", "argon2.exceptions", "aiocache"):
        if not importlib.util.find_spec(name.split(".")[0]):
            out[name] = quiet.QuietModule(name)
            out[name].__path__ = []

    if not importlib.util.find_spec("requests_cache"):
        m = out["requests_cache"] = quiet.QuietModule("requests_cache")

        def session(*a, **k):
            import requests
            return requests.Session()
        m.CachedSession, m.install_cache, m.uninstall_cache = session, lambda *a, **k: None, lambda *a, **k: None
    return out

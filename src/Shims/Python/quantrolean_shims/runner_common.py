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
"""What the corpus runners (run_backtrader, run_freqtrade) share:

- placeholder modules: a module the strategy file itself imports and this environment does not have (a helper file
  next to it in its repository, an uninstalled package) becomes a placeholder, so the file's classes still get
  defined. Every name taken from it is a class that can be imported, subclassed and passed around; calling it,
  iterating it or indexing it raises MissingModuleError, which the runners report with the place "missing-module".
  Imports made by libraries are left alone, so their optional-dependency checks still see ImportError.
- [REAL-NAMES] a package a shim stands in for (install_missing_finder(file, real) with the table load_real_names reads,
  written by probes/<platform>/real_names.py from the original): a module of it the shim lacks is answered as the
  corpus run of the original answers it - the original's import error where its import fails, else a placeholder
  that gives only the original module's names (any other name raises ImportError as the original does).
- [QUIET-MODULES] a missing package that only shows, logs or repeats something (quiet.py) answers every use instead of raising.
- live trading clients (LIVE_CLIENTS: MetaTrader5, ib_insync, alpaca ...): never the installed package, so no corpus
  file reaches a real terminal or account; the strategy gets a placeholder, a library sees ImportError.
- [OWN-MACHINE] libraries that reach other windows, keys, the mouse or COM (machine.HANDS): installed or not, the file gets one that
  does nothing (quiet.py); a library that uses one itself gets the real one.
- repository modules (--modules <root> of the workers): <root>/<stem of the corpus file> holds the modules the file
  imports from its own repository; it goes last on sys.path after the sandbox is on, and the imports its modules make
  are answered like the file's own. [GENERIC-NAMES] a folder name of any project (lib, scripts, tests ...) is looked for
  in the repository first: installed packages leave stray folders of these names on the search path.
- installed_imports / preload: the installed libraries a file imports are imported before the sandbox, because some
  load native parts (DLL calls) when imported, which the sandbox refuses for a strategy.
- utf8_output: print() of any character (emoji in log lines) never fails on a Windows code page.
- Captured: the stdout of a strategy file, kept in the run folder up to a size; it has what scripts do to a console
  (reconfigure, buffer, encoding).
- user_data: the folders a freqtrade-style strategy expects in its working folder.
- daily_equity / flush_equity: --equity, the daily equity of every result as a file beside result.json (date_utc,equity:
  the equity at the last step of each UTC day)."""
from __future__ import annotations

import ast
import builtins
import csv
import functools
import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import sys
import types

from quantrolean_shims import machine, quiet
from quantrolean_shims.readable import readable, readable_modules


class MissingModuleError(ImportError):
    """a placeholder of a module this environment does not have was used"""


class _PlaceholderMeta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return placeholder(f"{cls._ql_name}.{name}")

    def __call__(cls, *args, **kwargs):
        raise MissingModuleError(f"{cls._ql_name}: module {cls._ql_module} is not available")

    def __getitem__(cls, key):      # Cursor[Row] in an annotation
        return cls

    def __iter__(cls):
        raise MissingModuleError(f"{cls._ql_name}: module {cls._ql_module} is not available")


def _any_schema(cls, source, handler):
    """a pydantic model may have a field of a type that is not there"""
    from pydantic_core import core_schema
    return core_schema.any_schema()


def placeholder(name: str):
    """[TYPE-ONLY] a class to be named: in an annotation, a pydantic field, a base, an except clause (a name that says Error is one).
    Making one, or using what it should hold, raises MissingModuleError"""
    last = name.rsplit(".", 1)[-1]
    if last.endswith(("Error", "Exception", "Warning", "Timeout")):
        return type(last, (Exception,), {})
    return _PlaceholderMeta(last, (), {"_ql_name": name, "_ql_module": name.split(".")[0], "__get_pydantic_core_schema__": classmethod(_any_schema)})


class _PlaceholderModule(types.ModuleType):
    places = None      # [OTHER-PLACES] a worker's function (module, name) -> [object] when its layer has that name in another module
    closed = frozenset()      # its modules that are no packages: a class they lack is no module below them

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        found = _PlaceholderModule.places(self.__name__, name) if _PlaceholderModule.places else None
        if found:
            return found[0]
        allowed = self.__dict__.get("_ql_names")
        if allowed is not None and name not in allowed:   # [REAL-NAMES] only the original module's names
            raise AttributeError(f"module '{self.__name__}' has no attribute '{name}'")
        return placeholder(f"{self.__name__}.{name}")

    # `from package import Class` of a package that is there but has no such class ends at a module: it is used as the class [TYPE-ONLY]
    def __mro_entries__(self, bases):
        return (placeholder(self.__name__),)

    def __or__(self, other):
        return placeholder(self.__name__) | other

    def __ror__(self, other):
        return other | placeholder(self.__name__)

    def __getitem__(self, key):
        return self

    def __call__(self, *args, **kwargs):
        raise MissingModuleError(f"{self.__name__}: module {self.__name__.split('.')[0]} is not available")

    def __get_pydantic_core_schema__(self, source, handler):
        return _any_schema(self, source, handler)


class MissingFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """last on sys.meta_path: answers imports of the strategy file nobody else can find (listed in `used`)"""

    def __init__(self, file: str, real: dict | None = None):
        self.file = os.path.abspath(file)
        self.roots = []    # folders of the strategy's own repository modules (add_repo_modules)
        self.used = []
        self.quiet = []    # [QUIET-MODULES] those that answered every use
        self.real = real or {}   # [REAL-NAMES] module -> {"package", "names"} or {"error", "msg"} of an original
        self.real_tops = {m.split(".")[0] for m in self.real}

    def _from_strategy(self) -> bool:
        f = sys._getframe(2)
        while f is not None:
            name = f.f_code.co_filename
            # skip the import machinery and import wrappers a site may install (usercustomize / sitecustomize)
            if not name.startswith("<frozen") and "importlib" not in name and \
                    not name.endswith(("usercustomize.py", "sitecustomize.py")):
                path = os.path.abspath(name)
                return path == self.file or os.path.normcase(path).startswith(tuple(self.roots))
            f = f.f_back
        return False

    def find_spec(self, fullname, path=None, target=None):
        if not self._from_strategy():
            return None
        above, _, last = fullname.rpartition(".")
        if above in _PlaceholderModule.closed and last[:1].isupper():
            return None
        if fullname.split(".")[0] in self.real_tops:
            return self._real_spec(fullname)
        return importlib.util.spec_from_loader(fullname, self, is_package=True)

    def _real_spec(self, fullname):
        """[REAL-NAMES] a module of a package whose original's table we hold, missing here: answered as the corpus
        run of the original answers it under this same finder - a module that fails to import there (itself or an
        ancestor) raises its error; a module of the original becomes a placeholder with only its names, a package
        only where the original's is one; a module the original lacks the usual placeholder (the original's run
        gets one too), except below a module that is no package there"""
        parts = fullname.split(".")
        for i in range(1, len(parts) + 1):
            entry = self.real.get(".".join(parts[:i]))
            if entry is not None and "error" in entry:
                kind = getattr(builtins, entry["error"], None)
                if not (isinstance(kind, type) and issubclass(kind, ImportError)):
                    kind = ImportError
                raise kind(entry["msg"])
        entry = self.real.get(fullname)
        if entry is not None:
            return importlib.util.spec_from_loader(fullname, self, is_package=entry["package"])
        parent = fullname.rpartition(".")[0]
        up = self.real.get(parent)
        if up is not None and not up.get("package") and not _PlaceholderModule.places:
            raise ModuleNotFoundError(f"No module named '{fullname}'; '{parent}' is not a package", name=fullname)
        return importlib.util.spec_from_loader(fullname, self, is_package=True)

    def create_module(self, spec):
        if quiet.quiet(spec.name):
            self.quiet.append(spec.name)
            return quiet.module(spec.name)
        m = _PlaceholderModule(spec.name)
        entry = self.real.get(spec.name)
        if entry is not None:   # [REAL-NAMES] the original module's names, a package only where it is one
            m._ql_names = frozenset(entry["names"])
            m.__all__ = list(entry["names"])
            if entry["package"]:
                m.__path__ = []
        else:
            m.__path__, m.__all__ = [], []
        self.used.append(spec.name)
        return m

    def exec_module(self, module):
        pass


# Clients of live trading terminals, brokers and exchange accounts. A corpus run never reaches a real terminal or
# account, even where such a package is installed: the strategy gets the placeholder module (using it raises
# MissingModuleError), a library importing one sees it as not installed, and preload leaves them out.
LIVE_CLIENTS = frozenset({
    "MetaTrader5", "MetaTrader4", "mt5linux", "pymt5", "metaapi_cloud_sdk", "ib_insync", "ib_async", "ibapi",
    "alpaca", "alpaca_trade_api", "ctrader_open_api", "oandapyV20", "v20", "binance", "krakenex", "pykrakenapi",
    "kiteconnect", "fxcmpy", "pybit", "okx", "bitmex", "cbpro", "coinbase", "tda", "schwab", "robin_stocks",
    "tastytrade", "dhanhq", "fyers_apiv3", "SmartApi", "xtb"})


def is_live_client(name: str) -> bool:
    return name.split(".")[0] in LIVE_CLIENTS


class LiveClientFinder(importlib.abc.MetaPathFinder):
    """first on sys.meta_path: an import of a live-trading client never finds the installed package"""

    def __init__(self, missing: MissingFinder):
        self.missing = missing

    def find_spec(self, fullname, path=None, target=None):
        if machine.is_hand(fullname):       # [OWN-MACHINE] windows, keys, mouse and COM of this computer: only for an installed library itself
            return importlib.util.spec_from_loader(fullname, self.missing, is_package=True) if self.missing._from_strategy() else None
        if not is_live_client(fullname):
            return None
        if self.missing._from_strategy():
            return importlib.util.spec_from_loader(fullname, self.missing, is_package=True)
        raise ModuleNotFoundError(f"No module named '{fullname}' (live trading clients are off in corpus runs)",
                                  name=fullname)


def load_real_names(path: str) -> dict:
    """[REAL-NAMES] the table probes/nautilus/real_names.py writes: module -> {"package", "names"} or {"error", "msg"}"""
    table = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            if "version" not in row:
                table.update(row)
    return table


def install_missing_finder(file: str, real: dict | None = None) -> MissingFinder:
    finder = MissingFinder(file, real)
    sys.meta_path.append(finder)
    for name in [m for m in sys.modules if is_live_client(m) or machine.is_hand(m)]:  # imported before: the next import goes through us
        del sys.modules[name]
    sys.meta_path.insert(0, LiveClientFinder(finder))
    return finder


def repo_modules(root: str | None, file: str) -> str | None:
    """--modules <root>: the folder <root>/<stem of the corpus file> with modules of the file's own repository (the
    files it imports, laid out as one entry of the module search path), or None. Several roots (separated like the entries
    of PATH): the first one that has the file's folder"""
    for one in (root or "").split(os.pathsep):
        folder = os.path.join(os.path.abspath(one), os.path.splitext(os.path.basename(file))[0])
        if one and os.path.isdir(folder):
            return folder
    return None


def settings_job(data: str | None, file: str) -> dict:
    """[SETTINGS-FILES] what <data>/bots holds for a program: {"path": ..., "files": {path: git blob}}; empty without"""
    if not data:
        return {}
    with open(file, "rb") as f:
        name = hashlib.sha256(f.read()).hexdigest()
    try:
        with open(os.path.join(data, "bots", name + ".json"), encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {}


def settings_files(data: str | None, file: str, modules: str | None, shown=None) -> list:
    """[SETTINGS-FILES] --data <folder>: the files a program reads its settings from: <data>/bots/<sha256 of the program>.json = {"path": the
    program's path in its repository, "files": {path: git blob}}, <data>/blobs/<xx>/<blob>. A list of (path in the repository, bytes, the paths
    it is laid at: the working folder, beside the program and its modules, beside the folders above it); shown(path, text): the text the run sees"""
    job = settings_job(data, file)
    if not job:
        return []
    out = []
    above = job["path"].split("/")[:-1]
    roots = [modules] if modules else []
    for path, blob in job["files"].items():
        with open(os.path.join(data, "blobs", blob[:2], blob), "rb") as f:
            body = f.read()
        if shown:
            try:
                body = shown(path, body.decode("utf-8-sig")).encode("utf-8")
            except UnicodeDecodeError:
                pass
        places = [path] + [os.path.join(m, path) for m in roots]
        for up in range(len(above) + 1):        # beside the program, beside the folder above it ...
            head = "/".join(above[:len(above) - up]) + "/" if up < len(above) else ""
            if path.startswith(head):
                places.append(os.path.join(os.path.dirname(os.path.abspath(file)), *[".."] * up, path[len(head):]))
                if up == 0:
                    places += [path[len(head):]] + [os.path.join(m, path[len(head):]) for m in roots]
                else:
                    places += [os.path.join(m, f"_ql_up{up}", path[len(head):]) for m in roots]
        places = dict.fromkeys(os.path.abspath(p) for p in places)       # a folder named "*Best" is none on Windows
        out.append((path, body, [p for p in places if os.name != "nt" or not set(p[2:]) & set('<>:"|?*')]))
    return out


def lay_settings(settings: list, out: dict) -> None:
    """[SETTINGS-FILES] after the sandbox is on: the files exist for the program alone ([OWN-DISK]); out["settings"] names them"""
    for _, body, places in settings:
        for p in places:
            with open(p, "wb") as f:
                f.write(body)
    if settings:
        out["settings"] = [p for p, _, _ in settings]


def add_libs(folder: str | None) -> bool:
    """--libs <folder>: a folder of extra library packages (pure Python, e.g. the plotting package the original
    library's own environment has) goes last on sys.path before preload, so both sides of a comparison have it"""
    if not folder or not os.path.isdir(folder):
        return False
    sys.path.append(os.path.abspath(folder))
    return True


def repo_sources(folder: str | None, limit: int = 2000) -> list:
    """the texts of a repository module folder, for preload before the sandbox (nothing of them runs)"""
    texts = []
    for base, _dirs, files in os.walk(folder) if folder else ():
        for name in sorted(files):
            if name.endswith(".py") and len(texts) < limit:
                with open(os.path.join(base, name), encoding="utf-8-sig", errors="replace") as f:
                    text = f.read()
                texts.append(readable(text)[0] or text)
    return texts


GENERIC_NAMES = frozenset(("lib", "libs", "scripts", "Scripts", "include", "docs", "tests", "server", "build"))


class GenericNames(importlib.abc.MetaPathFinder):
    """[GENERIC-NAMES] lib, scripts, tests ... from the repository module folder before every other place: pywin32 puts
    its win32 folder with lib and scripts on sys.path, other packages leave a tests folder in site-packages"""

    def __init__(self, folder: str):
        self.folder = folder

    def find_spec(self, name, path=None, target=None):
        if path is None and name in GENERIC_NAMES:
            return importlib.machinery.PathFinder.find_spec(name, [self.folder])
        return None


def add_repo_modules(folder: str | None, finder: MissingFinder) -> bool:
    """after the sandbox: the folder goes last on sys.path (an installed package of the same name still wins, but for the
    GENERIC_NAMES) and the imports its modules make count as the strategy's own (placeholders for what this environment
    does not have)"""
    if not folder:
        return False
    sys.path.append(folder)
    sys.meta_path.insert(0, GenericNames(folder))
    readable_modules(folder)        # [READABLE-SOURCE]
    above_root(folder)
    finder.roots.append(os.path.normcase(os.path.abspath(folder)) + os.sep)
    return True


def above_root(folder: str) -> None:
    """[ABOVE-ROOT] a module of the repository that loads a file of the folder above it by its path (`BASE_DIR.parent / "config.py"`): the
    repository's folder has none above it here, such files lie in <folder>/_ql_above"""
    top, plain = os.path.normcase(os.path.dirname(os.path.abspath(folder))), importlib.util.spec_from_file_location

    def located(name, location=None, **more):
        if location is not None and not os.path.exists(location) and os.path.normcase(os.path.dirname(os.path.abspath(location))) == top:
            there = os.path.join(folder, "_ql_above", os.path.basename(location))
            location = there if os.path.exists(there) else location
        return plain(name, location, **more)
    importlib.util.spec_from_file_location = located


@functools.lru_cache(maxsize=8)        # a program that is started again at every bar asks for the same text each time
def relative_levels(text: str) -> int:
    """the highest level of the file's relative imports (from .x import y = 1, from ..x = 2), 0 without any"""
    try:
        return max((n.level for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom)), default=0)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return 0


def own_package(folder: str | None, levels: int = 3) -> str:
    """[RELATIVE-IMPORTS] nested synthetic packages for a file that imports relative to its own folder (from .x / ..x /
    ...x import y); returns the innermost name, the file's __package__. The innermost stands for the file's own folder
    and searches the repository module folder, the one above it <folder>/_ql_up1 (what the file and its modules take
    from the folder above), then _ql_up2 ...; what none of them holds ends at the placeholder finder. The packages'
    own __init__.py do not run."""
    levels = max(levels, 3)
    name = ""
    for i in range(levels):
        name += ("." if name else "") + f"_ql_file{i}"
        up = levels - 1 - i
        path = (os.path.join(folder, f"_ql_up{up}") if up else folder) if folder else None
        pkg = types.ModuleType(name)
        pkg.__path__ = [path] if path and os.path.isdir(path) else []
        pkg.__package__ = name
        sys.modules[name] = pkg
    return name


def installed_imports(text: str, own_packages) -> list:
    """the installed modules the file imports at any depth (read with ast, nothing of the file runs), the shim
    packages left out"""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.append(node.module)
    out = []
    for name in dict.fromkeys(names):
        if name.split(".")[0] in own_packages or name.split(".")[0] in GENERIC_NAMES or is_live_client(name) or machine.is_hand(name):
            continue
        try:
            if importlib.util.find_spec(name.split(".")[0]) is None:
                continue
            if "." in name and importlib.util.find_spec(name) is None:
                continue
        except (ImportError, ValueError, AttributeError):
            continue
        out.append(name)
    return out


def source_spec(name: str, path: str, mover=None):
    """the import spec of a script file read as Python source whatever its extension (a corpus file may be saved as
    .bak, .txt or .pyi; spec_from_file_location finds no loader for those and returns None); mover: a dates.Mover that
    moves the script's window dates onto its bars [AUTHOR-DATES]"""
    if mover is not None and mover.report is not None:
        from quantrolean_shims.dates import MovedLoader
        loader = MovedLoader(name, path, mover)
    else:
        loader = importlib.machinery.SourceFileLoader(name, path)
    return importlib.util.spec_from_file_location(name, path, loader=loader)


def load_on(spec, mod, finder: MissingFinder, out: dict) -> None:
    """[LEFT-BY-EXIT] runs the module; where a call of its own top level ends the program in a module of its repository (conf.parse_config(): no
    settings file, exit()), the module runs again without that statement: what follows are the strategies (out["left_by_exit"]: the statements).
    A program that ends itself in its own file, by argparse or by a test runner, ends as before."""
    path, left = spec.loader.path, {}
    while True:
        if left:
            data = spec.loader.get_data(path)
            tree = ast.parse(data, filename=path)
            tree.body = [ast.copy_location(ast.Pass(), node) if node.lineno in left else node for node in tree.body]
            code = spec.loader.source_to_code(tree, path)
        try:
            if left:
                exec(code, vars(mod))   # noqa: S102 - the corpus file, inside of the sandbox
            else:
                spec.loader.exec_module(mod)
            return
        except SystemExit as e:
            frames, tb = [], e.__traceback__
            while tb is not None:
                frames.append((os.path.normcase(os.path.abspath(tb.tb_frame.f_code.co_filename)), tb.tb_lineno))
                tb = tb.tb_next
            own = os.path.normcase(os.path.abspath(path))
            at = next((i for i, f in enumerate(frames) if f[0] == own), None)
            if at is None or at + 1 >= len(frames) or not frames[at + 1][0].startswith(tuple(finder.roots) or ("?",)) or len(left) > 4:
                raise
            text = spec.loader.get_data(path)
            node = next((n for n in ast.parse(text, filename=path).body if n.lineno <= frames[at][1] <= n.end_lineno), None)
            if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call) or node.lineno in left:
                raise
            left[node.lineno] = ast.unparse(node)[:120]
            out["left_by_exit"] = list(left.values())


def preload(text: str, own_packages) -> None:
    for name in installed_imports(text, own_packages):
        try:
            __import__(name)
            if name == "matplotlib":
                __import__("matplotlib.pyplot")
        except Exception:  # noqa: BLE001 - broken here: the strategy's own import reports it
            pass


def seed_draws() -> None:
    """[SEEDED-DRAWS] every random draw a file makes is the same on every engine and in every run: random and
    numpy.random start at 0, and so does every optuna sampler made without a seed - optuna draws from its own
    numpy RandomState (optuna/samplers/_lazy_random_state.py LazyRandomState._set_rng: RandomState() without a
    seed, from the system's entropy), so an optimisation in a file picked other parameters in every run. A sampler
    made with a seed keeps it (LazyRandomState seeds the state it gets here).
    torch, when the file has loaded it, starts at 0 too: its default generator takes a new seed in every process
    (torch.initial_seed() 528783939299100 / 528793358539300 / 528800982486300 in three fresh processes, 20.12.2026),
    so a strategy whose network starts from torch's draws decided differently from run to run (backtrader
    80fff060c0db, eight runs: no order twice, one order left open at net -5.31 three times and at +5.31 three
    times; seeded: no order in 3 of 3)."""
    import random

    import numpy as np   # the numpy the runner imported (a reference run may put another site first)
    random.seed(0)
    np.random.seed(0)
    torch = sys.modules.get("torch")
    if torch is not None and hasattr(torch, "manual_seed"):
        torch.manual_seed(0)
    lazy = sys.modules.get("optuna.samplers._lazy_random_state")
    if lazy is not None and not getattr(lazy.LazyRandomState, "_ql_seeded", False):
        def _set_rng(self):
            self._rng = np.random.RandomState(0)

        lazy.LazyRandomState._set_rng = _set_rng
        lazy.LazyRandomState._ql_seeded = True


def utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


class _Buffer(io.BufferedIOBase):
    """the bytes side of Captured (sys.stdout.buffer): a script wraps it in a TextIOWrapper or writes bytes to it"""

    def __init__(self, text: "Captured"):
        self.text = text

    def writable(self):
        return True

    def write(self, b):
        # a TextIOWrapper on Windows has made each line end two characters, the file does it again
        self.text.write(bytes(b).decode("utf-8", errors="replace").replace("\r\n", "\n"))
        return len(b)

    def flush(self):
        self.text.flush()

    def close(self):
        """stays open: a wrapper the script drops closes its buffer, the runner still writes"""


class Captured(io.TextIOBase):
    """stdout of the strategy: kept in the run folder up to `limit` characters, the rest counted"""
    encoding = "utf-8"
    errors = "replace"

    def __init__(self, path, limit: int):
        self.f = open(path, "w", encoding="utf-8", errors="replace")
        self.left, self.dropped = limit, 0
        self.buffer = _Buffer(self)

    def writable(self):
        return True

    def write(self, s):
        part = s[:self.left] if self.left > 0 else ""
        if part:
            self.f.write(part)
            self.left -= len(part)
        self.dropped += len(s) - len(part)
        return len(s)

    def reconfigure(self, **kwargs):
        """sys.stdout.reconfigure(encoding="utf-8"): it is UTF-8 already"""

    def flush(self):
        self.f.flush()


USER_DATA = ("data", "csvs", "logs", "models", "strategies", "notebooks", "plot", "backtest_results",
             "hyperopt_results", "freqaimodels", "hyperopts")


def user_data(run_dir: str) -> None:
    for sub in USER_DATA:
        os.makedirs(os.path.join(run_dir, "user_data", sub), exist_ok=True)


# Corpus symbols in the order a file's words suggest them (run_backtrader, run_backtestingpy).
SYMBOL_WORDS = (("BTCUSD", r"\b(btc\w*|bitcoin|crypto\w*|binance|ccxt\w*|\w*usdt|bitmex|bybit|coinbase|kraken)\b"),
                ("ETHUSD", r"\b(eth|ethusd\w*|ethereum)\b"),
                ("EURUSD", r"\b(eur\w*|forex|fx\w*|oanda\w*|currenc\w*)\b"),
                ("GBPUSD", r"\b(gbp\w*|cable)\b"),
                ("XAUUSD", r"\b(gold|xau\w*|gld)\b"),
                ("NAS100", r"\b(nasdaq|qqq|ndx|nq|aapl|msft|tsla|nvda|amzn|goog\w*|meta)\b"),
                ("US500", r"(\bspy\b|s&p|\bsp500\b|\^gspc|\bspx\b|\bes\b)"))
FALLBACK_ORDER = ("US500", "NAS100", "EURUSD", "BTCUSD", "XAUUSD", "GBPUSD", "ETHUSD")
FAMILY = {"US500": "index", "NAS100": "index", "EURUSD": "fx", "GBPUSD": "fx", "BTCUSD": "crypto",
          "ETHUSD": "crypto", "XAUUSD": "metal"}


def symbols_for(text: str) -> list:
    """the folder's symbols in the order the file's words suggest them, then the rest - those of the first one's
    family first (same trading hours, so further datas have the same bars as the first)"""
    low = text.lower()
    hits = sorted(((len(re.findall(rx, low)), -i, sym) for i, (sym, rx) in enumerate(SYMBOL_WORDS)), reverse=True)
    first = [sym for n, _, sym in hits if n > 0]
    rest = [s for s in FALLBACK_ORDER if s not in first]
    lead = FAMILY[(first or rest)[0]]
    return first + sorted(rest, key=lambda s: FAMILY[s] != lead)


def chart_of(path, file: str) -> tuple:
    """[OWN-CHART] (symbol, time frame) that a table (csv, stem;symbol;timeframe with the names of the bars folder) gives
    the file of that stem, None for what it leaves open or without a table"""
    if not path:
        return None, None
    stem = os.path.splitext(os.path.basename(file))[0]
    with open(path, encoding="utf-8-sig", newline="") as f:
        row = next((r for r in csv.DictReader(f, delimiter=";") if r["stem"] == stem), {})
    return row.get("symbol") or None, row.get("timeframe") or None


def daily_equity(stamps, values) -> list:
    """[UTC date, equity at the last step of that day] of an equity series (stamps: datetimes, naive = UTC)"""
    import numpy as np
    import pandas as pd
    if isinstance(stamps, pd.MultiIndex):       # (symbol, date): the level that holds the dates
        dates = [i for i, level in enumerate(stamps.levels) if isinstance(level, pd.DatetimeIndex)]
        stamps = stamps.get_level_values(dates[0] if dates else 0)
    idx = pd.DatetimeIndex(pd.to_datetime(list(stamps) if not hasattr(stamps, "dtype") else stamps))
    if idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    s = pd.Series(np.asarray(values, dtype=float), index=idx)
    s = s[~s.index.isna()]
    last = s.groupby(s.index.normalize()).last()
    return [[str(k.date()), round(float(v), 4)] for k, v in last.items()]


def flush_equity(run_dir: str, results) -> None:
    """write the equity series the runner kept on its results (key "_equity": (stamps, values)) as daily files
    equity_<result>.csv / equity_<result>_<column>.csv (date_utc,equity) beside result.json; the result names its file
    ("equity_file")"""
    def write(item, name):
        stamps, values = item.pop("_equity")
        try:
            rows = daily_equity(stamps, values)
        except (TypeError, ValueError) as e:        # bars without dates: the trades are still the run's result
            item["equity_error"] = f"{type(e).__name__}: {e}"[:200]
            return
        with open(os.path.join(run_dir, name), "w", encoding="utf-8", newline="") as f:
            f.write("date_utc,equity\n")
            f.writelines(f"{day},{v}\n" for day, v in rows)
        item["equity_file"] = name

    for i, r in enumerate(results or []):
        if "_equity" in r:
            write(r, f"equity_{i}.csv")
        for j, c in enumerate(r.get("columns") or []):
            if isinstance(c, dict) and "_equity" in c:
                write(c, f"equity_{i}_{j}.csv")

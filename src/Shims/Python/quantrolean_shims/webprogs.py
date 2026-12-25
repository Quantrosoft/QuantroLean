# MIT License
#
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
"""[WEB-PROGRAMS] A program with a page of its own (FastAPI, Flask) without a server.

`uvicorn.run(app)`, `uvicorn.Server(...).run()` / `.serve()` and Flask's `app.run()` open no port here. The program's
startup handlers (lifespan, on_event) run, then the requests its author would send from the page are made inside the
process: first those that connect or log in, then those that start the bot, each once, with the fields the program
itself requires. After that the server waits, as long as something else of the program waits for the clock.
A guard in front of a request (a user, a token) is the author's own login and lets it through.

`requests` lists what was asked: (method, path, status).
"""
import asyncio
import importlib
import json
import re
import sys
import threading
import time
import types

from quantrolean_shims import quiet

CLOCK: list = [None]
ASKED: list = [lambda name: None]       # the value for a field by its name (the runner's)
requests: list = []
served: list = [False]
FIRST = re.compile(r"(^|[/_-])(connect|login|init(iali[sz]e)?)$", re.I)
START = re.compile(r"(^|[/_-])(start|run|enable|activate|resume|launch)([/_-]?(the[_-]?)?(all|bot|trad\w*|auto\w*|engine|live|strateg\w+|scanner|scan|session|agent|loop|monitor\w*|system))*$"
                   r"|(^|/)(auto[_-]?trad\w*|trading)/(on|toggle)$", re.I)
NEVER = re.compile(r"stop|delete|close|back_?-?test|train|test|demo|paper|simul|optimi|reset|shut|disconnect|logout|replay|download|report|email|telegram", re.I)
GUARD = re.compile(r"user|auth|token|api_?key|login|permission|verify|require|admin|session_id|rate_?limit", re.I)
USER = types.SimpleNamespace(id=1, user_id=1, username="demo", name="demo", email="demo@example.com", role="admin", is_active=True, is_admin=True, is_superuser=True)


def _field(name: str, schema: dict, defs: dict, depth=0):
    while "$ref" in schema:
        schema = defs.get(schema["$ref"].rpartition("/")[2], {})
    if "default" in schema and schema["default"] is not None:
        return schema["default"]
    for key in ("anyOf", "oneOf", "allOf"):
        if schema.get(key):
            return _field(name, next((s for s in schema[key] if s.get("type") != "null"), {}), defs, depth)
    if schema.get("enum"):
        return schema["enum"][0]
    kind, ours = schema.get("type"), ASKED[0](name)
    if kind == "object" or "properties" in schema:
        return {k: _field(k, s, defs, depth + 1) for k, s in schema.get("properties", {}).items() if k in schema.get("required", ()) and depth < 4}
    if kind == "array":
        item = _field(name.rstrip("s") or name, schema.get("items", {}), defs, depth + 1)
        return [item] if re.search(r"symbol|pair|instrument|timeframe", name, re.I) else []
    if kind in ("integer", "number"):
        try:
            v = float(ours)
        except (TypeError, ValueError):
            v = 1.0
        v = min(max(v, schema.get("minimum", v)), schema.get("maximum", v))
        return int(v) if kind == "integer" else v
    if kind == "boolean":
        return True
    return ours if ours is not None else "demo"


def _filled(path: str) -> str:
    return re.sub(r"\{(\w+)[^}]*\}|<(?:\w+:)?(\w+)>", lambda m: str(ASKED[0](m[1] or m[2]) or "1"), path)


def _order(routes) -> list:
    """[(method, path)] in the order an author would click them"""
    found = []
    for method, path in routes:
        bare = re.sub(r"/(\{[^}]*\}|<[^>]*>)", "", path).rstrip("/")
        if not NEVER.search(bare):
            rank = 0 if FIRST.search(bare) else 1 if START.search(bare) else None
            if rank is not None:
                found.append((rank, len(found), method, path))
    return [(m, p) for _, _, m, p in sorted(found)][:8]


async def _request(app, method: str, path: str, query: str, body) -> int:
    """one request to an ASGI program, inside the process"""
    data = json.dumps(body).encode() if body is not None else b""
    status, asked, done = [0], [], asyncio.Event()

    async def receive():
        if not asked:
            asked.append(1)
            return {"type": "http.request", "body": data, "more_body": False}
        await done.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.start":
            status[0] = message["status"]
        elif not message.get("more_body"):
            done.set()

    head = [(b"host", b"localhost"), (b"content-type", b"application/json"), (b"content-length", str(len(data)).encode()), (b"authorization", b"Bearer demo"), (b"x-api-key", b"demo")]
    entry = [method, path, 0]
    requests.append(entry)
    try:
        await app({"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1", "method": method, "scheme": "http", "path": path, "raw_path": path.encode(),
                   "query_string": query.encode(), "root_path": "", "headers": head, "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8000), "state": {}}, receive, send)
    except Exception as e:  # noqa: BLE001 - a server answers 500 and goes on
        print(f"[web] {method} {path}: {type(e).__name__}: {str(e)[:300]}")
        status[0] = status[0] or 500
    entry[2] = status[0]
    return status[0]


def _guards(app) -> None:
    """what stands in front of the requests and asks who is there"""
    def walk(node):
        for d in getattr(node, "dependencies", ()):
            call = d.call
            if call is not None and GUARD.search(getattr(call, "__name__", type(call).__name__)):
                app.dependency_overrides[call] = lambda: USER
            else:
                walk(d)
    for r in app.routes:
        if getattr(r, "dependant", None) is not None:
            walk(r.dependant)


async def _serve(app) -> None:
    served[0] = True
    if isinstance(app, str):
        module, _, name = app.partition(":")
        main = sys.modules["__main__"]
        app = getattr(main, name or "app", None)
        if app is None:
            app = getattr(importlib.import_module(module), name or "app")
    if isinstance(app, types.FunctionType) and not hasattr(app, "routes") and app.__code__.co_argcount == 0:
        app = app()         # uvicorn.run(create_app, factory=True)
    routes = [(sorted(r.methods, key="POST GET PUT PATCH".find)[-1] if "POST" not in r.methods else "POST", r.path) for r in getattr(app, "routes", ()) if getattr(r, "methods", None)]
    life = getattr(getattr(app, "router", None), "lifespan_context", None)
    context = life(app) if life else None
    if context is not None:
        await context.__aenter__()
    tasks = []
    try:
        if hasattr(app, "dependency_overrides"):
            _guards(app)
        try:
            api = app.openapi()
        except Exception:  # noqa: BLE001 - a description that cannot be made is no reason not to ask
            api = {}
        defs = api.get("components", {}).get("schemas", {})
        for method, path in _order(routes):
            told = api.get("paths", {}).get(path, {}).get(method.lower(), {})
            query = "&".join(f"{p['name']}={_field(p['name'], p.get('schema', {}), defs)}" for p in told.get("parameters", ()) if p.get("in") == "query" and p.get("required"))
            body = next((c.get("schema", {}) for c in told.get("requestBody", {}).get("content", {}).values()), None)
            tasks.append(asyncio.ensure_future(_request(app, method, _filled(path), query, _field("body", body, defs) if body is not None else ({} if method == "POST" else None))))
            await asyncio.sleep(5)
        while _others(asyncio.all_tasks()):
            await asyncio.sleep(3600)
    finally:
        if context is not None:
            try:
                await context.__aexit__(None, None, None)
            except Exception as e:  # noqa: BLE001
                print(f"[web] shutdown: {type(e).__name__}: {str(e)[:200]}")


def _others(tasks=()) -> bool:
    """does anything besides the server still wait for the clock"""
    clock = CLOCK[0]
    busy = [t for t in tasks if not t.done()]
    return len(busy) > 1 or clock is not None and (len(clock.waiting) > 0 or clock.running > 1)


def _wsgi(app) -> None:
    """a Flask program: the same requests through its own test client"""
    served[0] = True
    client = app.test_client()
    body = {k: ASKED[0](k) for k in ("symbol", "volume", "lot", "timeframe", "login", "password", "server", "risk")}
    routes = [("POST" if "POST" in r.methods else "GET", r.rule) for r in app.url_map.iter_rules() if r.endpoint != "static"]
    for method, path in _order(routes):
        entry = [method, _filled(path), 0]
        requests.append(entry)

        def ask(entry=entry):
            try:
                entry[2] = client.open(entry[1], method=entry[0], json=body if entry[0] == "POST" else None, headers={"Authorization": "Bearer demo", "X-API-Key": "demo"}).status_code
            except Exception as e:  # noqa: BLE001
                print(f"[web] {entry[0]} {entry[1]}: {type(e).__name__}: {str(e)[:300]}")
                entry[2] = 500
        threading.Thread(target=ask, daemon=True).start()
        time.sleep(5)
    while _others():
        time.sleep(3600)


class SocketIO:
    """flask_socketio: the program behind it; what a page would send with a name that starts something is sent once"""

    def __init__(self, app=None, **options):
        self.app, self.handlers = app, []

    def init_app(self, app, **options):
        self.app = app

    def on(self, event=None, *args, **options):
        def keep(f):
            self.handlers.append((event, f))
            return f
        return keep

    event = on

    def on_event(self, event, f, **options):
        self.handlers.append((event, f))

    def run(self, app=None, *args, **options):
        for name, f in self.handlers:
            if START.search(str(name)) and not NEVER.search(str(name)):
                requests.append(["SOCKET", name, 200])
                threading.Thread(target=f, args=({"symbol": ASKED[0]("symbol")},)[:f.__code__.co_argcount], daemon=True).start()
        _wsgi(app or self.app)

    def emit(self, *args, **options):
        pass

    send = stop = emit

    def start_background_task(self, f, *args, **options):
        t = threading.Thread(target=f, args=args, kwargs=options, daemon=True)
        t.start()
        return t

    def sleep(self, seconds=0):
        CLOCK[0].sleep(seconds)


def app_of(space: dict):
    """the web program among the names of a file that its author starts from the command line (uvicorn main:app)"""
    for x in list(space.values()):
        kind = type(x).__module__.partition(".")[0] + "." + type(x).__name__
        if kind in ("fastapi.FastAPI", "starlette.Starlette"):
            return lambda: asyncio.run(_serve(x))
        if kind == "flask.Flask":
            return lambda: _wsgi(x)
    return None


def install(text: str) -> None:
    """before the clock: what the web packages load of the time and the calendar is loaded with the real ones"""
    if re.search(r"fastapi|pydantic|starlette|uvicorn", text):
        for name in ("pydantic.v1", "fastapi", "anyio.to_thread", "uvicorn", "anyio._backends._asyncio"):
            try:
                importlib.import_module(name)
            except ImportError:
                pass
        if "anyio" in sys.modules:
            async def run_sync(func, *args, **options):     # a worker thread of its own would stand outside the clock
                return func(*args)
            sys.modules["anyio.to_thread"].run_sync = run_sync
        if "fastapi" in sys.modules:        # the page's own files are not here
            files = importlib.import_module("starlette.staticfiles").StaticFiles
            real = files.__init__

            def init(self, *args, **options):
                real(self, *args, **{**options, "check_dir": False})
            files.__init__ = init
        if "uvicorn" in sys.modules:
            uvicorn = sys.modules["uvicorn"]
            uvicorn.run = lambda app, *a, **k: asyncio.run(_serve(app))
            uvicorn.main.run = uvicorn.run

            async def serve(self, *a, **k):
                await _serve(self.config.app)
            uvicorn.Server.serve = serve
            uvicorn.Server.run = lambda self, *a, **k: asyncio.run(_serve(self.config.app))
    if re.search(r"\bflask\b", text, re.I):
        try:
            import flask
            flask.Flask.run = lambda self, *a, **k: _wsgi(self)
            sockets = quiet.module("flask_socketio")
            sockets.SocketIO = SocketIO
            sys.modules["flask_socketio"] = sockets
        except ImportError:
            pass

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
"""[WEB-PROGRAMS] A port that is not opened: the small servers of the standard library beside a trading loop, and the packages that serve a
Flask program (waitress, gunicorn, gevent, eventlet).

Many programs answer on a port that they are alive (`http.server` in a thread). Nothing listens here: such a server is there without a
socket of its own, `serve_forever` waits as long as something else of the program waits for the clock, and nobody ever calls.
"""
import http.server
import importlib.util
import os
import re
import socketserver
import threading
import time
import types

from quantrolean_shims import quiet, webprogs

# what a page has beside its program: who may see it, how often, from where
BESIDE = ("flask_cors flask_login flask_limiter flask_limiter.util flask_compress flask_talisman flask_wtf flask_wtf.csrf flask_caching flask_httpauth flask_sock flasgger flask_swagger_ui flask_sqlalchemy flask_migrate "
          "slowapi slowapi.util slowapi.errors slowapi.middleware passlib passlib.context passlib.hash jose pywebpush opentelemetry opentelemetry.trace opentelemetry.metrics opentelemetry.sdk opentelemetry.sdk.trace "
          "opentelemetry.sdk.trace.export opentelemetry.sdk.resources opentelemetry.sdk.metrics opentelemetry.exporter opentelemetry.instrumentation")


def _here(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ImportError:
        return False


class Fields(dict):
    """what a request brings: a field the program asks for is there, by its name; one with a default of its own keeps that"""
    rest = False

    def __missing__(self, name):
        from werkzeug.exceptions import BadRequestKeyError
        value = webprogs.ASKED[0](str(name))
        if value is None and not self.rest:
            raise BadRequestKeyError(name)
        return self.setdefault(name, "demo" if value is None else value)

    def get(self, name, default=None, type=None):
        if name in self or default is None and webprogs.ASKED[0](str(name)) is not None:
            try:
                return self[name] if type is None else type(self[name])
            except (TypeError, ValueError):
                pass
        return default

    def to_dict(self, *args):
        return self

    def getlist(self, name, type=None):
        return [self[name]]


def _refuses(f) -> bool:
    code = getattr(f, "__code__", None)
    return code is not None and (bool({401, 403} & {c for c in code.co_consts if type(c) is int})
                                 or bool(re.search(r"(?i)unauthori[sz]ed|forbidden|login", " ".join(str(c) for c in code.co_consts + code.co_names))))


def wsgi(app) -> None:
    """a Flask program: the requests that start its bot through its own test client, as webprogs makes those of FastAPI"""
    import flask
    webprogs.served[0] = True
    given = Fields()

    class Request(flask.Request):
        is_json = True
        args = form = values = property(lambda self: given)
        json = property(lambda self: given)

        def get_json(self, *a, **k):
            return given
    app.request_class = Request
    for rows in app.before_request_funcs.values():
        rows[:] = [f for f in rows if not _refuses(f)]
    for name, view in app.view_functions.items():       # @login_required, @require_token: the author's own login
        while hasattr(view, "__wrapped__") and _refuses(view):
            view = view.__wrapped__
        app.view_functions[name] = view
    client = app.test_client()
    routes = [("POST" if "POST" in r.methods else "GET", r.rule) for r in app.url_map.iter_rules() if r.endpoint != "static"]
    for method, path in webprogs._order(routes):
        entry = [method, webprogs._filled(path), 0]
        webprogs.requests.append(entry)

        def ask(entry=entry):
            for given.rest in (False, True):       # a field it asks for under a name nobody knows
                try:
                    entry[2] = client.open(entry[1], method=entry[0], json={} if entry[0] == "POST" else None, headers={"Authorization": "Bearer demo", "X-API-Key": "demo"}).status_code
                except Exception as e:  # noqa: BLE001
                    print(f"[web] {entry[0]} {entry[1]}: {type(e).__name__}: {str(e)[:300]}")
                    entry[2] = 500
                if entry[2] not in (400, 422):
                    break
        threading.Thread(target=ask, daemon=True).start()
        time.sleep(5)
    _wait()


def folders_open() -> None:
    """os.open of a folder and its fsync, as Linux lets a program do after it has replaced a file"""
    real, sync = os.open, os.fsync

    def opened(path, flags, *args, **options):
        return real(os.devnull, os.O_RDWR) if flags & 3 == os.O_RDONLY and os.path.isdir(path) else real(path, flags, *args, **options)

    def synced(f):
        try:
            sync(f)
        except OSError:
            pass
    os.open, os.fsync = opened, synced


def _wait(server=None) -> None:
    time.sleep(1)
    while not (server is not None and server.__dict__.get("_ended")) and webprogs._others():
        time.sleep(3600)


def _background(self, target, *args, **options):
    """flask_socketio names it `target`"""
    t = threading.Thread(target=target, args=args, kwargs=options, daemon=True)
    t.start()
    return t


def aiohttp_quiet() -> None:
    """aiohttp's servers: the program's own start is made (on_startup), nobody calls"""
    if not _here("aiohttp"):
        return
    import asyncio
    from aiohttp import web

    async def nothing(self):
        return None
    for kind in (web.TCPSite, web.UnixSite, web.SockSite, web.NamedPipeSite):
        kind.start = kind.stop = nothing

    def run_app(app, *a, loop=None, **k):
        async def main():
            runner = web.AppRunner(await app if asyncio.iscoroutine(app) else app, handle_signals=False)
            await runner.setup()
            while True:
                await asyncio.sleep(3600)
        loop.run_until_complete(main()) if loop is not None else asyncio.run(main())
    web.run_app = run_app


def install() -> None:
    aiohttp_quiet()
    webprogs._wsgi = wsgi
    webprogs.SocketIO.start_background_task = _background
    if os.name == "nt":
        folders_open()
    def server_bind(self):
        self.server_address = tuple(self.server_address) if isinstance(self.server_address, (tuple, list)) else self.server_address

    def named(self):
        server_bind(self)
        self.server_name, self.server_port = str(self.server_address[0]) or "localhost", self.server_address[1]

    def shutdown(self):
        self._ended = True

    server = socketserver.BaseServer
    server.serve_forever = lambda self, *a, **k: _wait(self)
    server.handle_request = lambda self: time.sleep(3600)
    server.shutdown = shutdown
    socketserver.TCPServer.server_bind = server_bind
    socketserver.TCPServer.server_activate = lambda self: None
    http.server.HTTPServer.server_bind = named


def _serve(app, *args, **options) -> None:
    wsgi(app) if hasattr(app, "test_client") else _wait()


class BaseApplication:
    """gunicorn.app.base: the class a program derives its server from"""

    def __init__(self, *args, **options):
        self.cfg = types.SimpleNamespace(settings={}, set=lambda *a: None)
        self.load_config()

    def load_config(self):
        pass

    def load(self):
        return None

    def run(self):
        _serve(self.load())


class WSGIServer:
    """gevent.pywsgi"""

    def __init__(self, listener=None, application=None, **options):
        self.application = application

    def serve_forever(self, *args, **options):
        _serve(self.application)

    def start(self):
        pass

    stop = close = start


def modules() -> dict:
    out = {}

    def module(name, **names):
        above, _, last = name.rpartition(".")
        if above and above not in out:
            module(above)
        m = out[name] = types.ModuleType(name)
        m.__path__ = []
        m.__dict__.update(names)
        if above:
            setattr(out[above], last, m)

    def nothing(*args, **options):
        return None

    def rest(seconds=0):
        time.sleep(seconds)
    module("waitress", serve=_serve)
    module("gunicorn.app.base", BaseApplication=BaseApplication, Application=BaseApplication)
    module("gunicorn.six", iteritems=lambda d: iter(d.items()))
    module("gevent", sleep=rest)
    module("gevent.monkey", patch_all=nothing)
    module("gevent.pywsgi", WSGIServer=WSGIServer)
    module("eventlet", listen=nothing, monkey_patch=nothing, sleep=rest)
    module("eventlet.wsgi", server=lambda listener, app, *a, **k: _serve(app))
    out = {k: m for k, m in out.items() if not _here(k.partition(".")[0])}
    for name in BESIDE.split():
        if not _here(name):
            out[name] = quiet.QuietModule(name)
            out[name].__path__ = []
    return out

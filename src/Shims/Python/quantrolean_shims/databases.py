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
"""[DATABASES] A program that keeps its trades with SQLAlchemy in a server's database - Postgres, MySQL, SQL Server - has a file of its run folder instead.

The server's own column types and its "insert or update" are written the way SQLite knows them. The tables somebody created once by hand or by a
migration are there from the first question on, empty: every table the program's own classes describe."""
import functools
import json
import os
import re
import types
import weakref

SERVER = re.compile(r"(?i)(postgres|postgresql|mysql|mariadb|mssql|oracle|cockroachdb|timescaledb)\b")
ONLY_THERE = ("client_encoding", "executemany_mode", "executemany_batch_page_size", "executemany_values_page_size", "server_side_cursors", "use_native_hstore", "implicit_returning",
              "isolation_level", "fast_executemany", "charset", "encoding", "convert_unicode", "strategy", "async_fallback", "poolclass")
KNOWN: list = []          # weak references to every MetaData
FILES: set = set()        # the files that stand for a server
SAID = ((r"^\s*(?:CREATE EXTENSION|SELECT\s+create_hypertable|SELECT\s+add_\w+_policy|SET\s|COMMENT ON|GRANT\s|CREATE TYPE|DO \$\$|ANALYZE|CREATE SCHEMA)[\s\S]*", "SELECT 1"),
        (r"\b(?:BIG)?SERIAL\b\s*(?:NOT NULL\s*)?PRIMARY KEY", "INTEGER PRIMARY KEY"), (r"\b(?:BIG|SMALL)?SERIAL\b", "INTEGER"), (r"\b(?:INT|INTEGER|BIGINT)\s+(?:NOT NULL\s+)?AUTO_INCREMENT\s+PRIMARY KEY", "INTEGER PRIMARY KEY"),
        (r"\bAUTO_INCREMENT\b", ""), (r"\bDEFAULT\s+NOW\(\)", "DEFAULT CURRENT_TIMESTAMP"), (r"\bDEFAULT\s+(?:gen_random_uuid|uuid_generate_v4)\(\)", "DEFAULT (lower(hex(randomblob(16))))"),
        (r"\bNOW\(\)", "CURRENT_TIMESTAMP"), (r"::\s*\w+(?:\(\d+(?:,\s*\d+)?\)|\[\])?", ""), (r"\bILIKE\b", "LIKE"), (r"\bADD COLUMN IF NOT EXISTS\b", "ADD COLUMN"), (r"\bUSING\s+(?:gin|gist|btree|brin|hash)\s*(?=\()", ""),
        (r"\bTIMESTAMPTZ\b|\bTIMESTAMP\s+WITH(?:OUT)?\s+TIME\s+ZONE\b", "TIMESTAMP"), (r"\)\s*(?:ENGINE\s*=|DEFAULT CHARSET)[^;]*", ")"), (r"\bFOR UPDATE(?:\s+SKIP LOCKED|\s+NOWAIT)?\b", ""))
FOLDER: list = [None]


def of_the_folder(url, later: bool):
    """(address, was it a server's): demo.db for postgresql://me@host/demo"""
    said = url.render_as_string(hide_password=False) if hasattr(url, "render_as_string") else str(url)
    if SERVER.match(said):
        name = re.sub(r"\W+", "_", re.split(r"[?#]", said)[0].rstrip("/").rsplit("/", 1)[-1])[:40] or "demo"
        file = os.path.join(FOLDER[0] or os.getcwd(), name + ".db").replace(os.sep, "/")
        FILES.add(file)
        return f"sqlite{'+aiosqlite' if later else ''}:///" + file, True
    if later and re.match(r"sqlite(\+pysqlite)?:", said):
        return re.sub(r"^sqlite(\+pysqlite)?:", "sqlite+aiosqlite:", said), False
    if not later and said.startswith("sqlite+aiosqlite:"):
        return "sqlite:" + said.split(":", 1)[1], False
    return url, False


def fitting(options: dict, was_server: bool) -> dict:
    if not was_server:
        return options
    return {k: v for k, v in options.items() if k not in ONLY_THERE and k != "connect_args"}


def engines(sa) -> None:
    try:        # first: it takes the plain way in by its name
        import sqlalchemy.ext.asyncio as later
    except ImportError:
        later = None
    real = sa.create_engine

    def create_engine(url, *args, **options):
        address, server = of_the_folder(url, False)
        return real(address, *args, **fitting(options, server))
    sa.create_engine = sa.engine.create_engine = create_engine
    if later is None:
        return
    at_once = later.create_async_engine

    def create_async_engine(url, *args, **options):
        address, server = of_the_folder(url, True)
        return at_once(address, *args, **fitting(options, server))
    later.create_async_engine = create_async_engine


def types_of_a_server(sa) -> None:
    """JSONB, ARRAY, INET ... in a CREATE TABLE of SQLite"""
    from sqlalchemy.dialects import mysql, postgresql
    from sqlalchemy.ext.compiler import compiles
    said = {postgresql: dict(JSONB="JSON", JSON="JSON", HSTORE="JSON", INET="TEXT", CIDR="TEXT", MACADDR="TEXT", TSVECTOR="TEXT", INTERVAL="TEXT", UUID="CHAR(32)", BYTEA="BLOB",
                             DOUBLE_PRECISION="FLOAT", MONEY="FLOAT", BIT="INTEGER", OID="INTEGER", ENUM="VARCHAR", TIMESTAMP="TIMESTAMP"),
            mysql: dict(LONGTEXT="TEXT", MEDIUMTEXT="TEXT", TINYTEXT="TEXT", TINYINT="INTEGER", MEDIUMINT="INTEGER", BIGINT="BIGINT", INTEGER="INTEGER", DOUBLE="FLOAT", DATETIME="DATETIME",
                        LONGBLOB="BLOB", MEDIUMBLOB="BLOB", ENUM="VARCHAR", SET="VARCHAR", YEAR="INTEGER", JSON="JSON")}
    for dialect, names in said.items():
        for name, word in names.items():
            kind = getattr(dialect, name, None)
            if isinstance(kind, type) and kind.__module__.startswith("sqlalchemy.dialects"):
                compiles(kind, "sqlite")(lambda element, compiler, word=word, **options: word)
    for kind in (sa.ARRAY, postgresql.ARRAY):
        compiles(kind, "sqlite")(lambda element, compiler, **options: "JSON")
        kind.bind_processor = lambda self, dialect: as_text
        kind.result_processor = lambda self, dialect, told: lambda value: json.loads(value) if isinstance(value, str) else value


def as_text(value):
    return json.dumps(list(value) if isinstance(value, (set, tuple)) else value, default=str) if isinstance(value, (list, tuple, set, dict)) else value


def as_sqlite(statement: str) -> str:
    """a question in the server's own words"""
    for theirs, ours in SAID:
        statement = re.sub(theirs, ours, statement, flags=re.I)
    return statement


def questions(sa) -> None:
    """before a question: the tables are there; a list among its values is a text"""
    busy: list = []

    def tables(connection) -> None:
        many = [m for m in (r() for r in KNOWN) if m is not None and m.tables]
        engine = connection.engine
        now = sum(len(m.tables) for m in many)
        if busy or getattr(engine, "_ql_tables", 0) == now:
            return
        busy.append(True)
        try:
            engine._ql_tables = now
            for m in many:
                try:
                    m.create_all(connection)
                except Exception:  # noqa: BLE001 - a table of a type nobody can write down
                    for t in m.sorted_tables:
                        try:
                            t.create(connection, checkfirst=True)
                        except Exception:  # noqa: BLE001
                            continue
        finally:
            busy.pop()

    def before(connection, cursor, statement, values, context, executemany):
        if connection.dialect.name != "sqlite":
            return statement, values
        if not re.match(r"\s*(?:PRAGMA|CREATE|DROP|ALTER)\b", statement, re.I):
            tables(connection)
        if connection.engine.url.database in FILES:
            statement = as_sqlite(statement)
        rows = values if executemany else [values]
        if any(isinstance(v, (list, tuple, set, dict)) for r in rows for v in (r.values() if isinstance(r, dict) else r)):
            rows = [{k: as_text(v) for k, v in r.items()} if isinstance(r, dict) else tuple(as_text(v) for v in r) for r in rows]
            values = rows if executemany else rows[0]
        return statement, values
    sa.event.listen(sa.engine.Engine, "before_cursor_execute", before, retval=True)


def at_once() -> None:
    """[NO-WORKER] aiosqlite asks its database on a thread that waits for work beside the clock, which then stands still: here it is asked at once"""
    try:
        import aiosqlite.core as core
    except ImportError:
        return

    class AtOnce:
        def put_nowait(self, item):
            future, ask = item
            try:
                said = ask()
            except BaseException as e:  # noqa: BLE001
                if future and not future.done():
                    future.set_exception(e)
                return
            if future and not future.done():
                future.set_result(said)
        put = put_nowait
    core.SimpleQueue, core.Thread = AtOnce, lambda *a, **k: types.SimpleNamespace(start=lambda: None, join=lambda *a: None, is_alive=lambda: False, daemon=True, name="aiosqlite")


def install(text: str, folder: str) -> bool:
    """text: the program and its modules"""
    if "aiosqlite" in text or "create_async_engine" in text:
        at_once()
    if "sqlalchemy" not in text and "sqlmodel" not in text:
        return False
    try:
        import sqlalchemy as sa
        import sqlalchemy.event
        import sqlalchemy.orm  # noqa: F401
    except ImportError:
        return False
    FOLDER[0] = os.path.abspath(folder)
    begin = sa.MetaData.__init__

    def __init__(self, *args, **options):
        begin(self, *args, **options)
        KNOWN.append(weakref.ref(self))
    sa.MetaData.__init__ = __init__
    engines(sa)
    types_of_a_server(sa)
    questions(sa)
    return True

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
"""databases.py, setting_classes.py, lacking.py's [CAUGHT-FILE] and the words of a settings file that are numbers: small programs written for this test.

    python test_databases.py"""
import json
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

SHIMS = Path(__file__).resolve().parents[2] / "src/Shims/Python"
FAILS = []

SERVER = '''
import asyncio, os, sys
sys.path.insert(0, sys.argv[1])
from quantrolean_shims import databases
databases.install("import sqlalchemy", sys.argv[2])
from sqlalchemy import Column, Integer, String, create_engine, select, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, insert
from sqlalchemy.orm import declarative_base, sessionmaker
Base = declarative_base()

class Setting(Base):
    __tablename__ = "settings"
    id, name, more, tags = Column(Integer, primary_key=True), Column(String, unique=True), Column(JSONB), Column(ARRAY(String))

engine = create_engine("postgresql+psycopg2://me:pw@db:5432/bot?sslmode=require", pool_size=5, connect_args={"sslmode": "require"}, client_encoding="utf8")
s = sessionmaker(bind=engine)()
print(os.path.basename(engine.url.database), s.query(Setting).filter(Setting.name == "x").first())       # nobody made the table
s.add(Setting(name="a", more={"q": 1}, tags=["x", "y"]))
s.commit()
s.execute(insert(Setting).values(name="a", more={"q": 2}).on_conflict_do_update(index_elements=["name"], set_={"more": {"q": 3}}))
s.commit()
row = s.query(Setting).one()
print(row.name, row.more, row.tags)
with create_engine("mysql+pymysql://a:b@h/shop").begin() as c:
    c.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
    c.execute(text("CREATE TABLE IF NOT EXISTS candles (id SERIAL PRIMARY KEY, ts TIMESTAMPTZ DEFAULT NOW(), o NUMERIC(20,8), s VARCHAR(20))"))
    c.execute(text("INSERT INTO candles (o, s) VALUES (:o, :s)"), {"o": 1.25, "s": "BTC"})
    print(c.execute(text("SELECT id, o, s FROM candles WHERE s ILIKE 'btc' AND ts <= NOW()")).all())
own = create_engine("sqlite:///" + os.path.join(sys.argv[2], "own.db"))       # a file of its own stays what it is
with own.begin() as c:
    print(c.execute(text("SELECT count(*) FROM settings")).all(), os.path.exists(os.path.join(sys.argv[2], "own.db")))

async def later():
    from sqlalchemy.ext.asyncio import create_async_engine
    for address in ("postgresql+asyncpg://me:pw@db/late", "sqlite:///" + os.path.join(sys.argv[2], "late2.db")):
        e = create_async_engine(address, pool_pre_ping=True)
        async with e.begin() as c:
            print((await c.execute(select(Setting.name))).all())
        await e.dispose()
asyncio.run(later())
'''
SERVER_SAYS = ["bot.db None", "a {'q': 3} ['x', 'y']", "[(1, 1.25, 'BTC')]", "[(0,)] True", "[]", "[]"]

CLASSES = '''
import sys
sys.path.insert(0, sys.argv[1])
from quantrolean_shims import setting_classes
setting_classes.install(lambda name: {"symbol": "BTCUSDT"}.get(name.lower()))
from typing import List, Literal, Optional
from pydantic import Field, field_validator, model_validator
from pydantic import BaseSettings as Old
from pydantic_settings import BaseSettings, SettingsConfigDict
env = sys.argv[2] + "/.env"
open(env, "w").write(chr(10).join(["a_key=1", "other=3", "risk=abc", ""]))

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=env)
    a_key: str
    risk: float = 0.5
    mode: Literal["live", "paper"]
    symbol: str
    n: int
    many: List[str]
    nothing: Optional[int] = None
    named: str = Field(..., alias="API_KEY_X")
    secret_word: str = Field("short", min_length=32)

    @field_validator("n")
    @classmethod
    def positive(cls, v):
        assert v > 0
        return v

class Both(BaseSettings):
    demo_api_key: str = ""
    level: int = 4

    @model_validator(mode="after")
    def there(self):
        if not self.demo_api_key:
            raise ValueError("DEMO_API_KEY must be set")
        return self

class Never(BaseSettings):
    level: int = 4

    @model_validator(mode="after")
    def there(self):
        raise ValueError("not today")

s = Settings(secret_word="x")
print(s.a_key, s.risk, s.mode, s.symbol, s.n, s.many, s.nothing, s.named, Old is BaseSettings)
print(Both(), Both(level=7).level)
try:
    Never()
except ValueError as e:
    print("still refused", "not today" in str(e))
'''
CLASSES_SAY = ["1 0.5 paper BTCUSDT 1 ['demo'] None demo True", "demo_api_key='demo' level=4 7", "still refused True"]

BOT = '''import json
import logging
import os
import sys
import time

import ccxt

logging.basicConfig(filename="bot.log")


def load(name):
    try:
        with open(name) as f:
            return json.load(f)
    except Exception as e:
        logging.error("no settings: %s", e)
        return None


def main():
    config = load("config.json")
    if not config:
        END_HERE
    exchange = ccxt.binance({"apiKey": config["api_key"], "secret": config["api_secret"]})
    size = 0.1 * config["risk"]["leverage"] / 5
    if config["risk"]["leverage"] > 1:
        exchange.create_order("BTC/USDT", "market", "buy", round(size, 3))
    time.sleep(3600)
    print("SAYS", size, os.path.exists("nothing.json"))


main()
'''


def check(name, fine, text=""):
    print("ok  " if fine else "FAIL", name, "" if fine else text)
    if not fine:
        FAILS.append(name)


def alone(name, text, want, folder):
    place = Path(folder, name)
    place.mkdir()
    (place / "program.py").write_text(text, encoding="utf-8", newline="")
    p = subprocess.run([sys.executable, "-X", "utf8", str(place / "program.py"), str(SHIMS), str(place)], capture_output=True, text=True, encoding="utf-8", timeout=300)
    return name, p.stdout.splitlines() == want, p.stdout[-900:] + p.stderr[-900:]


def bot(name, text, folder, bars):
    place = Path(folder, name)
    place.mkdir()
    (place / "program.py").write_text(text, encoding="utf-8", newline="")
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(SHIMS / "quantrolean_shims/run_exchange_python.py"), "--file", str(place / "program.py"), "--run-dir", str(place / "run"), "--bars", str(bars),
                    "--start", "2025-01-07", "--end", "2025-01-09", "--trades", "--time-limit", "300"], capture_output=True, timeout=600)
    try:
        r = json.loads((place / "run/result.json").read_text(encoding="utf-8"))
    except OSError:
        return name, False, "no result"
    said = (place / "run/stdout.txt").read_text(encoding="utf-8").split()
    return name, r["status"] == "ok" and r["results"][0]["orders"] == 1 and r.get("asked_files") == ["config.json"] and said == ["SAYS", "0.1", "False"], f"{r.get('status')} {r.get('error')} {r.get('asked_files')} {said}"


def main():
    with tempfile.TemporaryDirectory(prefix="databases_", ignore_cleanup_errors=True) as folder:
        bars = Path(folder, "bars")
        bars.mkdir()
        t = 1735689600 + 60 * np.arange(20 * 1440)
        price = 20000 + 50 * np.sin(np.arange(len(t)) / 500)
        np.savez(bars / "BTCUSD_1m.npz", time=t, o=price, h=price + 1, l=price - 1, c=price, v=np.ones(len(t)))
        jobs = [(alone, "a server's database", SERVER, SERVER_SAYS, folder), (alone, "a class of settings", CLASSES, CLASSES_SAY, folder), (bot, "a caught missing file, back", BOT.replace("END_HERE", "return"), folder, bars),
                (bot, "a caught missing file, exit", BOT.replace("END_HERE", "sys.exit(1)"), folder, bars)]
        with ThreadPoolExecutor(4) as pool:
            for name, fine, text in pool.map(lambda j: j[0](*j[1:]), jobs):
                check(name, fine, text)
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    began = time.time()
    try:
        main()
    finally:
        print(f"{time.time() - began:.1f} s")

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
"""[ASKS-OUTSIDE] Packages that ask somebody outside - a language model, a news service, a network of people - without a net, and some small ones.

A program that lets a model or the news confirm its trades makes the client when it starts and asks later. Here the client is made, and every
question ends as it does on a machine without a net, so the program goes on by the rule it keeps for that case. What builds a question without
asking (a prompt, a tool, a graph, a chain) is taken as it is. Nothing here answers in place of a model: a program that only follows one trades nothing.

Small packages: feedparser (a feed without entries), vaderSentiment (a text without a mood), aiofiles, orjson, simplejson, pause, ratelimit;
pandas_datareader, pycoingecko, alpha_vantage and tvDatafeed ask for prices, which come from the run's own markets."""
import datetime
import enum
import importlib.abc
import importlib.machinery
import importlib.util
import json
import os
import re
import sqlite3
import sys
import time
import types

import pandas as pd

from quantrolean_shims import addresses, quiet

ROOTS = frozenset(("openai anthropic groq litellm cohere mistralai ollama together replicate instructor langchain langchain_core langchain_community langchain_openai langchain_anthropic langchain_google_genai "
                   "langchain_groq langchain_ollama langchain_deepseek langchain_mistralai langgraph crewai crewai_tools autogen agno pydantic_ai huggingface_hub transformers sentence_transformers tweepy praw prawcore "
                   "asyncpraw newsapi gnews newspaper snscrape ddgs duckduckgo_search pytrends tavily serpapi facebook stocktwits zhipuai dashscope volcenginesdkarkruntime perplexity xai_sdk").split())
BELOW = ("google.generativeai", "google.genai", "google.ai")
MAKES = re.compile(r"^(?:[A-Z]\w*|with_\w+|bind\w*|add_\w+|set_\w+|from_\w+|configure|compile|build|init_chat_model|pipe|partial|field|tool|traceable|patch|wrap\w*|get_logger|register\w*|setup|enable\w*|disable\w*|"
                   r"__\w+__)$")


class NoNet(ConnectionError):
    """what a question ends with; also the packages' own word for it (openai.APIError, APIConnectionError)"""
    status_code, code, message, response, body = 503, "no_net", "no net here", None, None


class Fault(Exception):
    """any other fault such a package names; none is raised here"""


class Base:
    """the base of a class of the program's own: a tool, a state, a form an answer should have"""

    def __init__(self, *args, **fields):
        self.__dict__.update(fields)

    def __init_subclass__(cls, **options):
        pass


class Client:
    """a name of such a package, and what is made with it"""

    def __init__(self, name: str):
        object.__setattr__(self, "_ql_name", name)

    def __getattr__(self, name):
        if name.startswith("__") or name in ("_ipython_display_", "_repr_html_"):
            raise AttributeError(name)
        return named(f"{self._ql_name}.{name}")

    def __call__(self, *args, **options):
        last = self._ql_name.rpartition(".")[2]
        if MAKES.match(last):
            if len(args) == 1 and not options and not last[:1].isupper() and isinstance(args[0], (types.FunctionType, type)):
                return args[0]       # @tool
            return Client(self._ql_name + ".made")
        if last == "made" and len(args) == 1 and isinstance(args[0], (types.FunctionType, type)):
            return args[0]      # @tool("name")
        raise NoNet(f"no net here: {self._ql_name}")

    def __mro_entries__(self, bases):
        return (Base,) if next(b for b in bases if isinstance(b, Client)) is self else ()

    def _same(self, *args):
        return self

    __getitem__ = __or__ = __ror__ = __rshift__ = __add__ = __radd__ = __enter__ = _same

    def __exit__(self, *exc):
        return False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def __iter__(self):
        raise NoNet(f"no net here: {self._ql_name}")

    def __await__(self):
        raise NoNet(f"no net here: {self._ql_name}")

    def __bool__(self):
        return True

    def __str__(self):
        return ""

    @classmethod
    def __get_pydantic_core_schema__(cls, source, handler):
        from pydantic_core import core_schema
        return core_schema.any_schema()


def named(name: str):
    last = name.rpartition(".")[2]
    if re.search(r"^(?:API|OpenAI|Anthropic|Groq|Tweepy|Praw|NewsAPI)?(?:Connection|Timeout|Service\w*|InternalServer|Server|)(?:Error|Exception)$|^(?:TweepyException|RequestException|ServerNotFound)$", last):
        return NoNet
    if last.endswith(("Error", "Exception", "Warning")):
        return type(last, (Fault,), {})
    return Client(name)


class Module(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        found = named(f"{self.__name__}.{name}")
        setattr(self, name, found)       # an except clause and a raise mean the same class
        return found


class Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """answers for such a package that is not installed and that the program's own repository does not hold"""

    def find_spec(self, name, path=None, target=None):
        top = name.partition(".")[0]
        if top not in ROOTS and not name.startswith(BELOW):
            return None
        if top in ROOTS and importlib.machinery.PathFinder.find_spec(top) is not None:
            return None
        return importlib.util.spec_from_loader(name, self, is_package=True)

    def create_module(self, spec):
        m = Module(spec.name)
        m.__path__, m.__all__ = [], []
        return m

    def exec_module(self, module):
        pass


# ---- small ones
class Feed(dict):
    """feedparser's answer: its keys are attributes too"""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"object has no attribute '{name}'") from None


def feed(*args, **options):
    return Feed(entries=[], feed=Feed(), bozo=1, bozo_exception=NoNet("no net here"), headers={}, version="", encoding="utf-8")


class Mood:
    """SentimentIntensityAnalyzer"""

    def __init__(self, *args, **options):
        self.lexicon = {}

    def polarity_scores(self, text):
        return {"neg": 0.0, "neu": 1.0, "pos": 0.0, "compound": 0.0}


class File:
    """aiofiles.open: a file whose methods are awaited"""

    def __init__(self, *args, **options):
        self.args, self.options, self.file = args, {k: v for k, v in options.items() if k not in ("loop", "executor")}, None

    def _open(self):
        if self.file is None:
            self.file = open(*self.args, **self.options)
        return self

    async def _opened(self):
        return self._open()

    def __await__(self):
        return self._opened().__await__()

    async def __aenter__(self):
        return self._open()

    async def __aexit__(self, *exc):
        self.file.close()

    def __aiter__(self):
        return self

    async def __anext__(self):
        line = self.file.readline()
        if not line:
            raise StopAsyncIteration
        return line

    def __getattr__(self, name):
        if name.startswith("__") or name == "file":
            raise AttributeError(name)
        there = getattr(self.file, name)
        if not callable(there):
            return there

        async def later(*args, **options):
            return there(*args, **options)
        return later


def awaited(f):
    async def later(*args, loop=None, executor=None, **options):
        return f(*args, **options)
    return later


def plain(x):
    if hasattr(x, "tolist"):
        return x.tolist()
    if isinstance(x, (datetime.datetime, datetime.date, datetime.time)):
        return x.isoformat()
    if hasattr(x, "__dataclass_fields__"):
        return {k: getattr(x, k) for k in x.__dataclass_fields__}
    return str(x)


def dumps(value, default=None, option=None) -> bytes:
    """orjson.dumps"""
    def other(x):
        return default(x) if default is not None and not hasattr(x, "tolist") and not isinstance(x, (datetime.datetime, datetime.date)) else plain(x)
    option = option or 0
    text = json.dumps(value, default=other, ensure_ascii=False, sort_keys=bool(option & 32), indent=2 if option & 1 else None, separators=None if option & 1 else (",", ":"))
    return (text + ("\n" if option & 1024 else "")).encode("utf-8")


def until(moment) -> None:
    """pause.until"""
    end = moment.timestamp() if isinstance(moment, datetime.datetime) else float(moment)
    time.sleep(max(end - time.time(), 0.0))


def kept(*args, **options):
    """ratelimit's decorators: the questions of a run need no pause between them"""
    return args[0] if len(args) == 1 and isinstance(args[0], types.FunctionType) and not options else lambda f: f


class Interval(enum.Enum):
    """tvDatafeed's"""
    in_1_minute, in_3_minute, in_5_minute, in_15_minute, in_30_minute, in_45_minute = 60, 180, 300, 900, 1800, 2700
    in_1_hour, in_2_hour, in_3_hour, in_4_hour, in_daily, in_weekly, in_monthly = 3600, 7200, 10800, 14400, 86400, 604800, 2592000


def modules(prices: addresses.Prices) -> dict:
    out: dict = {}

    def module(name, **names):
        if name.partition(".")[0] not in out and importlib.util.find_spec(name.partition(".")[0]) is not None:
            return
        m = out[name] = quiet.module(name)
        m.__dict__.update(names)
        above, _, last = name.rpartition(".")
        if above:
            setattr(out[above], last, m)
    module("feedparser", parse=feed, FeedParserDict=Feed)
    module("vaderSentiment")
    module("vaderSentiment.vaderSentiment", SentimentIntensityAnalyzer=Mood)
    module("aiofiles", open=File)
    module("aiofiles.os", path=types.SimpleNamespace(exists=awaited(os.path.exists), isfile=awaited(os.path.isfile), isdir=awaited(os.path.isdir), getsize=awaited(os.path.getsize)),
           **{n: awaited(getattr(os, n)) for n in ("makedirs", "mkdir", "remove", "unlink", "rename", "replace", "listdir", "stat", "rmdir")})
    module("orjson", dumps=dumps, loads=lambda s: json.loads(bytes(s) if isinstance(s, (bytearray, memoryview)) else s), JSONDecodeError=json.JSONDecodeError, JSONEncodeError=TypeError,
           OPT_INDENT_2=1, OPT_NAIVE_UTC=2, OPT_NON_STR_KEYS=4, OPT_SERIALIZE_NUMPY=16, OPT_SORT_KEYS=32, OPT_UTC_Z=128, OPT_OMIT_MICROSECONDS=8, OPT_APPEND_NEWLINE=1024, OPT_SERIALIZE_DATACLASS=0,
           OPT_SERIALIZE_UUID=0, OPT_PASSTHROUGH_DATETIME=512, OPT_STRICT_INTEGER=64)

    def reader(name, data_source="yahoo", start=None, end=None, *args, **options):
        """pandas_datareader.DataReader: Yahoo's daily prices, Stooq's the last day first"""
        yahoo = addresses.yahoo_package(prices)["yfinance"]
        d = yahoo.download(name, start=start or datetime.datetime.now() - datetime.timedelta(days=5 * 365), end=end, interval=options.get("interval") or "1d")
        if data_source in ("fred", "famafrench", "oecd", "econdb"):
            raise NoNet(f"no net here: {data_source}")
        return d.iloc[::-1] if data_source == "stooq" else d
    module("pandas_datareader", DataReader=reader, get_data_yahoo=lambda name, start=None, end=None, *a, **k: reader(name, "yahoo", start, end, **k), get_data_stooq=lambda name, start=None, end=None, *a, **k: reader(name, "stooq", start, end))
    module("pandas_datareader.data", DataReader=reader, get_data_yahoo=lambda name, start=None, end=None, *a, **k: reader(name, "yahoo", start, end, **k))
    module("simplejson", **{n: getattr(json, n) for n in ("dumps", "loads", "dump", "load", "JSONDecodeError", "JSONEncoder", "JSONDecoder")})
    module("pause", until=until, **{n: lambda k, unit=unit: time.sleep(k * unit) for n, unit in (("seconds", 1), ("minutes", 60), ("hours", 3600), ("days", 86400), ("weeks", 604800), ("milliseconds", 0.001))})
    module("ratelimit", limits=kept, RateLimitDecorator=kept, sleep_and_retry=kept, rate_limited=kept, RateLimitException=type("RateLimitException", (Exception,), {}))

    class Gecko:
        """pycoingecko.CoinGeckoAPI"""

        def __init__(self, *args, **options):
            pass

        @staticmethod
        def _ask(path, **q):
            code, said = prices.rest("GET", "https://api.coingecko.com/api/v3/" + path, {k: ",".join(v) if isinstance(v, (list, tuple)) else v for k, v in q.items()})
            if code != 200:
                raise ValueError(said)
            return said

        def get_price(self, ids, vs_currencies="usd", **q):
            return self._ask("simple/price", ids=ids, vs_currencies=vs_currencies)

        def get_coin_market_chart_by_id(self, id, vs_currency="usd", days=1, **q):
            return self._ask(f"coins/{id}/market_chart", days=days)

        def get_coin_ohlc_by_id(self, id, vs_currency="usd", days=1, **q):
            return self._ask(f"coins/{id}/ohlc", days=days)
    module("pycoingecko", CoinGeckoAPI=Gecko)

    class Tv:
        """tvDatafeed.TvDatafeed"""

        def __init__(self, *args, **options):
            pass

        def get_hist(self, symbol, exchange="NSE", interval=Interval.in_daily, n_bars=10, *args, **options):
            _, rows = prices.candles(str(symbol).rpartition(":")[2], getattr(interval, "value", 86400), int(n_bars))
            index = pd.DatetimeIndex(pd.to_datetime(rows[:, 0], unit="s", utc=True).tz_convert(prices.account.zone).tz_localize(None), name="datetime")
            return pd.DataFrame({"symbol": f"{exchange}:{symbol}", **{k: rows[:, i] for i, k in ((1, "open"), (2, "high"), (3, "low"), (4, "close"), (5, "volume"))}}, index=index)
    module("tvDatafeed", TvDatafeed=Tv, TvDatafeedLive=Tv, Interval=Interval)

    class Vantage:
        """alpha_vantage.timeseries.TimeSeries"""

        def __init__(self, key=None, output_format="json", *args, **options):
            self.table = output_format == "pandas"

        def _ask(self, function, **q):
            said = prices.rest("GET", "https://www.alphavantage.co/query", {"function": function, **q})[1]
            rows = next((v for k, v in said.items() if "Time Series" in k or k == "Global Quote"), None)
            if rows is None:
                raise ValueError(next(iter(said.values())))
            if self.table:
                d = pd.DataFrame.from_dict(rows, orient="index").astype(float) if function != "GLOBAL_QUOTE" else pd.DataFrame(rows, index=["Global Quote"])
                rows = d.set_axis(pd.DatetimeIndex(d.index, name="date")) if function != "GLOBAL_QUOTE" else d
            return rows, said.get("Meta Data")

        def get_intraday(self, symbol, interval="15min", outputsize="compact", **q):
            return self._ask("TIME_SERIES_INTRADAY", symbol=symbol, interval=interval, outputsize=outputsize)

        def get_daily(self, symbol, outputsize="compact"):
            return self._ask("TIME_SERIES_DAILY", symbol=symbol, outputsize=outputsize)

        def get_daily_adjusted(self, symbol, outputsize="compact"):
            return self._ask("TIME_SERIES_DAILY_ADJUSTED", symbol=symbol, outputsize=outputsize)

        def get_quote_endpoint(self, symbol):
            return self._ask("GLOBAL_QUOTE", symbol=symbol)
    module("alpha_vantage")
    module("alpha_vantage.timeseries", TimeSeries=Vantage)
    module("sqlcipher3", dbapi2=sqlite3, connect=sqlite3.connect)
    if not any(isinstance(x, Finder) for x in sys.meta_path):
        sys.meta_path.append(Finder())
    return out

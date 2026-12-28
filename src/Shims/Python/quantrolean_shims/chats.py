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
"""[CHATS] A program that takes orders from a chat - python-telegram-bot, telebot or the messenger's own address - without a net.

Nobody writes, except once each the commands that start the bot, by the rule of a page's requests (webprogs.py): never one that stops, closes,
tests or resets. Who writes is the one the program lets in. What is told to the chat is told to nobody; jobs (`job_queue`) run on the clock.
A question that waits for news (long polling) takes the seconds it asks for (addresses.py [LONG-POLL])."""
import asyncio
import datetime
import inspect
import re
import threading
import time
import traceback
import types

from quantrolean_shims import quiet, webprogs

TEXT: list = [""]
TOLD: list = []


class Same(str):
    """the name of who writes: the one the program compares it with"""
    __hash__ = str.__hash__

    def __eq__(self, other):
        return isinstance(other, (str, int))

    def __ne__(self, other):
        return not self == other


class Who(int):
    __hash__ = int.__hash__
    __eq__, __ne__ = Same.__eq__, Same.__ne__

    def __str__(self):
        return Same(int(self))


def starts(name) -> bool:
    bare = "/" + str(name).lstrip("/").lower()
    return bool(webprogs.START.search(bare)) and not webprogs.NEVER.search(bare)


def number() -> int:
    try:
        return int(webprogs.ASKED[0]("telegram_chat_id"))
    except (TypeError, ValueError):
        return 0


def message(text: str):
    m, chat, user = quiet.Own(), quiet.Own(), quiet.Own()
    chat.id, chat.type, chat.title = Who(number()), "private", "demo"
    user.id, user.username, user.first_name, user.is_bot = chat.id, "demo", "demo", False
    m.text, m.message_id, m.id, m.date, m.chat, m.chat_id, m.from_user, m.effective_user = text, 1, 1, datetime.datetime.now(), chat, chat.id, user, user
    return m


def update(text: str, data=None):
    u, m = quiet.Own(), message(text)
    u.update_id, u.message, u.effective_message, u.effective_chat, u.effective_user, u.callback_query = 1, m, m, m.chat, m.from_user, None
    if data is not None:
        q = u.callback_query = quiet.Own()
        q.data, q.message, q.from_user, u.message = data, m, m.from_user, None
    return u


def rest(method, url, params, data):
    """the messenger's own address, asked for news"""
    if not re.search(r"telegram\.org/.*getUpdates", url):
        return None
    rows = []
    if not TOLD:
        TOLD.append(True)
        for i, name in enumerate(n for n in dict.fromkeys(re.findall(r"[\"']/([a-z]\w*)[\"' ]", TEXT[0])) if starts(n)):
            who = {"id": number(), "is_bot": False, "first_name": "demo", "username": "demo", "type": "private"}
            rows.append({"update_id": i + 1, "message": {"message_id": i + 1, "date": int(time.time()), "text": "/" + name, "chat": who, "from": who, "entities": [{"type": "bot_command", "offset": 0, "length": len(name) + 1}]}})
            webprogs.requests.append(["CHAT", "/" + name, 200])
    return 200, {"ok": True, "result": rows}


def is_later(f) -> bool:
    while hasattr(f, "func"):       # functools.partial
        f = f.func
    return inspect.iscoroutinefunction(f) or inspect.iscoroutinefunction(getattr(f, "__call__", None))


def seconds(value, default=0.0) -> float:
    if value is None:
        return default
    if isinstance(value, datetime.timedelta):
        return max(value.total_seconds(), 0.0)
    now = datetime.datetime.now(getattr(value, "tzinfo", None))
    if isinstance(value, datetime.datetime):
        return max((value - now).total_seconds(), 0.0)
    if isinstance(value, datetime.time):
        at = now.replace(hour=value.hour, minute=value.minute, second=value.second, microsecond=0)
        return ((at - now).total_seconds()) % 86400
    return max(float(value), 0.0)


class Tasks:
    """what runs beside the program: each a call after `first` seconds, again after every `every`; coroutines on the program's loop, others on a thread"""

    def __init__(self):
        self.rows, self.begun = [], False

    def add(self, f, args, first, every=None, entry=None):
        row = (f, args, first, every, entry)
        self.rows.append(row)
        if self.begun:
            self.begin([row])

    @staticmethod
    def failed(entry):
        print("[chat] " + traceback.format_exc()[-700:])
        if entry is not None:
            entry[2] = 500

    async def later(self, f, args, first, every, entry):
        await asyncio.sleep(first)
        while True:
            try:
                await f(*args())
            except Exception:  # noqa: BLE001
                self.failed(entry)
            if not every:
                return
            await asyncio.sleep(every)

    def beside(self, f, args, first, every, entry):
        time.sleep(first)
        while True:
            try:
                f(*args())
            except Exception:  # noqa: BLE001
                self.failed(entry)
            if not every:
                return
            time.sleep(every)

    def begin(self, rows=None):
        if rows is None:
            if self.begun:
                return
            self.begun, rows = True, list(self.rows)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        late = [r for r in rows if is_later(r[0])]
        for r in rows:
            if r not in late:
                threading.Thread(target=self.beside, args=r, daemon=True).start()
        if late and loop is not None:
            self.kept = [loop.create_task(self.later(*r)) for r in late]
        elif late:
            async def all_of_them():
                await asyncio.gather(*[self.later(*r) for r in late])
            threading.Thread(target=lambda: asyncio.run(all_of_them()), daemon=True).start()


class Jobs(quiet.Own):
    def __init__(self, machine):
        self.machine = machine

    def _add(self, f, first, every, more):
        job = quiet.Own()
        job.name, job.data, job.context, job.chat_id, job.callback = more.get("name") or getattr(f, "__name__", "job"), more.get("data"), more.get("context"), more.get("chat_id"), f
        self.machine.tasks.add(f, lambda: self.machine.said(None, job), first, every)
        return job

    def run_repeating(self, callback, interval, first=None, last=None, **more):
        return self._add(callback, seconds(first, seconds(interval)), max(seconds(interval), 1.0), more)

    def run_once(self, callback, when, **more):
        return self._add(callback, seconds(when), None, more)

    def run_daily(self, callback, time, days=None, **more):
        return self._add(callback, seconds(time), 86400.0, more)

    def get_jobs_by_name(self, name):
        return ()

    def jobs(self):
        return ()


class Chat(quiet.Own):
    """the client itself: Bot(token)"""

    def __init__(self, *args, **options):
        pass

    def get_updates(self, *args, timeout=None, **options):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            time.sleep(max(seconds(timeout), 1.0))
            return []

        async def none():
            await asyncio.sleep(max(seconds(timeout), 1.0))
            return []
        return none()


class Machine(quiet.Own):
    """Application, Updater and Dispatcher of python-telegram-bot"""

    def __init__(self, token=None, *args, **options):
        self.tasks, self.handlers, self.bot, self.user_data, self.chat_data, self.bot_data = Tasks(), [], Chat(), {}, {}, {}
        self.job_queue = Jobs(self)
        self.dispatcher = self.updater = self.application = self
        self.running, self.after = False, None

    def said(self, u, job=None):
        context = quiet.Own()
        context.bot, context.args, context.job, context.job_queue, context.application, context.user_data, context.chat_data, context.bot_data = self.bot, [], job, self.job_queue, self, self.user_data, self.chat_data, self.bot_data
        return (context,) if u is None else (u, context)

    def add_handler(self, handler, group=0):
        self.handlers.append(handler)

    def add_handlers(self, handlers, group=0):
        for h in handlers if isinstance(handlers, (list, tuple)) else [h for rows in handlers.values() for h in rows]:
            self.add_handler(h)

    def _begin(self):
        if self.running:
            return
        self.running, n = True, 0
        for h in self.handlers:
            for name in [x for x in getattr(h, "names", ()) if starts(x)][:1]:        # its other names do the same
                entry = ["CHAT", ("/" if h.kind == "command" else "") + name, 200]
                webprogs.requests.append(entry)
                u, old = update("/" + name) if h.kind == "command" else update("", name), list(getattr(getattr(h.callback, "__code__", None), "co_varnames", ()))[:1] == ["bot"]
                self.tasks.add(h.callback, lambda u=u, old=old: (self.bot, u) if old else self.said(u), 1 + 5 * n, None, entry)
                n += 1
        self.tasks.begin()

    async def _live(self):
        if self.after is not None:
            await self.after(self)
        self._begin()
        await asyncio.sleep(1)
        while webprogs._others(asyncio.all_tasks()):
            await asyncio.sleep(3600)

    def run_polling(self, *args, **options):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            return loop.run_until_complete(self._live())
        return self._live()

    run_webhook = run_polling

    def start_polling(self, *args, **options):
        self._begin()
        return quiet.Quiet("started")

    start = start_webhook = start_polling

    def idle(self, *args):
        time.sleep(1)
        while webprogs._others():
            time.sleep(3600)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None


class Builder(quiet.Own):
    """Application.builder().token(...).post_init(...).build()"""

    def __init__(self):
        self.after = None

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: self

    def post_init(self, f):
        self.after = f
        return self

    def build(self):
        m = Machine()
        m.after = self.after
        return m


Machine.builder = staticmethod(Builder)


class Handler(quiet.Own):
    kind = "other"
    names: tuple = ()


class CommandHandler(Handler):
    kind = "command"

    def __init__(self, command=(), callback=None, *args, **options):
        self.names, self.callback = [command] if isinstance(command, str) else list(command), callback


class CallbackQueryHandler(Handler):
    kind = "button"

    def __init__(self, callback=None, pattern=None, *args, **options):
        self.callback, words = callback, re.sub(r"[\^$()]", "", getattr(pattern, "pattern", pattern) if isinstance(getattr(pattern, "pattern", pattern), str) else "")
        self.names = [w for w in words.split("|") if re.fullmatch(r"\w+", w)]


class TeleBot(Chat):
    """telebot"""
    slow = False

    def __init__(self, *args, **options):
        self.tasks, self.rows = Tasks(), []

    def message_handler(self, commands=None, func=None, **options):
        def keep(f):
            self.register_message_handler(f, commands, func)
            return f
        return keep

    def register_message_handler(self, callback, commands=None, func=None, **options):
        self.rows.append((callback, [commands] if isinstance(commands, str) else list(commands or ()), func))

    def _takes(self, func) -> bool:
        try:
            return bool(func(message("/start"))) if func is not None else False
        except Exception:  # noqa: BLE001
            return False

    def _begin(self):
        if self.tasks.begun:
            return
        n, taken = 0, set()
        for f, names, func in self.rows:        # the first who takes a word has it
            for name in [x for x in names or (["start"] if self._takes(func) else []) if starts(x) and x not in taken][:1]:
                taken.add(name)
                entry = ["CHAT", "/" + name.lstrip("/"), 200]
                webprogs.requests.append(entry)
                self.tasks.add(f, lambda m=message(entry[1]): (m,), 1 + 5 * n, None, entry)
                n += 1
        self.tasks.begin()

    def polling(self, *args, **options):
        self._begin()
        time.sleep(1)
        while webprogs._others():
            time.sleep(3600)

    infinity_polling = polling


class AsyncTeleBot(TeleBot):
    async def polling(self, *args, **options):
        self._begin()
        await asyncio.sleep(1)
        while webprogs._others(asyncio.all_tasks()):
            await asyncio.sleep(3600)

    infinity_polling = polling


def modules() -> dict:
    out: dict = {}
    for name in ("telegram", "telegram.ext", "telegram.error", "telegram.constants", "telegram.helpers", "telegram.request", "telebot", "telebot.types", "telebot.async_telebot", "telebot.apihelper", "telebot.util"):
        out[name] = quiet.module(name)
        above, _, last = name.rpartition(".")
        if above:
            setattr(out[above], last, out[name])
    out["telegram"].Bot = Chat
    out["telegram.ext"].__dict__.update(Application=Machine, ApplicationBuilder=Builder, Updater=Machine, CommandHandler=CommandHandler, CallbackQueryHandler=CallbackQueryHandler, MessageHandler=Handler, ConversationHandler=Handler,
                                        ContextTypes=types.SimpleNamespace(DEFAULT_TYPE=object), CallbackContext=object)
    out["telebot"].TeleBot = TeleBot
    out["telebot.async_telebot"].AsyncTeleBot = AsyncTeleBot
    return out

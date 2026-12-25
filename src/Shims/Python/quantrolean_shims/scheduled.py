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
"""[SCHEDULED-JOBS] APScheduler's schedulers on the simulated clock, written after its public documentation.

Blocking-, Background- and AsyncIOScheduler with the triggers interval, cron and date; one job runs after the other. A
cron field takes *, */n, a, a-b, a-b/n and lists of them, names of days and months, "last" as a day of the month; a field
left out below the finest one that is given is its least value, above it any. Without a time zone the hours are UTC, as
those of the simulated clock."""
from __future__ import annotations

import asyncio
import calendar
import datetime as dt
import threading
import types
import zoneinfo

from quantrolean_shims.quiet import Quiet, module

CLOCK: list = [None]
FIELDS = ("year", "month", "day", "week", "day_of_week", "hour", "minute", "second")
LEAST = {"month": 1, "day": 1, "week": 1, "day_of_week": 0, "hour": 0, "minute": 0, "second": 0}
MOST = {"year": 9999, "month": 12, "day": 31, "week": 53, "day_of_week": 6, "hour": 23, "minute": 59, "second": 59}
NAMES = {"day_of_week": ("mon", "tue", "wed", "thu", "fri", "sat", "sun"), "month": ("", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")}


class JobLookupError(KeyError):
    pass


def _zone(z):
    if z is None:
        return dt.timezone.utc
    if isinstance(z, dt.tzinfo) and not hasattr(z, "zone"):
        return z
    try:
        return zoneinfo.ZoneInfo(str(getattr(z, "zone", None) or z))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return dt.timezone.utc


def _numbers(name: str, text) -> set | None:
    """the values a cron field allows; None: any"""
    out: set = set()
    names = NAMES.get(name, ())
    for part in str(text).strip().lower().split(","):
        part, _, step = part.strip().partition("/")
        ends = [str(names.index(x[:3])) if x[:3] in names and x else x for x in part.split("-")]
        if part == "last" and name == "day":
            out.add(-1)
            continue
        if part == "*":
            if not step:
                return None
            low, high = LEAST.get(name, 1970), MOST[name]
        else:
            low, high = int(ends[0]), int(ends[-1]) if len(ends) > 1 or not step else MOST[name]
        out |= set(range(low, high + 1, int(step or 1)))
    return out


class IntervalTrigger:
    def __init__(self, weeks=0, days=0, hours=0, minutes=0, seconds=0, start_date=None, end_date=None, timezone=None, jitter=None):
        self.every = max(dt.timedelta(weeks=weeks or 0, days=days or 0, hours=hours or 0, minutes=minutes or 0, seconds=seconds or 0).total_seconds(), 1.0)
        self.zone, self.first, self.until = timezone, start_date, end_date

    def next(self, last, now, zone):
        if last is not None:
            t = last + self.every
        else:
            t = _stamp(self.first, _zone(self.zone or zone)) if self.first is not None else now + self.every
        if t <= now:
            t += (int((now - t) // self.every) + 1) * self.every
        return t if self.until is None or t <= _stamp(self.until, _zone(self.zone or zone)) else None


class CronTrigger:
    def __init__(self, year=None, month=None, day=None, week=None, day_of_week=None, hour=None, minute=None, second=None, start_date=None, end_date=None, timezone=None, jitter=None):
        given = dict(zip(FIELDS, (year, month, day, week, day_of_week, hour, minute, second)))
        finest = max((i for i, f in enumerate(FIELDS) if given[f] is not None), default=-1)
        self.fields = {f: _numbers(f, given[f]) if given[f] is not None else ({LEAST[f]} if i > finest and f in LEAST and f not in ("week", "day_of_week") else None)
                       for i, f in enumerate(FIELDS)}
        self.zone, self.first, self.until = timezone, start_date, end_date

    @classmethod
    def from_crontab(cls, line, timezone=None):
        minute, hour, day, month, dow = line.split()
        if dow[:1].isdigit():       # crontab counts from Sunday = 0, APScheduler takes the number as its own Monday = 0
            pass
        return cls(minute=minute, hour=hour, day=day, month=month, day_of_week=dow, timezone=timezone)

    def next(self, last, now, zone):
        z, f = _zone(self.zone or zone), self.fields
        t = now if self.first is None else max(now, _stamp(self.first, z) - 1)
        here = dt.datetime.fromtimestamp(int(t) + 1, z)
        ok = lambda name, v: f[name] is None or v in f[name]        # noqa: E731
        for n in range(1500):
            d = here.date() + dt.timedelta(days=n)
            long = calendar.monthrange(d.year, d.month)[1]
            if not (ok("year", d.year) and ok("month", d.month) and (ok("day", d.day) or d.day == long and -1 in (f["day"] or ())) and ok("week", d.isocalendar()[1])
                    and ok("day_of_week", d.weekday())):
                continue
            floor = (here.hour, here.minute, here.second) if n == 0 else (0, 0, 0)
            for h in range(floor[0], 24):
                if ok("hour", h):
                    for m in range(floor[1] if h == floor[0] else 0, 60):
                        if ok("minute", m):
                            for s in range(floor[2] if (h, m) == floor[:2] else 0, 60):
                                if ok("second", s):
                                    at = dt.datetime.combine(d, dt.time(h, m, s), z).timestamp()
                                    return at if self.until is None or at <= _stamp(self.until, z) else None
        return None


class DateTrigger:
    def __init__(self, run_date=None, timezone=None):
        self.at, self.zone = run_date, timezone

    def next(self, last, now, zone):
        if last is not None:
            return None
        return now if self.at is None else max(_stamp(self.at, _zone(self.zone or zone)), now)


def _stamp(x, zone) -> float:
    if isinstance(x, str):
        x = dt.datetime.fromisoformat(x)
    if not isinstance(x, dt.datetime):
        x = dt.datetime(x.year, x.month, x.day)
    return (x if x.tzinfo is not None else x.replace(tzinfo=zone)).timestamp()


class Job:
    def __init__(self, scheduler, f, trigger, args, kwargs, name, number):
        self._scheduler, self.func, self.trigger, self.args, self.kwargs = scheduler, f, trigger, tuple(args or ()), dict(kwargs or {})
        self.id, self.name = str(name), getattr(f, "__name__", str(name))
        self.number, self.last, self.at, self.paused = number, None, None, False

    @property
    def next_run_time(self):
        return None if self.at is None or self.paused else dt.datetime.fromtimestamp(self.at, _zone(self._scheduler.zone))

    def remove(self):
        self._scheduler.jobs.pop(self.id, None)

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def modify(self, **changes):
        for k, v in changes.items():
            if k == "next_run_time":
                self.at = None if v is None else _stamp(v, _zone(self._scheduler.zone))
            else:
                setattr(self, k, v)

    def reschedule(self, trigger, **options):
        self.trigger, self.last, self.at = _trigger(trigger, options), None, None


def _trigger(trigger, options):
    if trigger is None:
        return DateTrigger()
    if isinstance(trigger, str):
        return {"interval": IntervalTrigger, "cron": CronTrigger, "date": DateTrigger}[trigger](**options)
    return trigger


class Scheduler:
    def __init__(self, *args, timezone=None, **options):
        self.zone, self.jobs, self.running, self.state, self.number, self.told = timezone, {}, False, 0, 0, []

    def configure(self, *args, timezone=None, **options):
        self.zone = timezone or self.zone

    def add_job(self, func, trigger=None, args=None, kwargs=None, id=None, name=None, misfire_grace_time=None, coalesce=None, max_instances=None, next_run_time=0,  # noqa: A002
                jobstore=None, executor=None, replace_existing=False, **options):
        self.number += 1
        job = Job(self, func, _trigger(trigger, options), args, kwargs, id or f"job{self.number}", self.number)
        if name:
            job.name = name
        if next_run_time is None:
            job.paused = True
        elif next_run_time != 0:
            job.at = _stamp(next_run_time, _zone(self.zone))
        self.jobs[job.id] = job
        return job

    def scheduled_job(self, trigger, args=None, kwargs=None, id=None, name=None, **options):  # noqa: A002
        def keep(f):
            self.add_job(f, trigger, args, kwargs, id, name, **options)
            return f
        return keep

    def get_job(self, job_id, *args):
        return self.jobs.get(str(job_id))

    def get_jobs(self, *args):
        return list(self.jobs.values())

    def remove_job(self, job_id, *args):
        if self.jobs.pop(str(job_id), None) is None:
            raise JobLookupError(job_id)

    def remove_all_jobs(self, *args):
        self.jobs.clear()

    def pause_job(self, job_id, *args):
        self.jobs[str(job_id)].pause()

    def resume_job(self, job_id, *args):
        self.jobs[str(job_id)].resume()

    def modify_job(self, job_id, *args, **changes):
        self.jobs[str(job_id)].modify(**changes)

    def reschedule_job(self, job_id, *args, trigger=None, **options):
        self.jobs[str(job_id)].reschedule(trigger, **options)

    def add_listener(self, f, mask=None):
        self.told.append(f)

    def print_jobs(self, *args, **options):
        for j in self.jobs.values():
            print(j.name, j.next_run_time)

    def shutdown(self, wait=True):
        self.running, self.state = False, 0

    def pause(self):
        self.state = 2

    def resume(self):
        self.state = 1

    def _due(self):
        """(seconds to wait, the job that is due then)"""
        now, first = CLOCK[0].now, None
        for j in list(self.jobs.values()):
            if j.at is None and not j.paused:
                j.at = j.trigger.next(j.last, now, self.zone)
                if j.at is None:
                    self.jobs.pop(j.id, None)
                    continue
            if j.at is not None and not j.paused and (first is None or (j.at, j.number) < (first.at, first.number)):
                first = j
        return (max(first.at - now, 0.0), first) if first is not None else (60.0, None)

    def _runs(self, job):
        job.last, job.at = job.at, None
        try:
            return job.func(*job.args, **job.kwargs)
        except Exception as e:  # noqa: BLE001 - it logs what a job dies of and goes on
            self._failed(job, e)
            return None

    def _failed(self, job, e):
        print(f"Job \"{job.name}\" raised an exception: {type(e).__name__}: {str(e)[:300]}")
        for f in self.told:
            f(types.SimpleNamespace(job_id=job.id, exception=e, traceback="", code=8192, scheduled_run_time=None, retval=None))

    def _loop(self):
        while self.running:
            wait, job = self._due()
            if job is None and not self.jobs and isinstance(self, BlockingScheduler):
                return
            if wait > 0:
                CLOCK[0].sleep(min(wait, 60.0))     # a job may be added meanwhile
                continue
            if self.state == 1 and job is not None:
                self._runs(job)
            else:
                CLOCK[0].sleep(60)


class BackgroundScheduler(Scheduler):
    def start(self, paused=False):
        self.running, self.state = True, 2 if paused else 1
        threading.Thread(target=self._loop, daemon=True).start()


class BlockingScheduler(Scheduler):
    def start(self, paused=False):
        self.running, self.state = True, 2 if paused else 1
        self._loop()


class AsyncIOScheduler(Scheduler):
    def start(self, paused=False):
        self.running, self.state = True, 2 if paused else 1
        loop = asyncio.get_event_loop()
        self._task = loop.create_task(self._aloop())

    async def _aloop(self):
        while self.running:
            wait, job = self._due()
            if wait > 0 or job is None or self.state != 1:
                await asyncio.sleep(min(wait, 60.0) or 60.0)
                continue
            r = self._runs(job)
            if asyncio.iscoroutine(r):
                asyncio.ensure_future(self._awaits(job, r))

    async def _awaits(self, job, r):
        try:
            await r
        except Exception as e:  # noqa: BLE001
            self._failed(job, e)


def modules() -> dict:
    out = {}
    for name in ("", ".schedulers", ".schedulers.background", ".schedulers.blocking", ".schedulers.asyncio", ".schedulers.base", ".schedulers.tornado", ".triggers", ".triggers.interval",
                 ".triggers.cron", ".triggers.date", ".triggers.combining", ".executors", ".executors.pool", ".executors.asyncio", ".executors.debug", ".jobstores", ".jobstores.base",
                 ".jobstores.memory", ".jobstores.sqlalchemy", ".jobstores.redis", ".events", ".job", ".util"):
        out["apscheduler" + name] = module("apscheduler" + name)
    for name in ("background", "blocking", "asyncio", "base"):
        vars(out["apscheduler.schedulers." + name]).update(BackgroundScheduler=BackgroundScheduler, BlockingScheduler=BlockingScheduler, AsyncIOScheduler=AsyncIOScheduler, BaseScheduler=Scheduler)
    vars(out["apscheduler.triggers.interval"]).update(IntervalTrigger=IntervalTrigger)
    vars(out["apscheduler.triggers.cron"]).update(CronTrigger=CronTrigger)
    vars(out["apscheduler.triggers.date"]).update(DateTrigger=DateTrigger)
    vars(out["apscheduler.jobstores.base"]).update(JobLookupError=JobLookupError, ConflictingIdError=type("ConflictingIdError", (KeyError,), {}))
    vars(out["apscheduler.job"]).update(Job=Job)
    vars(out["apscheduler.events"]).update(EVENT_JOB_EXECUTED=4096, EVENT_JOB_ERROR=8192, EVENT_JOB_MISSED=16384, JobEvent=Quiet, JobExecutionEvent=Quiet)
    for name, m in out.items():
        head, _, last = name.rpartition(".")
        if head:
            setattr(out[head], last, m)
    return out

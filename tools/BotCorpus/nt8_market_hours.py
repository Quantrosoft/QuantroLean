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
"""Give futures in a Lean market-hours database the holidays of a NinjaTrader 8 trading-hours template.

    python nt8_market_hours.py --template "<...>/templates/TradingHours/CME US Index Futures ETH.xml" --market cme
        --roots NQ,MNQ,ES,MES,YM,MYM,RTY,M2K --database <data>/market-hours/market-hours-database.json --out <file>

Why: Lean's database closes hours the platform has open and the other way round (index futures 2018-2026: it closes 5760
minutes the template has open - all of 2018-12-05 and 2025-01-20 and nine evenings from 18:00 New York on - and opens
6105 minutes the template closes). Lean delivers no tick of a closed hour, so a strategy misses sessions its original
traded. Checked on recorded NQ trades: they exist on 2025-01-20 and in the evenings of 2018-12-25, 2019-01-01,
2019-07-03, 2019-12-25, 2020-01-01, 2022-12-26 and 2023-01-02. An hour a template has open without trades costs nothing.

A template holds the week's sessions, full holidays (the trading day has no session, its evening before included) and
partial holidays (a session that ends early or begins late). For every calendar day of the template's years this writes
the root's holidays / earlyCloses / lateOpens so that Lean's own rules (SecurityExchangeHours.GetMarketHours) give
exactly the template's open minutes; the weekly hours stay as they are. Lean adds the holidays of the market's "[*]"
entry to every root, so those move from there into every other root of the market, which keeps its calendar.
Nothing is written unless every day of the range agrees.

Lean 2.5.18356 reads `market-hours.json` and takes `market-hours-database.json` only when that file is missing. It
accepts the format written here under either name, so an --out named `market-hours-database.json` is also written as
`market-hours.json` beside it - otherwise Lean would run on the unpatched file `lean_bars.py` copied there."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAY = {n.capitalize(): i for i, n in enumerate(NAMES)}
ZONES = {"Central Standard Time": "America/Chicago", "Eastern Standard Time": "America/New_York"}
UTC = ZoneInfo("UTC")
DAY = timedelta(days=1)


def parse_day(text):
    return datetime.strptime(text, "%m/%d/%Y").date()


def format_day(d):
    return f"{d.month}/{d.day}/{d.year}"


def minutes(text):
    days, _, clock = text.rpartition(".") if "." in text else ("0", "", text)
    h, m, _ = clock.split(":")
    return int(days) * 1440 + int(h) * 60 + int(m)


def clock(minute):
    return f"{minute // 60:02d}:{minute % 60:02d}:00"


def hhmm(text):
    return int(text) // 100 * 60 + int(text) % 100


class Template:
    """The open minutes a trading-hours template gives, per calendar day of another zone."""

    def __init__(self, path):
        t = ET.parse(path).getroot().find("TradingHours")
        self.name, self.zone = t.findtext("Name"), ZoneInfo(ZONES[t.findtext("TimeZone")])
        self.full = {date.fromisoformat(h.findtext("Date")[:10]) for h in t.find("HolidaysSerializable")}
        self.partial = {}
        for p in t.find("PartialHolidaysSerializable"):
            if len(p.find("Sessions")):
                raise SystemExit(f"{p.findtext('Date')}: a partial holiday with sessions of its own is not handled")
            c = p.find("Constraint")
            self.partial[date.fromisoformat(p.findtext("Date")[:10])] = (
                p.findtext("IsEarlyEnd") == "true", p.findtext("IsLateBegin") == "true",
                WEEKDAY[c.findtext("BeginDay")], hhmm(c.findtext("BeginTime")),
                WEEKDAY[c.findtext("EndDay")], hhmm(c.findtext("EndTime")))
        self.sessions = [(WEEKDAY[s.findtext("BeginDay")], hhmm(s.findtext("BeginTime")), WEEKDAY[s.findtext("EndDay")],
                          hhmm(s.findtext("EndTime")), WEEKDAY[s.findtext("TradingDay")]) for s in t.find("Sessions")]

    def years(self):
        days = self.full | set(self.partial)
        return min(d.year for d in days), max(d.year for d in days)

    def open_minutes(self, first, last, zone):
        """{calendar day of `zone`: set of open minutes} for first..last"""
        def at(d, minute):
            return (datetime(d.year, d.month, d.day, minute // 60, minute % 60, tzinfo=self.zone)).astimezone(UTC)

        out = {}
        d = first - 2 * DAY
        while d <= last + 2 * DAY:
            for begin_day, begin, end_day, end, trading_day in self.sessions:
                if trading_day != d.weekday() or d in self.full:
                    continue
                a = at(d - ((trading_day - begin_day) % 7) * DAY, begin)
                b = at(d - ((trading_day - end_day) % 7) * DAY, end)
                if d in self.partial:
                    early, late, cb_day, cb, ce_day, ce = self.partial[d]
                    if early:
                        b = min(b, at(d - ((trading_day - ce_day) % 7) * DAY, ce))
                    if late:
                        a = max(a, at(d - ((trading_day - cb_day) % 7) * DAY, cb))
                while a < b:
                    x = a.astimezone(zone)
                    out.setdefault(x.date(), set()).add(x.hour * 60 + x.minute)
                    a += timedelta(minutes=1)
            d += DAY
        return out


def week_minutes(entry):
    """[set of open minutes of a regular Monday, ..., Sunday] of a database entry"""
    return [{m for s in entry[n] for m in range(minutes(s["start"]), minutes(s["end"]))} for n in NAMES]


def lean_minutes(regular, holiday, early, late):
    """The open minutes Lean gives a day: closed on a holiday; up to an early close and / or from a late open on."""
    if holiday:
        return set()
    if early is None and late is None:
        return regular
    before = {m for m in regular if early is not None and m < early}
    after = {m for m in regular if late is not None and m >= late}
    if early is not None and late is not None and early >= late:
        return before & after
    return before | after


def day_rule(regular, wanted):
    """(holiday, early close, late open) that turn a regular day into the wanted one; None = not needed"""
    if wanted == regular:
        return False, None, None
    if not wanted:
        return True, None, None
    missing = regular - wanted
    if min(missing) == min(regular):                      # begins late
        return False, None, min(wanted)
    early = max(m for m in wanted if m < min(missing)) + 1  # the end of the last open minute, never inside a pause
    later = [m for m in wanted if m > min(missing)]
    return False, early, min(later) if later else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--template", required=True)
    ap.add_argument("--market", required=True)
    ap.add_argument("--roots", required=True)
    ap.add_argument("--database", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    template = Template(args.template)
    y0, y1 = template.years()
    first, last = date(y0, 1, 1), date(y1, 12, 31)
    with open(args.database, encoding="utf-8") as f:
        database = json.load(f)
    entries = database["entries"]
    prefix = f"Future-{args.market}-"
    star = entries.get(prefix + "[*]")
    roots = [r.strip() for r in args.roots.split(",")]
    missing = [r for r in roots if prefix + r not in entries]
    if missing:
        raise SystemExit(f"no database entry {prefix}<root> for {missing}")
    shared = star.get("holidays", []) if star else []
    if shared:                                            # the other roots keep the holidays they had through "[*]"
        for key, entry in entries.items():
            if key.startswith(prefix) and key != prefix + "[*]" and key[len(prefix):] not in roots:
                own = {parse_day(x) for x in entry.get("holidays", [])} | {parse_day(x) for x in shared}
                entry["holidays"] = [format_day(d) for d in sorted(own)]
        star["holidays"] = []
        print(f"{prefix}[*]: its {len(shared)} holidays moved into the market's other roots; a root without an entry of "
              "its own has none now")

    wanted_by_zone = {}
    for root in roots:
        entry = entries[prefix + root]
        zone = ZoneInfo(entry["exchangeTimeZone"])
        if zone.key not in wanted_by_zone:
            wanted_by_zone[zone.key] = template.open_minutes(first, last, zone)
        wanted, week = wanted_by_zone[zone.key], week_minutes(entry)
        inside = lambda d: first <= d <= last
        holidays = {d for d in map(parse_day, entry.get("holidays", []) + shared) if not inside(d)}
        early = {parse_day(k): minutes(v) for k, v in entry.get("earlyCloses", {}).items() if not inside(parse_day(k))}
        late = {parse_day(k): minutes(v) for k, v in entry.get("lateOpens", {}).items() if not inside(parse_day(k))}
        d, bad = first, []
        while d <= last:
            regular, want = week[d.weekday()], wanted.get(d, set())
            holiday, e, o = day_rule(regular, want)
            if lean_minutes(regular, holiday, e, o) != want:
                bad.append(d)
            if holiday:
                holidays.add(d)
            if e is not None:
                early[d] = e
            if o is not None:
                late[d] = o
            d += DAY
        if bad:
            raise SystemExit(f"{root}: {len(bad)} days cannot be written as holiday / early close / late open, first "
                             f"{bad[:5]} - the weekly hours of the entry differ from the template '{template.name}'")
        entry["holidays"] = [format_day(x) for x in sorted(holidays)]
        entry["earlyCloses"] = {format_day(k): clock(v) for k, v in sorted(early.items())}
        entry["lateOpens"] = {format_day(k): clock(v) for k, v in sorted(late.items())}
        n = lambda s: sum(1 for x in s if inside(x))
        print(f"{prefix}{root}: {first}..{last} as '{template.name}': {n(holidays)} closed days, {n(early)} early closes, "
              f"{n(late)} late opens; every day agrees")
    out = Path(args.out)
    for path in [out] + ([out.with_name("market-hours.json")] if out.name == "market-hours-database.json" else []):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(database, f, indent=2)
            f.write("\n")
        print("written", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

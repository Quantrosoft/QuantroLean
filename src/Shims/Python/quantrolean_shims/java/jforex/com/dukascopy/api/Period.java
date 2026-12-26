/* MIT License
Copyright (c) 2026 Quantrosoft Pte. Ltd.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/
package com.dukascopy.api;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/** A size of bars: a number of units. */
public final class Period implements Comparable<Period>, java.io.Serializable {
    private static final List<Period> BASIC = new ArrayList<>();
    public static final Period TICK = basic("TICK", "Ticks", Unit.Millisecond, 0);
    public static final Period ONE_SEC = basic("ONE_SEC", "1 Sec", Unit.Second, 1);
    public static final Period TWO_SECS = basic("TWO_SECS", "2 Secs", Unit.Second, 2);
    public static final Period TEN_SECS = basic("TEN_SECS", "10 Secs", Unit.Second, 10);
    public static final Period TWENTY_SECS = basic("TWENTY_SECS", "20 Secs", Unit.Second, 20);
    public static final Period THIRTY_SECS = basic("THIRTY_SECS", "30 Secs", Unit.Second, 30);
    public static final Period ONE_MIN = basic("ONE_MIN", "1 Min", Unit.Minute, 1);
    public static final Period FIVE_MINS = basic("FIVE_MINS", "5 Mins", Unit.Minute, 5);
    public static final Period TEN_MINS = basic("TEN_MINS", "10 Mins", Unit.Minute, 10);
    public static final Period FIFTEEN_MINS = basic("FIFTEEN_MINS", "15 Mins", Unit.Minute, 15);
    public static final Period TWENTY_MINS = basic("TWENTY_MINS", "20 Mins", Unit.Minute, 20);
    public static final Period THIRTY_MINS = basic("THIRTY_MINS", "30 Mins", Unit.Minute, 30);
    public static final Period ONE_HOUR = basic("ONE_HOUR", "Hourly", Unit.Hour, 1);
    public static final Period FOUR_HOURS = basic("FOUR_HOURS", "4 Hours", Unit.Hour, 4);
    public static final Period DAILY = basic("DAILY", "Daily", Unit.Day, 1);
    public static final Period DAILY_SUNDAY_IN_MONDAY = basic("DAILY_SUNDAY_IN_MONDAY", "Daily (Sunday in Monday)", Unit.Day, 1);
    public static final Period DAILY_SKIP_SUNDAY = basic("DAILY_SKIP_SUNDAY", "Daily (skip Sunday)", Unit.Day, 1);
    public static final Period WEEKLY = basic("WEEKLY", "Weekly", Unit.Week, 1);
    public static final Period MONTHLY = basic("MONTHLY", "Monthly", Unit.Month, 1);
    public static final Period ONE_YEAR = basic("ONE_YEAR", "Yearly", Unit.Year, 1);
    public static final Period INFINITY = basic("INFINITY", "Infinity", Unit.Year, -1);
    public final Unit unit;
    public final int numOfUnits;
    public final long interval;
    private final String name;
    private final String text;

    private Period(String name, String text, Unit unit, int count) {
        this.name = name;
        this.text = text;
        this.unit = unit;
        numOfUnits = count;
        interval = count < 0 ? -1 : unit.getInterval() * count;
    }

    private static Period basic(String name, String text, Unit unit, int count) { Period p = new Period(name, text, unit, count); BASIC.add(p); return p; }

    public Unit getUnit() { return unit; }
    public int getNumOfUnits() { return numOfUnits; }
    public long getInterval() { return interval; }
    public JFTimeZone getJFTimeZone() { return null; }
    @Override public boolean equals(Object o) { return o instanceof Period p && p.unit == unit && p.numOfUnits == numOfUnits && (p.name == name || p.name == null || name == null); }
    @Override public int hashCode() { return Objects.hash(unit, numOfUnits); }
    @Override public Object clone() { return this; }
    @Override public int compareTo(Period o) { return Long.compare(interval < 0 ? Long.MAX_VALUE : interval, o.interval < 0 ? Long.MAX_VALUE : o.interval); }
    @Override public String toString() { return text; }
    public int ordinal() { return BASIC.indexOf(this); }
    public String name() { return name; }
    public static Period[] values() { return BASIC.toArray(new Period[0]); }
    public static Period[] valuesForIndicator() { return values(); }
    public static Period valueOf(String name) {
        for (Period p : BASIC) if (p.name.equals(name)) return p;
        throw new IllegalArgumentException("no period " + name);
    }
    public static Period valueOfToString(String s) { for (Period p : BASIC) if (p.text.equals(s) || p.name.equals(s)) return p; return null; }
    public boolean isSmallerThan(Period p) { return compareTo(p) < 0; }
    public static Period createCustomPeriod(Unit unit, int count) {
        for (Period p : BASIC) if (p.unit == unit && p.numOfUnits == count && count > 0) return p;
        Period c = new Period(null, count + " " + unit + "s", unit, count);
        for (Period p : BASIC) if (p.interval == c.interval && unit.getInterval() < Unit.Day.getInterval()) return p;
        return c;
    }
    public static Period createCustomPeriod(Unit unit, int count, JFTimeZone zone) { return createCustomPeriod(unit, count); }
    public static Period createCustomPeriod(String name, Unit unit, int count) { return createCustomPeriod(unit, count); }
    public static boolean isPeriodCompliant(Period p) { return p != null && (p.interval >= 86400000L || p.interval > 0 && 86400000L % p.interval == 0); }
    public static Period isPeriodBasic(Period p) { return BASIC.contains(p) ? p : null; }
    public static Period getBasicPeriodForCustom(Period p) { Period r = ONE_SEC; for (Period q : BASIC) if (q.interval > 0 && q.interval <= p.interval && p.interval % q.interval == 0) r = q; return r; }
    public static Period getCompliancyPeriod() { return DAILY; }
    public static Period noDailyFilterPeriod(Period p) { return p != null && p.unit == Unit.Day && p.numOfUnits == 1 ? DAILY : p; }
    public boolean isTickBasedPeriod() { return this == TICK; }
    public static boolean isTimeZoneValid(Unit unit, int count, JFTimeZone zone) { return true; }
    public static boolean isInfinity(Period p) { return p != null && p.numOfUnits < 0; }
    private Object readResolve() { return name == null ? this : valueOf(name); }
}

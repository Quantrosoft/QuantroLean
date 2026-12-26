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
package org.joda.time;

import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Date;

/** A moment in a time zone; without one it is UTC, the time of the data. */
public final class DateTime implements Comparable<DateTime>, java.io.Serializable {
    private final ZonedDateTime t;

    private DateTime(ZonedDateTime t) { this.t = t; }
    public DateTime() { this(qljava.Clock.instant().atZone(ZoneOffset.UTC)); }
    public DateTime(DateTimeZone z) { this(qljava.Clock.instant().atZone(z.zone)); }
    public DateTime(long ms) { this(Instant.ofEpochMilli(ms).atZone(ZoneOffset.UTC)); }
    public DateTime(long ms, DateTimeZone z) { this(Instant.ofEpochMilli(ms).atZone(z.zone)); }
    public DateTime(Object o) { this(of(o)); }
    private static ZonedDateTime of(Object o) {
        if (o == null) return qljava.Clock.instant().atZone(ZoneOffset.UTC);
        if (o instanceof DateTime d) return d.t;
        if (o instanceof Date d) return Instant.ofEpochMilli(d.getTime()).atZone(ZoneOffset.UTC);
        if (o instanceof java.util.Calendar c) return Instant.ofEpochMilli(c.getTimeInMillis()).atZone(c.getTimeZone().toZoneId());
        if (o instanceof Long n) return Instant.ofEpochMilli(n).atZone(ZoneOffset.UTC);
        String s = o.toString();
        return s.length() <= 10 ? java.time.LocalDate.parse(s).atStartOfDay(ZoneOffset.UTC) : s.endsWith("Z") || s.lastIndexOf('+') > 10 ? ZonedDateTime.parse(s) : java.time.LocalDateTime.parse(s).atZone(ZoneOffset.UTC);
    }
    public DateTime(int y, int m, int d, int h, int min) { this(y, m, d, h, min, 0, 0, DateTimeZone.UTC); }
    public DateTime(int y, int m, int d, int h, int min, DateTimeZone z) { this(y, m, d, h, min, 0, 0, z); }
    public DateTime(int y, int m, int d, int h, int min, int s) { this(y, m, d, h, min, s, 0, DateTimeZone.UTC); }
    public DateTime(int y, int m, int d, int h, int min, int s, int ms) { this(y, m, d, h, min, s, ms, DateTimeZone.UTC); }
    public DateTime(int y, int m, int d, int h, int min, int s, int ms, DateTimeZone z) { this(ZonedDateTime.of(y, m, d, h, min, s, ms * 1000000, z.zone)); }
    public static DateTime now() { return new DateTime(); }

    public long getMillis() { return t.toInstant().toEpochMilli(); }
    public int getYear() { return t.getYear(); }
    public int getMonthOfYear() { return t.getMonthValue(); }
    public int getDayOfMonth() { return t.getDayOfMonth(); }
    public int getDayOfYear() { return t.getDayOfYear(); }
    public int getDayOfWeek() { return t.getDayOfWeek().getValue(); }
    public int getWeekOfWeekyear() { return t.get(java.time.temporal.IsoFields.WEEK_OF_WEEK_BASED_YEAR); }
    public int getHourOfDay() { return t.getHour(); }
    public int getMinuteOfHour() { return t.getMinute(); }
    public int getMinuteOfDay() { return 60 * t.getHour() + t.getMinute(); }
    public int getSecondOfMinute() { return t.getSecond(); }
    public int getMillisOfSecond() { return t.getNano() / 1000000; }
    public DateTime plusYears(int n) { return new DateTime(t.plusYears(n)); }
    public DateTime plusMonths(int n) { return new DateTime(t.plusMonths(n)); }
    public DateTime plusWeeks(int n) { return new DateTime(t.plusWeeks(n)); }
    public DateTime plusDays(int n) { return new DateTime(t.plusDays(n)); }
    public DateTime plusHours(int n) { return new DateTime(t.plusHours(n)); }
    public DateTime plusMinutes(int n) { return new DateTime(t.plusMinutes(n)); }
    public DateTime plusSeconds(int n) { return new DateTime(t.plusSeconds(n)); }
    public DateTime plus(long ms) { return new DateTime(t.plusNanos(ms * 1000000)); }
    public DateTime minusYears(int n) { return plusYears(-n); }
    public DateTime minusMonths(int n) { return plusMonths(-n); }
    public DateTime minusWeeks(int n) { return plusWeeks(-n); }
    public DateTime minusDays(int n) { return plusDays(-n); }
    public DateTime minusHours(int n) { return plusHours(-n); }
    public DateTime minusMinutes(int n) { return plusMinutes(-n); }
    public DateTime minusSeconds(int n) { return plusSeconds(-n); }
    public DateTime withTime(int h, int min, int s, int ms) { return new DateTime(t.with(java.time.LocalTime.of(h, min, s, ms * 1000000))); }
    public DateTime withTimeAtStartOfDay() { return new DateTime(t.toLocalDate().atStartOfDay(t.getZone())); }
    public DateTime withHourOfDay(int n) { return new DateTime(t.withHour(n)); }
    public DateTime withMinuteOfHour(int n) { return new DateTime(t.withMinute(n)); }
    public DateTime withSecondOfMinute(int n) { return new DateTime(t.withSecond(n)); }
    public DateTime withMillisOfSecond(int n) { return new DateTime(t.withNano(n * 1000000)); }
    public DateTime withDayOfWeek(int n) { return new DateTime(t.with(java.time.DayOfWeek.of(n))); }
    public DateTime withDayOfMonth(int n) { return new DateTime(t.withDayOfMonth(n)); }
    public DateTime withZone(DateTimeZone z) { return new DateTime(t.withZoneSameInstant(z.zone)); }
    public DateTimeZone getZone() { ZoneId z = t.getZone(); return DateTimeZone.forID(z.getId()); }
    public boolean isBefore(DateTime o) { return compareTo(o) < 0; }
    public boolean isAfter(DateTime o) { return compareTo(o) > 0; }
    public boolean isEqual(DateTime o) { return compareTo(o) == 0; }
    public Date toDate() { return new Date(getMillis()); }
    public DateTime toDateTime() { return this; }
    public String toString(String pattern) { return t.format(DateTimeFormatter.ofPattern(pattern)); }
    @Override public String toString() { return t.format(DateTimeFormatter.ISO_OFFSET_DATE_TIME); }
    @Override public int compareTo(DateTime o) { return Long.compare(getMillis(), o.getMillis()); }
    @Override public int hashCode() { return Long.hashCode(getMillis()); }
    @Override public boolean equals(Object o) { return o instanceof DateTime d && d.t.equals(t); }
}

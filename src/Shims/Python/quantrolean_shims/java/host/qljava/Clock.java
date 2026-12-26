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
package qljava;

import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.Calendar;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/** The time of the data. The runner writes these calls into the copy of a program where it asks the machine for the time; the machine's time zone is
    the one the runner starts it with. */
public final class Clock {
    private static volatile long now;
    private Clock() { }
    public static void set(long ms) { now = ms; }
    public static long millis() { return now; }
    public static long nanos() { return now * 1000000L; }
    public static Instant instant() { return Instant.ofEpochMilli(now); }
    public static Date date() { return new Date(now); }
    public static ZonedDateTime zoned(ZoneId z) { return instant().atZone(z); }
    public static ZonedDateTime zoned() { return zoned(ZoneId.systemDefault()); }
    public static LocalDateTime dateTime(ZoneId z) { return zoned(z).toLocalDateTime(); }
    public static LocalDateTime dateTime() { return dateTime(ZoneId.systemDefault()); }
    public static LocalDate day(ZoneId z) { return zoned(z).toLocalDate(); }
    public static LocalDate day() { return day(ZoneId.systemDefault()); }
    public static LocalTime time(ZoneId z) { return zoned(z).toLocalTime(); }
    public static LocalTime time() { return time(ZoneId.systemDefault()); }
    public static Calendar calendar(TimeZone z) { Calendar c = Calendar.getInstance(z); c.setTimeInMillis(now); return c; }
    public static Calendar calendar(TimeZone z, Locale l) { return calendar(z); }
    public static Calendar calendar() { return calendar(TimeZone.getDefault()); }
}

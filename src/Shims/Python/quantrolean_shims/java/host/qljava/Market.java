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

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.DoubleBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.DayOfWeek;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;

/** The minutes of one market and its calendar: a trading day starts at 17:00 New York for currencies, at 18:00 for metals and indices,
    at 00:00 UTC for coins and at midnight New York for shares. */
public final class Market {
    public static final ZoneId NEW_YORK = ZoneId.of("America/New_York");
    public final String name;
    public final String kind;
    public final double tick;
    public final long[] t;
    public final double[] o;
    public final double[] h;
    public final double[] l;
    public final double[] c;
    public final double[] v;
    private final ZoneId zone;
    private final int hour;
    private long from;
    private long to;

    /** the file holds time (ms), open, high, low, close and volume one behind the other, little endian */
    public Market(String name, String kind, double tick, Path file) throws IOException {
        this.name = name;
        this.kind = kind;
        this.tick = tick;
        DoubleBuffer b = ByteBuffer.wrap(Files.readAllBytes(file)).order(ByteOrder.LITTLE_ENDIAN).asDoubleBuffer();
        int n = b.remaining() / 6;
        double[] times = column(b, n);
        t = new long[n];
        for (int i = 0; i < n; i++) t[i] = (long) times[i];
        o = column(b, n);
        h = column(b, n);
        l = column(b, n);
        c = column(b, n);
        v = column(b, n);
        zone = zone(kind);
        hour = hour(kind);
    }

    /** the calendar alone, for a layer that reads its quotes itself */
    public Market(String name, String kind, double tick, long[] t) {
        this.name = name;
        this.kind = kind;
        this.tick = tick;
        this.t = t;
        o = h = l = c = v = null;
        zone = zone(kind);
        hour = hour(kind);
    }

    private static ZoneId zone(String kind) { return kind.equals("coin") ? ZoneId.of("UTC") : NEW_YORK; }
    private static int hour(String kind) { return switch (kind) { case "fx" -> 17; case "metal", "index" -> 18; default -> 0; }; }

    private static double[] column(DoubleBuffer b, int n) { double[] x = new double[n]; b.get(x); return x; }

    private long at(LocalDate d) { return d.atTime(hour, 0).atZone(zone).toInstant().toEpochMilli(); }

    private void find(long ms) {
        if (from <= ms && ms < to) return;
        LocalDate d = Instant.ofEpochMilli(ms).atZone(zone).toLocalDate();
        long s = at(d);
        if (ms < s) { d = d.minusDays(1); s = at(d); }
        from = s;
        to = at(d.plusDays(1));
    }

    public long dayStart(long ms) { find(ms); return from; }
    public long dayEnd(long ms) { find(ms); return to; }

    /** the date a trading day is called by: the one it ends on */
    public LocalDate dateOf(long ms) { find(ms); return Instant.ofEpochMilli(to - 1).atZone(zone).toLocalDate(); }

    /** start of the trading day called d */
    public long startOf(LocalDate d) { return at(hour == 0 ? d : d.minusDays(1)); }

    public long weekStart(long ms) { LocalDate d = dateOf(ms); return startOf(d.minusDays(d.getDayOfWeek().getValue() - 1)); }

    /** the hours of the New York stock exchange on the day of ms; currencies and coins have no others than their own */
    public long[] regular(long ms) {
        if (hour == 17 || kind.equals("coin")) return new long[] {dayStart(ms), dayEnd(ms)};
        LocalDate d = dateOf(ms);
        return new long[] {d.atTime(9, 30).atZone(NEW_YORK).toInstant().toEpochMilli(), d.atTime(16, 0).atZone(NEW_YORK).toInstant().toEpochMilli()};
    }

    public boolean open(long ms, boolean regular) {
        DayOfWeek w = dateOf(ms).getDayOfWeek();
        if (!kind.equals("coin") && (w == DayOfWeek.SATURDAY || w == DayOfWeek.SUNDAY)) return false;
        long[] r = regular(ms);
        return !regular || r[0] <= ms && ms < r[1];
    }

    /** {start, end} of the bar that holds ms: size in milliseconds below a day, else -1 day, -7 week, -30 month, -365 year */
    public long[] bar(long ms, long size) {
        if (size > 0) {
            long base = size % 3600000L == 0 ? dayStart(ms) : 0, s = ms - Math.floorMod(ms - base, size);
            return new long[] {s, base == 0 ? s + size : Math.min(s + size, to)};
        }
        if (size == -7) { long s = weekStart(ms); return new long[] {s, startOf(dateOf(ms).minusDays(dateOf(ms).getDayOfWeek().getValue() - 1).plusDays(7))}; }
        if (size == -30) { LocalDate d = dateOf(ms).withDayOfMonth(1); return new long[] {startOf(d), startOf(d.plusMonths(1))}; }
        if (size == -365) { LocalDate d = dateOf(ms).withDayOfYear(1); return new long[] {startOf(d), startOf(d.plusYears(1))}; }
        return new long[] {dayStart(ms), dayEnd(ms)};
    }

    /** the first minute at or after ms */
    public int index(long ms) {
        int a = java.util.Arrays.binarySearch(t, ms);
        return a >= 0 ? a : -a - 1;
    }
}

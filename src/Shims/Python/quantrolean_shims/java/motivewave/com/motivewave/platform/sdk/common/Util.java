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
package com.motivewave.platform.sdk.common;

import java.awt.Color;
import java.awt.Font;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collection;
import java.util.List;
import java.util.Objects;
import java.util.TimeZone;

/** Helpers studies call: extremes, rounding, times and moving averages over a whole series. */
public class Util {
    public static final int SECONDS_IN_MINUTE = 60;
    public static final int SECONDS_IN_HOUR = 3600;
    public static final int SECONDS_IN_DAY = 86400;
    public static final int SECONDS_IN_WEEK = 604800;
    public static final long MILLIS_IN_MINUTE = 60000L;
    public static final long MILLIS_IN_HOUR = 3600000L;
    public static final long MILLIS_IN_DAY = 86400000L;
    public static final long MILLIS_IN_WEEK = 604800000L;
    public static final long MILLIS_IN_MONTH = 2592000000L;
    public static final long MILLIS_IN_YEAR = 31536000000L;
    private static final TimeZone NEW_YORK = TimeZone.getTimeZone("America/New_York");
    public static double min(double... x) { double m = x[0]; for (double v : x) m = Math.min(m, v); return m; }
    public static double max(double... x) { double m = x[0]; for (double v : x) m = Math.max(m, v); return m; }
    public static double max(double a, double b) { return Math.max(a, b); }
    public static int max(int a, int b) { return Math.max(a, b); }
    public static float minFloat(float... x) { float m = x[0]; for (float v : x) m = Math.min(m, v); return m; }
    public static float maxFloat(float... x) { float m = x[0]; for (float v : x) m = Math.max(m, v); return m; }
    public static int minInt(int... x) { int m = x[0]; for (int v : x) m = Math.min(m, v); return m; }
    public static int maxInt(int... x) { int m = x[0]; for (int v : x) m = Math.max(m, v); return m; }
    public static long minLong(long... x) { long m = x[0]; for (long v : x) m = Math.min(m, v); return m; }
    public static long maxLong(long... x) { long m = x[0]; for (long v : x) m = Math.max(m, v); return m; }
    public static Double maxDouble(Double... x) { Double m = null; for (Double v : x) if (v != null && (m == null || v > m)) m = v; return m; }
    public static Double minDouble(Double... x) { Double m = null; for (Double v : x) if (v != null && (m == null || v < m)) m = v; return m; }
    @SafeVarargs public static <T> List<T> list(T... x) { return new ArrayList<>(Arrays.asList(x)); }
    public static <T> T first(List<T> x) { return x == null || x.isEmpty() ? null : x.get(0); }
    public static <T> T last(List<T> x) { return x == null || x.isEmpty() ? null : x.get(x.size() - 1); }
    public static boolean compare(Object a, Object b) { return Objects.equals(a, b); }
    public static boolean in(Object o, Object... list) { return Arrays.asList(list).contains(o); }
    public static boolean in(String s, String... list) { return Arrays.asList(list).contains(s); }
    public static boolean isEmpty(Object o) { return o == null || o instanceof String s && s.isEmpty() || o instanceof Collection<?> c && c.isEmpty(); }
    public static double round(double v, int places) { return Double.isNaN(v) || Double.isInfinite(v) ? v : BigDecimal.valueOf(v).setScale(places, RoundingMode.HALF_UP).doubleValue(); }
    public static double round(double v, double step) { return Math.rint(v / step) * step; }
    public static float round(float v, int places) { return (float) round((double) v, places); }
    public static float round(float v, float step) { return (float) round((double) v, (double) step); }
    public static double roundDouble(double v, int places) { return round(v, places); }
    public static int toInt(Object v) { return v instanceof Number n ? n.intValue() : 0; }
    public static double toDouble(Object v) { return toDouble(v, 0); }
    public static double toDouble(Object v, double def) { return v instanceof Number n ? n.doubleValue() : def; }
    public static double toDouble(String v) { return Double.parseDouble(v); }
    public static String formatDouble(double v, int places) { return String.format(java.util.Locale.ROOT, "%." + places + "f", v); }
    public static String formatMK(double v) { return formatDouble(v, 0); }
    public static String formatMMDDYYYY(long t) { return time(t, NEW_YORK, "MM/dd/yyyy"); }
    public static String formatMMDDYYYY(long t, TimeZone z) { return time(t, z, "MM/dd/yyyy"); }
    public static String formatMMDDYYYYHHMM(long t) { return time(t, NEW_YORK, "MM/dd/yyyy HH:mm"); }
    public static String formatMMDDYYYYHHMM(long t, TimeZone z) { return time(t, z, "MM/dd/yyyy HH:mm"); }
    public static String formatMMDDYYYYHHMMSS(long t) { return time(t, NEW_YORK, "MM/dd/yyyy HH:mm:ss"); }
    public static String formatYYYYMMMDDHHSSMMM(long t) { return time(t, NEW_YORK, "yyyy-MM-dd HH:mm:ss.SSS"); }
    public static String formatYYYYMMMDDHHSSMMM(long t, TimeZone z) { return time(t, z, "yyyy-MM-dd HH:mm:ss.SSS"); }
    private static String time(long t, TimeZone z, String pattern) { return Instant.ofEpochMilli(t).atZone(z.toZoneId()).format(DateTimeFormatter.ofPattern(pattern)); }
    public static long roundMinutes(long t, int minutes) { return t - Math.floorMod(t, minutes * MILLIS_IN_MINUTE); }
    public static long roundHour(long t) { return roundMinutes(t, 60); }
    public static long getMidnight(long t) { return getMidnight(t, NEW_YORK); }
    public static long getMidnight(long t, TimeZone z) { return Instant.ofEpochMilli(t).atZone(z.toZoneId()).toLocalDate().atStartOfDay(z.toZoneId()).toInstant().toEpochMilli(); }
    public static long getMidnight(Calendar c, long t) { return getMidnight(t, c.getTimeZone()); }
    public static long getMidnightEST(long t) { return getMidnight(t, NEW_YORK); }
    public static long getMidnightGMT(long t) { return getMidnight(t, TimeZone.getTimeZone("GMT")); }
    public static long getNextDayMidnight(long t) { return getNextDayMidnight(t, NEW_YORK); }
    public static long getNextDayMidnight(long t, TimeZone z) { return Instant.ofEpochMilli(t).atZone(z.toZoneId()).toLocalDate().plusDays(1).atStartOfDay(z.toZoneId()).toInstant().toEpochMilli(); }
    public static long getStartOfBar(long start, long end, Instrument i, BarSize b, boolean rth) {
        if (!b.isIntraday()) return switch (b.getIntervalType()) {
            case WEEK -> i.getStartOfWeek(start, rth);
            case MONTH -> begin(start, i, rth, 1, 0);
            case YEAR -> begin(start, i, rth, 2, 0);
            default -> i.getStartOfDay(start, rth);
        };
        long day = b.getSizeMillis() % MILLIS_IN_HOUR == 0 ? i.getStartOfDay(start, rth) : 0;
        return start - Math.floorMod(start - day, b.getSizeMillis());
    }
    public static long getEndOfBar(long start, long end, Instrument i, BarSize b, boolean rth) {
        long s = getStartOfBar(start, end, i, b, rth);
        return b.isIntraday() ? s + b.getSizeMillis() : switch (b.getIntervalType()) {
            case WEEK -> s + MILLIS_IN_WEEK;
            case MONTH -> begin(start, i, rth, 1, 1);
            case YEAR -> begin(start, i, rth, 2, 1);
            default -> i.getEndOfDay(start, rth);
        };
    }
    /** the start of the trading day that opens the month (1) or year (2) of t, `more` of them later */
    private static long begin(long t, Instrument i, boolean rth, int unit, int more) {
        ZonedDateTime d = Instant.ofEpochMilli(i.getEndOfDay(t, rth) - 1).atZone(i.getTimeZone().toZoneId());
        LocalDate first = unit == 1 ? d.toLocalDate().withDayOfMonth(1).plusMonths(more) : d.toLocalDate().withDayOfYear(1).plusYears(more);
        return i.getStartOfDay(first.atTime(12, 0).atZone(d.getZone()).toInstant().toEpochMilli(), rth);
    }
    public static long getStartOfNextDay(long t, Instrument i, boolean rth) { return i.getStartOfDay(i.getEndOfDay(t, false) + 1, rth); }
    public static long getStartOfPrevDay(long t, Instrument i, boolean rth) { return i.getStartOfDay(i.getStartOfDay(t, false) - 1, rth); }
    public static long getStartOfNextWeek(long t, Instrument i, boolean rth) { return i.getStartOfWeek(t + MILLIS_IN_WEEK, rth); }
    public static long getStartOfPrevWeek(long t, Instrument i, boolean rth) { return i.getStartOfWeek(t - MILLIS_IN_WEEK, rth); }
    public static long getStartOfNextMonth(long t, Instrument i, boolean rth) { return begin(t, i, rth, 1, 1); }
    public static long getStartOfPrevMonth(long t, Instrument i, boolean rth) { return begin(t, i, rth, 1, -1); }
    public static long getStartOfNextYear(long t, Instrument i, boolean rth) { return begin(t, i, rth, 2, 1); }
    public static long getStartOfPrevYear(long t, Instrument i, boolean rth) { return begin(t, i, rth, 2, -1); }
    public static void calcLatestMA(DataContext ctx, Enums.MAMethod m, Object input, int period, int shift, Object key, boolean fill) { calcMAAt(ctx.getDataSeries().size() - 1, ctx, m, input, period, shift, key); }
    public static void calcSeriesMA(DataContext ctx, Enums.MAMethod m, Object input, int period, int shift, Object key, boolean fill) { calcSeriesMA(ctx, m, input, period, shift, key, fill, true); }
    public static void calcSeriesMA(DataContext ctx, Enums.MAMethod m, Object input, int period, int shift, Object key, boolean fill, boolean unfinished) {
        DataSeries s = ctx.getDataSeries();
        for (int i = 0; i < s.size(); i++) if (unfinished || s.isBarComplete(i)) calcMAAt(i, ctx, m, input, period, shift, key);
    }
    public static void calcMAAt(int index, DataContext ctx, Enums.MAMethod m, Object input, int period, int shift, Object key) {
        DataSeries s = ctx.getDataSeries();
        Double v = s.ma(m, index, period, input);
        if (v != null && index + shift >= 0 && index + shift < s.size()) s.setDouble(index + shift, key, v);
    }
    public static void schedule(Runnable r) { r.run(); }
    public static Color awtColor(int r, int g, int b) { return new Color(r, g, b); }
    public static Color awtColor(int r, int g, int b, int a) { return new Color(r, g, b, a); }
    public static Color adjustColor(Color c, double f) { return c; }
    public static Color getAlphaFill(Color c) { return c; }
    public static Color getAlphaFill(Color c, int a) { return c; }
    public static Color fromHex(String s) { return Color.decode(s.startsWith("#") ? s : "#" + s); }
    public static int strWidth(String s, Font f) { return 7 * s.length(); }
    public static double slope(double x0, double y0, double x1, double y1) { return (y1 - y0) / (x1 - x0); }
}

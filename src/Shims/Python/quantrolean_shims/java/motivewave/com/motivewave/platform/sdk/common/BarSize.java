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

/** The length of a bar. Only bars of time are made; the others can be named and compared. */
public final class BarSize implements Comparable<BarSize> {
    private final Enums.BarSizeType type;
    private final Enums.IntervalType unit;
    private final int interval;
    private BarSize(Enums.BarSizeType type, Enums.IntervalType unit, int interval) { this.type = type; this.unit = unit; this.interval = interval; }
    public static BarSize getBarSize(int minutes) { return minutes % 1440 == 0 && minutes > 0 ? day(minutes / 1440) : minute(minutes); }
    public static BarSize getBarSize(Enums.BarSizeType type, int interval) { return type == Enums.BarSizeType.LINEAR ? getBarSize(interval) : new BarSize(type, Enums.IntervalType.POINT, interval); }
    public static BarSize getBarSize(Enums.BarSizeType type, int interval, boolean points) { return getBarSize(type, interval); }
    public static BarSize getBarSize(Enums.BarSizeType type, Enums.IntervalType unit, int interval) { return new BarSize(type, unit, interval); }
    public static BarSize getBarSize(Enums.BarSizeType type, Enums.IntervalType unit, int interval, boolean points) { return new BarSize(type, unit, interval); }
    public static BarSize second(int n) { return new BarSize(Enums.BarSizeType.LINEAR, Enums.IntervalType.SECOND, n); }
    public static BarSize minute(int n) { return new BarSize(Enums.BarSizeType.LINEAR, Enums.IntervalType.MINUTE, n); }
    public static BarSize hour(int n) { return minute(60 * n); }
    public static BarSize day(int n) { return new BarSize(Enums.BarSizeType.LINEAR, Enums.IntervalType.DAY, n); }
    public static BarSize week(int n) { return new BarSize(Enums.BarSizeType.LINEAR, Enums.IntervalType.WEEK, n); }
    public static BarSize month(int n) { return new BarSize(Enums.BarSizeType.LINEAR, Enums.IntervalType.MONTH, n); }
    public static BarSize year(int n) { return new BarSize(Enums.BarSizeType.LINEAR, Enums.IntervalType.YEAR, n); }
    public Enums.BarSizeType getType() { return type; }
    public Enums.IntervalType getIntervalType() { return unit; }
    public int getInterval() { return interval; }
    public int getIntervalMinutes() { return (int) (getSizeMillis() / 60000L); }
    public int getIntervalSeconds() { return (int) (getSizeMillis() / 1000L); }
    public long getIntervalMillis() { return getSizeMillis(); }
    public long getSizeMillis() {
        long day = 86400000L;
        return interval * switch (unit) {
            case YEAR -> 365 * day;
            case MONTH -> 30 * day;
            case WEEK -> 7 * day;
            case DAY -> day;
            case HOUR -> 3600000L;
            case MINUTE -> 60000L;
            case SECOND -> 1000L;
            default -> 1L;
        };
    }
    public boolean isLinear() { return type == Enums.BarSizeType.LINEAR; }
    public boolean isFixedSize() { return isLinear(); }
    public boolean isIntraday() { return !isLinear() || getSizeMillis() < 86400000L; }
    public boolean isRenko() { return type == Enums.BarSizeType.RENKO; }
    public boolean isRange() { return type == Enums.BarSizeType.RANGE; }
    public boolean isTick() { return type == Enums.BarSizeType.TICK; }
    public String getKey() { return type + ":" + unit + ":" + interval; }
    public String getName() { return interval + " " + unit.name().toLowerCase(); }
    public String getShortName() { return interval + unit.name().substring(0, 1).toLowerCase(); }
    @Override public String toString() { return getName(); }
    @Override public int compareTo(BarSize b) { return Long.compare(getSizeMillis(), b.getSizeMillis()); }
    @Override public boolean equals(Object o) { return o instanceof BarSize b && b.type == type && b.getSizeMillis() == getSizeMillis(); }
    @Override public int hashCode() { return type.hashCode() * 31 + Long.hashCode(getSizeMillis()); }
}

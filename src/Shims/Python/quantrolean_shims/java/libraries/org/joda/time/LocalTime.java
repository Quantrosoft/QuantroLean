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

/** A time of day without a date and a zone. */
public final class LocalTime implements Comparable<LocalTime>, java.io.Serializable {
    private final java.time.LocalTime t;

    private LocalTime(java.time.LocalTime t) { this.t = t; }
    public LocalTime() { this(qljava.Clock.instant().atZone(java.time.ZoneOffset.UTC).toLocalTime()); }
    public LocalTime(int h, int min) { this(java.time.LocalTime.of(h, min)); }
    public LocalTime(int h, int min, int s) { this(java.time.LocalTime.of(h, min, s)); }
    public LocalTime(int h, int min, int s, int ms) { this(java.time.LocalTime.of(h, min, s, ms * 1000000)); }

    /** "8", "8:00", "08:00:30" and "08:00:30.250": one digit is enough for the hour. */
    public static LocalTime parse(String text) {
        String[] p = text.trim().split(":");
        if (p.length > 3) throw new IllegalArgumentException("Invalid format: \"" + text + "\"");
        try {
            double s = p.length > 2 ? Double.parseDouble(p[2]) : 0;
            return new LocalTime(Integer.parseInt(p[0]), p.length > 1 ? Integer.parseInt(p[1]) : 0, (int) s, (int) Math.round(1000 * (s - (int) s)));
        } catch (NumberFormatException e) {
            throw new IllegalArgumentException("Invalid format: \"" + text + "\"", e);
        }
    }

    public int getHourOfDay() { return t.getHour(); }
    public int getMinuteOfHour() { return t.getMinute(); }
    public int getSecondOfMinute() { return t.getSecond(); }
    public int getMillisOfSecond() { return t.getNano() / 1000000; }
    public int getMillisOfDay() { return (int) (t.toNanoOfDay() / 1000000); }
    public LocalTime plusHours(int n) { return new LocalTime(t.plusHours(n)); }
    public LocalTime plusMinutes(int n) { return new LocalTime(t.plusMinutes(n)); }
    public LocalTime plusSeconds(int n) { return new LocalTime(t.plusSeconds(n)); }
    public LocalTime minusHours(int n) { return plusHours(-n); }
    public LocalTime minusMinutes(int n) { return plusMinutes(-n); }
    public LocalTime minusSeconds(int n) { return plusSeconds(-n); }
    public boolean isBefore(LocalTime o) { return compareTo(o) < 0; }
    public boolean isAfter(LocalTime o) { return compareTo(o) > 0; }
    public boolean isEqual(LocalTime o) { return compareTo(o) == 0; }
    public String toString(String pattern) { return t.format(java.time.format.DateTimeFormatter.ofPattern(pattern)); }
    @Override public String toString() { return t.format(java.time.format.DateTimeFormatter.ofPattern("HH:mm:ss.SSS")); }
    @Override public int compareTo(LocalTime o) { return t.compareTo(o.t); }
    @Override public int hashCode() { return t.hashCode(); }
    @Override public boolean equals(Object o) { return o instanceof LocalTime d && d.t.equals(t); }
}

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

import java.time.ZoneId;
import java.time.ZoneOffset;

/** A time zone by its name. */
public final class DateTimeZone {
    public static final DateTimeZone UTC = new DateTimeZone(ZoneOffset.UTC);
    final ZoneId zone;

    private DateTimeZone(ZoneId zone) { this.zone = zone; }

    public static DateTimeZone forID(String id) { return new DateTimeZone(ZoneId.of(id)); }
    public static DateTimeZone forTimeZone(java.util.TimeZone z) { return new DateTimeZone(z.toZoneId()); }
    public static DateTimeZone forOffsetHours(int h) { return new DateTimeZone(ZoneOffset.ofHours(h)); }
    public static DateTimeZone getDefault() { return UTC; }
    public String getID() { return zone.getId(); }
    @Override public String toString() { return getID(); }
}

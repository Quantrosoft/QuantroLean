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
package com.dukascopy.api.util;

import java.text.ParseException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.TimeZone;

/** Times as text, in GMT. */
public class DateUtils {
    public static final TimeZone GMT_TIME_ZONE = TimeZone.getTimeZone("GMT");

    private static SimpleDateFormat of(String s) { SimpleDateFormat f = new SimpleDateFormat(s); f.setTimeZone(GMT_TIME_ZONE); return f; }
    public static String format(long time) { return of("yyyy-MM-dd HH:mm:ss.SSS").format(new Date(time)); }
    public static String format(Object o) { return o instanceof Number n ? format(n.longValue()) : String.valueOf(o); }
    public static String formatToSeconds(long time) { return of("yyyy-MM-dd HH:mm:ss").format(new Date(time)); }
    public static String formatToSeconds(Object o) { return o instanceof Number n ? formatToSeconds(n.longValue()) : String.valueOf(o); }
    public static long parse(String s) throws ParseException { return of("yyyy-MM-dd HH:mm:ss.SSS").parse(s).getTime(); }
    public static long parseAsSeconds(String s) throws ParseException { return of("yyyy-MM-dd HH:mm:ss").parse(s).getTime(); }
}

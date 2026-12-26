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
package org.apache.commons.lang3;

/** Small helps with text. */
public final class StringUtils {
    public static final String EMPTY = "";

    private StringUtils() { }

    public static boolean isEmpty(CharSequence s) { return s == null || s.length() == 0; }
    public static boolean isNotEmpty(CharSequence s) { return !isEmpty(s); }
    public static boolean isBlank(CharSequence s) { return s == null || s.toString().isBlank(); }
    public static boolean isNotBlank(CharSequence s) { return !isBlank(s); }
    public static boolean contains(CharSequence s, CharSequence x) { return s != null && x != null && s.toString().contains(x); }
    public static boolean startsWith(CharSequence s, CharSequence x) { return s != null && x != null && s.toString().startsWith(x.toString()); }
    public static boolean equals(CharSequence s, CharSequence x) { return s == null ? x == null : x != null && s.toString().equals(x.toString()); }
    public static String defaultString(String s) { return s == null ? "" : s; }
    public static String removeStart(String s, String x) { return startsWith(s, x) ? s.substring(x.length()) : s; }
    public static String substringBefore(String s, String x) { int k = s.indexOf(x); return k < 0 ? s : s.substring(0, k); }
    public static String substringAfter(String s, String x) { int k = s.indexOf(x); return k < 0 ? "" : s.substring(k + x.length()); }
    public static String[] split(String s, char c) { return split(s, String.valueOf(c)); }
    public static String[] split(String s, String any) { java.util.StringTokenizer t = new java.util.StringTokenizer(s, any); String[] r = new String[t.countTokens()]; for (int i = 0; i < r.length; i++) r[i] = t.nextToken(); return r; }
    public static String join(Object[] a, String by) { return join(java.util.Arrays.asList(a), by); }
    public static String join(Iterable<?> a, String by) { StringBuilder b = new StringBuilder(); for (Object o : a) b.append(b.length() == 0 ? "" : by).append(o); return b.toString(); }
}

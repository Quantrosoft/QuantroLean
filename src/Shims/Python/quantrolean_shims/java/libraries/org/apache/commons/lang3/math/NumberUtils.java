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
package org.apache.commons.lang3.math;

public final class NumberUtils {
    private NumberUtils() { }

    public static double max(double... a) { double m = a[0]; for (double x : a) m = Math.max(m, x); return m; }
    public static double min(double... a) { double m = a[0]; for (double x : a) m = Math.min(m, x); return m; }
    public static int max(int... a) { int m = a[0]; for (int x : a) m = Math.max(m, x); return m; }
    public static int min(int... a) { int m = a[0]; for (int x : a) m = Math.min(m, x); return m; }
    public static int toInt(String s, int other) { try { return Integer.parseInt(s); } catch (NumberFormatException e) { return other; } }
}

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

import java.util.Arrays;

/** Small helps with arrays. */
public final class ArrayUtils {
    public static final String[] EMPTY_STRING_ARRAY = {};

    private ArrayUtils() { }

    public static double[] clone(double[] a) { return a == null ? null : a.clone(); }
    public static int[] clone(int[] a) { return a == null ? null : a.clone(); }
    public static <T> T[] clone(T[] a) { return a == null ? null : a.clone(); }
    public static void reverse(double[] a) { for (int i = 0, k = a.length - 1; i < k; i++, k--) { double x = a[i]; a[i] = a[k]; a[k] = x; } }
    public static void reverse(int[] a) { for (int i = 0, k = a.length - 1; i < k; i++, k--) { int x = a[i]; a[i] = a[k]; a[k] = x; } }
    public static void reverse(Object[] a) { for (int i = 0, k = a.length - 1; i < k; i++, k--) { Object x = a[i]; a[i] = a[k]; a[k] = x; } }
    public static int indexOf(double[] a, double x) { for (int i = 0; i < a.length; i++) if (a[i] == x) return i; return -1; }
    public static int indexOf(int[] a, int x) { for (int i = 0; i < a.length; i++) if (a[i] == x) return i; return -1; }
    public static int indexOf(Object[] a, Object x) { return Arrays.asList(a).indexOf(x); }
    public static boolean contains(Object[] a, Object x) { return indexOf(a, x) >= 0; }
    public static Double[] toObject(double[] a) { Double[] r = new Double[a.length]; for (int i = 0; i < r.length; i++) r[i] = a[i]; return r; }
    public static Integer[] toObject(int[] a) { Integer[] r = new Integer[a.length]; for (int i = 0; i < r.length; i++) r[i] = a[i]; return r; }
    public static double[] toPrimitive(Double[] a) { double[] r = new double[a.length]; for (int i = 0; i < r.length; i++) r[i] = a[i]; return r; }
    public static int[] toPrimitive(Integer[] a) { int[] r = new int[a.length]; for (int i = 0; i < r.length; i++) r[i] = a[i]; return r; }
    @SafeVarargs public static <T> T[] addAll(T[] a, T... b) { T[] r = Arrays.copyOf(a, a.length + b.length); System.arraycopy(b, 0, r, a.length, b.length); return r; }
    public static double[] addAll(double[] a, double... b) { double[] r = Arrays.copyOf(a, a.length + b.length); System.arraycopy(b, 0, r, a.length, b.length); return r; }
    public static double[] subarray(double[] a, int from, int to) { return Arrays.copyOfRange(a, from, to); }
}

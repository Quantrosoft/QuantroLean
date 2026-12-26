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
package com.google.common.base;

/** What a method asks of its arguments. */
public final class Preconditions {
    private Preconditions() { }
    public static void checkArgument(boolean ok) { if (!ok) throw new IllegalArgumentException(); }
    public static void checkArgument(boolean ok, Object message) { if (!ok) throw new IllegalArgumentException(String.valueOf(message)); }
    public static void checkArgument(boolean ok, String message, Object... parts) { if (!ok) throw new IllegalArgumentException(String.format(message, parts)); }
    public static void checkState(boolean ok) { if (!ok) throw new IllegalStateException(); }
    public static void checkState(boolean ok, Object message) { if (!ok) throw new IllegalStateException(String.valueOf(message)); }
    public static void checkState(boolean ok, String message, Object... parts) { if (!ok) throw new IllegalStateException(String.format(message, parts)); }
    public static <T> T checkNotNull(T x) { return java.util.Objects.requireNonNull(x); }
    public static <T> T checkNotNull(T x, Object message) { return java.util.Objects.requireNonNull(x, String.valueOf(message)); }
}

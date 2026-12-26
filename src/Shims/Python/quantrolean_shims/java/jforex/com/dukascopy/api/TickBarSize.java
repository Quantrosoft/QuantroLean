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
package com.dukascopy.api;

/** A number of ticks. */
public final class TickBarSize implements Comparable<TickBarSize>, java.io.Serializable {
    public static final TickBarSize TWO = new TickBarSize(2);
    public static final TickBarSize THREE = new TickBarSize(3);
    public static final TickBarSize FOUR = new TickBarSize(4);
    public static final TickBarSize FIVE = new TickBarSize(5);
    private final int count;

    private TickBarSize(int count) { this.count = count; }

    public int getSize() { return count; }
    public String getName() { return toString(); }
    public static TickBarSize valueOf(int count) { return new TickBarSize(count); }
    public static TickBarSize valueOf(String s) { return new TickBarSize(Integer.parseInt(s.replaceAll("[^0-9]", ""))); }
    @Override public String toString() { return count + " ticks"; }
    @Override public int compareTo(TickBarSize o) { return Integer.compare(count, o.count); }
    @Override public int hashCode() { return count; }
    @Override public boolean equals(Object o) { return o instanceof TickBarSize x && x.count == count; }
}

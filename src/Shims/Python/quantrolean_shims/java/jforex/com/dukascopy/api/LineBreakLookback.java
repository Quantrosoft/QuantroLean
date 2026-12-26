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

/** A number of lines. */
public final class LineBreakLookback implements Comparable<LineBreakLookback>, java.io.Serializable {
    public static final LineBreakLookback ONE_LINE = new LineBreakLookback(1);
    public static final LineBreakLookback TWO_LINES = new LineBreakLookback(2);
    public static final LineBreakLookback THREE_LINES = new LineBreakLookback(3);
    public static final LineBreakLookback FOUR_LINES = new LineBreakLookback(4);
    public static final LineBreakLookback FIVE_LINES = new LineBreakLookback(5);
    private final int count;

    private LineBreakLookback(int count) { this.count = count; }

    public int getNumOfLines() { return count; }
    public String getName() { return toString(); }
    public static LineBreakLookback valueOf(int count) { return new LineBreakLookback(count); }
    public static LineBreakLookback valueOf(String s) { return new LineBreakLookback(Integer.parseInt(s.replaceAll("[^0-9]", ""))); }
    @Override public String toString() { return count + " lines"; }
    @Override public int compareTo(LineBreakLookback o) { return Integer.compare(count, o.count); }
    @Override public int hashCode() { return count; }
    @Override public boolean equals(Object o) { return o instanceof LineBreakLookback x && x.count == count; }
}

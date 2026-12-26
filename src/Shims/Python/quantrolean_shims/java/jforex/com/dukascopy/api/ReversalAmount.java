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

/** A number of boxes. */
public final class ReversalAmount implements Comparable<ReversalAmount>, java.io.Serializable {
    public static final ReversalAmount ONE = new ReversalAmount(1);
    public static final ReversalAmount TWO = new ReversalAmount(2);
    public static final ReversalAmount THREE = new ReversalAmount(3);
    public static final ReversalAmount FOUR = new ReversalAmount(4);
    public static final ReversalAmount FIVE = new ReversalAmount(5);
    private final int count;

    private ReversalAmount(int count) { this.count = count; }

    public int getAmount() { return count; }
    public String getName() { return toString(); }
    public static ReversalAmount valueOf(int count) { return new ReversalAmount(count); }
    public static ReversalAmount valueOf(String s) { return new ReversalAmount(Integer.parseInt(s.replaceAll("[^0-9]", ""))); }
    @Override public String toString() { return count + " boxes"; }
    @Override public int compareTo(ReversalAmount o) { return Integer.compare(count, o.count); }
    @Override public int hashCode() { return count; }
    @Override public boolean equals(Object o) { return o instanceof ReversalAmount x && x.count == count; }
}

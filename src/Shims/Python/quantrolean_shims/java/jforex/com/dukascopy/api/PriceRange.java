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

/** A number of pips. */
public final class PriceRange implements Comparable<PriceRange>, java.io.Serializable {
    public static final PriceRange ONE_PIP = new PriceRange(1);
    public static final PriceRange TWO_PIPS = new PriceRange(2);
    public static final PriceRange THREE_PIPS = new PriceRange(3);
    public static final PriceRange FOUR_PIPS = new PriceRange(4);
    public static final PriceRange FIVE_PIPS = new PriceRange(5);
    public static final PriceRange SIX_PIPS = new PriceRange(6);
    private final int count;

    private PriceRange(int count) { this.count = count; }

    public int getPipCount() { return count; }
    public String getName() { return toString(); }
    public static PriceRange valueOf(int count) { return new PriceRange(count); }
    public static PriceRange valueOf(String s) { return new PriceRange(Integer.parseInt(s.replaceAll("[^0-9]", ""))); }
    @Override public String toString() { return count + " pips"; }
    @Override public int compareTo(PriceRange o) { return Integer.compare(count, o.count); }
    @Override public int hashCode() { return count; }
    @Override public boolean equals(Object o) { return o instanceof PriceRange x && x.count == count; }
}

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
package qljava.jforex;

import com.dukascopy.api.Instrument;

/** Bars with a bid and an ask side; the last one may still be forming. */
abstract class Bars {
    static final int OPEN = 0, HIGH = 1, LOW = 2, CLOSE = 3, VOLUME = 4;
    int n;
    /** the bars up to this index are finished */
    int finished = -1;
    final java.util.Map<Object, Line> lines = new java.util.HashMap<>();
    abstract Instrument instrument();
    /** side 0 bid, 1 ask */
    abstract double x(int side, int what, int i);
    abstract long start(int i);
    abstract long end(int i);

    /** the last bar that starts at or before ms */
    int find(long ms) {
        int a = 0, b = n;
        while (a < b) { int m = (a + b) >>> 1; if (start(m) <= ms) a = m + 1; else b = m; }
        return a - 1;
    }

    Bar bar(int side, int i) { return new Bar(start(i), end(i), x(side, OPEN, i), x(side, CLOSE, i), x(side, LOW, i), x(side, HIGH, i), x(side, VOLUME, i), 1); }
}

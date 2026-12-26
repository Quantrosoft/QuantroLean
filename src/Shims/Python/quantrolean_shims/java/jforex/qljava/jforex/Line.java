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

import java.util.Arrays;

/** Columns of numbers beside the bars: finished bars are computed once, the bar under way anew at every call. The first `outs` columns are
    what a program sees. */
abstract class Line {
    private static final int WARM = 5000;
    final Bars b;
    final int outs;
    /** bars after a bar that its value still depends on */
    int ahead;
    /** bars before a bar that its value depends on, as the platform says it */
    int lookback;
    private final double[][] y;
    private int base;
    private int done;
    private boolean any;

    Line(Bars b, int outs, int columns) {
        this.b = b;
        this.outs = outs;
        y = new double[columns][64];
    }

    /** computes the columns of bar i; the bars before it are there */
    abstract void step(int i);

    /** the first bar this line has */
    final int base() { return base; }

    final double at(int column, int i) {
        if (i < 0 || i >= b.n) return Double.NaN;
        need(i);
        return y[column][i - base];
    }

    final double old(int column, int i) { return i < base ? Double.NaN : y[column][i - base]; }
    final void set(int column, int i, double v) { y[column][i - base] = v; }

    private void need(int i) {
        if (!any || i < base + (base > 0 ? WARM / 2 : 0)) { any = true; base = Math.max(0, i - WARM); done = base - 1; }
        int last = b.finished - ahead;
        for (int k = done + 1; k <= i; k++) {
            if (k - base >= y[0].length) for (int c = 0; c < y.length; c++) y[c] = Arrays.copyOf(y[c], 2 * y[c].length);
            step(k);
            if (k <= last) done = k;
        }
    }

    double[] row(int i) {
        double[] r = new double[outs];
        for (int c = 0; c < outs; c++) r[c] = at(c, i);
        return r;
    }
}

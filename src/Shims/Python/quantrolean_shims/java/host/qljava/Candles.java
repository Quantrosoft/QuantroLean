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
package qljava;

import java.util.Arrays;

/** Bars of one size made of the minutes as they pass; the last one may still be forming. */
public final class Candles {
    public final Market market;
    public final long size;
    public int n;
    public long[] start = new long[1024];
    public long[] end = new long[1024];
    public double[][] x = new double[5][1024];      // open high low close volume
    /** the bars up to this index are finished */
    public int finished = -1;

    public Candles(Market m, long size) { market = m; this.size = size; }

    private void grow() {
        if (n < start.length) return;
        start = Arrays.copyOf(start, 2 * n);
        end = Arrays.copyOf(end, 2 * n);
        for (int i = 0; i < 5; i++) x[i] = Arrays.copyOf(x[i], 2 * n);
    }

    /** a price at ms; opens the next bar where the last has ended */
    public void touch(long ms, double price, double volume) {
        if (n == 0 || ms >= end[n - 1]) {
            finished = n - 1;
            grow();
            long[] b = market.bar(ms, size);
            start[n] = b[0];
            end[n] = b[1];
            for (int i = 0; i < 4; i++) x[i][n] = price;
            x[4][n] = 0;
            n++;
        }
        int i = n - 1;
        x[1][i] = Math.max(x[1][i], price);
        x[2][i] = Math.min(x[2][i], price);
        x[3][i] = price;
        x[4][i] += volume;
    }

    /** the whole minute k; true when the bar ends with it */
    public boolean add(int k) {
        Market m = market;
        touch(m.t[k], m.o[k], m.v[k]);
        int i = n - 1;
        x[1][i] = Math.max(x[1][i], m.h[k]);
        x[2][i] = Math.min(x[2][i], m.l[k]);
        x[3][i] = m.c[k];
        boolean last = k + 1 < m.t.length ? m.t[k + 1] >= end[i] : m.t[k] + 60000 >= end[i];
        if (last) finished = i;
        return last;
    }

    public int find(long ms) {
        int a = Arrays.binarySearch(start, 0, n, ms);
        return a >= 0 ? a : -a - 2;
    }
}

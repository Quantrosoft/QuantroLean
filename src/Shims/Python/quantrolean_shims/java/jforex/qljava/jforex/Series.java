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
import java.util.Arrays;
import qljava.Market;

/** Time bars of one size. Minutes are read from the market's file; only the one under way is held here. */
final class Series extends Bars {
    final Quotes q;
    final long size;
    /** the last quote opened a bar */
    boolean fresh;
    private final boolean minutes;
    private long[] start = new long[1024];
    private long[] end = new long[1024];
    private final double[][] x = new double[9][];
    private final double[] now = new double[9];

    Series(Quotes q, long size) {
        this.q = q;
        this.size = size;
        minutes = size == 60000;
        if (!minutes) for (int i = 0; i < 9; i++) x[i] = new double[1024];
    }

    @Override Instrument instrument() { return q.instrument; }

    private void open(long ms) {
        finished = n - 1;
        if (!minutes) {
            if (n == start.length) {
                start = Arrays.copyOf(start, 2 * n);
                end = Arrays.copyOf(end, 2 * n);
                for (int i = 0; i < 9; i++) x[i] = Arrays.copyOf(x[i], 2 * n);
            }
            long[] b = q.calendar.bar(ms, size);
            start[n] = b[0];
            end[n] = b[1];
        }
        n++;
    }

    private boolean over(long ms) { return n == 0 || (minutes ? ms > q.t[n - 1] : ms >= end[n - 1]); }

    /** a quote of the minute that starts at ms; true when it opens a bar */
    boolean touch(long ms, double bid, double ask, double volume) {
        boolean first = over(ms);
        if (first) open(ms);
        double[][] a = x;
        int i = n - 1;
        for (int s = 0; s < 2; s++) {
            double p = s == 0 ? bid : ask;
            int o = 4 * s;
            if (minutes) {
                if (first) now[o] = now[o + 1] = now[o + 2] = p;
                now[o + 1] = Math.max(now[o + 1], p);
                now[o + 2] = Math.min(now[o + 2], p);
                now[o + 3] = p;
            } else {
                if (first) a[o][i] = a[o + 1][i] = a[o + 2][i] = p;
                a[o + 1][i] = Math.max(a[o + 1][i], p);
                a[o + 2][i] = Math.min(a[o + 2][i], p);
                a[o + 3][i] = p;
            }
        }
        if (minutes) now[8] = (first ? 0 : now[8]) + volume;
        else a[8][i] = (first ? 0 : a[8][i]) + volume;
        return first;
    }

    /** a minute that has passed */
    void whole(int k) {
        if (minutes) { finished = n - 1; n++; return; }
        long ms = q.t[k];
        boolean first = over(ms);
        if (first) open(ms);
        int i = n - 1;
        for (int o = 0; o < 8; o += 4) {
            if (first) { x[o][i] = q.px(k, o); x[o + 1][i] = q.px(k, o + 1); x[o + 2][i] = q.px(k, o + 2); }
            else { x[o + 1][i] = Math.max(x[o + 1][i], q.px(k, o + 1)); x[o + 2][i] = Math.min(x[o + 2][i], q.px(k, o + 2)); }
            x[o + 3][i] = q.px(k, o + 3);
        }
        x[8][i] = (first ? 0 : x[8][i]) + q.volume(k);
    }

    @Override double x(int side, int what, int i) {
        int j = what == VOLUME ? 8 : 4 * side + what;
        if (!minutes) return x[j][i];
        if (i == n - 1 && i > finished && q.minute == i) return now[j];
        return j == 8 ? q.volume(i) : q.px(i, j);
    }

    @Override long start(int i) { return minutes ? q.t[i] : start[i]; }
    @Override long end(int i) { return minutes ? q.t[i] + 60000 : end[i]; }
}

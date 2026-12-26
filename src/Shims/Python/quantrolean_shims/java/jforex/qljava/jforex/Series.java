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

/**
 * Time bars of one size. Prices stay in the market's file: a bar is held as the minutes it spans and the ones that made its extremes,
 * so that a program may follow every pair in many sizes for years. The bar under way is in now.
 */
final class Series extends Bars {
    final Quotes q;
    final long size;
    /** the last quote opened a bar */
    boolean fresh;
    private final boolean minutes;
    /** start and end in minutes, the first minute's place in the file, the minutes of bid high, bid low, ask high, ask low */
    private final int[][] at = new int[7][];
    private float[] volume;
    private final double[] now = new double[9];
    private long until;

    Series(Quotes q, long size) {
        this.q = q;
        this.size = size;
        minutes = size == 60000;
        if (minutes) return;
        for (int i = 0; i < at.length; i++) at[i] = new int[1024];
        volume = new float[1024];
    }

    @Override Instrument instrument() { return q.instrument; }

    private void open(int k) {
        finished = n - 1;
        if (!minutes) {
            if (n == volume.length) {
                int room = n + n / 2;
                for (int i = 0; i < at.length; i++) at[i] = Arrays.copyOf(at[i], room);
                volume = Arrays.copyOf(volume, room);
            }
            if (n > 0) volume[n - 1] = (float) now[8];
            long[] b = q.calendar.bar(q.t[k], size);
            until = b[1];
            at[0][n] = (int) (b[0] / 60000);
            at[1][n] = (int) (b[1] / 60000);
            for (int i = 2; i < at.length; i++) at[i][n] = k;
        }
        n++;
    }

    private boolean over(int k) { return n == 0 || (minutes ? q.t[k] > q.t[n - 1] : q.t[k] >= until); }

    private void price(int k, int o, double p, boolean first) {
        if (first) now[o] = now[o + 1] = now[o + 2] = p;
        if (p > now[o + 1]) { now[o + 1] = p; if (!minutes) at[3 + o / 2][n - 1] = k; }
        if (p < now[o + 2]) { now[o + 2] = p; if (!minutes) at[4 + o / 2][n - 1] = k; }
        now[o + 3] = p;
    }

    /** a quote of minute k; true when it opens a bar */
    boolean touch(int k, double bid, double ask, double volume) {
        boolean first = over(k);
        if (first) { open(k); now[8] = 0; }
        price(k, 0, bid, first);
        price(k, 4, ask, first);
        now[8] += volume;
        return first;
    }

    /** a minute that has passed */
    void whole(int k) {
        if (minutes) { finished = n - 1; n++; return; }
        boolean first = over(k);
        if (first) { open(k); now[8] = 0; }
        for (int o = 0; o < 8; o += 4) for (int j = first ? 0 : 1; j < 4; j++) price(k, o, q.px(k, o + j), first && j == 0);
        now[8] += q.volume(k);
    }

    @Override double x(int side, int what, int i) {
        int j = what == VOLUME ? 8 : 4 * side + what;
        if (minutes) return i == n - 1 && i > finished && q.minute == i ? now[j] : j == 8 ? q.volume(i) : q.px(i, j);
        if (i == n - 1) return now[j];
        if (j == 8) return volume[i];
        return switch (what) {
            case 0 -> q.px(at[2][i], j);
            case 3 -> q.px(at[2][i + 1] - 1, j);
            default -> q.px(at[2 + 2 * side + what][i], j);
        };
    }

    @Override long start(int i) { return minutes ? q.t[i] : at[0][i] * 60000L; }
    @Override long end(int i) { return minutes ? q.t[i] + 60000 : at[1][i] * 60000L; }
}

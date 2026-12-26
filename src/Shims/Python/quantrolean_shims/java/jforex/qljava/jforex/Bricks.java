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
import com.dukascopy.api.JFException;
import com.dukascopy.api.feed.IFeedDescriptor;
import java.util.Arrays;

/** Bars that end with the price or with a number of quotes: renko, price range, tick bars. There are four quotes a minute, so a tick bar holds
    more time than the platform's, and a range bar that the market jumps over is cut at its size. Both sides show the prices of the feed's side. */
final class Bricks extends Bars {
    private final Quotes q;
    private final boolean ask;
    private final double size;
    private final int count;
    private final char kind;
    private long[] start = new long[256];
    private long[] end = new long[256];
    private final double[][] x = new double[5][256];

    Bricks(Quotes q, IFeedDescriptor f) throws JFException {
        this.q = q;
        ask = f.getOfferSide() == com.dukascopy.api.OfferSide.ASK;
        kind = switch (f.getDataType()) { case RENKO -> 'r'; case PRICE_RANGE_AGGREGATION -> 'p'; case TICK_BAR -> 't'; default -> throw new JFException("feed " + f.getDataType() + " is not made"); };
        size = kind == 't' ? 0 : f.getPriceRange().getPipCount() * q.instrument.getPipValue();
        count = kind == 't' ? f.getTickBarSize().getSize() : 0;
        for (int i = 0; i <= q.minute; i++) for (int s = 0; s <= (i == q.minute ? q.step : Quotes.STEPS - 1); s++) quote(q.t[i] + 15000L * s, q.path(i, s, ask), q.volume(i) / Quotes.STEPS);
    }

    @Override Instrument instrument() { return q.instrument; }
    @Override double x(int side, int what, int i) { return x[what][i]; }
    @Override long start(int i) { return start[i]; }
    @Override long end(int i) { return end[i]; }

    private void open(long ms, double p) {
        if (n == start.length) { start = Arrays.copyOf(start, 2 * n); end = Arrays.copyOf(end, 2 * n); for (int k = 0; k < 5; k++) x[k] = Arrays.copyOf(x[k], 2 * n); }
        finished = n - 1;
        start[n] = end[n] = ms;
        x[OPEN][n] = x[HIGH][n] = x[LOW][n] = x[CLOSE][n] = p;
        x[VOLUME][n] = 0;
        ticks = 0;
        n++;
    }

    private int ticks;

    private void end(long ms, double from, double to) {
        int i = n - 1;
        x[OPEN][i] = from;
        x[CLOSE][i] = to;
        x[HIGH][i] = Math.max(from, to);
        x[LOW][i] = Math.min(from, to);
        end[i] = ms;
        open(ms, to);
    }

    void quote(long ms, double p, double volume) {
        if (n == 0) open(ms, p);
        int i = n - 1;
        if (kind == 'r') {
            double top = i == 0 ? x[OPEN][0] : Math.max(x[OPEN][i - 1], x[CLOSE][i - 1]), bottom = i == 0 ? top : Math.min(x[OPEN][i - 1], x[CLOSE][i - 1]);
            while (p >= top + size - 1e-9) { end(ms, top, top + size); bottom = top; top += size; }
            while (p <= bottom - size + 1e-9) { end(ms, bottom, bottom - size); top = bottom; bottom -= size; }
            i = n - 1;
        } else if (kind == 'p') {
            while (p > x[LOW][n - 1] + size + 1e-9) { i = n - 1; double to = x[LOW][i] + size; x[HIGH][i] = Math.max(x[HIGH][i], to); x[CLOSE][i] = to; end[i] = ms; open(ms, to); }
            while (p < x[HIGH][n - 1] - size - 1e-9) { i = n - 1; double to = x[HIGH][i] - size; x[LOW][i] = Math.min(x[LOW][i], to); x[CLOSE][i] = to; end[i] = ms; open(ms, to); }
            i = n - 1;
        } else if (ticks >= count) { open(ms, p); i = n - 1; }
        ticks++;
        x[HIGH][i] = Math.max(x[HIGH][i], p);
        x[LOW][i] = Math.min(x[LOW][i], p);
        x[CLOSE][i] = p;
        x[VOLUME][i] += volume;
        end[i] = ms;
    }

    void quote(long ms, double volume) { quote(ms, ask ? q.ask : q.bid, volume); }
}

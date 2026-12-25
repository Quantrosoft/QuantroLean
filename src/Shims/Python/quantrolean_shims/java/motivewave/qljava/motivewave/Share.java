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
package qljava.motivewave;

import com.motivewave.platform.sdk.common.Bar;
import com.motivewave.platform.sdk.common.BarSize;
import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.Instrument;
import com.motivewave.platform.sdk.common.Tick;
import com.motivewave.platform.sdk.common.TickOperation;
import java.util.ArrayList;
import java.util.List;
import qljava.Candles;
import qljava.Clock;
import qljava.Market;

/** Instrument on the market of the host; it shows no minute that has not passed. */
final class Share implements Instrument {
    private final Market m;
    /** the minutes that have passed */
    int passed;
    double last;

    private final String symbol;
    final double point;

    Share(Market m, String symbol, double point) { this.m = m; this.symbol = symbol; this.point = point; }

    record Quote(float getPrice, float getVolumeAsFloat, long getTime, boolean isAskTick) implements Tick { }
    record Candle(BarSize getBarSize, long getStartTime, long getEndTime, boolean isComplete, float getOpen, float getHigh, float getLow, float getClose, float getVolumeAsFloat) implements Bar { }

    @Override public String getSymbol() { return symbol; }
    @Override public double getPointValue() { return point; }
    @Override public Enums.InstrumentType getType() {
        return switch (m.kind) { case "fx" -> Enums.InstrumentType.FOREX; case "coin" -> Enums.InstrumentType.CRYPTO_CURRENCY; case "share" -> Enums.InstrumentType.STOCK; default -> Enums.InstrumentType.FUTURE; };
    }
    @Override public double getTickSize() { return m.tick; }
    @Override public float getLastPrice() { return (float) last; }
    @Override public long getLastTimestamp() { return Clock.millis(); }
    @Override public long getStartOfDay(long ms, boolean rth) { return rth ? m.regular(ms)[0] : m.dayStart(ms); }
    @Override public long getEndOfDay(long ms, boolean rth) { return rth ? m.regular(ms)[1] : m.dayEnd(ms); }
    @Override public long getStartOfWeek(long ms, boolean rth) { long s = m.weekStart(ms); return rth ? m.regular(s)[0] : s; }
    @Override public boolean isInsideTradingHours(long ms, boolean rth) { return m.open(ms, rth); }

    /** the four prices of a minute in the order they are walked: the extreme nearer to the open first */
    static double[] path(Market m, int k) {
        boolean lowFirst = m.o[k] - m.l[k] <= m.h[k] - m.o[k];
        return new double[] {m.o[k], lowFirst ? m.l[k] : m.h[k], lowFirst ? m.h[k] : m.l[k], m.c[k]};
    }

    @Override public void forEachTick(long start, long end, boolean rth, TickOperation op) {
        for (int k = m.index(start); k < passed && m.t[k] < end; k++) {
            if (rth && !m.open(m.t[k], true)) continue;
            double[] p = path(m, k);
            for (int i = 0; i < 4; i++) op.onTick(new Quote((float) p[i], (float) (m.v[k] / 4), m.t[k] + 15000L * i, i > 0 && p[i] >= p[i - 1]));
        }
    }
    @Override public List<Bar> getBars(long start, long end, BarSize size, boolean rth) {
        Candles c = new Candles(m, Run.sizeOf(size));
        for (int k = m.index(start); k < passed && m.t[k] < end; k++) if (!rth || m.open(m.t[k], true)) c.add(k);
        List<Bar> all = new ArrayList<>();
        for (int i = 0; i < c.n; i++) all.add(new Candle(size, c.start[i], c.end[i], i <= c.finished, (float) c.x[0][i], (float) c.x[1][i], (float) c.x[2][i], (float) c.x[3][i], (float) c.x[4][i]));
        return all;
    }
}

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

import com.motivewave.platform.sdk.common.BarSize;
import com.motivewave.platform.sdk.common.Calc;
import com.motivewave.platform.sdk.common.DataSeries;
import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.Instrument;
import java.util.Arrays;
import java.util.BitSet;
import java.util.HashMap;
import java.util.Map;
import qljava.Candles;

/** DataSeries on the candles of the host. */
final class Series implements DataSeries {
    final Candles candles;
    private final BarSize size;
    private final Instrument instrument;
    private final Map<Object, Object[]> values = new HashMap<>();
    private final Map<Object, BitSet> done = new HashMap<>();
    private final Map<Object, BitSet> signals = new HashMap<>();
    private final Map<Object, Calc.Memory> memories = new HashMap<>();
    private static final Object ALL = new Object();

    Series(Candles c, BarSize size, Instrument i) { candles = c; this.size = size; instrument = i; }

    @Override public int size() { return candles.n; }
    @Override public BarSize getBarSize() { return size; }
    @Override public Instrument getInstrument() { return instrument; }
    @Override public double price(int i, Enums.BarInput key, Instrument other) {
        double[][] x = candles.x;
        if (i < 0 || i >= candles.n) return Double.NaN;      // the platform's own studies read before the first bar
        return switch (key) {
            case OPEN -> x[0][i];
            case HIGH -> x[1][i];
            case LOW -> x[2][i];
            case CLOSE, SETTLEMENT -> x[3][i];
            case VOLUME -> x[4][i];
            case MIDPOINT -> (x[1][i] + x[2][i]) / 2;
            case TP -> (x[1][i] + x[2][i] + x[3][i]) / 3;
            case WP -> (x[1][i] + x[2][i] + 2 * x[3][i]) / 4;
            case WAP -> (x[0][i] + x[1][i] + x[2][i] + x[3][i]) / 4;
            case TR -> i == 0 ? x[1][i] - x[2][i] : Math.max(x[1][i], x[3][i - 1]) - Math.min(x[2][i], x[3][i - 1]);
            case OPEN_INTEREST -> 0;
        };
    }
    @Override public long getStartTime(int i) { return i < 0 || i >= candles.n ? 0 : candles.start[i]; }
    @Override public long getEndTime(int i) { return i < 0 || i >= candles.n ? 0 : candles.end[i]; }
    @Override public boolean isBarComplete(int i) { return i <= candles.finished; }
    @Override public int findIndex(long ms) { return candles.find(ms); }
    @Override public Object getValue(int i, Object key) {
        if (key instanceof Enums.BarInput in) return i < 0 || i >= candles.n ? null : (Object) price(i, in, null);
        Object[] v = values.get(key);
        return v == null || i < 0 || i >= v.length ? null : v[i];
    }
    @Override public void setValue(int i, Object key, Object x) {
        if (i < 0) return;
        Object[] v = values.get(key);
        if (v == null || i >= v.length) {
            Object[] w = new Object[Math.max(Math.max(i + 1, candles.n + 256), v == null ? 0 : 2 * v.length)];
            if (v != null) System.arraycopy(v, 0, w, 0, v.length);
            values.put(key, v = w);
        }
        v[i] = x;
    }
    @Override public void setComplete(int i, Object key, boolean b) { done.computeIfAbsent(key, k -> new BitSet()).set(i, b); }
    @Override public boolean isComplete(int i, Object key) { BitSet s = done.get(key); return s != null && s.get(i); }
    @Override public void setComplete(int i, boolean b) { setComplete(i, ALL, b && isBarComplete(i)); }
    @Override public boolean isComplete(int i) { return isComplete(i, ALL); }
    @Override public void setSignalTriggered(int i, Object key, boolean b) { signals.computeIfAbsent(key, k -> new BitSet()).set(i, b); }
    @Override public boolean isSignalTriggered(int i, Object key) { BitSet s = signals.get(key); return s != null && s.get(i); }
    @Override public Calc.Memory memory(Object id) { return memories.computeIfAbsent(id, k -> new Calc.Memory()); }
}

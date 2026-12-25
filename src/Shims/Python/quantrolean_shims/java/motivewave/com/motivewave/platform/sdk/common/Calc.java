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
package com.motivewave.platform.sdk.common;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** The arithmetic of DataSeries. A value that is missing or not a number is left out, as the documentation says. */
public final class Calc {
    private Calc() { }

    /** The values of a recursive average up to the bar before the latest. */
    public static final class Memory {
        double[] v = new double[256];
        int upto = -1;
        void keep(int i, double x) {
            if (i >= v.length) v = Arrays.copyOf(v, Math.max(i + 1, v.length * 2));
            v[i] = x;
            upto = i;
        }
    }

    /** One value for every bar. */
    interface Line { double at(int index); }

    static Object number(Object o) { return o instanceof Number n && !Double.isNaN(n.doubleValue()) ? o : null; }

    static double at(DataSeries s, int index, Object key, Instrument i) {
        if (index < 0 || index >= s.size()) return Double.NaN;
        if (key instanceof Enums.BarInput in) return s.price(index, in, i);
        return s.getValue(index, key) instanceof Number n ? n.doubleValue() : Double.NaN;
    }

    static double trueRange(DataSeries s, int index, Instrument i) {
        double h = s.price(index, Enums.BarInput.HIGH, i), l = s.price(index, Enums.BarInput.LOW, i);
        if (index == 0) return h - l;
        double c = s.price(index - 1, Enums.BarInput.CLOSE, i);
        return Math.max(h, c) - Math.min(l, c);
    }

    static double directional(DataSeries s, int index, Instrument i, boolean up) {
        if (index == 0) return 0;
        double a = s.price(index, Enums.BarInput.HIGH, i) - s.price(index - 1, Enums.BarInput.HIGH, i);
        double b = s.price(index - 1, Enums.BarInput.LOW, i) - s.price(index, Enums.BarInput.LOW, i);
        return up ? (a > b && a > 0 ? a : 0) : (b > a && b > 0 ? b : 0);
    }

    static Double range(DataSeries s, int index, int period, Instrument i) {
        if (period <= 0 || index < period) return null;
        double sum = 0;
        for (int k = index - period + 1; k <= index; k++) sum += trueRange(s, k, i);
        return sum / period;
    }

    static double mean(Line x, int index, int period) {
        if (period <= 0 || index + 1 < period) return Double.NaN;
        double sum = 0;
        int n = 0;
        for (int k = index - period + 1; k <= index; k++) {
            double v = x.at(k);
            if (!Double.isNaN(v)) { sum += v; n++; }
        }
        return n == 0 ? Double.NaN : sum / n;
    }

    /** x smoothed with the share `part` of every new value, begun with the mean of the first `period` values */
    static double recursive(DataSeries s, Object id, Line x, int index, int period, double part) {
        Memory m = s.memory(id);
        for (int k = m.upto + 1; k < index; k++) m.keep(k, step(m, x, k, period, part));
        return index <= m.upto ? m.v[index] : step(m, x, index, period, part);
    }

    private static double step(Memory m, Line x, int k, int period, double part) {
        double before = k > 0 ? m.v[k - 1] : Double.NaN, now = x.at(k);
        if (!Double.isNaN(before)) return Double.isNaN(now) ? before : before + part * (now - before);
        if (Double.isNaN(now) || k + 1 < period) return Double.NaN;
        for (int j = k - period + 1; j < k; j++) if (Double.isNaN(x.at(j))) return Double.NaN;
        return mean(x, k, period);
    }

    static double exponential(DataSeries s, List<Object> id, Line x, int index, int period) { return recursive(s, id, x, index, period, 2.0 / (period + 1)); }

    static Double average(DataSeries s, Enums.MAMethod method, int index, int period, Object key, Instrument i) {
        if (period <= 0 || index < 0) return null;
        Line x = k -> at(s, k, key, i);
        List<Object> id = List.of(method, period, key);
        double v = switch (method) {
            case SMA -> mean(x, index, period);
            case EMA -> exponential(s, id, x, index, period);
            case SMMA, MEMA -> recursive(s, List.of("smoothed", period, key), x, index, period, 1.0 / period);
            case WMA -> weighted(x, index, period, k -> 1.0);
            case VWMA -> volume(s, x, index, period, i);
            case TMA -> mean(k -> mean(x, k, (period + 1) / 2), index, period / 2 + 1);
            case KAMA -> adaptive(s, id, x, index, period);
            case DEMA, TEMA -> {
                Line e1 = k -> exponential(s, List.of("e1", period, key), x, k, period);
                Line e2 = k -> exponential(s, List.of("e2", period, key), e1, k, period);
                if (method == Enums.MAMethod.DEMA) yield 2 * e1.at(index) - e2.at(index);
                yield 3 * e1.at(index) - 3 * e2.at(index) + exponential(s, List.of("e3", period, key), e2, index, period);
            }
        };
        return Double.isNaN(v) ? null : (Double) v;
    }

    static double weighted(Line x, int index, int period, Line extra) {
        if (index + 1 < period) return Double.NaN;
        double sum = 0, all = 0;
        for (int k = 0; k < period; k++) {
            double v = x.at(index - k), w = (period - k) * extra.at(index - k);
            if (!Double.isNaN(v)) { sum += v * w; all += w; }
        }
        return all == 0 ? Double.NaN : sum / all;
    }

    static double volume(DataSeries s, Line x, int index, int period, Instrument i) {
        if (index + 1 < period) return Double.NaN;
        double sum = 0, all = 0;
        for (int k = index - period + 1; k <= index; k++) {
            double v = x.at(k), w = s.price(k, Enums.BarInput.VOLUME, i);
            if (!Double.isNaN(v)) { sum += v * w; all += w; }
        }
        return all == 0 ? mean(x, index, period) : sum / all;
    }

    /** Kaufman's average: the smoothing moves between those of 2 and 30 bars with the efficiency of the move */
    static double adaptive(DataSeries s, List<Object> id, Line x, int index, int period) {
        Memory m = s.memory(id);
        for (int k = m.upto + 1; k < index; k++) m.keep(k, adapt(m, x, k, period));
        return index <= m.upto ? m.v[index] : adapt(m, x, index, period);
    }

    private static double adapt(Memory m, Line x, int k, int period) {
        if (k < period) return Double.NaN;
        double now = x.at(k), before = m.v[k - 1], way = 0;
        if (Double.isNaN(now)) return before;
        for (int j = k - period + 1; j <= k; j++) way += Math.abs(x.at(j) - x.at(j - 1));
        double e = way == 0 ? 0 : Math.abs(now - x.at(k - period)) / way, part = Math.pow(e * (2.0 / 3 - 2.0 / 31) + 2.0 / 31, 2);
        return Double.isNaN(before) ? now : before + part * (now - before);
    }

    static Double std(DataSeries s, int index, int period, Object key, Instrument i) {
        Line x = k -> at(s, k, key, i);
        double mean = mean(x, index, period), sum = 0;
        if (Double.isNaN(mean)) return null;
        int n = 0;
        for (int k = index - period + 1; k <= index; k++) {
            double v = x.at(k);
            if (!Double.isNaN(v)) { sum += (v - mean) * (v - mean); n++; }
        }
        return Math.sqrt(sum / n);
    }

    static Double extreme(DataSeries s, int index, int period, Object key, Instrument i, int sign) {
        double best = Double.NaN;
        for (int k = Math.max(0, index - period + 1); k <= index; k++) {
            double v = at(s, k, key, i);
            if (!Double.isNaN(v) && (Double.isNaN(best) || sign * v > sign * best)) best = v;
        }
        return Double.isNaN(best) ? null : (Double) best;
    }

    static Double highest(DataSeries s, int index, int period, Object key, Instrument i) { return extreme(s, index, period, key, i, 1); }
    static Double lowest(DataSeries s, int index, int period, Object key, Instrument i) { return extreme(s, index, period, key, i, -1); }

    static Double sum(DataSeries s, int index, int period, Object key, Instrument i) {
        double sum = 0;
        int n = 0;
        for (int k = Math.max(0, index - period + 1); k <= index; k++) {
            double v = at(s, k, key, i);
            if (!Double.isNaN(v)) { sum += v; n++; }
        }
        return n == 0 ? null : (Double) sum;
    }

    static Double roc(DataSeries s, int index, int period, Object key, Instrument i) {
        double now = at(s, index, key, i), then = at(s, index - period, key, i);
        return Double.isNaN(now) || Double.isNaN(then) || then == 0 ? null : (Double) ((now - then) / then);
    }

    static Double stochastic(DataSeries s, int index, int period, Object key, Object high, Object low, Instrument i) {
        if (index + 1 < period) return null;
        double now = at(s, index, key, i);
        Double h = highest(s, index, period, high, i), l = lowest(s, index, period, low, i);
        return Double.isNaN(now) || h == null || l == null ? null : h.equals(l) ? (Double) 0.0 : (Double) (100 * (now - l) / (h - l));
    }

    static List<SwingPoint> swings(DataSeries s, boolean top, int strength, int maxBars) {
        List<SwingPoint> all = new ArrayList<>();
        Enums.BarInput key = top ? Enums.BarInput.HIGH : Enums.BarInput.LOW;
        int sign = top ? 1 : -1;
        for (int k = Math.max(strength, s.size() - maxBars); k + strength < s.size(); k++) {
            double v = s.price(k, key, null);
            int left = 0, right = 0;
            while (left < strength && sign * v > sign * s.price(k - left - 1, key, null)) left++;
            while (right < strength && sign * v >= sign * s.price(k + right + 1, key, null)) right++;
            if (left == strength && right == strength) all.add(new SwingPoint(top, k, s.getStartTime(k), v, left, right));
        }
        return all;
    }
}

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

import com.dukascopy.api.IIndicators.AppliedPrice;
import com.dukascopy.api.IIndicators.MaType;
import com.dukascopy.api.JFException;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

/** The indicator functions, written from their published formulas. Averages that remember start with the plain mean of their first bars. */
final class Functions {
    /** name: outputs, price series, settings when the program gives none */
    record About(int outs, boolean price, Object... options) { }
    static final Map<String, About> KNOWN = new TreeMap<>();
    private static final Map<String, String> OTHER = Map.ofEntries(Map.entry("DONCHIANCHANNEL", "DONCHIAN"), Map.entry("HEIKENASHI", "HEIKINASHI"), Map.entry("PLUS_DI", "PLUSDI"), Map.entry("MINUS_DI", "MINUSDI"),
        Map.entry("LINEARREG", "LINEARREG"), Map.entry("LINEAR_REG", "LINEARREG"), Map.entry("STDDEV", "STDDEV"), Map.entry("STD_DEV", "STDDEV"), Map.entry("WILLR", "WILLR"), Map.entry("BBANDS", "BBANDS"),
        Map.entry("VOLUME_WAP", "VOLUMEWAP"), Map.entry("VOLUMEWAP2", "VOLUMEWAP2"), Map.entry("SUPPORTRESISTANCE", "SUPPORTRESISTANCE"), Map.entry("TRENDENVELOPES", "TRENDENV"));

    static {
        Object[][] all = {{"ADX", 1, false, 14}, {"PLUSDI", 1, false, 14}, {"MINUSDI", 1, false, 14}, {"ALLIGATOR", 3, true, 13, 8, 5}, {"ATR", 1, false, 14}, {"TRANGE", 1, false}, {"BBANDS", 3, true, 20, 2.0, 2.0, MaType.SMA}, {"CCI", 1, false, 14},
            {"DONCHIAN", 2, false, 20}, {"SMA", 1, true, 30}, {"EMA", 1, true, 30}, {"WMA", 1, true, 30}, {"LWMA", 1, true, 30}, {"SMMA", 1, true, 30}, {"HMA", 1, true, 14}, {"KAMA", 1, true, 30, 2, 30}, {"DEMA", 1, true, 30}, {"TEMA", 1, true, 30},
            {"TRIMA", 1, true, 30}, {"T3", 1, true, 5, 0.7}, {"MA", 1, true, 30, MaType.SMA}, {"FRACTAL", 2, false, 2}, {"HEIKINASHI", 4, false}, {"ICHIMOKU", 7, false, 9, 26, 52}, {"LINEARREG", 1, true, 14}, {"MACD", 3, true, 12, 26, 9},
            {"MAX", 1, true, 30}, {"MIN", 1, true, 30}, {"MINMAX", 2, true, 30}, {"MOM", 1, true, 10}, {"PIVOT2", 13, false}, {"ROC", 1, true, 10}, {"RSI", 1, true, 14}, {"SAR", 1, false, 0.02, 0.2}, {"SMI", 2, false, 5, 5, 5, 5},
            {"STDDEV", 1, true, 5, 1.0}, {"STOCH", 2, false, 5, 3, MaType.SMA, 3, MaType.SMA}, {"SUPPORTRESISTANCE", 2, false}, {"TRENDENV", 2, false, 14, 0.1}, {"TRIX", 1, true, 30}, {"VOLUME", 1, false}, {"VOLUMEWAP", 1, true, 14},
            {"VOLUMEWAP2", 1, true}, {"WILLR", 1, false, 14}, {"ZIGZAG", 1, false, 12, 5, 3}, {"CDLENGULFING", 1, false}, {"CDLMARUBOZU", 1, false}, {"CDLCLOSINGMARUBOZU", 1, false}, {"CDLMORNINGSTAR", 1, false, 0.3},
            {"CDLEVENINGSTAR", 1, false, 0.3}, {"CDLABANDONEDBABY", 1, false, 0.3}};
        for (Object[] a : all) KNOWN.put((String) a[0], new About((Integer) a[1], (Boolean) a[2], java.util.Arrays.copyOfRange(a, 3, a.length)));
    }

    private Functions() { }

    static String name(String asked) { String s = asked.toUpperCase(Locale.ROOT); return OTHER.getOrDefault(s, s); }

    interface Step { void go(Line l, int i); }
    /** a number of each bar */
    interface Src { double at(int i); }

    private static final class By extends Line {
        private final Step s;
        By(Bars b, int outs, int columns, int lookback, Step s) { super(b, outs, columns); this.lookback = lookback; this.s = s; }
        @Override void step(int i) { s.go(this, i); }
    }

    static double price(Bars b, int side, AppliedPrice p, int i) {
        return switch (p == null ? AppliedPrice.CLOSE : p) {
            case CLOSE -> b.x(side, Bars.CLOSE, i); case OPEN -> b.x(side, Bars.OPEN, i); case HIGH -> b.x(side, Bars.HIGH, i); case LOW -> b.x(side, Bars.LOW, i); case VOLUME -> b.x(side, Bars.VOLUME, i); case TIMESTAMP -> b.start(i);
            case MEDIAN_PRICE -> (b.x(side, Bars.HIGH, i) + b.x(side, Bars.LOW, i)) / 2; case TYPICAL_PRICE -> (b.x(side, Bars.HIGH, i) + b.x(side, Bars.LOW, i) + b.x(side, Bars.CLOSE, i)) / 3;
            case WEIGHTED_CLOSE -> (b.x(side, Bars.HIGH, i) + b.x(side, Bars.LOW, i) + 2 * b.x(side, Bars.CLOSE, i)) / 4;
        };
    }

    private static int whole(Object o) { return ((Number) o).intValue(); }
    private static double real(Object o) { return ((Number) o).doubleValue(); }
    private static MaType type(Object o) { return o instanceof MaType m ? m : MaType.values()[whole(o)]; }

    private static double high(Bars b, int s, int i, int n) { double v = i - n + 1 < 0 ? Double.NaN : b.x(s, Bars.HIGH, i); for (int k = i - n + 1; k < i && v == v; k++) v = Math.max(v, b.x(s, Bars.HIGH, k)); return v; }
    private static double low(Bars b, int s, int i, int n) { double v = i - n + 1 < 0 ? Double.NaN : b.x(s, Bars.LOW, i); for (int k = i - n + 1; k < i && v == v; k++) v = Math.min(v, b.x(s, Bars.LOW, k)); return v; }
    private static double sum(Src x, int i, int n) { if (i - n + 1 < 0) return Double.NaN; double v = 0; for (int k = i - n + 1; k <= i; k++) v += x.at(k); return v; }
    private static Src column(Line l, int c) { return i -> l.at(c, i); }

    private static double range(Bars b, int s, int i) {
        double h = b.x(s, Bars.HIGH, i), l = b.x(s, Bars.LOW, i);
        if (i == 0) return h - l;
        double c = b.x(s, Bars.CLOSE, i - 1);
        return Math.max(h, c) - Math.min(l, c);
    }

    /** an average that remembers: weight a of the new number; it starts with the mean of the first n */
    private static Line run(Bars b, Src x, int n, double a) {
        return new By(b, 1, 1, n - 1, (l, i) -> {
            double before = l.old(0, i - 1), v = x.at(i);
            l.set(0, i, before == before ? before + a * (v - before) : i - n + 1 < l.base() ? Double.NaN : sum(x, i, n) / n);
        });
    }

    private static Line weighted(Bars b, Src x, int n) {
        return new By(b, 1, 1, n - 1, (l, i) -> { double v = i - n + 1 < 0 ? Double.NaN : 0; for (int k = 0; k < n && v == v; k++) v += (n - k) * x.at(i - k); l.set(0, i, v * 2 / (n * (n + 1.0))); });
    }

    private static Line plain(Bars b, int back, Src f) { return new By(b, 1, 1, back, (l, i) -> l.set(0, i, f.at(i))); }

    static Line average(Bars b, Src x, int n, MaType t) throws JFException {
        if (n <= 1) return plain(b, 0, x);
        switch (t) {
            case SMA: return plain(b, n - 1, i -> sum(x, i, n) / n);
            case EMA: return run(b, x, n, 2.0 / (n + 1));
            case SMMA: return run(b, x, n, 1.0 / n);
            case WMA: case LWMA: return weighted(b, x, n);
            case HMA: { Line half = weighted(b, x, Math.max(1, n / 2)), all = weighted(b, x, n); return weighted(b, i -> 2 * half.at(0, i) - all.at(0, i), Math.max(1, (int) Math.sqrt(n))); }
            case DEMA: { Line e = average(b, x, n, MaType.EMA), f = average(b, column(e, 0), n, MaType.EMA); return plain(b, 2 * n - 2, i -> 2 * e.at(0, i) - f.at(0, i)); }
            case TEMA: { Line e = average(b, x, n, MaType.EMA), f = average(b, column(e, 0), n, MaType.EMA), g = average(b, column(f, 0), n, MaType.EMA); return plain(b, 3 * n - 3, i -> 3 * e.at(0, i) - 3 * f.at(0, i) + g.at(0, i)); }
            case TRIMA: { Line e = average(b, x, (n + 1) / 2, MaType.SMA); return average(b, column(e, 0), n / 2 + 1, MaType.SMA); }
            case T3: return t3(b, x, n, 0.7);
            case KAMA: return kama(b, x, n, 2, 30);
            default: throw new JFException("average " + t + " is not made");
        }
    }

    private static Line t3(Bars b, Src x, int n, double v) throws JFException {
        Line[] e = new Line[6];
        for (int k = 0; k < 6; k++) e[k] = average(b, k == 0 ? x : column(e[k - 1], 0), n, MaType.EMA);
        double c1 = -v * v * v, c2 = 3 * v * v + 3 * v * v * v, c3 = -6 * v * v - 3 * v - 3 * v * v * v, c4 = 1 + 3 * v + v * v * v + 3 * v * v;
        return plain(b, 6 * n - 6, i -> c1 * e[5].at(0, i) + c2 * e[4].at(0, i) + c3 * e[3].at(0, i) + c4 * e[2].at(0, i));
    }

    private static Line kama(Bars b, Src x, int n, int fast, int slow) {
        double f = 2.0 / (fast + 1), s = 2.0 / (slow + 1);
        return new By(b, 1, 1, n, (l, i) -> {
            if (i < n) { l.set(0, i, Double.NaN); return; }
            double way = 0, before = l.old(0, i - 1);
            for (int k = i - n + 1; k <= i; k++) way += Math.abs(x.at(k) - x.at(k - 1));
            double r = way > 0 ? Math.min(1, Math.abs(x.at(i) - x.at(i - n)) / way) : 1, a = Math.pow(r * (f - s) + s, 2), p = before == before ? before : x.at(i - 1);
            l.set(0, i, p + a * (x.at(i) - p));
        });
    }

    /** columns: ADX, +DI, -DI, smoothed range, +DM, -DM */
    private static Line directional(Bars b, int s, int n) {
        return new By(b, 3, 6, 2 * n - 1, (l, i) -> {
            for (int c = 0; c < 6; c++) l.set(c, i, Double.NaN);
            if (i - l.base() < n) return;
            double up = 0, down = 0, tr = 0;
            boolean first = l.old(3, i - 1) != l.old(3, i - 1);
            for (int k = first ? i - n + 1 : i; k <= i; k++) {
                double u = b.x(s, Bars.HIGH, k) - b.x(s, Bars.HIGH, k - 1), d = b.x(s, Bars.LOW, k - 1) - b.x(s, Bars.LOW, k);
                if (u > d && u > 0) up += u;
                if (d > u && d > 0) down += d;
                tr += range(b, s, k);
            }
            if (!first) { double keep = 1 - 1.0 / n; tr += l.old(3, i - 1) * keep; up += l.old(4, i - 1) * keep; down += l.old(5, i - 1) * keep; }
            l.set(3, i, tr);
            l.set(4, i, up);
            l.set(5, i, down);
            double p = tr > 0 ? 100 * up / tr : 0, m = tr > 0 ? 100 * down / tr : 0;
            l.set(1, i, p);
            l.set(2, i, m);
            double before = l.old(0, i - 1), dx = p + m > 0 ? 100 * Math.abs(p - m) / (p + m) : 0;
            if (before == before) l.set(0, i, before + (dx - before) / n);
            else if (i - l.base() >= 2 * n - 1) {
                double v = dx;
                for (int k = i - n + 1; k < i; k++) { double q = l.old(1, k) + l.old(2, k); v += q > 0 ? 100 * Math.abs(l.old(1, k) - l.old(2, k)) / q : 0; }
                l.set(0, i, v / n);
            }
        });
    }

    private static Line only(Bars b, Line of, int c) { return plain(b, of.lookback, column(of, c)); }

    /** columns: SAR, side, extreme, step */
    private static Line sar(Bars b, int s, double a, double most) {
        return new By(b, 1, 4, 1, (l, i) -> {
            double h = b.x(s, Bars.HIGH, i), lo = b.x(s, Bars.LOW, i);
            if (i == l.base()) { l.set(0, i, Double.NaN); l.set(1, i, 0); return; }
            double h1 = b.x(s, Bars.HIGH, i - 1), l1 = b.x(s, Bars.LOW, i - 1), side = l.old(1, i - 1), v, x, f;
            if (side == 0) {
                side = l1 - lo > h - h1 && l1 - lo > 0 ? -1 : 1;
                v = side > 0 ? l1 : h1;
                x = side > 0 ? h : lo;
                f = a;
            } else {
                x = l.old(2, i - 1);
                f = l.old(3, i - 1);
                v = l.old(0, i - 1);
                v += f * (x - v);
                double h2 = i - 2 >= l.base() ? b.x(s, Bars.HIGH, i - 2) : h1, l2 = i - 2 >= l.base() ? b.x(s, Bars.LOW, i - 2) : l1;
                v = side > 0 ? Math.min(v, Math.min(l1, l2)) : Math.max(v, Math.max(h1, h2));
            }
            if (side > 0 ? lo <= v : h >= v) { side = -side; v = side > 0 ? Math.min(x, Math.min(lo, l1)) : Math.max(x, Math.max(h, h1)); x = side > 0 ? h : lo; f = a; }
            else if (side > 0 ? h > x : lo < x) { x = side > 0 ? h : lo; f = Math.min(most, f + a); }
            l.set(0, i, v);
            l.set(1, i, side);
            l.set(2, i, x);
            l.set(3, i, f);
        });
    }

    /** the high (low) of bar i when no bar within n on either side goes beyond it */
    private static double peak(Bars b, int s, int i, int n, boolean up) {
        if (i - n < 0 || i + n >= b.n) return Double.NaN;
        double v = b.x(s, up ? Bars.HIGH : Bars.LOW, i);
        for (int k = i - n; k <= i + n; k++) if (k != i && (up ? b.x(s, Bars.HIGH, k) >= v : b.x(s, Bars.LOW, k) <= v)) return Double.NaN;
        return v;
    }

    /** turning points of the last bars; the newest moves with the market */
    private static final class ZigZag extends Line {
        private final int s, depth, back;
        private final double least;
        private double[] found = new double[0];
        private int first, seen = -1;
        private double last;

        ZigZag(Bars b, int s, int depth, int deviation, int back) {
            super(b, 1, 1);
            this.s = s;
            this.depth = Math.max(1, depth);
            this.back = Math.max(0, back);
            least = deviation * b.instrument().getPipValue();
            ahead = 1 << 28;
            lookback = depth;
        }

        private void find(int from) {
            first = Math.max(0, from);
            int n = b.n - first;
            double[] up = new double[n], down = new double[n];
            double lastUp = 0, lastDown = 0;
            for (int i = depth; i < n; i++) {
                double lo = low(b, s, first + i, depth), hi = high(b, s, first + i, depth), l = b.x(s, Bars.LOW, first + i), h = b.x(s, Bars.HIGH, first + i);
                if (lo != lastDown) { lastDown = lo; if (l - lo <= least) { for (int k = 1; k <= back && i - k >= 0; k++) if (down[i - k] > lo) down[i - k] = 0; if (l == lo) down[i] = lo; } }
                if (hi != lastUp) { lastUp = hi; if (hi - h <= least) { for (int k = 1; k <= back && i - k >= 0; k++) if (up[i - k] != 0 && up[i - k] < hi) up[i - k] = 0; if (h == hi) up[i] = hi; } }
            }
            found = new double[n];
            java.util.Arrays.fill(found, Double.NaN);
            int look = 0, at = -1;
            for (int i = 0; i < n; i++) {
                if (up[i] != 0 && look <= 0 && !(look == 0 && down[i] != 0)) { look = 1; at = i; found[i] = up[i]; }
                else if (up[i] != 0 && look == 1 && up[i] > found[at]) { found[at] = Double.NaN; at = i; found[i] = up[i]; }
                else if (down[i] != 0 && look >= 0) { look = -1; at = i; found[i] = down[i]; }
                else if (down[i] != 0 && look == -1 && down[i] < found[at]) { found[at] = Double.NaN; at = i; found[i] = down[i]; }
            }
        }

        @Override void step(int i) { set(0, i, Double.NaN); }
        @Override double[] row(int i) {
            double now = b.x(s, Bars.HIGH, b.n - 1) * 3 + b.x(s, Bars.LOW, b.n - 1);
            if (seen != b.n || last != now || i < first + 20 * depth && first > 0) { find(Math.min(i, b.n) - Math.max(1000, 40 * depth)); seen = b.n; last = now; }
            return new double[] {i < first || i >= b.n ? Double.NaN : found[i - first]};
        }
    }

    // candles: the body, the shadows, and what was usual over the ten bars before
    private static double body(Bars b, int s, int i) { return Math.abs(b.x(s, Bars.CLOSE, i) - b.x(s, Bars.OPEN, i)); }
    private static int colour(Bars b, int s, int i) { return b.x(s, Bars.CLOSE, i) >= b.x(s, Bars.OPEN, i) ? 1 : -1; }
    private static double usual(Bars b, int s, int i, boolean body) { double v = 0; for (int k = i - 10; k < i; k++) v += body ? body(b, s, k) : b.x(s, Bars.HIGH, k) - b.x(s, Bars.LOW, k); return v / 10; }
    private static double upper(Bars b, int s, int i) { return b.x(s, Bars.HIGH, i) - Math.max(b.x(s, Bars.OPEN, i), b.x(s, Bars.CLOSE, i)); }
    private static double lower(Bars b, int s, int i) { return Math.min(b.x(s, Bars.OPEN, i), b.x(s, Bars.CLOSE, i)) - b.x(s, Bars.LOW, i); }

    private static double candle(String name, Bars b, int s, int i, double part) {
        if (i < 13) return 0;
        double o = b.x(s, Bars.OPEN, i), c = b.x(s, Bars.CLOSE, i), o1 = b.x(s, Bars.OPEN, i - 1), c1 = b.x(s, Bars.CLOSE, i - 1), o2 = b.x(s, Bars.OPEN, i - 2), c2 = b.x(s, Bars.CLOSE, i - 2);
        double tiny = 0.1 * usual(b, s, i, false);
        switch (name) {
            case "CDLENGULFING": return colour(b, s, i) == 1 && colour(b, s, i - 1) == -1 && c > o1 && o < c1 ? 100 : colour(b, s, i) == -1 && colour(b, s, i - 1) == 1 && o > c1 && c < o1 ? -100 : 0;
            case "CDLMARUBOZU": return body(b, s, i) > usual(b, s, i, true) && upper(b, s, i) < tiny && lower(b, s, i) < tiny ? 100 * colour(b, s, i) : 0;
            case "CDLCLOSINGMARUBOZU": return body(b, s, i) > usual(b, s, i, true) && (colour(b, s, i) == 1 ? upper(b, s, i) : lower(b, s, i)) < tiny ? 100 * colour(b, s, i) : 0;
            default:
        }
        boolean morning = name.equals("CDLMORNINGSTAR") || name.equals("CDLABANDONEDBABY") && c2 < o2, baby = name.equals("CDLABANDONEDBABY");
        if (body(b, s, i - 2) <= usual(b, s, i - 2, true) || colour(b, s, i - 2) != (morning ? -1 : 1) || body(b, s, i) <= usual(b, s, i, true) || colour(b, s, i) != (morning ? 1 : -1)) return 0;
        if (baby) {
            if (body(b, s, i - 1) > 0.1 * usual(b, s, i - 1, false)) return 0;
            boolean gap = morning ? b.x(s, Bars.HIGH, i - 1) < b.x(s, Bars.LOW, i - 2) && b.x(s, Bars.HIGH, i - 1) < b.x(s, Bars.LOW, i) : b.x(s, Bars.LOW, i - 1) > b.x(s, Bars.HIGH, i - 2) && b.x(s, Bars.LOW, i - 1) > b.x(s, Bars.HIGH, i);
            if (!gap) return 0;
        } else if (body(b, s, i - 1) > usual(b, s, i - 1, true) || !(morning ? Math.max(o1, c1) < c2 : Math.min(o1, c1) > c2)) return 0;
        return morning ? c > c2 + part * (o2 - c2) ? 100 : 0 : c < c2 - part * (c2 - o2) ? -100 : 0;
    }

    static Line make(String asked, Bars b, int s, AppliedPrice p, Object... given) throws JFException {
        String name = name(asked);
        About about = KNOWN.get(name);
        if (about == null) throw new JFException("indicator " + asked + " is not made");
        Object[] o = about.options.clone();
        for (int i = 0; i < Math.min(o.length, given.length); i++) if (given[i] != null) o[i] = given[i];
        Src x = i -> i < 0 ? Double.NaN : price(b, s, p, i);
        int n = o.length > 0 && !(o[0] instanceof MaType) ? whole(o[0]) : 0;
        switch (name) {
            case "SMA": case "EMA": case "WMA": case "LWMA": case "SMMA": case "HMA": case "DEMA": case "TEMA": case "TRIMA": return average(b, x, n, MaType.valueOf(name));
            case "MA": return average(b, x, n, type(o[1]));
            case "T3": return t3(b, x, n, real(o[1]));
            case "KAMA": return kama(b, x, n, whole(o[1]), whole(o[2]));
            case "TRANGE": return plain(b, 1, i -> range(b, s, i));
            case "ATR": return run(b, i -> range(b, s, i), n, 1.0 / n);
            case "ADX": return only(b, directional(b, s, n), 0);
            case "PLUSDI": return only(b, directional(b, s, n), 1);
            case "MINUSDI": return only(b, directional(b, s, n), 2);
            case "SAR": return sar(b, s, real(o[0]), real(o[1]));
            case "VOLUME": return plain(b, 0, i -> b.x(s, Bars.VOLUME, i));
            case "MAX": return plain(b, n - 1, i -> { double v = i - n + 1 < 0 ? Double.NaN : x.at(i); for (int k = i - n + 1; k < i && v == v; k++) v = Math.max(v, x.at(k)); return v; });
            case "MIN": return plain(b, n - 1, i -> { double v = i - n + 1 < 0 ? Double.NaN : x.at(i); for (int k = i - n + 1; k < i && v == v; k++) v = Math.min(v, x.at(k)); return v; });
            case "MOM": return plain(b, n, i -> x.at(i) - x.at(i - n));
            case "ROC": return plain(b, n, i -> 100 * (x.at(i) / x.at(i - n) - 1));
            case "WILLR": return plain(b, n - 1, i -> { double h = high(b, s, i, n), l = low(b, s, i, n); return h > l ? -100 * (h - b.x(s, Bars.CLOSE, i)) / (h - l) : h == h ? 0 : h; });
            case "STDDEV": { double k = real(o[1]); return plain(b, n - 1, i -> k * spread(x, i, n)); }
            case "LINEARREG": return plain(b, n - 1, i -> { double m = (n - 1) / 2.0, q = 0, v = i - n + 1 < 0 ? Double.NaN : 0; for (int k = 0; k < n && v == v; k++) { double y = x.at(i - n + 1 + k); v += y; q += (k - m) * y; } return v / n + q / (n * (n * n - 1.0) / 12) * m; });
            case "CCI": { Src t = i -> price(b, s, AppliedPrice.TYPICAL_PRICE, i); return plain(b, n - 1, i -> { double m = sum(t, i, n) / n, d = 0; for (int k = i - n + 1; k <= i && m == m; k++) d += Math.abs(t.at(k) - m); return d > 0 ? (t.at(i) - m) / (0.015 * d / n) : m == m ? 0 : m; }); }
            case "VOLUMEWAP": return plain(b, n - 1, i -> { if (i - n + 1 < 0) return Double.NaN; double v = 0, w = 0; for (int k = i - n + 1; k <= i; k++) { double q = b.x(s, Bars.VOLUME, k); v += q * x.at(k); w += q; } return w > 0 ? v / w : x.at(i); });
            case "TRIX": { Line e = average(b, x, n, MaType.EMA), f = average(b, column(e, 0), n, MaType.EMA), g = average(b, column(f, 0), n, MaType.EMA); return plain(b, 3 * n - 2, i -> 100 * (g.at(0, i) / g.at(0, i - 1) - 1)); }
            case "RSI": {      // columns: RSI, mean gain, mean loss
                return new By(b, 1, 3, n, (l, i) -> {
                    double up, down, before = l.old(1, i - 1);
                    if (before == before) {
                        double d = x.at(i) - x.at(i - 1);
                        up = (before * (n - 1) + Math.max(d, 0)) / n;
                        down = (l.old(2, i - 1) * (n - 1) + Math.max(-d, 0)) / n;
                    } else if (i - n < l.base()) up = down = Double.NaN;
                    else { up = down = 0; for (int k = i - n + 1; k <= i; k++) { double d = x.at(k) - x.at(k - 1); up += Math.max(d, 0) / n; down += Math.max(-d, 0) / n; } }
                    l.set(1, i, up);
                    l.set(2, i, down);
                    l.set(0, i, up + down > 0 ? 100 * up / (up + down) : up == up ? 0 : up);
                });
            }
            case "BBANDS": {
                double u = real(o[1]), d = real(o[2]);
                Line m = average(b, x, n, type(o[3]));
                return new By(b, 3, 3, n - 1, (l, i) -> { double e = spread(x, i, n), c = m.at(0, i); l.set(0, i, c + u * e); l.set(1, i, c); l.set(2, i, c - d * e); });
            }
            case "MACD": {
                Line f = average(b, x, n, MaType.EMA), g = average(b, x, whole(o[1]), MaType.EMA);
                Src d = i -> f.at(0, i) - g.at(0, i);
                int k = whole(o[2]);
                return new By(b, 3, 3, whole(o[1]) + k - 2, (l, i) -> {
                    double m = d.at(i), before = l.old(1, i - 1), v = before == before ? before + 2.0 / (k + 1) * (m - before) : i - k + 1 < l.base() ? Double.NaN : sum(d, i, k) / k;
                    l.set(0, i, m);
                    l.set(1, i, v);
                    l.set(2, i, m - v);
                });
            }
            case "STOCH": {
                Src r = i -> { double h = high(b, s, i, n), l = low(b, s, i, n); return h > l ? 100 * (b.x(s, Bars.CLOSE, i) - l) / (h - l) : h == h ? 0 : h; };
                Line k = average(b, r, whole(o[1]), type(o[2])), d = average(b, column(k, 0), whole(o[3]), type(o[4]));
                return new By(b, 2, 2, n + whole(o[1]) + whole(o[3]) - 3, (l, i) -> { l.set(0, i, k.at(0, i)); l.set(1, i, d.at(0, i)); });
            }
            case "SMI": {      // twice smoothed distance of the close from the middle of the range, against half the range
                Line d = average(b, column(average(b, i -> b.x(s, Bars.CLOSE, i) - (high(b, s, i, n) + low(b, s, i, n)) / 2, whole(o[1]), MaType.EMA), 0), whole(o[2]), MaType.EMA);
                Line r = average(b, column(average(b, i -> high(b, s, i, n) - low(b, s, i, n), whole(o[1]), MaType.EMA), 0), whole(o[2]), MaType.EMA);
                Line v = plain(b, 0, i -> r.at(0, i) > 0 ? 200 * d.at(0, i) / r.at(0, i) : r.at(0, i));
                Line q = average(b, column(v, 0), whole(o[3]), MaType.EMA);
                return new By(b, 2, 2, n + whole(o[1]) + whole(o[2]) + whole(o[3]) - 4, (l, i) -> { l.set(0, i, v.at(0, i)); l.set(1, i, q.at(0, i)); });
            }
            case "MINMAX": { Line a = make("MIN", b, s, p, n), z = make("MAX", b, s, p, n); return new By(b, 2, 2, n - 1, (l, i) -> { l.set(0, i, a.at(0, i)); l.set(1, i, z.at(0, i)); }); }
            case "DONCHIAN": return new By(b, 2, 2, n - 1, (l, i) -> { l.set(0, i, high(b, s, i, n)); l.set(1, i, low(b, s, i, n)); });
            case "HEIKINASHI": return new By(b, 4, 4, 0, (l, i) -> {
                double c = (b.x(s, Bars.OPEN, i) + b.x(s, Bars.HIGH, i) + b.x(s, Bars.LOW, i) + b.x(s, Bars.CLOSE, i)) / 4, before = l.old(0, i - 1), a = before == before ? (before + l.old(1, i - 1)) / 2 : (b.x(s, Bars.OPEN, i) + b.x(s, Bars.CLOSE, i)) / 2;
                l.set(0, i, a);
                l.set(1, i, c);
                l.set(2, i, Math.max(b.x(s, Bars.HIGH, i), Math.max(a, c)));
                l.set(3, i, Math.min(b.x(s, Bars.LOW, i), Math.min(a, c)));
            });
            case "ALLIGATOR": {
                Line j = average(b, x, n, MaType.SMMA), t = average(b, x, whole(o[1]), MaType.SMMA), q = average(b, x, whole(o[2]), MaType.SMMA);
                return new By(b, 3, 3, n - 1, (l, i) -> { l.set(0, i, j.at(0, i)); l.set(1, i, t.at(0, i)); l.set(2, i, q.at(0, i)); });
            }
            case "ICHIMOKU": {      // both spans stand under the bar they are drawn at; the lagging line is the bar's own close
                int k = whole(o[1]), c = whole(o[2]);
                return new By(b, 7, 7, c + k, (l, i) -> {
                    int e = i - k;
                    double u = e < 0 ? Double.NaN : (high(b, s, e, n) + low(b, s, e, n) + high(b, s, e, k) + low(b, s, e, k)) / 4, v = e < 0 ? Double.NaN : (high(b, s, e, c) + low(b, s, e, c)) / 2;
                    double[] r = {(high(b, s, i, n) + low(b, s, i, n)) / 2, (high(b, s, i, k) + low(b, s, i, k)) / 2, b.x(s, Bars.CLOSE, i), u, v, u, v};
                    for (int q = 0; q < 7; q++) l.set(q, i, r[q]);
                });
            }
            case "FRACTAL": { Line l = new By(b, 2, 2, n, (q, i) -> { q.set(0, i, peak(b, s, i, n, true)); q.set(1, i, peak(b, s, i, n, false)); }); l.ahead = n; return l; }
            case "SUPPORTRESISTANCE": {
                Line l = new By(b, 2, 2, 2, (q, i) -> { for (int c = 0; c < 2; c++) { double v = peak(b, s, i, 2, c == 0); q.set(c, i, v == v ? v : q.old(c, i - 1)); } });
                l.ahead = 2;
                return l;
            }
            case "PIVOT2": return new By(b, 13, 13, 1, (l, i) -> {
                double h = i < 1 ? Double.NaN : b.x(s, Bars.HIGH, i - 1), w = i < 1 ? h : b.x(s, Bars.LOW, i - 1), v = i < 1 ? h : (h + w + b.x(s, Bars.CLOSE, i - 1)) / 3;
                double r1 = 2 * v - w, s1 = 2 * v - h, r2 = v + h - w, s2 = v - h + w, r3 = h + 2 * (v - w), s3 = w - 2 * (h - v);
                double[] r = {v, r1, s1, r2, s2, r3, s3, (v + r1) / 2, (v + s1) / 2, (r1 + r2) / 2, (s1 + s2) / 2, (r2 + r3) / 2, (s2 + s3) / 2};
                for (int k = 0; k < 13; k++) l.set(k, i, r[k]);
            });
            case "TRENDENV": {      // columns: low band while up, high band while down, the bands, the side
                double w = real(o[1]) / 100;
                Line m = average(b, i -> b.x(s, Bars.CLOSE, i), n, MaType.SMA);
                return new By(b, 2, 5, n - 1, (l, i) -> {
                    double lo = (1 - w) * m.at(0, i), hi = (1 + w) * m.at(0, i), l1 = l.old(2, i - 1), h1 = l.old(3, i - 1), c = b.x(s, Bars.CLOSE, i), side = i == l.base() ? 0 : l.old(4, i - 1);
                    side = c > h1 ? 1 : c < l1 ? -1 : side;
                    if (side > 0 && lo < l1) lo = l1;
                    if (side < 0 && hi > h1) hi = h1;
                    l.set(0, i, side > 0 ? lo : Double.NaN);
                    l.set(1, i, side < 0 ? hi : Double.NaN);
                    l.set(2, i, lo);
                    l.set(3, i, hi);
                    l.set(4, i, side);
                });
            }
            case "VOLUMEWAP2": return new By(b, 1, 3, 0, (l, i) -> {      // from the start of the day
                boolean fresh = i == l.base() || java.time.Instant.ofEpochMilli(b.start(i)).atZone(qljava.Market.NEW_YORK).minusHours(17).getDayOfYear() != java.time.Instant.ofEpochMilli(b.start(i - 1)).atZone(qljava.Market.NEW_YORK).minusHours(17).getDayOfYear();
                double v = b.x(s, Bars.VOLUME, i), a = (fresh ? 0 : l.old(1, i - 1)) + v * x.at(i), w = (fresh ? 0 : l.old(2, i - 1)) + v;
                l.set(1, i, a);
                l.set(2, i, w);
                l.set(0, i, w > 0 ? a / w : x.at(i));
            });
            case "ZIGZAG": return new ZigZag(b, s, n, whole(o[1]), whole(o[2]));
            default: { double part = o.length > 0 ? real(o[0]) : 0; return plain(b, 13, i -> candle(name, b, s, i, part)); }
        }
    }

    private static double spread(Src x, int i, int n) {
        double m = sum(x, i, n) / n, v = 0;
        for (int k = i - n + 1; k <= i && m == m; k++) v += (x.at(k) - m) * (x.at(k) - m);
        return m == m ? Math.sqrt(v / n) : m;
    }

    static List<String> names() { return List.copyOf(KNOWN.keySet()); }
}

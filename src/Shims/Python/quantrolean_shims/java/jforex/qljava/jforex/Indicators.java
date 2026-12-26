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

import com.dukascopy.api.Filter;
import com.dukascopy.api.IIndicators;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.feed.IFeedDescriptor;
import com.dukascopy.api.indicators.IIndicator;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** The indicator functions of a program: the layer's own and those the program registers. */
final class Indicators implements IIndicators {
    private final Desk d;
    private final Map<String, Class<? extends IIndicator>> own = new HashMap<>();

    Indicators(Desk d) { this.d = d; }

    private static int side(OfferSide s) { return s == OfferSide.ASK ? 1 : 0; }

    private Line line(Bars b, String name, OfferSide side, AppliedPrice[] prices, Object[] options) throws JFException {
        List<Object> key = Arrays.asList(name.toUpperCase(Locale.ROOT), side, Arrays.asList(prices), Arrays.asList(options));
        Line l = b.lines.get(key);
        if (l == null) {
            Class<? extends IIndicator> c = own.get(name.toUpperCase(Locale.ROOT));
            l = c == null ? Functions.make(name, b, side(side), prices.length == 0 ? null : prices[0], options) : new Own(d, b, side(side), prices, made(c), options);
            if (b.lines.size() > 2000) b.lines.clear();
            b.lines.put(key, l);
        }
        return l;
    }

    private IIndicator made(Class<? extends IIndicator> c) throws JFException {
        try {
            IIndicator i = java.security.AccessController.doPrivileged((java.security.PrivilegedExceptionAction<IIndicator>) () -> {
                var k = c.getDeclaredConstructor();
                k.setAccessible(true);
                return k.newInstance();
            });
            i.onStart(d.indicatorContext());
            return i;
        } catch (java.security.PrivilegedActionException e) { throw new JFException("indicator " + c.getName() + ": " + e, e); }
    }

    private static double[] row(Bars b, Line l, int shift) throws JFException {
        if (shift < 0) throw new JFException(JFException.Error.CALL_INCORRECT, "shift " + shift);
        int i = b.n - 1 - shift;
        if (i >= 0) return l.row(i);
        double[] r = new double[l.outs];
        Arrays.fill(r, Double.NaN);
        return r;
    }

    private static double[][] rows(Line l, int a, int z) {
        double[][] r = new double[l.outs][Math.max(0, z - a + 1)];
        if (l instanceof Own o && z >= a) {
            Object[] v = o.span(a, z);
            for (int c = 0; c < l.outs; c++) for (int i = 0; i < r[c].length; i++) r[c][i] = v[c] instanceof double[] x ? x[i] : v[c] instanceof int[] w ? w[i] : Double.NaN;
            return r;
        }
        for (int i = a; i <= z; i++) { double[] v = l.row(i); for (int c = 0; c < v.length; c++) r[c][i - a] = v[c]; }
        return r;
    }

    private static int first(Bars b, long from) { int a = b.find(from); return a < 0 || b.start(a) < from && b.end(a) <= from ? a + 1 : a; }
    private static AppliedPrice[] one(AppliedPrice p) { return p == null ? new AppliedPrice[0] : new AppliedPrice[] {p}; }

    @Override public double[] at(String name, Instrument i, Period p, OfferSide side, AppliedPrice price, int shift, Object... o) throws JFException { Bars b = d.bars(i, p); return row(b, line(b, name, side, one(price), o), shift); }
    @Override public double[][] over(String name, Instrument i, Period p, OfferSide side, AppliedPrice price, long from, long to, Object... o) throws JFException { Bars b = d.bars(i, p); return rows(line(b, name, side, one(price), o), first(b, from), b.find(to)); }
    @Override public double[][] around(String name, Instrument i, Period p, OfferSide side, AppliedPrice price, int before, long time, int after, Object... o) throws JFException { return near(d.bars(i, p), name, side, one(price), before, time, after, o); }
    @Override public double[] at(String name, IFeedDescriptor f, OfferSide side, AppliedPrice price, int shift, Object... o) throws JFException { Bars b = d.bars(f); return row(b, line(b, name, side, one(price), o), shift); }
    @Override public double[][] over(String name, IFeedDescriptor f, OfferSide side, AppliedPrice price, long from, long to, Object... o) throws JFException { Bars b = d.bars(f); return rows(line(b, name, side, one(price), o), first(b, from), b.find(to)); }
    @Override public double[][] around(String name, IFeedDescriptor f, OfferSide side, AppliedPrice price, int before, long time, int after, Object... o) throws JFException { return near(d.bars(f), name, side, one(price), before, time, after, o); }

    private double[][] near(Bars b, String name, OfferSide side, AppliedPrice[] price, int before, long time, int after, Object[] o) throws JFException {
        int z = b.find(time), a = before > 0 ? z - before + 1 : z + 1, e = Math.min(b.n - 1, z + after), lack = Math.max(0, -a);
        double[][] r = rows(line(b, name, side, price, o), Math.max(0, a), e);
        if (lack > 0) for (int c = 0; c < r.length; c++) { double[] w = new double[r[c].length + lack]; Arrays.fill(w, 0, lack, Double.NaN); System.arraycopy(r[c], 0, w, lack, r[c].length); r[c] = w; }
        return r;
    }

    private Object[] boxed(String name, Bars b, OfferSide[] s, AppliedPrice[] p, Object[] o, int shift) throws JFException {
        Line l = line(b, name, s == null || s.length == 0 ? OfferSide.BID : s[0], p == null ? new AppliedPrice[0] : p, o == null ? new Object[0] : o);
        if (l instanceof Own w && b.n - 1 - shift >= 0) return w.values(b.n - 1 - shift);
        double[] v = row(b, l, shift);
        if (candles(name)) return new Object[] {v};
        Object[] r = new Object[v.length];
        for (int c = 0; c < r.length; c++) if (Functions.name(name).startsWith("CDL")) r[c] = (int) v[c]; else r[c] = v[c];
        return r;
    }

    private static boolean candles(String name) { return Functions.name(name).equals("HEIKINASHI"); }
    private Object[] arrays(String name, double[][] v) { if (candles(name)) return new Object[] {Arrays.copyOf(Feeds.turned(v), v[0].length, Object[].class)}; Object[] r = new Object[v.length]; for (int c = 0; c < r.length; c++) r[c] = Functions.name(name).startsWith("CDL") ? Feeds.wholes(v[c]) : v[c]; return r; }
    private Object[] arrays(String name, Bars b, OfferSide[] s, AppliedPrice[] p, Object[] o, long from, long to) throws JFException {
        Line l = line(b, name, s == null || s.length == 0 ? OfferSide.BID : s[0], p == null ? new AppliedPrice[0] : p, o == null ? new Object[0] : o);
        int a = first(b, from), z = b.find(to);
        return l instanceof Own w && z >= a ? w.span(a, z) : arrays(name, rows(l, a, z));
    }
    private Object[] arrays(String name, Bars b, OfferSide[] s, AppliedPrice[] p, Object[] o, int before, long time, int after) throws JFException {
        OfferSide side = s == null || s.length == 0 ? OfferSide.BID : s[0];
        AppliedPrice[] prices = p == null ? new AppliedPrice[0] : p;
        Object[] options = o == null ? new Object[0] : o, r = arrays(name, near(b, name, side, prices, before, time, after, options));
        if (line(b, name, side, prices, options) instanceof Own w) for (int c = 0; c < r.length; c++) if (w.whole(c)) r[c] = Feeds.wholes((double[]) r[c]);
        return r;
    }

    @Override public Object[] calculateIndicator(Instrument i, Period p, OfferSide[] s, String name, AppliedPrice[] in, Object[] o, int shift) throws JFException { return boxed(name, d.bars(i, p), s, in, o, shift); }
    @Override public Object[] calculateIndicator(Instrument i, Period p, OfferSide[] s, String name, AppliedPrice[] in, Object[] o, long from, long to) throws JFException { return arrays(name, d.bars(i, p), s, in, o, from, to); }
    @Override public Object[] calculateIndicator(Instrument i, Period p, OfferSide[] s, String name, AppliedPrice[] in, Object[] o, Filter f, int before, long time, int after) throws JFException { return arrays(name, d.bars(i, p), s, in, o, before, time, after); }
    @Override public Object[] calculateIndicator(IFeedDescriptor f, OfferSide[] s, String name, AppliedPrice[] in, Object[] o, int shift) throws JFException { return boxed(name, d.bars(f), s, in, o, shift); }
    @Override public Object[] calculateIndicator(IFeedDescriptor f, OfferSide[] s, String name, AppliedPrice[] in, Object[] o, int before, long time, int after) throws JFException { return arrays(name, d.bars(f), s, in, o, before, time, after); }
    @Override public Object[] calculateIndicator(IFeedDescriptor f, OfferSide[] s, String name, AppliedPrice[] in, Object[] o, long from, long to) throws JFException { return arrays(name, d.bars(f), s, in, o, from, to); }

    @Override public Collection<String> getAllNames() { List<String> r = new ArrayList<>(Functions.names()); r.addAll(own.keySet()); return r; }
    @Override public IIndicator getIndicator(String name) {
        try {
            Class<? extends IIndicator> c = own.get(name.toUpperCase(Locale.ROOT));
            return c != null ? made(c) : Functions.KNOWN.containsKey(Functions.name(name)) ? new Built(name) : null;
        } catch (JFException e) { throw new IllegalStateException(e.getMessage(), e); }
    }
    @Override public String registerCustomIndicator(Class<? extends IIndicator> type) throws JFException { String n = made(type).getIndicatorInfo().getName().toUpperCase(Locale.ROOT); own.put(n, type); return n; }
}

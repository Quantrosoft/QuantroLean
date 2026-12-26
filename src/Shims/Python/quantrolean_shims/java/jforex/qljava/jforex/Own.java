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
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.indicators.IIndicator;
import com.dukascopy.api.indicators.IndicatorResult;
import com.dukascopy.api.indicators.InputParameterInfo;
import com.dukascopy.api.indicators.OutputParameterInfo;
import java.lang.reflect.Array;

/** An indicator the program brings itself: it is given the bars it asks for and computes one bar at a time, several at once for a span. */
final class Own extends Line {
    private static final int BEFORE = 200;
    private final IIndicator f;
    private final int side;
    private final AppliedPrice[] prices;
    private final Desk desk;
    private Object[] last;
    private int from;
    private int count;

    Own(Desk desk, Bars b, int side, AppliedPrice[] prices, IIndicator f, Object[] options) {
        super(b, f.getIndicatorInfo().getNumberOfOutputs(), 1);
        this.desk = desk;
        this.f = f;
        this.side = side;
        this.prices = prices;
        for (int i = 0; i < Math.min(options.length, f.getIndicatorInfo().getNumberOfOptionalInputs()); i++) f.setOptInputParameter(i, options[i]);
        lookback = f.getLookback();
        ahead = Math.max(0, f.getLookforward());
    }

    @Override void step(int i) { set(0, i, Double.NaN); }

    /** the values of the bars a to z, one array for each output */
    Object[] span(int a, int z) {
        int more = f.getIndicatorInfo().isUnstablePeriod() ? BEFORE : 0, first = Math.max(0, a - lookback - more), end = Math.min(b.n - 1, z + ahead), n = end - first + 1, begin = Math.min(lookback, n - 1);
        var info = f.getIndicatorInfo();
        for (int k = 0; k < info.getNumberOfInputs(); k++) {
            InputParameterInfo in = f.getInputParameterInfo(k);
            Bars src = b;
            int s = in.getOfferSide() == null ? side : in.getOfferSide() == OfferSide.ASK ? 1 : 0, to = end;
            if (in.getPeriod() != null || in.getInstrument() != null) {
                Bars other = desk.other(b, in.getInstrument(), in.getPeriod());
                if (other != null) { src = other; to = other.find(b.start(end)); }
            }
            f.setInputParameter(k, input(src, s, in, k < prices.length && prices[k] != null ? prices[k] : in.getAppliedPrice(), to, n));
        }
        Object[] out = new Object[outs];
        for (int k = 0; k < outs; k++) {
            OutputParameterInfo.Type t = f.getOutputParameterInfo(k).getType();
            int size = Math.max(0, n - begin);
            out[k] = t == OutputParameterInfo.Type.INT ? new int[size] : t == OutputParameterInfo.Type.DOUBLE || t == null ? new double[size] : new Object[size];
            if (out[k] instanceof double[] d) java.util.Arrays.fill(d, Double.NaN);
            f.setOutputParameter(k, out[k]);
        }
        IndicatorResult r = f.calculate(begin, n - 1);
        int shift = first + (r == null ? begin : Math.max(begin, r.getFirstValueIndex()));
        Object[] cut = new Object[outs];
        for (int k = 0; k < outs; k++) {
            cut[k] = Array.newInstance(out[k].getClass().getComponentType(), z - a + 1);
            for (int i = a; i <= z; i++) {
                int j = i - shift;
                if (j >= 0 && j < Array.getLength(out[k])) Array.set(cut[k], i - a, Array.get(out[k], j));
                else if (cut[k] instanceof double[] d) d[i - a] = Double.NaN;
            }
        }
        return cut;
    }

    static Object input(Bars b, int side, InputParameterInfo in, AppliedPrice price, int to, int n) {
        int first = to - n + 1;
        if (in.getType() == InputParameterInfo.Type.BAR) {
            var r = new com.dukascopy.api.IBar[n];
            for (int i = 0; i < n; i++) r[i] = first + i < 0 ? b.bar(side, 0) : b.bar(side, first + i);
            return r;
        }
        if (in.getType() == InputParameterInfo.Type.DOUBLE) {
            double[] r = new double[n];
            for (int i = 0; i < n; i++) r[i] = first + i < 0 ? Double.NaN : Functions.price(b, side, price, first + i);
            return r;
        }
        double[][] r = new double[5][n];
        int[] what = {Bars.OPEN, Bars.CLOSE, Bars.HIGH, Bars.LOW, Bars.VOLUME};
        for (int k = 0; k < 5; k++) for (int i = 0; i < n; i++) r[k][i] = first + i < 0 ? Double.NaN : b.x(side, what[k], first + i);
        return r;
    }

    /** the values of bar i; finished bars are kept a little while */
    Object[] values(int i) {
        if (last == null || count != b.n || i != from || i >= b.finished - ahead) { last = span(i, i); from = i; count = b.n; }
        Object[] r = new Object[outs];
        for (int k = 0; k < outs; k++) r[k] = Array.get(last[k], 0);
        return r;
    }

    boolean whole(int k) { return f.getOutputParameterInfo(k).getType() == OutputParameterInfo.Type.INT; }

    @Override double[] row(int i) {
        Object[] v = values(i);
        double[] r = new double[outs];
        for (int k = 0; k < outs; k++) r[k] = v[k] instanceof Number x ? x.doubleValue() : Double.NaN;
        return r;
    }
}

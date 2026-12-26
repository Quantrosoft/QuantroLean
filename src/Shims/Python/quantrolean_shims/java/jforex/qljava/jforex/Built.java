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

import com.dukascopy.api.IBar;
import com.dukascopy.api.IIndicators.AppliedPrice;
import com.dukascopy.api.IIndicators.MaType;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.indicators.IIndicator;
import com.dukascopy.api.indicators.IIndicatorContext;
import com.dukascopy.api.indicators.IndicatorInfo;
import com.dukascopy.api.indicators.IndicatorResult;
import com.dukascopy.api.indicators.InputParameterInfo;
import com.dukascopy.api.indicators.OptInputParameterInfo;
import com.dukascopy.api.indicators.OutputParameterInfo;

/** One of the layer's functions as an object, as a program's own indicator uses it: arrays in, arrays out. */
final class Built implements IIndicator {
    private final String name;
    private final Functions.About about;
    private final Object[] options;
    private final Object[] out;
    private Object in;

    Built(String name) {
        this.name = Functions.name(name);
        about = Functions.KNOWN.get(this.name);
        options = about.options().clone();
        out = new Object[about.outs()];
    }

    /** bars held in arrays: open, close, high, low, volume, or one series of numbers for all of them */
    private static final class Held extends Bars {
        private final double[][] x;
        Held(Object in) {
            if (in instanceof double[] d) x = new double[][] {d, d, d, d, d};
            else if (in instanceof IBar[] b) {
                x = new double[5][b.length];
                for (int i = 0; i < b.length; i++) { x[0][i] = b[i].getOpen(); x[1][i] = b[i].getClose(); x[2][i] = b[i].getHigh(); x[3][i] = b[i].getLow(); x[4][i] = b[i].getVolume(); }
            } else x = (double[][]) in;
            n = x[0].length;
            finished = n - 1;
        }
        @Override Instrument instrument() { return Instrument.EURUSD; }
        @Override double x(int side, int what, int i) { return x[switch (what) { case OPEN -> 0; case CLOSE -> 1; case HIGH -> 2; case LOW -> 3; default -> Math.min(4, x.length - 1); }][i]; }
        @Override long start(int i) { return 60000L * i; }
        @Override long end(int i) { return 60000L * (i + 1); }
    }

    private Line line(Object of) { try { return Functions.make(name, new Held(of), 0, AppliedPrice.CLOSE, options); } catch (JFException e) { throw new IllegalStateException(e.getMessage(), e); } }

    @Override public void onStart(IIndicatorContext context) { }
    @Override public IndicatorInfo getIndicatorInfo() { return new IndicatorInfo(name, name, "All", true, false, false, 1, options.length, about.outs()); }
    @Override public InputParameterInfo getInputParameterInfo(int i) { return new InputParameterInfo("In", about.price() ? InputParameterInfo.Type.DOUBLE : InputParameterInfo.Type.PRICE); }
    @Override public OptInputParameterInfo getOptInputParameterInfo(int i) { return new OptInputParameterInfo("Option " + i, OptInputParameterInfo.Type.OTHER, null); }
    @Override public OutputParameterInfo getOutputParameterInfo(int i) { return new OutputParameterInfo("Out " + i, name.startsWith("CDL") ? OutputParameterInfo.Type.INT : OutputParameterInfo.Type.DOUBLE, OutputParameterInfo.DrawingStyle.LINE); }
    @Override public void setInputParameter(int i, Object array) { in = array; }
    @Override public void setOptInputParameter(int i, Object value) { options[i] = options[i] instanceof MaType && value instanceof Number n ? MaType.values()[n.intValue()] : value; }
    @Override public void setOutputParameter(int i, Object array) { out[i] = array; }
    @Override public int getLookback() { return line(new double[] {1}).lookback; }
    @Override public int getLookforward() { return Math.min(100, line(new double[] {1}).ahead); }

    @Override public IndicatorResult calculate(int start, int end) {
        Line l = line(in);
        int a = Math.max(start, l.lookback), n = Math.max(0, end - a + 1);
        for (int k = 0; k < n; k++) {
            double[] r = l.row(a + k);
            for (int c = 0; c < r.length; c++) if (out[c] instanceof double[] d) d[k] = r[c]; else if (out[c] instanceof int[] w) w[k] = (int) r[c];
        }
        return new IndicatorResult(a, n);
    }
}

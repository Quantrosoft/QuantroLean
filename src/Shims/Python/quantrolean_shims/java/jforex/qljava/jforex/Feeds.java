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

import com.dukascopy.api.IIndicators;
import com.dukascopy.api.IIndicators.AppliedPrice;
import com.dukascopy.api.JFException;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.feed.IFeedDescriptor;
import com.dukascopy.api.indicators.IIndicatorCalculator;

/** The calls of an indicator function on a feed; they hand over an object that computes. */
public final class Feeds {
    private Feeds() { }

    public static int[] wholes(double[] x) { int[] r = new int[x.length]; for (int i = 0; i < r.length; i++) r[i] = (int) x[i]; return r; }

    public static IIndicatorCalculator<Double, double[]> one(IIndicators f, String name, IFeedDescriptor feed, OfferSide side, AppliedPrice price, Object... options) {
        return new IIndicatorCalculator<>() {
            @Override public Double calculate(int shift) throws JFException { return f.at(name, feed, side, price, shift, options)[0]; }
            @Override public double[] calculate(long from, long to) throws JFException { return f.over(name, feed, side, price, from, to, options)[0]; }
            @Override public double[] calculate(int before, long time, int after) throws JFException { return f.around(name, feed, side, price, before, time, after, options)[0]; }
        };
    }

    public static IIndicatorCalculator<Integer, int[]> whole(IIndicators f, String name, IFeedDescriptor feed, OfferSide side, AppliedPrice price, Object... options) {
        return new IIndicatorCalculator<>() {
            @Override public Integer calculate(int shift) throws JFException { return (int) f.at(name, feed, side, price, shift, options)[0]; }
            @Override public int[] calculate(long from, long to) throws JFException { return wholes(f.over(name, feed, side, price, from, to, options)[0]); }
            @Override public int[] calculate(int before, long time, int after) throws JFException { return wholes(f.around(name, feed, side, price, before, time, after, options)[0]); }
        };
    }

    /** Heikin-Ashi bars: one array of four prices for each bar in place of four lines */
    public static double[][] turned(double[][] v) {
        double[][] r = new double[v.length == 0 ? 0 : v[0].length][v.length];
        for (int k = 0; k < v.length; k++) for (int i = 0; i < r.length; i++) r[i][k] = v[k][i];
        return r;
    }

    private static double[][] shaped(String name, double[][] v) { return name.equals("heikinAshi") ? turned(v) : v; }

    public static IIndicatorCalculator<double[], double[][]> all(IIndicators f, String name, IFeedDescriptor feed, OfferSide side, AppliedPrice price, Object... options) {
        return new IIndicatorCalculator<>() {
            @Override public double[] calculate(int shift) throws JFException { return f.at(name, feed, side, price, shift, options); }
            @Override public double[][] calculate(long from, long to) throws JFException { return shaped(name, f.over(name, feed, side, price, from, to, options)); }
            @Override public double[][] calculate(int before, long time, int after) throws JFException { return shaped(name, f.around(name, feed, side, price, before, time, after, options)); }
        };
    }
}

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

import com.dukascopy.api.feed.IPointAndFigure;
import com.dukascopy.api.feed.IRangeBar;
import com.dukascopy.api.feed.IRenkoBar;
import com.dukascopy.api.feed.ITickBar;
import com.dukascopy.api.util.DateUtils;

/** A bar as a program gets it. */
record Bar(long time, long end, double open, double close, double low, double high, double volume, long elements) implements IRenkoBar, IRangeBar, ITickBar, IPointAndFigure {
    @Override public long getTime() { return time; }
    @Override public long getEndTime() { return end; }
    @Override public double getOpen() { return open; }
    @Override public double getClose() { return close; }
    @Override public double getLow() { return low; }
    @Override public double getHigh() { return high; }
    @Override public double getVolume() { return volume; }
    @Override public long getFormedElementsCount() { return elements; }
    @Override public Boolean isRising() { return close >= open; }
    @Override public Double getWickPrice() { return close >= open ? low : high; }
    @Override public IRenkoBar getInProgressBar() { return this; }
    @Override public String toString() { return "Bar{" + DateUtils.format(time) + " O: " + open + " C: " + close + " H: " + high + " L: " + low + " V: " + volume + "}"; }
}

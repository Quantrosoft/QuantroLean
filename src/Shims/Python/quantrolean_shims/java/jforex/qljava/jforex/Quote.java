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

import com.dukascopy.api.ITick;
import com.dukascopy.api.util.DateUtils;

/** A tick as a program gets it. */
record Quote(long time, double bid, double ask, double volume) implements ITick {
    @Override public long getTime() { return time; }
    @Override public double getAsk() { return ask; }
    @Override public double getBid() { return bid; }
    @Override public double getAskVolume() { return volume; }
    @Override public double getBidVolume() { return volume; }
    @Override public double[] getAsks() { return new double[] {ask}; }
    @Override public double[] getBids() { return new double[] {bid}; }
    @Override public double[] getAskVolumes() { return new double[] {volume}; }
    @Override public double[] getBidVolumes() { return new double[] {volume}; }
    @Override public double getTotalAskVolume() { return volume; }
    @Override public double getTotalBidVolume() { return volume; }
    @Override public String toString() { return "Tick{" + DateUtils.format(time) + " " + ask + " / " + bid + "}"; }
}

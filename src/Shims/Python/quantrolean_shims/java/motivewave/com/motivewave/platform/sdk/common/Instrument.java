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

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import java.util.TimeZone;

/** The one market of a run. There is one stream of prices, so bid, ask and last are the same. */
public interface Instrument {
    String getSymbol();
    Enums.InstrumentType getType();
    double getTickSize();
    float getLastPrice();
    long getLastTimestamp();
    long getStartOfDay(long time, boolean rth);
    long getEndOfDay(long time, boolean rth);
    long getStartOfWeek(long time, boolean rth);
    boolean isInsideTradingHours(long time, boolean rth);
    void forEachTick(long start, long end, boolean rth, TickOperation op);
    List<Bar> getBars(long start, long end, BarSize size, boolean rth) throws MException;
    default String getUnderlying() { return getSymbol(); }
    default String getActiveSymbol() { return getSymbol(); }
    default String getExchangeSymbol() { return getSymbol(); }
    default Enums.Service getBroker() { return Enums.Service.SIMULATED; }
    default Enums.Service getDataSource() { return Enums.Service.SIMULATED; }
    default double round(double v) { double t = getTickSize(); return Double.isNaN(v) || Double.isInfinite(v) ? v : new BigDecimal(Math.rint(v / t)).multiply(BigDecimal.valueOf(t)).doubleValue(); }
    default float round(float v) { return (float) round((double) v); }
    default String format(double v) { return Double.isNaN(v) ? "" : BigDecimal.valueOf(round(v)).toPlainString(); }
    default String format(float v) { return format((double) v); }
    default int getDefaultQuantity() { return 1; }
    default float getDefaultQuantityAsFloat() { return 1f; }
    default float getQuantityInc() { return 1f; }
    default double getPointSize() { return getType() == Enums.InstrumentType.FOREX ? 10 * getTickSize() : 1.0; }
    default double getPointValue() { return 1.0; }
    default double calcPnL(double move, float qty) { return move * qty * getPointValue(); }
    default double calcPnL(double move, int qty) { return move * qty * getPointValue(); }
    default double calcCommission(float qty) { return 0; }
    default double calcCommission(int qty) { return 0; }
    default float getBidPrice() { return getLastPrice(); }
    default float getAskPrice() { return getLastPrice(); }
    default float getMidpoint() { return getLastPrice(); }
    default float getBuyPrice() { return getLastPrice(); }
    default float getSellPrice() { return getLastPrice(); }
    default float getSpread() { return 0f; }
    default int getLastSize() { return 1; }
    default TimeZone getTimeZone() { return TimeZone.getTimeZone("America/New_York"); }
    default List<Tick> getTicks(long start, long end) { return getTicks(start, end, false); }
    default List<Tick> getTicks(long start, long end, boolean rth) { List<Tick> all = new ArrayList<>(); forEachTick(start, end, rth, all::add); return all; }
    default List<Tick> getTicks(long start, long end, boolean rth, boolean bars) { return getTicks(start, end, rth); }
    default void forEachTick(long start, long end, TickOperation op) { forEachTick(start, end, false, op); }
    default void forEachTick(long start, long end, boolean rth, boolean bars, TickOperation op) { forEachTick(start, end, rth, op); }
    default void forEachBar(long start, long end, BarSize size, boolean rth, BarOperation op) throws MException { for (Bar b : getBars(start, end, size, rth)) op.onBar(b); }
    default void addListener(TickOperation l) { }
    default void removeListener(TickOperation l) { }
    default void addListener(DOMListener l) { }
    default void removeListener(DOMListener l) { }
}

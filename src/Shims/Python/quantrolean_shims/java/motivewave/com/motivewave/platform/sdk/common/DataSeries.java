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

import java.awt.Color;
import java.util.List;

/** The bars of one size and the values a study keeps beside them; every index is a bar, the last may still be forming. */
public interface DataSeries {
    int size();
    BarSize getBarSize();
    Instrument getInstrument();
    /** a price of a bar, of the only instrument there is */
    double price(int index, Enums.BarInput key, Instrument i);
    long getStartTime(int index);
    long getEndTime(int index);
    boolean isBarComplete(int index);
    int findIndex(long time);
    Object getValue(int index, Object key);
    void setValue(int index, Object key, Object v);
    void setComplete(int index, boolean b);
    boolean isComplete(int index);
    void setComplete(int index, Object key, boolean b);
    boolean isComplete(int index, Object key);
    void setSignalTriggered(int index, Object key, boolean b);
    boolean isSignalTriggered(int index, Object key);
    /** what a recursive average remembers of the bars before */
    Calc.Memory memory(Object id);

    default boolean hasData() { return size() > 0; }
    default boolean hasData(Instrument i) { return size() > 0; }
    default Enums.BarData getBarData() { return Enums.BarData.PRICE; }
    default long getStartTime() { return getStartTime(size() - 1); }
    default long getStartTime(Instrument i) { return getStartTime(); }
    default long getEndTime() { return getEndTime(size() - 1); }
    default long getEndTime(Instrument i) { return getEndTime(); }
    default int getStartIndex() { return Math.max(0, size() - 300); }
    default int getEndIndex() { return size() - 1; }
    default long getVisibleStartTime() { return getStartTime(getStartIndex()); }
    default long getVisibleEndTime() { return getEndTime(); }
    default boolean isLatestData() { return true; }
    default boolean isLastBarComplete() { return size() > 0 && isBarComplete(size() - 1); }
    default void setComplete(int index) { setComplete(index, true); }
    default void setComplete(int index, Object key) { setComplete(index, key, true); }
    default boolean isPathBreak(int index, Object key) { return false; }
    default void setPathBreak(int index, Object key, boolean b) { }
    default Double ma(Enums.MAMethod m, int index, int period, Object key) { return Calc.average(this, m, index, period, key, null); }
    default Double ma(Enums.MAMethod m, int index, int period, Enums.BarInput key, Instrument i) { return Calc.average(this, m, index, period, key, i); }
    default Double atr(int index, int period, Instrument i) { return Calc.range(this, index, period, i); }
    default Double atr(int index, int period) { return atr(index, period, null); }
    default Double atr(int period, Instrument i) { return atr(isLastBarComplete() ? size() - 1 : size() - 2, period, i); }
    default Double atr(int period) { return atr(period, null); }
    default Double lowest(int index, int period, Enums.BarInput key) { return Calc.lowest(this, index, period, key, null); }
    default Double highestVisible(Object key) { return Calc.highest(this, size() - 1, 300, key, null); }
    default Double lowestVisible(Object key) { return Calc.lowest(this, size() - 1, 300, key, null); }
    default Double stochasticK(int index, int period, Object key) { return Calc.stochastic(this, index, period, key, key, key, null); }
    default Double stochasticK(int index, int period) { return stochasticK(index, period, (Instrument) null); }
    default Double stochasticK(int index, int period, Instrument i) { return Calc.stochastic(this, index, period, Enums.BarInput.CLOSE, Enums.BarInput.HIGH, Enums.BarInput.LOW, i); }
    default Double stochasticK(int index, int period, Enums.BarInput key, Instrument i) { return Calc.stochastic(this, index, period, key, key, key, i); }
    default float mfm(int index, Instrument i) {
        double h = price(index, Enums.BarInput.HIGH, i), l = price(index, Enums.BarInput.LOW, i), c = price(index, Enums.BarInput.CLOSE, i);
        return h == l ? 0f : (float) ((c - l - (h - c)) / (h - l));
    }
    default float mfm(int index) { return mfm(index, null); }
    default List<SwingPoint> calcSwingPoints(boolean top, int strength) { return Calc.swings(this, top, strength, size()); }
    default List<SwingPoint> calcSwingPoints(boolean top, int strength, int maxBars) { return Calc.swings(this, top, strength, maxBars); }
    default List<SwingPoint> calcSwingPoints(int strength) { return calcSwingPoints(strength, size()); }
    default List<SwingPoint> calcSwingPoints(int strength, int maxBars) {
        List<SwingPoint> all = calcSwingPoints(true, strength, maxBars);
        all.addAll(calcSwingPoints(false, strength, maxBars));
        all.sort(java.util.Comparator.comparingInt(SwingPoint::getIndex));
        return all;
    }
    default float getOpen(int index) { return (float) price(index, Enums.BarInput.OPEN, null); }
    default float getOpen() { return getOpen(size() - 1); }
    default float getOpen(int index, Instrument i) { return (float) price(index, Enums.BarInput.OPEN, i); }
    default float getOpen(Instrument i) { return getOpen(size() - 1, i); }
    default float getAskOpen(int index) { return (float) price(index, Enums.BarInput.OPEN, null); }
    default float getAskOpen() { return getAskOpen(size() - 1); }
    default float getAskOpen(int index, Instrument i) { return (float) price(index, Enums.BarInput.OPEN, i); }
    default float getAskOpen(Instrument i) { return getAskOpen(size() - 1, i); }
    default float getBidOpen(int index) { return (float) price(index, Enums.BarInput.OPEN, null); }
    default float getBidOpen() { return getBidOpen(size() - 1); }
    default float getBidOpen(int index, Instrument i) { return (float) price(index, Enums.BarInput.OPEN, i); }
    default float getBidOpen(Instrument i) { return getBidOpen(size() - 1, i); }
    default float getHigh(int index) { return (float) price(index, Enums.BarInput.HIGH, null); }
    default float getHigh() { return getHigh(size() - 1); }
    default float getHigh(int index, Instrument i) { return (float) price(index, Enums.BarInput.HIGH, i); }
    default float getHigh(Instrument i) { return getHigh(size() - 1, i); }
    default float getAskHigh(int index) { return (float) price(index, Enums.BarInput.HIGH, null); }
    default float getAskHigh() { return getAskHigh(size() - 1); }
    default float getAskHigh(int index, Instrument i) { return (float) price(index, Enums.BarInput.HIGH, i); }
    default float getAskHigh(Instrument i) { return getAskHigh(size() - 1, i); }
    default float getBidHigh(int index) { return (float) price(index, Enums.BarInput.HIGH, null); }
    default float getBidHigh() { return getBidHigh(size() - 1); }
    default float getBidHigh(int index, Instrument i) { return (float) price(index, Enums.BarInput.HIGH, i); }
    default float getBidHigh(Instrument i) { return getBidHigh(size() - 1, i); }
    default float getRealHigh(int index) { return (float) price(index, Enums.BarInput.HIGH, null); }
    default float getRealHigh() { return getRealHigh(size() - 1); }
    default float getLow(int index) { return (float) price(index, Enums.BarInput.LOW, null); }
    default float getLow() { return getLow(size() - 1); }
    default float getLow(int index, Instrument i) { return (float) price(index, Enums.BarInput.LOW, i); }
    default float getLow(Instrument i) { return getLow(size() - 1, i); }
    default float getAskLow(int index) { return (float) price(index, Enums.BarInput.LOW, null); }
    default float getAskLow() { return getAskLow(size() - 1); }
    default float getAskLow(int index, Instrument i) { return (float) price(index, Enums.BarInput.LOW, i); }
    default float getAskLow(Instrument i) { return getAskLow(size() - 1, i); }
    default float getBidLow(int index) { return (float) price(index, Enums.BarInput.LOW, null); }
    default float getBidLow() { return getBidLow(size() - 1); }
    default float getBidLow(int index, Instrument i) { return (float) price(index, Enums.BarInput.LOW, i); }
    default float getBidLow(Instrument i) { return getBidLow(size() - 1, i); }
    default float getRealLow(int index) { return (float) price(index, Enums.BarInput.LOW, null); }
    default float getRealLow() { return getRealLow(size() - 1); }
    default float getClose(int index) { return (float) price(index, Enums.BarInput.CLOSE, null); }
    default float getClose() { return getClose(size() - 1); }
    default float getClose(int index, Instrument i) { return (float) price(index, Enums.BarInput.CLOSE, i); }
    default float getClose(Instrument i) { return getClose(size() - 1, i); }
    default float getAskClose(int index) { return (float) price(index, Enums.BarInput.CLOSE, null); }
    default float getAskClose() { return getAskClose(size() - 1); }
    default float getAskClose(int index, Instrument i) { return (float) price(index, Enums.BarInput.CLOSE, i); }
    default float getAskClose(Instrument i) { return getAskClose(size() - 1, i); }
    default float getBidClose(int index) { return (float) price(index, Enums.BarInput.CLOSE, null); }
    default float getBidClose() { return getBidClose(size() - 1); }
    default float getBidClose(int index, Instrument i) { return (float) price(index, Enums.BarInput.CLOSE, i); }
    default float getBidClose(Instrument i) { return getBidClose(size() - 1, i); }
    default long getVolume(int index) { return (long) price(index, Enums.BarInput.VOLUME, null); }
    default long getVolume() { return getVolume(size() - 1); }
    default long getVolume(int index, Instrument i) { return (long) price(index, Enums.BarInput.VOLUME, i); }
    default long getVolume(Instrument i) { return getVolume(size() - 1, i); }
    default float getVolumeAsFloat(int index) { return (float) price(index, Enums.BarInput.VOLUME, null); }
    default float getVolumeAsFloat() { return getVolumeAsFloat(size() - 1); }
    default float getVolumeAsFloat(int index, Instrument i) { return (float) price(index, Enums.BarInput.VOLUME, i); }
    default float getVolumeAsFloat(Instrument i) { return getVolumeAsFloat(size() - 1, i); }
    default long getOpenInterest(int index) { return 0; }
    default long getOpenInterest() { return 0; }
    default Float getTrueRange(int index, Instrument i) { return (float) (Calc.trueRange(this, index, i)); }
    default Float getTrueRange(int index) { return getTrueRange(index, null); }
    default Float getTrueRange() { return getTrueRange(size() - 1, null); }
    default Float getTrueRange(Instrument i) { return getTrueRange(size() - 1, i); }
    default Float getTypicalPrice(int index, Instrument i) { return (float) (price(index, Enums.BarInput.TP, i)); }
    default Float getTypicalPrice(int index) { return getTypicalPrice(index, null); }
    default Float getTypicalPrice() { return getTypicalPrice(size() - 1, null); }
    default Float getTypicalPrice(Instrument i) { return getTypicalPrice(size() - 1, i); }
    default Float getRange(int index, Instrument i) { return (float) (price(index, Enums.BarInput.HIGH, i) - price(index, Enums.BarInput.LOW, i)); }
    default Float getRange(int index) { return getRange(index, null); }
    default Float getRange() { return getRange(size() - 1, null); }
    default Float getRange(Instrument i) { return getRange(size() - 1, i); }
    default Float getPositiveDM(int index, Instrument i) { return (float) (Calc.directional(this, index, i, true)); }
    default Float getPositiveDM(int index) { return getPositiveDM(index, null); }
    default Float getPositiveDM() { return getPositiveDM(size() - 1, null); }
    default Float getPositiveDM(Instrument i) { return getPositiveDM(size() - 1, i); }
    default Float getNegativeDM(int index, Instrument i) { return (float) (Calc.directional(this, index, i, false)); }
    default Float getNegativeDM(int index) { return getNegativeDM(index, null); }
    default Float getNegativeDM() { return getNegativeDM(size() - 1, null); }
    default Float getNegativeDM(Instrument i) { return getNegativeDM(size() - 1, i); }
    default Double sma(int index, int period, Object key) { return ma(Enums.MAMethod.SMA, index, period, key); }
    default Double sma(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.SMA, index, period, key, i); }
    default Double wma(int index, int period, Object key) { return ma(Enums.MAMethod.WMA, index, period, key); }
    default Double wma(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.WMA, index, period, key, i); }
    default Double ema(int index, int period, Object key) { return ma(Enums.MAMethod.EMA, index, period, key); }
    default Double ema(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.EMA, index, period, key, i); }
    default Double dema(int index, int period, Object key) { return ma(Enums.MAMethod.DEMA, index, period, key); }
    default Double dema(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.DEMA, index, period, key, i); }
    default Double tema(int index, int period, Object key) { return ma(Enums.MAMethod.TEMA, index, period, key); }
    default Double tema(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.TEMA, index, period, key, i); }
    default Double tma(int index, int period, Object key) { return ma(Enums.MAMethod.TMA, index, period, key); }
    default Double tma(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.TMA, index, period, key, i); }
    default Double mema(int index, int period, Object key) { return ma(Enums.MAMethod.MEMA, index, period, key); }
    default Double mema(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.MEMA, index, period, key, i); }
    default Double smma(int index, int period, Object key) { return ma(Enums.MAMethod.SMMA, index, period, key); }
    default Double smma(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.SMMA, index, period, key, i); }
    default Double vwma(int index, int period, Object key) { return ma(Enums.MAMethod.VWMA, index, period, key); }
    default Double vwma(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.VWMA, index, period, key, i); }
    default Double kama(int index, int period, Object key) { return ma(Enums.MAMethod.KAMA, index, period, key); }
    default Double kama(int index, int period, Enums.BarInput key, Instrument i) { return ma(Enums.MAMethod.KAMA, index, period, key, i); }
    default Double std(int index, int period, Object key) { return Calc.std(this, index, period, key, null); }
    default Double std(int index, int period, Enums.BarInput key, Instrument i) { return Calc.std(this, index, period, key, i); }
    default Double highest(int index, int period, Object key) { return Calc.highest(this, index, period, key, null); }
    default Double highest(int index, int period, Enums.BarInput key, Instrument i) { return Calc.highest(this, index, period, key, i); }
    default Double lowest(int index, int period, Object key) { return Calc.lowest(this, index, period, key, null); }
    default Double lowest(int index, int period, Enums.BarInput key, Instrument i) { return Calc.lowest(this, index, period, key, i); }
    default Double sum(int index, int period, Object key) { return Calc.sum(this, index, period, key, null); }
    default Double sum(int index, int period, Enums.BarInput key, Instrument i) { return Calc.sum(this, index, period, key, i); }
    default Double roc(int index, int period, Object key) { return Calc.roc(this, index, period, key, null); }
    default Double roc(int index, int period, Enums.BarInput key, Instrument i) { return Calc.roc(this, index, period, key, i); }
    default Double getDouble(int index, Object key) { return Calc.number(getValue(index, key)) instanceof Number n ? (Double) n.doubleValue() : null; }
    default Double getDouble(int index, Enums.BarInput key, Instrument i) { return (double) price(index, key, i); }
    default double getDouble(int index, Object key, double def) { Double v = getDouble(index, key); return v == null ? def : v; }
    default Double getDouble(long start, Object key) { return getDouble(findIndex(start), key); }
    default Double getDouble(long start, Enums.BarInput key, Instrument i) { return getDouble(findIndex(start), key, i); }
    default Double getDouble(Object key) { return getDouble(size() - 1, key); }
    default Double getDouble(Enums.BarInput key, Instrument i) { return getDouble(size() - 1, key, i); }
    default void setDouble(int index, Object key, Double v) { setValue(index, key, v); }
    default void setDouble(Object key, Double v) { setValue(size() - 1, key, v); }
    default Float getFloat(int index, Object key) { return Calc.number(getValue(index, key)) instanceof Number n ? (Float) n.floatValue() : null; }
    default Float getFloat(int index, Enums.BarInput key, Instrument i) { return (float) price(index, key, i); }
    default float getFloat(int index, Object key, float def) { Float v = getFloat(index, key); return v == null ? def : v; }
    default Float getFloat(long start, Object key) { return getFloat(findIndex(start), key); }
    default Float getFloat(long start, Enums.BarInput key, Instrument i) { return getFloat(findIndex(start), key, i); }
    default Float getFloat(Object key) { return getFloat(size() - 1, key); }
    default Float getFloat(Enums.BarInput key, Instrument i) { return getFloat(size() - 1, key, i); }
    default void setFloat(int index, Object key, Float v) { setValue(index, key, v); }
    default void setFloat(Object key, Float v) { setValue(size() - 1, key, v); }
    default Float getFloat(Object key, float def) { Float v = getFloat(key); return v == null ? (Float) def : v; }
    default int getInt(int index, Object key) { return getValue(index, key) instanceof Number n ? n.intValue() : 0; }
    default int getInt(Object key) { return getInt(size() - 1, key); }
    default void setInt(int index, Object key, int v) { setValue(index, key, v); }
    default void setInt(Object key, int v) { setValue(size() - 1, key, v); }
    default Boolean getBoolean(int index, Object key) { return getValue(index, key) instanceof Boolean b ? b : null; }
    default Boolean getBoolean(Object key) { return getBoolean(size() - 1, key); }
    default boolean getBoolean(int index, Object key, boolean def) { return getValue(index, key) instanceof Boolean b ? b : def; }
    default boolean getBoolean(Object key, boolean def) { return getBoolean(size() - 1, key, def); }
    default void setBoolean(int index, Object key, Boolean v) { setValue(index, key, v); }
    default void setBoolean(Object key, Boolean v) { setValue(size() - 1, key, v); }
    default Object getValue(Object key) { return getValue(size() - 1, key); }
    default void setValue(Object key, Object v) { setValue(size() - 1, key, v); }
    default Object getValue(int index, Enums.BarInput key, Instrument i) { return getDouble(index, key, i); }
    default void setPriceBarColor(int index, Color c) { }
    default void setPriceBarColor(Color c) { }
    default Color getPriceBarColor(int index) { return null; }
    default Color getPriceBarColor() { return null; }
    default void setBarColor(int index, Object key, Color c) { }
    default void setBarColor(Object key, Color c) { }
    default Color getBarColor(int index, Object key) { return null; }
    default Color getBarColor(Object key) { return null; }
    default void setPathColor(int index, Object key, Color c) { }
    default void setPathColor(Object key, Color c) { }
    default Color getPathColor(int index, Object key) { return null; }
    default Color getPathColor(Object key) { return null; }
}

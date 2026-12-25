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
import java.util.TimeZone;

public interface DataContext {
    DataSeries getDataSeries();
    DataSeries getDataSeries(BarSize size);
    Instrument getInstrument();
    long getCurrentTime();
    void signal(int index, Object key, String message, Object value);
    void clearSignal(int index, Object key);
    default BarSize getChartBarSize() { return getDataSeries().getBarSize(); }
    default Instrument getTradeInstrument() { return getInstrument(); }
    default List<Instrument> getInstruments() { return List.of(getInstrument()); }
    default boolean isSignalEnabled(Object key) { return true; }
    default boolean isRTH() { return false; }
    default TimeZone getTimeZone() { return TimeZone.getTimeZone("America/New_York"); }
    default Defaults getDefaults() { return new Defaults(); }
    default boolean isLoadingData() { return false; }
    default boolean isReplayMode() { return true; }
    default Object addNote(float price, String note, TextStyle style) { return note; }
    default Object addNote(float price, String note, Color bg) { return note; }
    default boolean updateNote(Object id, float price, String note, TextStyle style) { return true; }
    default boolean removeNote(Object id) { return true; }
    default void removeAllNotes() { }
    default void clearBarWidths() { }
    default void setBarWidthAt(int index, double w) { }
    default double getBarWidthAt(int index) { return 1; }
}

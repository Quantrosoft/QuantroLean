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
package com.dukascopy.api;

import com.dukascopy.api.drawings.IChartObjectFactory;
import com.dukascopy.api.feed.IFeedDescriptor;
import com.dukascopy.api.indicators.IIndicator;
import com.dukascopy.api.indicators.OutputParameterInfo;

public interface IChart extends Iterable<IChartObject>, IChartPanel {
    default IChartObject draw(String key, IChart.Type type, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default IChartObject draw(String key, IChart.Type type, long time1, double price1, long time2, double price2) { return null; }
    default IChartObject draw(String key, IChart.Type type, long time1, double price1) { return null; }
    default IChartObject drawUnlocked(String key, IChart.Type type, long time1, double price1, long time2, double price2, long time3, double price3) { return null; }
    default IChartObject drawUnlocked(String key, IChart.Type type, long time1, double price1, long time2, double price2) { return null; }
    default IChartObject drawUnlocked(String key, IChart.Type type, long time1, double price1) { return null; }
    default void move(IChartObject objectToMove, long newTime, double newPrice) { }
    default void move(String chartObjectKey, long newTime, double newPrice) { }
    default void comment(String comment) { }
    default void setCommentHorizontalPosition(int position) { }
    default int getCommentHorizontalPosition() { return 0; }
    default void setCommentVerticalPosition(int position) { }
    default int getCommentVerticalPosition() { return 0; }
    default void setCommentFont(java.awt.Font font) { }
    default java.awt.Font getCommentFont() { return null; }
    default void setCommentColor(java.awt.Color color) { }
    default java.awt.Color getCommentColor() { return null; }
    default IChartObject get(String key) { return null; }
    default IChartObject remove(String key) { return null; }
    default void remove(IChartObject chartObject) { }
    default java.util.List<IChartObject> remove(java.util.List<IChartObject> chartObjects) { return java.util.List.of(); }
    default java.util.List<IChartObject> getAll() { return java.util.List.of(); }
    default void removeAll() { }
    default int size() { return 0; }
    default double priceMin(int index) { return 0; }
    default double priceMax(int index) { return 0; }
    default void setVerticalAxisScale(double minPriceValue, double maxPriceValue) { }
    default void setVerticalAutoscale(boolean autoscale) { }
    default int getBarsCount() { return 0; }
    default int windowsTotal() { return 0; }
    default Instrument getInstrument() { return null; }
    default void setInstrument(Instrument instrument) { }
    default Period getSelectedPeriod() { return null; }
    default OfferSide getSelectedOfferSide() { return null; }
    default void addIndicator(IIndicator indicator) { }
    default void addIndicator(IIndicator indicator, Object[] optParams) { }
    default void addIndicator(IIndicator indicator, Object[] optParams, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { }
    default void addSubIndicator(Integer subChartId, IIndicator indicator) { }
    default IChartPanel add(IIndicator indicator) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Period basePeriod) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Instrument instrument, Period period, OfferSide offerSide) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Instrument instrument, Period period, OfferSide offerSide, Period basePeriod) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Period basePeriod, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Period basePeriod, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Instrument instrument, Period period, OfferSide offerSide, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Instrument instrument, Period period, OfferSide offerSide, Period basePeriod, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return null; }
    default void removeIndicator(IIndicator indicator) { }
    default java.util.List<IIndicator> getIndicators() { return java.util.List.of(); }
    default DataType getDataType() { return null; }
    default PriceRange getPriceRange() { return null; }
    default LineBreakLookback getLineBreakLookback() { return null; }
    default ReversalAmount getReversalAmount() { return null; }
    default Filter getFilter() { return null; }
    default IFeedDescriptor getFeedDescriptor() { return null; }
    default void repaint() { }
    default IChartObjectFactory getChartObjectFactory() { return null; }
    default void add(IChartObject chartObject) { }
    default void addToMainChart(IChartObject object) { }
    default void addToSubChart(Integer subChartId, int indicatorId, IChartObject object) { }
    default void addToMainChartUnlocked(IChartObject object) { }
    default Boolean isChartObjectUnlocked(IChartObject chartObject) { return null; }
    default TickBarSize getTickBarSize() { return null; }
    default java.util.List<IChartObject> getStrategyChartObjects() { return java.util.List.of(); }
    default java.awt.image.BufferedImage getImage() { return null; }
    default void setDataPresentationType(DataType.DataPresentationType presentationType) { }
    default DataType.DataPresentationType getDataPresentationType() { return null; }
    default void selectDrawing(String key) { }
    default void selectDrawing(IChartObject chartObject) { }
    default void navigateAndSelectDrawing(String key) { }
    default void navigateAndSelectDrawing(IChartObject chartObject) { }
    default java.util.List<IIndicatorPanel> getIndicatorPanels() { return java.util.List.of(); }
    default void addSubIndicator(IIndicator indicator) { }
    default void addSubIndicatorByPanelIndex(Integer subPanelIndex, IIndicator indicator) { }
    default void addToSubChart(int subPanelIndex, IChartObject chartObject) { }
    default ITimedData[] getLastRequestedData() { return null; }
    default java.util.Map<IIndicator,Object[]> getLastCalculatedIndicatorOutputs() { return java.util.Map.of(); }
    default long getMinTime() { return 0; }
    default long getMaxTime() { return 0; }
    default void setCustomRange(int unitsBefore, long time, int unitsAfter) { }
    default double getMinPrice() { return 0; }
    default double getMaxPrice() { return 0; }
    default boolean isHistoricalTesterChart() { return false; }
    default void setFeedDescriptor(IFeedDescriptor feedDescriptor) { }
    default void setFocus() { }
    default void setChartAutoShiftActive(boolean active) { }
    default boolean isAlive() { return false; }
    default void switchPickingPriceMode(boolean isPickingPrice, IChart.PickingPriceListener listener) { }

    enum Type {
        VLINE, HLINE, ORDER_LINE, ENTRY_ORDER, STOP_LOSS, TAKE_PROFIT, TIMEMARKER, TIMERANGE, PRICEMARKER, POLY_LINE, PENCIL, SHORT_LINE, LONG_LINE, RAY_LINE, TREND, TRENDBYANGLE, FIBOCHANNEL, REGRESSION, CHANNEL, STDDEVCHANNEL, GANNLINE, GANNFAN, GANNGRID, FIBO, FIBOTIMES, FIBOTIMES_PERCENTS, FIBOFAN, FIBOARC, FIBOCIRCLES, EXPANSION, RECTANGLE, TRIANGLE, ELLIPSE, PITCHFORK, SCHIFF_PITCHFORK, MODIFIED_SCHIFF_PITCHFORK, CYCLES, PERCENT, TEXT, LABEL, SCREEN_LABEL, SIGNAL_UP, SIGNAL_DOWN, CANDLESTICK, VOLUME_PROFILE, OHLC_INFORMER, PATTERN_WIDGET, CUSTOM_CHART_WIDGED, XABCD_PATTERN, ABCD_PATTERN, HEAD_AND_SHOULDERS, ELLIOTT_IMPULSE_WAVE, ELLIOTT_TRIANGLE_WAVE, ELLIOTT_TRIPLE_COMBO_WAVE, ELLIOTT_CORRECTION_WAVE, ELLIOTT_DOUBLE_COMBO_WAVE, TRIANGLE_PATTERN
    }

    interface PickingPriceListener { }
}

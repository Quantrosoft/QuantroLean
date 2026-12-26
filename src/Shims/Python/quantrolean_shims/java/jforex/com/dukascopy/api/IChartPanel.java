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

import com.dukascopy.api.indicators.IIndicator;
import com.dukascopy.api.indicators.OutputParameterInfo;
import com.dukascopy.api.instrument.IFinancialInstrument;

public interface IChartPanel {
    default void add(IChartObject chartObject) { }
    default IChartPanel add(IIndicator indicator) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Period basePeriod) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Instrument instrument, Period period, OfferSide offerSide) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Instrument instrument, Period period, OfferSide offerSide, Period basePeriod) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, IFinancialInstrument financialInstrument, Period period, OfferSide offerSide) { return add(indicator, optParams, (Instrument) financialInstrument, period, offerSide); }
    default IChartPanel add(IIndicator indicator, Object[] optParams, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Period basePeriod, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Period basePeriod, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Instrument instrument, Period period, OfferSide offerSide, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, Instrument instrument, Period period, OfferSide offerSide, Period basePeriod, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return null; }
    default IChartPanel add(IIndicator indicator, Object[] optParams, IFinancialInstrument financialInstrument, Period period, OfferSide offerSide, OfferSide[] offerSides, IIndicators.AppliedPrice[] appliedPrices, java.awt.Color[] outputColors, OutputParameterInfo.DrawingStyle[] outputDrawingStyles, int[] outputWidths) { return add(indicator, optParams, (Instrument) financialInstrument, period, offerSide, offerSides, appliedPrices, outputColors, outputDrawingStyles, outputWidths); }
    default java.util.List<IIndicator> getIndicators() { return java.util.List.of(); }
    default IChartObject get(String chartObjectKey) { return null; }
    default java.util.List<IChartObject> getAll() { return java.util.List.of(); }
    default double getMinPrice() { return 0; }
    default double getMaxPrice() { return 0; }
    default void removeIndicator(IIndicator indicator) { }
    default IChartObject remove(String chartObjectKey) { return null; }
    default void remove(IChartObject chartObject) { }
    default void removeAll() { }
}

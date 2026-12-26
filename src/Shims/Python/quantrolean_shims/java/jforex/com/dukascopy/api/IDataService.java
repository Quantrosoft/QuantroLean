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

import com.dukascopy.api.feed.IFeedDescriptor;

public interface IDataService {
    default void addDailyHighLowListener(Instrument instrument, IDailyHighLowListener listener) { }
    default void removeDailyHighLowListener(IDailyHighLowListener listener) { }
    default java.util.Collection<IDailyHighLowListener> getDailyHighLowListeners(Instrument instrument) { return java.util.List.of(); }
    default java.util.Map<Instrument,java.util.Collection<IDailyHighLowListener>> getDailyHighLowListeners() { return java.util.Map.of(); }
    default void removeAllDailyHighLowListeners() { }
    default void addHighLowListener(Period period, Instrument instrument, OfferSide offerSide, IHighLowListener listener) { }
    default void addHighLowListener(Period period, Instrument instrument, IHighLowListener listener) { }
    default void removeHighLowListener(IHighLowListener listener) { }
    default java.util.Collection<IHighLowListener> getHighLowListeners(Period period, Instrument instrument) { return java.util.List.of(); }
    default java.util.Map<Instrument,java.util.Collection<IHighLowListener>> getHighLowListeners(Period period) { return java.util.Map.of(); }
    default java.util.Map<Period,java.util.Map<Instrument,java.util.Collection<IHighLowListener>>> getHighLowListeners() { return java.util.Map.of(); }
    default void removeAllHighLowListeners() { }
    default long getTimeOfFirstCandle(IFeedDescriptor feedDescriptor) { return 0; }
    default long getTimeOfFirstTick(Instrument instrument) { return 0; }
    default long getTimeOfFirstTickBar(Instrument instrument) { return 0; }
    default long getTimeOfFirstCandle(Instrument instrument, Period period) { return 0; }
    default long getTimeOfFirstRangeBar(Instrument instrument, PriceRange priceRange) { return 0; }
    default long getTimeOfFirstPointAndFigure(Instrument instrument, PriceRange priceRange, ReversalAmount reversalAmount) { return 0; }
    default long getTimeOfFirstRenko(Instrument instrument, PriceRange priceRange) { return 0; }
    default long getTimeOfFirstRenko(Instrument instrument, Period timeSession) { return 0; }
    default long getTimeOfFirstLineBreak(Instrument instrument, Period timeSession) { return 0; }
    default long getTimeOfFirstKagi(Instrument instrument, Period timeSession) { return 0; }
    default IFXSentimentIndex getFXSentimentIndex(Instrument instrument) { return null; }
    default IFXSentimentIndex getFXSentimentIndex(Instrument instrument, long time) { return null; }
    default IFXSentimentIndex getFXSentimentIndex(java.util.Currency currency) { return getFXSentimentIndex(com.dukascopy.api.JFCurrency.getInstance(currency.getCurrencyCode())); }
    default IFXSentimentIndex getFXSentimentIndex(ICurrency currency) { return null; }
    default IFXSentimentIndex getFXSentimentIndex(java.util.Currency currency, long time) { return getFXSentimentIndex(com.dukascopy.api.JFCurrency.getInstance(currency.getCurrencyCode()), time); }
    default IFXSentimentIndex getFXSentimentIndex(ICurrency currency, long time) { return null; }
    default boolean isOfflineTime(long time) { return false; }
    default boolean isOfflineTime(long time, Instrument instrument) { return false; }
    default ITimeDomain getOfflineTimeDomain() throws JFException { return null; }
    default ITimeDomain getOfflineTimeDomain(Instrument instrument) { return null; }
    default ITimeDomain getOfflineTimeDomain(int shift) throws JFException { return null; }
    default ITimeDomain getOfflineTimeDomain(int shift, Instrument instrument) { return null; }
    default java.util.Set<ITimeDomain> getOfflineTimeDomains(long from, long to) throws JFException { return java.util.Set.of(); }
    default java.util.Set<ITimeDomain> getOfflineTimeDomains(long from, long to, Instrument instrument) { return java.util.Set.of(); }
    default java.util.Map<String,Object> getServerProperties() { return java.util.Map.of(); }
    default double getLongSwapRateCoefficient(Instrument instrument) { return 0; }
    default double getShortSwapRateCoefficient(Instrument instrument) { return 0; }
    default double getLongSwapInPips(Instrument instrument) { return 0; }
    default double getShortSwapInPips(Instrument instrument) { return 0; }
    default double getLongSwapInAccountCurrency(Instrument instrument, double amount) { return 0; }
    default double getShortSwapInAccountCurrency(Instrument instrument, double amount) { return 0; }
}

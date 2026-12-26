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

import com.dukascopy.api.feed.IBarFeedListener;
import com.dukascopy.api.feed.IFeedDescriptor;
import com.dukascopy.api.feed.IFeedListener;
import com.dukascopy.api.feed.IPointAndFigureFeedListener;
import com.dukascopy.api.feed.IRangeBarFeedListener;
import com.dukascopy.api.feed.IRenkoBarFeedListener;
import com.dukascopy.api.feed.ITailoredFeedDescriptor;
import com.dukascopy.api.feed.ITailoredFeedListener;
import com.dukascopy.api.feed.ITickBarFeedListener;
import com.dukascopy.api.feed.ITickFeedListener;
import com.dukascopy.api.instrument.IFinancialInstrument;

public interface IContext {
    default IEngine getEngine() { return null; }
    default IChart getChart(Instrument instrument) { return null; }
    default java.util.Set<IChart> getCharts(Instrument instrument) { return java.util.Set.of(); }
    default java.util.Set<IChart> getCharts() { return java.util.Set.of(); }
    default IChart getLastActiveChart() { return null; }
    default IChart openChart(IFeedDescriptor feedDescriptor) { return null; }
    default IChart openChart(java.io.File template) { return null; }
    default void saveChart(IChart chart, java.io.File template) { }
    default void closeChart(IChart chart) { }
    default IUserInterface getUserInterface() { return null; }
    default IHistory getHistory() { return null; }
    default IConsole getConsole() { return null; }
    default IIndicators getIndicators() { return null; }
    default IAccount getAccount() { return null; }
    default IDownloadableStrategies getDownloadableStrategies() { return null; }
    default JFUtils getUtils() { return null; }
    default IDataService getDataService() { return null; }
    default IReportService getReportService() { return null; }
    default void setSubscribedInstruments(java.util.Set<Instrument> instruments) { }
    default void setSubscribedInstruments(java.util.Set<Instrument> instruments, boolean lock) { }
    default void unsubscribeInstruments(java.util.Set<Instrument> instruments) { }
    default void setSubscribedFinancialInstruments(java.util.Set<IFinancialInstrument> financialInstruments, boolean lock) { }
    default java.util.Set<Instrument> getSubscribedInstruments() { return java.util.Set.of(); }
    default void stop() { }
    default boolean isStopped() { return false; }
    default boolean isFullAccessGranted() { return false; }
    default <T> java.util.concurrent.Future<T> executeTask(java.util.concurrent.Callable<T> callable) { return null; }
    default java.io.File getFilesDir() { return null; }
    default void pause() { }
    default <T extends ITimedData> void subscribeToFeed(ITailoredFeedDescriptor<T> feedDescriptor, ITailoredFeedListener<T> feedListener) { }
    default <T extends ITimedData> void unsubscribeFromFeed(ITailoredFeedListener<T> feedListener) { }
    default <T extends ITimedData> void unsubscribeFromFeed(ITailoredFeedListener<T> feedListener, ITailoredFeedDescriptor<T> feedDescriptor) { }
    default void subscribeToFeed(IFeedDescriptor feedDescriptor, IFeedListener feedListener) { }
    default void unsubscribeFromFeed(IFeedListener feedListener) { }
    default void unsubscribeFromFeed(IFeedListener feedListener, IFeedDescriptor feedDescriptor) { }
    default void subscribeToTicksFeed(Instrument instrument, ITickFeedListener listener) { }
    default void unsubscribeFromTicksFeed(ITickFeedListener listener) { }
    default void subscribeToBarsFeed(Instrument instrument, Period period, OfferSide offerSide, IBarFeedListener listener) { }
    default void unsubscribeFromBarsFeed(IBarFeedListener listener) { }
    default void addConfigurationChangeListener(String parameter, java.beans.PropertyChangeListener listener) { }
    default void removeConfigurationChangeListener(String parameter, java.beans.PropertyChangeListener listener) { }
    default void setConfigurableChangeListener(ConfigurableChangeListener listener) { }
    default long getTime() { return 0; }
    default void setSubscribedFinancialInstruments(java.util.Set<IFinancialInstrument> financialInstruments) { }
    default IChart getChart(IFinancialInstrument financialInstrument) { return getChart((Instrument) financialInstrument); }
    default java.util.Set<IChart> getCharts(IFinancialInstrument financialInstrument) { return getCharts((Instrument) financialInstrument); }
    default java.util.Set<IFinancialInstrument> getSubscribedFinancialInstruments() { return java.util.Set.of(); }
    default void subscribeToRangeBarFeed(Instrument instrument, OfferSide offerSide, PriceRange priceRange, IRangeBarFeedListener listener) { }
    default void unsubscribeFromRangeBarFeed(IRangeBarFeedListener listener) { }
    default void subscribeToPointAndFigureFeed(Instrument instrument, OfferSide offerSide, PriceRange priceRange, ReversalAmount reversalAmount, IPointAndFigureFeedListener listener) { }
    default void unsubscribeFromPointAndFigureFeed(IPointAndFigureFeedListener listener) { }
    default void subscribeToTickBarFeed(Instrument instrument, OfferSide offerSide, TickBarSize tickBarSize, ITickBarFeedListener listener) { }
    default void unsubscribeFromTickBarFeed(ITickBarFeedListener listener) { }
    default void subscribeToRenkoBarFeed(Instrument instrument, OfferSide offerSide, PriceRange brickSize, IRenkoBarFeedListener listener) { }
    default void unsubscribeFromRenkoBarFeed(IRenkoBarFeedListener listener) { }
}

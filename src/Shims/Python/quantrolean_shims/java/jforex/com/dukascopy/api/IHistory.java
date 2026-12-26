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
import com.dukascopy.api.feed.IFeedListener;
import com.dukascopy.api.feed.IPointAndFigure;
import com.dukascopy.api.feed.IPointAndFigureFeedListener;
import com.dukascopy.api.feed.IRangeBar;
import com.dukascopy.api.feed.IRangeBarFeedListener;
import com.dukascopy.api.feed.IRenkoBar;
import com.dukascopy.api.feed.IRenkoBarFeedListener;
import com.dukascopy.api.feed.ITailoredFeedDescriptor;
import com.dukascopy.api.feed.ITailoredFeedListener;
import com.dukascopy.api.feed.ITickBar;
import com.dukascopy.api.feed.ITickBarFeedListener;
import com.dukascopy.api.instrument.IFinancialInstrument;

public interface IHistory {
    default long getTimeOfLastTick(Instrument instrument) throws JFException { return 0; }
    default ITick getLastTick(Instrument instrument) throws JFException { return null; }
    default long getStartTimeOfCurrentBar(Instrument instrument, Period period) throws JFException { return 0; }
    default IBar getBar(Instrument instrument, Period period, OfferSide side, int shift) throws JFException { return null; }
    default void readTicks(Instrument instrument, long from, long to, LoadingDataListener tickListener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readTicks(Instrument instrument, int numberOfOneSecondIntervalsBefore, long time, int numberOfOneSecondIntervalsAfter, LoadingDataListener tickListener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readBars(Instrument instrument, Period period, OfferSide side, long from, long to, LoadingDataListener barListener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readBars(Instrument instrument, Period period, OfferSide side, Filter filter, long from, long to, LoadingDataListener barListener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readBars(Instrument instrument, Period period, OfferSide side, Filter filter, int numberOfCandlesBefore, long time, int numberOfCandlesAfter, LoadingDataListener barListener, LoadingProgressListener loadingProgress) throws JFException { }
    default java.util.List<ITick> getTicks(Instrument instrument, long from, long to) throws JFException { return java.util.List.of(); }
    default java.util.List<ITick> getTicks(Instrument instrument, int numberOfOneSecondIntervalsBefore, long time, int numberOfOneSecondIntervalsAfter) throws JFException { return java.util.List.of(); }
    default java.util.List<IBar> getBars(Instrument instrument, Period period, OfferSide side, long from, long to) throws JFException { return java.util.List.of(); }
    default java.util.List<IBar> getBars(Instrument instrument, Period period, OfferSide side, Filter filter, long from, long to) throws JFException { return java.util.List.of(); }
    default java.util.List<IBar> getBars(Instrument instrument, Period period, OfferSide side, Filter filter, int numberOfCandlesBefore, long time, int numberOfCandlesAfter) throws JFException { return java.util.List.of(); }
    default long getBarStart(Period period, long time) throws JFException { return 0; }
    default long getNextBarStart(Period period, long barTime) throws JFException { return 0; }
    default long getPreviousBarStart(Period period, long barTime) throws JFException { return 0; }
    default long getTimeForNBarsBack(Period period, long to, int numberOfBars) throws JFException { return 0; }
    default long getTimeForNBarsForward(Period period, long from, int numberOfBars) throws JFException { return 0; }
    default void readOrdersHistory(Instrument instrument, long from, long to, LoadingOrdersListener ordersListener, LoadingProgressListener loadingProgress) throws JFException { }
    default java.util.List<IOrder> getOrdersHistory(Instrument instrument, long from, long to) throws JFException { return java.util.List.of(); }
    default IOrder getHistoricalOrderById(String id) throws JFException { return null; }
    default java.util.List<IOrder> getOpenOrders(Instrument instrument, long from, long to) { return java.util.List.of(); }
    default double getEquity() { return 0; }
    default ITick getTick(Instrument instrument, int shift) throws JFException { return null; }
    default ITimedData getFeedData(IFeedDescriptor feedDescriptor, int shift) throws JFException { return null; }
    default <T extends ITimedData> T getFeedData(ITailoredFeedDescriptor<T> feedDescriptor, int shift) throws JFException { return null; }
    default java.util.List<ITimedData> getFeedData(IFeedDescriptor feedDescriptor, long from, long to) throws JFException { return java.util.List.of(); }
    default <T extends ITimedData> java.util.List<T> getFeedData(ITailoredFeedDescriptor<T> feedDescriptor, long from, long to) throws JFException { return java.util.List.of(); }
    default java.util.List<ITimedData> getFeedData(IFeedDescriptor feedDescriptor, int numberOfFeedBarsBefore, long time, int numberOfFeedBarsAfter) throws JFException { return java.util.List.of(); }
    default <T extends ITimedData> java.util.List<T> getFeedData(ITailoredFeedDescriptor<T> feedDescriptor, int numberOfFeedBarsBefore, long time, int numberOfFeedBarsAfter) throws JFException { return java.util.List.of(); }
    default void readFeedData(IFeedDescriptor feedDescriptor, long from, long to, IFeedListener feedListener, LoadingProgressListener loadingProgress) throws JFException { }
    default <T extends ITimedData> void readFeedData(ITailoredFeedDescriptor<T> feedDescriptor, long from, long to, ITailoredFeedListener<T> feedListener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readFeedData(IFeedDescriptor feedDescriptor, int numberOfFeedDataBefore, long time, int numberOfFeedDataAfter, IFeedListener feedListener, LoadingProgressListener loadingProgress) throws JFException { }
    default <T extends ITimedData> void readFeedData(ITailoredFeedDescriptor<T> feedDescriptor, int numberOfFeedDataBefore, long time, int numberOfFeedDataAfter, ITailoredFeedListener<T> feedListener, LoadingProgressListener loadingProgress) throws JFException { }
    default <T extends ITimedData> java.util.stream.Stream<T> readFeedData(ITailoredFeedDescriptor<T> feedDescriptor, int numberOfFeedDataBefore, long time, int numberOfFeedDataAfter, LoadingProgressListener loadingProgressListener) throws JFException { return null; }
    default <T extends ITimedData> java.util.stream.Stream<T> readFeedData(ITailoredFeedDescriptor<T> feedDescriptor, long from, long to, LoadingProgressListener loadingProgressListener) throws JFException { return null; }
    default void readTicks(IFinancialInstrument financialInstrument, int numberOfOneSecondIntervalsBefore, long time, int numberOfOneSecondIntervalsAfter, LoadingDataListener tickListener, LoadingProgressListener loadingProgress) throws JFException { readTicks((Instrument) financialInstrument, numberOfOneSecondIntervalsBefore, time, numberOfOneSecondIntervalsAfter, tickListener, loadingProgress); }
    default java.util.List<IBar> getBars(IFinancialInstrument financialInstrument, Period period, OfferSide side, Filter filter, long from, long to) throws JFException { return getBars((Instrument) financialInstrument, period, side, filter, from, to); }
    default long getTimeOfLastTick(IFinancialInstrument financialInstrument) throws JFException { return getTimeOfLastTick((Instrument) financialInstrument); }
    default ITick getLastTick(IFinancialInstrument financialInstrument) throws JFException { return getLastTick((Instrument) financialInstrument); }
    default long getStartTimeOfCurrentBar(IFinancialInstrument financialInstrument, Period period) throws JFException { return getStartTimeOfCurrentBar((Instrument) financialInstrument, period); }
    default IBar getBar(IFinancialInstrument financialInstrument, Period period, OfferSide side, int shift) throws JFException { return getBar((Instrument) financialInstrument, period, side, shift); }
    default java.util.List<ITick> getTicks(IFinancialInstrument financialInstrument, long from, long to) throws JFException { return getTicks((Instrument) financialInstrument, from, to); }
    default java.util.List<ITick> getTicks(IFinancialInstrument financialInstrument, int numberOfOneSecondIntervalsBefore, long time, int numberOfOneSecondIntervalsAfter) throws JFException { return getTicks((Instrument) financialInstrument, numberOfOneSecondIntervalsBefore, time, numberOfOneSecondIntervalsAfter); }
    default java.util.List<IBar> getBars(IFinancialInstrument financialInstrument, Period period, OfferSide side, long from, long to) throws JFException { return getBars((Instrument) financialInstrument, period, side, from, to); }
    default java.util.List<IBar> getBars(IFinancialInstrument financialInstrument, Period period, OfferSide side, Filter filter, int numberOfCandlesBefore, long time, int numberOfCandlesAfter) throws JFException { return getBars((Instrument) financialInstrument, period, side, filter, numberOfCandlesBefore, time, numberOfCandlesAfter); }
    default java.util.List<IOrder> getOrdersHistory(IFinancialInstrument financialInstrument, long from, long to) throws JFException { return getOrdersHistory((Instrument) financialInstrument, from, to); }
    default java.util.List<IOrder> getOpenOrders(IFinancialInstrument financialInstrument, long from, long to) { return getOpenOrders((Instrument) financialInstrument, from, to); }
    default ITick getTick(IFinancialInstrument financialInstrument, int shift) throws JFException { return getTick((Instrument) financialInstrument, shift); }
    default IPointAndFigure getPointAndFigure(Instrument instrument, OfferSide offerSide, PriceRange boxSize, ReversalAmount reversalAmount, int shift) throws JFException { return null; }
    default java.util.List<IPointAndFigure> getPointAndFigures(Instrument instrument, OfferSide offerSide, PriceRange boxSize, ReversalAmount reversalAmount, long from, long to) throws JFException { return java.util.List.of(); }
    default java.util.List<IPointAndFigure> getPointAndFigures(Instrument instrument, OfferSide offerSide, PriceRange boxSize, ReversalAmount reversalAmount, int numberOfBarsBefore, long time, int numberOfBarsAfter) throws JFException { return java.util.List.of(); }
    default void readPointAndFigures(Instrument instrument, OfferSide offerSide, PriceRange boxSize, ReversalAmount reversalAmount, long from, long to, IPointAndFigureFeedListener listener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readPointAndFigures(Instrument instrument, OfferSide offerSide, PriceRange boxSize, ReversalAmount reversalAmount, int numberOfBarsBefore, long time, int numberOfBarsAfter, IPointAndFigureFeedListener listener, LoadingProgressListener loadingProgress) throws JFException { }
    default ITickBar getTickBar(Instrument instrument, OfferSide offerSide, TickBarSize tickBarSize, int shift) throws JFException { return null; }
    default java.util.List<ITickBar> getTickBars(Instrument instrument, OfferSide offerSide, TickBarSize tickBarSize, long from, long to) throws JFException { return java.util.List.of(); }
    default java.util.List<ITickBar> getTickBars(Instrument instrument, OfferSide offerSide, TickBarSize tickBarSize, int numberOfBarsBefore, long time, int numberOfBarsAfter) throws JFException { return java.util.List.of(); }
    default void readTickBars(Instrument instrument, OfferSide offerSide, TickBarSize tickBarSize, long from, long to, ITickBarFeedListener listener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readTickBars(Instrument instrument, OfferSide offerSide, TickBarSize tickBarSize, int numberOfBarsBefore, long time, int numberOfBarsAfter, ITickBarFeedListener listener, LoadingProgressListener loadingProgress) throws JFException { }
    default java.util.List<IRangeBar> getRangeBars(Instrument instrument, OfferSide offerSide, PriceRange priceRange, long from, long to) throws JFException { return java.util.List.of(); }
    default java.util.List<IRangeBar> getRangeBars(Instrument instrument, OfferSide offerSide, PriceRange priceRange, int numberOfBarsBefore, long time, int numberOfBarsAfter) throws JFException { return java.util.List.of(); }
    default void readRangeBars(Instrument instrument, OfferSide offerSide, PriceRange priceRange, long from, long to, IRangeBarFeedListener listener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readRangeBars(Instrument instrument, OfferSide offerSide, PriceRange priceRange, int numberOfBarsBefore, long time, int numberOfBarsAfter, IRangeBarFeedListener listener, LoadingProgressListener loadingProgress) throws JFException { }
    default IRangeBar getRangeBar(Instrument instrument, OfferSide offerSide, PriceRange priceRange, int shift) throws JFException { return null; }
    default IRenkoBar getRenkoBar(Instrument instrument, OfferSide offerSide, PriceRange brickSize, int shift) throws JFException { return null; }
    default java.util.List<IRenkoBar> getRenkoBars(Instrument instrument, OfferSide offerSide, PriceRange brickSize, long from, long to) throws JFException { return java.util.List.of(); }
    default java.util.List<IRenkoBar> getRenkoBars(Instrument instrument, OfferSide offerSide, PriceRange brickSize, int numberOfBarsBefore, long time, int numberOfBarsAfter) throws JFException { return java.util.List.of(); }
    default void readRenkoBars(Instrument instrument, OfferSide offerSide, PriceRange brickSize, long from, long to, IRenkoBarFeedListener listener, LoadingProgressListener loadingProgress) throws JFException { }
    default void readRenkoBars(Instrument instrument, OfferSide offerSide, PriceRange brickSize, int numberOfBarsBefore, long time, int numberOfBarsAfter, IRenkoBarFeedListener listener, LoadingProgressListener loadingProgress) throws JFException { }
}

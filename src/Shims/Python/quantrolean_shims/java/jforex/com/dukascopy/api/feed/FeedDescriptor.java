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
package com.dukascopy.api.feed;

import com.dukascopy.api.DataType;
import com.dukascopy.api.Filter;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.LineBreakLookback;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.PriceRange;
import com.dukascopy.api.ReversalAmount;
import com.dukascopy.api.TickBarSize;

public class FeedDescriptor implements IFeedDescriptor {
    private Instrument instrument;
    private OfferSide offerSide = OfferSide.BID;
    private DataType dataType;
    private Period period = Period.TICK;
    private PriceRange priceRange;
    private ReversalAmount reversalAmount;
    private TickBarSize tickBarSize;
    private Filter filter = Filter.NO_FILTER;
    private Period renkoSession;
    private Period timeSession;
    private CreationPoint creationPoint;
    private LineBreakLookback lineBreakLookback;
    public FeedDescriptor() {  }
    public FeedDescriptor(DataType dataType, Instrument instrument, Period period, OfferSide offerSide) { this.dataType = dataType; this.instrument = instrument; this.period = period; this.offerSide = offerSide; }
    public FeedDescriptor(DataType dataType, Instrument instrument, Period period, OfferSide offerSide, PriceRange priceRange, ReversalAmount reversalAmount, TickBarSize tickBarSize, Filter filter) { this.dataType = dataType; this.instrument = instrument; this.period = period; this.offerSide = offerSide; this.priceRange = priceRange; this.reversalAmount = reversalAmount; this.tickBarSize = tickBarSize; this.filter = filter; }
    public FeedDescriptor(IFeedDescriptor feedDescriptor) { instrument = feedDescriptor.getInstrument(); offerSide = feedDescriptor.getOfferSide(); dataType = feedDescriptor.getDataType(); period = feedDescriptor.getPeriod(); priceRange = feedDescriptor.getPriceRange(); reversalAmount = feedDescriptor.getReversalAmount(); tickBarSize = feedDescriptor.getTickBarSize(); filter = feedDescriptor.getFilter(); timeSession = feedDescriptor.getTimeSession(); creationPoint = feedDescriptor.getCreationPoint(); lineBreakLookback = feedDescriptor.getLineBreakLookback(); }
    public Instrument getInstrument() { return instrument; }
    public void setInstrument(Instrument instrument) { this.instrument = instrument; }
    public OfferSide getOfferSide() { return offerSide; }
    public void setOfferSide(OfferSide offerSide) { this.offerSide = offerSide; }
    public DataType getDataType() { return dataType; }
    public void setDataType(DataType dataType) { this.dataType = dataType; }
    public Period getPeriod() { return period; }
    public void setPeriod(Period period) { this.period = period; }
    public PriceRange getPriceRange() { return priceRange; }
    public void setPriceRange(PriceRange priceRange) { this.priceRange = priceRange; }
    public ReversalAmount getReversalAmount() { return reversalAmount; }
    public void setReversalAmount(ReversalAmount reversalAmount) { this.reversalAmount = reversalAmount; }
    public TickBarSize getTickBarSize() { return tickBarSize; }
    public void setTickBarSize(TickBarSize tickBarSize) { this.tickBarSize = tickBarSize; }
    public Filter getFilter() { return filter; }
    public void setFilter(Filter filter) { this.filter = filter; }
    public void setRenkoSession(Period nissonRenkoSessionPeriod) { this.renkoSession = nissonRenkoSessionPeriod; }
    public Period getRenkoSession() { return renkoSession; }
    public void setTimeSession(Period timeSession) { this.timeSession = timeSession; }
    public Period getTimeSession() { return timeSession; }
    public void setCreationPoint(CreationPoint creationPoint) { this.creationPoint = creationPoint; }
    public CreationPoint getCreationPoint() { return creationPoint; }
    public void setLineBreakLookback(LineBreakLookback numOfLines) { this.lineBreakLookback = numOfLines; }
    public LineBreakLookback getLineBreakLookback() { return lineBreakLookback; }
    private Object[] all() { return new Object[] {dataType, instrument, period, offerSide, priceRange, reversalAmount, tickBarSize, filter}; }
    @Override public int hashCode() { return java.util.Arrays.hashCode(all()); }
    @Override public boolean equals(Object o) { return o instanceof FeedDescriptor f && java.util.Arrays.equals(all(), f.all()); }
    @Override public String toString() { return java.util.Arrays.toString(all()); }
}

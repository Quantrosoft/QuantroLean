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

public interface IFeedDescriptor {
    Period DEFAULT_BASE_PERIOD = Period.TICK;
    Period INFINITE_BASE_PERIOD = Period.INFINITY;
    default Instrument getInstrument() { return null; }
    default void setInstrument(Instrument instrument) { }
    default OfferSide getOfferSide() { return null; }
    default void setOfferSide(OfferSide offerSide) { }
    default DataType getDataType() { return null; }
    default void setDataType(DataType dataType) { }
    default Period getPeriod() { return null; }
    default void setPeriod(Period period) { }
    default PriceRange getPriceRange() { return null; }
    default void setPriceRange(PriceRange priceRange) { }
    default ReversalAmount getReversalAmount() { return null; }
    default void setReversalAmount(ReversalAmount reversalAmount) { }
    default TickBarSize getTickBarSize() { return null; }
    default void setTickBarSize(TickBarSize tickBarSize) { }
    default Filter getFilter() { return null; }
    default void setFilter(Filter filter) { }
    default void setRenkoSession(Period renkoSession) { }
    default Period getRenkoSession() { return null; }
    default void setTimeSession(Period timeSession) { }
    default Period getTimeSession() { return null; }
    default void setCreationPoint(CreationPoint creationPoint) { }
    default CreationPoint getCreationPoint() { return null; }
    default void setLineBreakLookback(LineBreakLookback numOfLines) { }
    default LineBreakLookback getLineBreakLookback() { return null; }
}

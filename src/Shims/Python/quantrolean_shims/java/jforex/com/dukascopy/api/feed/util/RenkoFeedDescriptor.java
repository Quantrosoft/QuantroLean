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
package com.dukascopy.api.feed.util;

import com.dukascopy.api.DataType;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.PriceRange;
import com.dukascopy.api.feed.CreationPoint;
import com.dukascopy.api.feed.FeedDescriptor;
import com.dukascopy.api.feed.IRenkoBar;
import com.dukascopy.api.feed.ITailoredFeedDescriptor;

public class RenkoFeedDescriptor extends FeedDescriptor implements ITailoredFeedDescriptor<IRenkoBar> {
    public RenkoFeedDescriptor(Instrument instrument, PriceRange brickSize, OfferSide offerSide) { setDataType(DataType.RENKO); setInstrument(instrument); setPriceRange(brickSize); setOfferSide(offerSide); }
    public RenkoFeedDescriptor(Instrument instrument, PriceRange brickSize, OfferSide offerSide, Period basePeriod) { setDataType(DataType.RENKO); setInstrument(instrument); setPriceRange(brickSize); setOfferSide(offerSide); setPeriod(basePeriod); }
    public RenkoFeedDescriptor(Instrument instrument, PriceRange brickSize, OfferSide offerSide, Period timeSession, CreationPoint creationPoint) { setDataType(DataType.RENKO); setInstrument(instrument); setPriceRange(brickSize); setOfferSide(offerSide); setTimeSession(timeSession); setCreationPoint(creationPoint); }
    public RenkoFeedDescriptor(Instrument instrument, PriceRange brickSize, OfferSide offerSide, Period timeSession, CreationPoint creationPoint, Period basePeriod) { setDataType(DataType.RENKO); setInstrument(instrument); setPriceRange(brickSize); setOfferSide(offerSide); setTimeSession(timeSession); setCreationPoint(creationPoint); setPeriod(basePeriod); }
}

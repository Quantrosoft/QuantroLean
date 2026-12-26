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
package com.dukascopy.api.indicators;

import com.dukascopy.api.Filter;
import com.dukascopy.api.IIndicators;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;

public class InputParameterInfo {
    private String name;
    private InputParameterInfo.Type type;
    private IIndicators.AppliedPrice appliedPrice;
    private OfferSide offerSide;
    private Period period;
    private Instrument instrument;
    private Filter filter;
    private boolean allowIndependentPeriod;
    private boolean autoAdjustTimeZone;
    public InputParameterInfo() {  }
    public InputParameterInfo(String name, InputParameterInfo.Type type) { this.name = name; this.type = type; }
    public String getName() { return name; }
    public void setName(String name) { this.name = name; }
    public InputParameterInfo.Type getType() { return type; }
    public void setType(InputParameterInfo.Type type) { this.type = type; }
    public IIndicators.AppliedPrice getAppliedPrice() { return appliedPrice; }
    public void setAppliedPrice(IIndicators.AppliedPrice appliedPrice) { this.appliedPrice = appliedPrice; }
    public OfferSide getOfferSide() { return offerSide; }
    public void setOfferSide(OfferSide side) { this.offerSide = side; }
    public Period getPeriod() { return period; }
    public void setPeriod(Period period) { this.period = period; }
    public Instrument getInstrument() { return instrument; }
    public void setInstrument(Instrument instrument) { this.instrument = instrument; }
    public Filter getFilter() { return filter; }
    public void setFilter(Filter filter) { this.filter = filter; }
    public boolean isAllowIndependentPeriod() { return allowIndependentPeriod; }
    public void setAllowIndependentPeriod(boolean allowIndependentPeriod) { this.allowIndependentPeriod = allowIndependentPeriod; }
    public boolean isAutoAdjustTimeZone() { return autoAdjustTimeZone; }
    public void setAutoAdjustTimeZone(boolean autoAdjustTimeZone) { this.autoAdjustTimeZone = autoAdjustTimeZone; }

    public enum Type {
        PRICE, DOUBLE, BAR
    }
}

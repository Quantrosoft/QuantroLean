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

import com.dukascopy.api.IAccount;
import com.dukascopy.api.IConsole;
import com.dukascopy.api.IDataService;
import com.dukascopy.api.IHistory;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFTimeZone;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.feed.IFeedDescriptor;
import com.dukascopy.api.instrument.IFinancialInstrument;

public interface IIndicatorContext {
    default IConsole getConsole() { return null; }
    default IIndicatorsProvider getIndicatorsProvider() { return null; }
    default Instrument getInstrument() { return null; }
    default Period getPeriod() { return null; }
    default OfferSide getOfferSide() { return null; }
    default IHistory getHistory() { return null; }
    default IAccount getAccount() { return null; }
    default IFeedDescriptor getFeedDescriptor() { return null; }
    default JFTimeZone getJFTimeZone() { return null; }
    default Instrument[] getChartInstruments() { return null; }
    default IFinancialInstrument[] getChartFinancialInstruments() { return null; }
    default IDataService getDataService() { return null; }
    default boolean isLive() { return false; }
    default java.io.File getFilesDir() { return null; }
    default <V> java.util.concurrent.Future<V> calculateAsynchronously(java.util.concurrent.Callable<V> task) { return null; }
    default void updateCalculationProgress(int percent) { }
}

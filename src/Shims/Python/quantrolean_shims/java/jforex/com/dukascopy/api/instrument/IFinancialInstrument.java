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
package com.dukascopy.api.instrument;

import com.dukascopy.api.ICurrency;
import com.dukascopy.api.IInstrumentGroup;

public interface IFinancialInstrument {
    default IFinancialInstrument.Type getType() { return null; }
    default IInstrumentGroup getGroup() { return null; }
    default String getDescription() { return null; }
    default String getName() { return null; }
    default ICurrency getPrimaryJFCurrency() { return null; }
    default ICurrency getSecondaryJFCurrency() { return null; }
    default double getPipValue() { return 0; }
    default int getPipScale() { return 0; }
    default int getTickScale() { return 0; }
    default double getMinTradeAmount() { return 0; }
    default double getTradeAmountIncrement() { return 0; }
    default double getAmountPerContract() { return 0; }
    default double getLeverageUse() { return 0; }
    default String getCountry() { return null; }
    default boolean isExotic() { return false; }
    default java.util.Currency getPrimaryCurrency() { return null; }
    default java.util.Currency getSecondaryCurrency() { return null; }

    enum Type {
        FOREX, CFD, METAL
    }
}

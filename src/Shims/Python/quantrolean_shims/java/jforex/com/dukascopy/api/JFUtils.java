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

import com.dukascopy.api.instrument.IFinancialInstrument;
import com.dukascopy.api.util.IEmailResponse;

public interface JFUtils {
    default double convert(Instrument instrumentFrom, Instrument instrumentTo, double amount) throws JFException { return 0; }
    default double convert(Instrument instrumentFrom, Instrument instrumentTo, double amount, int decimalPlaces) throws JFException { return 0; }
    default double convert(Instrument instrumentFrom, Instrument instrumentTo, double amount, int decimalPlaces, OfferSide offerSide) throws JFException { return 0; }
    default double getRate(ICurrency from, ICurrency to) throws JFException { return 0; }
    default double getRate(ICurrency from, ICurrency to, OfferSide offerSide) throws JFException { return 0; }
    default double convertPipToCurrency(Instrument instrument, ICurrency currency) throws JFException { return 0; }
    default double convertPipToCurrency(Instrument instrument, ICurrency currency, OfferSide offerSide) throws JFException { return 0; }
    default double convertProfitLoss(double profitLoss, ICurrency sourceCurrency, ICurrency targetCurrency, int scale) { return 0; }
    default java.math.BigDecimal convertProfitLoss(java.math.BigDecimal profitLoss, ICurrency sourceCurrency, ICurrency targetCurrency, int scale) { return null; }
    default java.text.DecimalFormat getLocalizedDecimalFormat() { return null; }
    default String getFormattedAmount(java.math.BigDecimal amount, Instrument instrument) { return null; }
    default long getTimeForNPeriodsBack(Period period, long to, int numberOfPeriods) throws JFException { return 0; }
    default long getTimeForNPeriodsForward(Period period, long from, int numberOfPeriods) throws JFException { return 0; }
    default java.util.concurrent.Future<IEmailResponse> sendMail(String to, String subject, String content) throws JFException { return null; }
    default java.math.BigDecimal getAmountPerContract(Instrument instrument) { return null; }
    default java.math.BigDecimal getMinTradeAmount(Instrument instrument) { return null; }
    default double convert(IFinancialInstrument instrumentFrom, IFinancialInstrument instrumentTo, double amount) throws JFException { return convert((Instrument) instrumentFrom, (Instrument) instrumentTo, amount); }
    default double convert(IFinancialInstrument instrumentFrom, IFinancialInstrument instrumentTo, double amount, int decimalPlaces) throws JFException { return convert((Instrument) instrumentFrom, (Instrument) instrumentTo, amount, decimalPlaces); }
    default double convert(IFinancialInstrument instrumentFrom, IFinancialInstrument instrumentTo, double amount, int decimalPlaces, OfferSide offerSide) throws JFException { return convert((Instrument) instrumentFrom, (Instrument) instrumentTo, amount, decimalPlaces, offerSide); }
    default double convertPipToCurrency(Instrument instrument, java.util.Currency currency) throws JFException { return convertPipToCurrency(instrument, com.dukascopy.api.JFCurrency.getInstance(currency.getCurrencyCode())); }
    default double convertPipToCurrency(IFinancialInstrument financialInstrument, ICurrency currency) throws JFException { return convertPipToCurrency((Instrument) financialInstrument, currency); }
    default double convertPipToCurrency(Instrument instrument, java.util.Currency currency, OfferSide offerSide) throws JFException { return convertPipToCurrency(instrument, com.dukascopy.api.JFCurrency.getInstance(currency.getCurrencyCode()), offerSide); }
    default double convertPipToCurrency(IFinancialInstrument financialInstrument, ICurrency currency, OfferSide offerSide) throws JFException { return convertPipToCurrency((Instrument) financialInstrument, currency, offerSide); }
    default void sendMail(String smtpServer, String from, String to, String subject, String content) throws JFException { }
}

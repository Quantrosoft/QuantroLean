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

public interface IOrder {
    default Instrument getInstrument() { return null; }
    default String getLabel() { return null; }
    default String getId() { return null; }
    default long getCreationTime() { return 0; }
    default long getCloseTime() { return 0; }
    default IEngine.OrderCommand getOrderCommand() { return null; }
    default boolean isLong() { return false; }
    default long getFillTime() { return 0; }
    default double getOriginalAmount() { return 0; }
    default double getAmount() { return 0; }
    default double getRequestedAmount() { return 0; }
    default double getOpenPrice() { return 0; }
    default double getClosePrice() { return 0; }
    default double getStopLossPrice() { return 0; }
    default double getTakeProfitPrice() { return 0; }
    default void setStopLossPrice(double price) throws JFException { }
    default void setStopLossPrice(double price, OfferSide side) throws JFException { }
    default void setStopLossPrice(double price, OfferSide side, double trailingStep) throws JFException { }
    default void setLabel(String label) throws JFException { }
    default OfferSide getStopLossSide() { return null; }
    default double getTrailingStep() { return 0; }
    default void setTakeProfitPrice(double price) throws JFException { }
    default String getComment() { return null; }
    default void setComment(String comment) throws JFException { }
    default void setRequestedAmount(double amount) throws JFException { }
    default void setOpenPrice(double price) throws JFException { }
    default void setOpenPrice(double price, double slippage) throws JFException { }
    default void close(double amount, double price, double slippage) throws JFException { }
    default void close(double amount, double price) throws JFException { }
    default void close(double amount) throws JFException { }
    default void close() throws JFException { }
    default IOrder.State getState() { return null; }
    default void setGoodTillTime(long goodTillTime) throws JFException { }
    default long getGoodTillTime() { return 0; }
    default void waitForUpdate(long timeoutMills) { }
    default IMessage waitForUpdate(long timeout, java.util.concurrent.TimeUnit unit) { return null; }
    default IMessage waitForUpdate(IOrder.State... states) throws JFException { return null; }
    default IMessage waitForUpdate(long timeoutMills, IOrder.State... states) throws JFException { return null; }
    default IMessage waitForUpdate(long timeout, java.util.concurrent.TimeUnit unit, IOrder.State... states) throws JFException { return null; }
    default double getProfitLossInPips() { return 0; }
    default double getProfitLossInUSD() { return 0; }
    default double getProfitLossInAccountCurrency() { return 0; }
    default double getCommission() { return 0; }
    default double getCommissionInUSD() { return 0; }
    default java.util.List<IFillOrder> getFillHistory() { return java.util.List.of(); }
    default java.util.List<ICloseOrder> getCloseHistory() { return java.util.List.of(); }
    default boolean isOCO() { return false; }
    default void groupToOco(IOrder second) throws JFException { }
    default void ungroupOco() throws JFException { }
    default IEntryOrder getEntryOrder() { return null; }
    default IEntryOrder getGroupedEntryOrder() { return null; }
    default boolean compare(IOrder order) { return false; }
    default IFinancialInstrument getFinancialInstrument() { return null; }

    enum State {
        CREATED, OPENED, FILLED, CLOSED, CANCELED
    }
}

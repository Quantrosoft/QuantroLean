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

public interface IEngine {
    default IOrder submitOrder(String label, Instrument instrument, IEngine.OrderCommand orderCommand, double amount, double price, double slippage, double stopLossPrice, double takeProfitPrice, long goodTillTime, String comment) throws JFException { return null; }
    default IOrder submitOrder(String label, Instrument instrument, IEngine.OrderCommand orderCommand, double amount, double price, double slippage, double stopLossPrice, double takeProfitPrice, long goodTillTime) throws JFException { return null; }
    default IOrder submitOrder(String label, Instrument instrument, IEngine.OrderCommand orderCommand, double amount, double price, double slippage, double stopLossPrice, double takeProfitPrice) throws JFException { return null; }
    default IOrder submitOrder(String label, Instrument instrument, IEngine.OrderCommand orderCommand, double amount, double price, double slippage) throws JFException { return null; }
    default IOrder submitOrder(String label, Instrument instrument, IEngine.OrderCommand orderCommand, double amount, double price) throws JFException { return null; }
    default IOrder submitOrder(String label, Instrument instrument, IEngine.OrderCommand orderCommand, double amount) throws JFException { return null; }
    default IOrder getOrder(String label) throws JFException { return null; }
    default IOrder getOrderById(String orderId) { return null; }
    default java.util.List<IOrder> getOrders(Instrument instrument) throws JFException { return java.util.List.of(); }
    default java.util.List<IOrder> getOrders() throws JFException { return java.util.List.of(); }
    default IOrder mergeOrders(String label, IOrder... orders) throws JFException { return null; }
    default IOrder mergeOrders(String label, String comment, IOrder... orders) throws JFException { return null; }
    default IOrder mergeOrders(String label, java.util.Collection<IOrder> orders) throws JFException { return null; }
    default IOrder mergeOrders(String label, String comment, java.util.Collection<IOrder> orders) throws JFException { return null; }
    default void closeOrders(IOrder... orders) throws JFException { }
    default void closeOrders(java.util.Collection<IOrder> orders) throws JFException { }
    default IEngine.Type getType() { return null; }
    default void broadcast(String topic, String message) throws JFException { }
    default IEngine.StrategyMode getStrategyMode() { return null; }
    default IEngine.RunMode getRunMode() { return null; }
    default boolean isTradable(Instrument instrument) { return false; }
    default IOrder submitOrder(String label, IFinancialInstrument financialInstrument, IEngine.OrderCommand orderCommand, double amount, double price, double slippage, double stopLossPrice, double takeProfitPrice, long goodTillTime, String comment) throws JFException { return submitOrder(label, (Instrument) financialInstrument, orderCommand, amount, price, slippage, stopLossPrice, takeProfitPrice, goodTillTime, comment); }
    default IOrder submitOrder(String label, IFinancialInstrument financialInstrument, IEngine.OrderCommand orderCommand, double amount, double price, double slippage, double stopLossPrice, double takeProfitPrice, long goodTillTime) throws JFException { return submitOrder(label, (Instrument) financialInstrument, orderCommand, amount, price, slippage, stopLossPrice, takeProfitPrice, goodTillTime); }
    default IOrder submitOrder(String label, IFinancialInstrument financialInstrument, IEngine.OrderCommand orderCommand, double amount, double price, double slippage, double stopLossPrice, double takeProfitPrice) throws JFException { return submitOrder(label, (Instrument) financialInstrument, orderCommand, amount, price, slippage, stopLossPrice, takeProfitPrice); }
    default IOrder submitOrder(String label, IFinancialInstrument financialInstrument, IEngine.OrderCommand orderCommand, double amount, double price, double slippage) throws JFException { return submitOrder(label, (Instrument) financialInstrument, orderCommand, amount, price, slippage); }
    default IOrder submitOrder(String label, IFinancialInstrument financialInstrument, IEngine.OrderCommand orderCommand, double amount, double price) throws JFException { return submitOrder(label, (Instrument) financialInstrument, orderCommand, amount, price); }
    default IOrder submitOrder(String label, IFinancialInstrument financialInstrument, IEngine.OrderCommand orderCommand, double amount) throws JFException { return submitOrder(label, (Instrument) financialInstrument, orderCommand, amount); }
    default java.util.List<IOrder> getOrders(IFinancialInstrument financialInstrument) throws JFException { return getOrders((Instrument) financialInstrument); }
    default void mergeOrders(IOrder... orders) throws JFException { }
    default String getAccount() { return null; }

    enum OrderCommand {
        BUY, SELL, BUYLIMIT, SELLLIMIT, BUYSTOP, SELLSTOP, BUYLIMIT_BYBID, SELLLIMIT_BYASK, BUYSTOP_BYBID, SELLSTOP_BYASK, PLACE_BID, PLACE_OFFER;
        public boolean isLong() { return name().startsWith("BUY") || this == PLACE_BID; }
        public boolean isShort() { return !isLong(); }
        public boolean isConditional() { return this != BUY && this != SELL; }
    }

    enum Type {
        LIVE, DEMO, TEST
    }

    enum RunMode {
        REMOTE, LOCAL
    }

    enum StrategyMode {
        INDEPENDENT, SIGNALS
    }
}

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

public interface IMessage {
    default IMessage.Type getType() { return null; }
    default java.util.Set<IMessage.Reason> getReasons() { return java.util.Set.of(); }
    default String getContent() { return null; }
    default IOrder getOrder() { return null; }
    default long getCreationTime() { return 0; }

    enum Type {
        ORDER_SUBMIT_REJECTED, ORDER_SUBMIT_OK, ORDER_FILL_REJECTED, ORDER_CLOSE_REJECTED, ORDER_CLOSE_OK, ORDER_FILL_OK, ORDERS_MERGE_OK, ORDERS_MERGE_REJECTED, ORDER_CHANGED_OK, ORDER_CHANGED_REJECTED, MAIL, NEWS, CALENDAR, NOTIFICATION, INSTRUMENT_STATUS, CONNECTION_STATUS, STRATEGY_BROADCAST, SENDING_ORDER, STOP_LOSS_LEVEL_CHANGED, WITHDRAWAL
    }

    enum Reason {
        ORDER_CLOSED_BY_SL, ORDER_CLOSED_BY_TP, ORDER_CLOSED_BY_MERGE, ORDER_CHANGED_SL, ORDER_CHANGED_TP, ORDER_CHANGED_AMOUNT, ORDER_CHANGED_PRICE, ORDER_CHANGED_GTT, ORDER_CHANGED_TYPE, ORDER_FULLY_FILLED, ORDER_CHANGED_LABEL, ORDER_CHANGED_COMMENT, UNDEFINED
    }
}

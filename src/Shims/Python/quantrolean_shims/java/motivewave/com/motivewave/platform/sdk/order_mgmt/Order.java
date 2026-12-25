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
package com.motivewave.platform.sdk.order_mgmt;

import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.Instrument;

public interface Order {
    String getOrderId();
    Instrument getInstrument();
    Enums.OrderType getType();
    Enums.OrderAction getAction();
    float getQuantityAsFloat();
    float getAvgFillPrice();
    float getFilledAsFloat();
    long getLastFillTime();
    Object getReferenceID();
    Float getLimitPrice();
    Float getStopPrice();
    Enums.TIF getTIF();
    Float getAdjLimitPrice();
    void setAdjLimitPrice(Float p);
    Float getAdjStopPrice();
    void setAdjStopPrice(Float p);
    float getAdjQuantityAsFloat();
    void setAdjQuantity(float q);
    boolean isCancelled();
    boolean isFilled();
    boolean exists();
    boolean isActive();
    default String getAccountId() { return "run"; }
    default String getExchangeOrderId() { return getOrderId(); }
    boolean isAdjusted();
    default boolean isBuy() { return getAction() == Enums.OrderAction.BUY; }
    default boolean isSell() { return !isBuy(); }
    default int getQuantity() { return Math.round(getQuantityAsFloat()); }
    default int getFilled() { return Math.round(getFilledAsFloat()); }
    default float getLastFillPrice() { return getAvgFillPrice(); }
    default int getAdjQuantity() { return Math.round(getAdjQuantityAsFloat()); }
    default void setAdjQuantity(int q) { setAdjQuantity((float) q); }
    default Enums.TIF getAdjTIF() { return getTIF(); }
    default void setAdjTIF(Enums.TIF t) { }
}

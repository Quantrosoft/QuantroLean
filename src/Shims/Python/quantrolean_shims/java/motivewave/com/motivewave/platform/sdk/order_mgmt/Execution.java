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

/** One fill. */
public class Execution {
    private final Order order;
    private final double pnl;
    private final float position;
    private final Enums.ExecutionType type;
    public Execution(Order order, double pnl, float position, Enums.ExecutionType type) { this.order = order; this.pnl = pnl; this.position = position; this.type = type; }
    public String getId() { return order.getOrderId(); }
    public String getAccountId() { return order.getAccountId(); }
    public Instrument getInstrument() { return order.getInstrument(); }
    public Object getReferenceId() { return order.getReferenceID(); }
    public long getTime() { return order.getLastFillTime(); }
    public Enums.OrderAction getAction() { return order.getAction(); }
    public int getQuantity() { return order.getFilled(); }
    public float getQuantityAsFloat() { return order.getFilledAsFloat(); }
    public float getAvgPrice() { return order.getAvgFillPrice(); }
    public Enums.ExecutionType getType() { return type; }
    public double getPnl() { return pnl; }
    public double getNetPnl() { return pnl; }
    public double getCommission() { return 0; }
    public int getPosition() { return Math.round(position); }
    public float getPositionAsFloat() { return position; }
}

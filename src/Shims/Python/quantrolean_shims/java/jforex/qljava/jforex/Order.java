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
package qljava.jforex;

import com.dukascopy.api.ICloseOrder;
import com.dukascopy.api.IEngine;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.OfferSide;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

/** One order and the position it became. What a program asks for happens when its call has ended or when it waits for the order. */
final class Order implements IOrder {
    static final double MOST = 1e5;      // millions; a program that raises its amount after every order gets here
    final World w;
    final Quotes q;
    final String id;
    String label;
    String comment;
    IEngine.OrderCommand command;
    State state = State.CREATED;
    /** in millions, as the platform counts */
    double amount;
    double first;
    double price;
    double slippage;
    double stop;
    double target;
    OfferSide stopSide;
    double trail;
    double distance;
    double open;
    double close;
    long created;
    long filled;
    long closed;
    long until;
    IOrder partner;
    final List<Runnable> asked = new ArrayList<>();
    final List<ICloseOrder> closes = new ArrayList<>();
    IMessage last;

    Order(World w, Quotes q, String id, String label, IEngine.OrderCommand command, double amount) {
        this.w = w;
        this.q = q;
        this.id = id;
        this.label = label;
        this.command = command;
        this.amount = first = amount;
        stopSide = command.isLong() ? OfferSide.BID : OfferSide.ASK;
        created = w.now;
    }

    boolean live() { return state == State.CREATED || state == State.OPENED || state == State.FILLED; }

    private void ask(Runnable r) throws JFException {
        if (!live()) throw new JFException(JFException.Error.ORDER_STATE_IMMUTABLE, "order " + label + " is " + state);
        asked.add(r);
        w.asked.add(this);
    }

    /** the price the position could be closed at */
    double exit() { return command.isLong() ? q.bid : q.ask; }

    /** profit of `lots` millions between the opening and p, in the account's currency */
    double profit(double lots, double p) { return (command.isLong() ? p - open : open - p) * lots * 1e6 * w.rate(q.instrument.getSecondaryJFCurrency().getCurrencyCode()); }

    @Override public Instrument getInstrument() { return q.instrument; }
    @Override public String getLabel() { return label; }
    @Override public String getId() { return id; }
    @Override public long getCreationTime() { return created; }
    @Override public long getCloseTime() { return closed; }
    @Override public IEngine.OrderCommand getOrderCommand() { return command; }
    @Override public boolean isLong() { return command.isLong(); }
    @Override public long getFillTime() { return filled; }
    @Override public double getOriginalAmount() { return first; }
    @Override public double getAmount() { return amount; }
    @Override public double getRequestedAmount() { return state == State.FILLED ? 0 : amount; }
    @Override public double getOpenPrice() { return state == State.CREATED || state == State.OPENED ? price : open; }
    @Override public double getClosePrice() { return close; }
    @Override public double getStopLossPrice() { return stop; }
    @Override public double getTakeProfitPrice() { return target; }
    @Override public OfferSide getStopLossSide() { return stopSide; }
    @Override public double getTrailingStep() { return trail; }
    @Override public String getComment() { return comment; }
    @Override public State getState() { return state; }
    @Override public long getGoodTillTime() { return until; }
    @Override public double getCommission() { return 0; }
    @Override public List<ICloseOrder> getCloseHistory() { return closes; }
    @Override public boolean isOCO() { return partner != null; }

    @Override public void setStopLossPrice(double p) throws JFException { setStopLossPrice(p, isLong() ? OfferSide.BID : OfferSide.ASK, 0); }
    @Override public void setStopLossPrice(double p, OfferSide side) throws JFException { setStopLossPrice(p, side, 0); }
    @Override public void setStopLossPrice(double p, OfferSide side, double step) throws JFException {
        ask(() -> {
            stop = Double.isNaN(p) || p <= 0 ? 0 : p;
            stopSide = side;
            trail = step;
            distance = stop == 0 || step <= 0 ? 0 : Math.abs(q.quote(side) - stop);
            w.tell(IMessage.Type.ORDER_CHANGED_OK, this, null, IMessage.Reason.ORDER_CHANGED_SL);
        });
    }
    @Override public void setTakeProfitPrice(double p) throws JFException {
        ask(() -> { target = Double.isNaN(p) || p <= 0 ? 0 : p; w.tell(IMessage.Type.ORDER_CHANGED_OK, this, null, IMessage.Reason.ORDER_CHANGED_TP); });
    }
    @Override public void setLabel(String s) throws JFException { ask(() -> { label = s; w.tell(IMessage.Type.ORDER_CHANGED_OK, this, null, IMessage.Reason.ORDER_CHANGED_LABEL); }); }
    @Override public void setComment(String s) throws JFException { ask(() -> { comment = s; w.tell(IMessage.Type.ORDER_CHANGED_OK, this, null, IMessage.Reason.ORDER_CHANGED_COMMENT); }); }
    @Override public void setGoodTillTime(long ms) throws JFException { ask(() -> { until = ms; w.tell(IMessage.Type.ORDER_CHANGED_OK, this, null, IMessage.Reason.ORDER_CHANGED_GTT); }); }
    @Override public void setOpenPrice(double p, double slip) throws JFException { slippage = slip; setOpenPrice(p); }
    @Override public void setOpenPrice(double p) throws JFException {
        if (state == State.FILLED) throw new JFException(JFException.Error.ORDER_STATE_IMMUTABLE, "order " + label + " is filled");
        ask(() -> {
            if (state == State.FILLED) { w.tell(IMessage.Type.ORDER_CHANGED_REJECTED, this, "filled before", IMessage.Reason.UNDEFINED); return; }
            price = p;
            w.tell(IMessage.Type.ORDER_CHANGED_OK, this, null, IMessage.Reason.ORDER_CHANGED_PRICE);
        });
    }
    @Override public void setRequestedAmount(double lots) throws JFException {
        ask(() -> {
            if (state == State.FILLED) { w.tell(IMessage.Type.ORDER_CHANGED_REJECTED, this, "filled before", IMessage.Reason.UNDEFINED); return; }
            if (lots <= 0) { w.cancel(this, null); return; }
            amount = first = lots;
            w.tell(IMessage.Type.ORDER_CHANGED_OK, this, null, IMessage.Reason.ORDER_CHANGED_AMOUNT);
        });
    }
    @Override public void close(double lots, double p, double slip) throws JFException { close(lots); }
    @Override public void close(double lots, double p) throws JFException { close(lots); }
    @Override public void close() throws JFException { close(0); }
    @Override public void close(double lots) throws JFException {
        if (!(lots >= 0 && lots <= MOST)) throw new JFException(JFException.Error.INVALID_AMOUNT, "amount " + lots);
        ask(() -> { if (state == State.FILLED) w.close(this, lots <= 0 ? amount : lots, exit()); else w.cancel(this, null); });
    }
    @Override public void groupToOco(IOrder second) throws JFException { partner = second; ((Order) second).partner = this; }
    @Override public void ungroupOco() { if (partner != null) ((Order) partner).partner = null; partner = null; }

    @Override public void waitForUpdate(long ms) { w.settle(); }
    @Override public IMessage waitForUpdate(long ms, TimeUnit unit) { return update(); }
    @Override public IMessage waitForUpdate(State... states) { return update(); }
    @Override public IMessage waitForUpdate(long ms, State... states) { return update(); }
    @Override public IMessage waitForUpdate(long ms, TimeUnit unit, State... states) { return update(); }
    private IMessage update() { IMessage before = last; w.settle(); return last == before ? null : last; }

    @Override public double getProfitLossInPips() {
        if (filled == 0) return 0;
        double p = state == State.CLOSED ? close : exit();
        return Math.round((isLong() ? p - open : open - p) / q.instrument.getPipValue() * 10) / 10.0;
    }
    @Override public double getProfitLossInUSD() { return getProfitLossInAccountCurrency(); }
    @Override public double getProfitLossInAccountCurrency() { return filled == 0 ? 0 : state == State.CLOSED ? profit(first, close) : profit(amount, exit()); }
    @Override public String toString() { return "[" + id + " " + label + " " + q.instrument + " " + command + " " + state + " " + amount + " at " + getOpenPrice() + "]"; }
}

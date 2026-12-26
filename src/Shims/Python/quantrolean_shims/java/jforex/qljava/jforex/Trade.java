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

import com.dukascopy.api.IEngine;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.JFException.Error;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.List;

/** The order desk. */
final class Trade implements IEngine {
    private final World w;

    Trade(World w) { this.w = w; }

    @Override public IOrder submitOrder(String label, Instrument i, OrderCommand c, double amount) throws JFException { return submitOrder(label, i, c, amount, 0); }
    @Override public IOrder submitOrder(String label, Instrument i, OrderCommand c, double amount, double price) throws JFException { return submitOrder(label, i, c, amount, price, -1); }
    @Override public IOrder submitOrder(String label, Instrument i, OrderCommand c, double amount, double price, double slip) throws JFException { return submitOrder(label, i, c, amount, price, slip, 0, 0); }
    @Override public IOrder submitOrder(String label, Instrument i, OrderCommand c, double amount, double price, double slip, double stop, double target) throws JFException { return submitOrder(label, i, c, amount, price, slip, stop, target, 0); }
    @Override public IOrder submitOrder(String label, Instrument i, OrderCommand c, double amount, double price, double slip, double stop, double target, long until) throws JFException {
        return submitOrder(label, i, c, amount, price, slip, stop, target, until, null);
    }
    @Override public IOrder submitOrder(String label, Instrument i, OrderCommand c, double amount, double price, double slip, double stop, double target, long until, String comment) throws JFException {
        if (c == null) throw new JFException(Error.COMMAND_IS_NULL, "no command");
        name(label);
        if (!(amount > 0 && amount <= Order.MOST)) throw new JFException(Error.INVALID_AMOUNT, "amount " + amount);
        if (i != null && amount * 1e6 < i.getMinTradeAmount() * (1 - 1e-9)) throw new JFException(Error.INVALID_AMOUNT, "amount " + amount + " is less than the market's smallest");
        if (c.isConditional() && !(price > 0)) throw new JFException(Error.ZERO_PRICE_NOT_ALLOWED, "price " + price);
        Quotes q = w.market(i);
        if (q == null || q.minute < 0) throw new JFException(Error.ORDER_INCORRECT, "no quotes of " + i);
        Order o = new Order(w, q, String.valueOf(++w.sent), label, c, amount);
        o.price = Double.isNaN(price) ? 0 : price;
        o.slippage = slip;
        o.stop = stop > 0 ? stop : 0;
        o.target = target > 0 ? target : 0;
        o.until = until;
        o.comment = comment;
        w.orders.add(o);
        w.asked.add(o);
        return o;
    }

    private void name(String label) throws JFException {
        if (label == null || !label.matches("[A-Za-z][A-Za-z0-9_]{0,255}")) throw new JFException(Error.LABEL_INCONSISTENT, "label " + label);
        if (getOrder(label) != null) throw new JFException(Error.LABEL_NOT_UNIQUE, "label " + label);
    }

    @Override public IOrder getOrder(String label) { for (Order o : w.orders) if (o.label.equals(label)) return o; return null; }
    @Override public IOrder getOrderById(String id) { for (Order o : w.orders) if (o.id.equals(id)) return o; for (Order o : w.history) if (o.id.equals(id)) return o; return null; }
    @Override public List<IOrder> getOrders() { return new ArrayList<>(w.orders); }
    @Override public List<IOrder> getOrders(Instrument i) { List<IOrder> r = new ArrayList<>(); for (Order o : w.orders) if (o.q.instrument == i) r.add(o); return r; }

    @Override public void mergeOrders(IOrder... orders) throws JFException { mergeOrders("merged_" + orders[0].getId(), null, Arrays.asList(orders)); }
    @Override public IOrder mergeOrders(String label, IOrder... orders) throws JFException { return mergeOrders(label, null, Arrays.asList(orders)); }
    @Override public IOrder mergeOrders(String label, String comment, IOrder... orders) throws JFException { return mergeOrders(label, comment, Arrays.asList(orders)); }
    @Override public IOrder mergeOrders(String label, Collection<IOrder> orders) throws JFException { return mergeOrders(label, null, orders); }
    @Override public IOrder mergeOrders(String label, String comment, Collection<IOrder> orders) throws JFException {
        name(label);
        w.settle();
        List<Order> parts = new ArrayList<>();
        double net = 0;
        for (IOrder x : orders) {
            Order o = (Order) x;
            if (o.state != IOrder.State.FILLED || !parts.isEmpty() && parts.get(0).q != o.q) throw new JFException(Error.ORDER_INCORRECT, "only filled orders of one market are merged");
            if (o.stop > 0 || o.target > 0) throw new JFException(Error.ORDER_INCORRECT, "an order with a stop or a target is not merged");
            parts.add(o);
            net += o.isLong() ? o.amount : -o.amount;
        }
        if (parts.size() < 2) throw new JFException(Error.ORDER_INCORRECT, "less than two orders to merge");
        Order into = new Order(w, parts.get(0).q, String.valueOf(++w.sent), label, net >= 0 ? OrderCommand.BUY : OrderCommand.SELL, 0);
        into.comment = comment;
        return w.merge(into, parts);
    }

    @Override public void closeOrders(IOrder... orders) throws JFException { for (IOrder o : orders) o.close(); }
    @Override public void closeOrders(Collection<IOrder> orders) throws JFException { for (IOrder o : orders) o.close(); }
    @Override public Type getType() { return Type.TEST; }
    @Override public RunMode getRunMode() { return RunMode.LOCAL; }
    @Override public StrategyMode getStrategyMode() { return StrategyMode.INDEPENDENT; }
    @Override public boolean isTradable(Instrument i) { return w.market(i) != null; }
    @Override public void broadcast(String topic, String message) { w.tell(IMessage.Type.STRATEGY_BROADCAST, null, message); }
}

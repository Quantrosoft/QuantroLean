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
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder.State;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.OfferSide;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.EnumSet;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** The markets, the orders and the account of one run. An order a program sends is filled at the quote of the moment; a stop, a limit or a
    target at its price when the market passes it inside a minute, and at the first price beyond it when a minute opens there. */
final class World {
    static final double LEVERAGE = 100;
    /** use of the margin at which the platform closes the positions */
    static final double CUT = 200;
    /** a market without a quote for so many ms is closed */
    static final long QUIET = 600000;
    final Path folder;
    final long from;
    final double deposit;
    /** false: no order is refused and no position closed for want of margin */
    boolean margined = true;
    long now;
    final Map<Instrument, Quotes> markets = new LinkedHashMap<>();
    final Set<String> missing = new LinkedHashSet<>();
    final List<Order> orders = new ArrayList<>();
    final List<Order> history = new ArrayList<>();
    final Set<Order> asked = new LinkedHashSet<>();
    /** [QUIET-MARKET] what was asked for while a market had no quotes waits for its next one */
    private final Set<Order> later = new LinkedHashSet<>();
    final ArrayDeque<IMessage> messages = new ArrayDeque<>();
    final Map<String, Integer> refused = new LinkedHashMap<>();
    /** entry, exit, units, entry price, exit price, profit in the account's currency, market, side */
    final List<Object[]> trades = new ArrayList<>();
    double balance;
    int sent;
    int cuts;
    private final Map<String, Object[]> rates = new HashMap<>();

    World(Path folder, long from, double deposit) {
        this.folder = folder;
        this.from = from;
        this.deposit = balance = deposit;
    }

    /** a market, followed from now on; null when there are no quotes of it */
    Quotes market(Instrument i) {
        if (i == null) return null;
        Quotes q = markets.get(i);
        if (q == null && !missing.contains(i.toString())) {
            q = Quotes.open(i, folder, from);
            if (q == null) missing.add(i.toString());
            else { q.begin(now); markets.put(i, q); }
        }
        return q;
    }

    private Quotes quotes(Instrument i) {
        Quotes q = i == null ? null : markets.get(i);
        return q != null || i == null ? q : Quotes.open(i, folder, from);
    }

    /** what one unit of a currency is worth in dollars, from whichever way round there are quotes (CHF/USD is a market of the platform, its quotes are those of USD/CHF) */
    double rate(String code) {
        if (code.equals("USD")) return 1;
        Object[] r = rates.computeIfAbsent(code, c -> {
            Quotes q = quotes(Instrument.fromString(c + "/USD")), turned = q == null ? quotes(Instrument.fromString("USD/" + c)) : null;
            return new Object[] {q == null ? turned : q, q != null, 0L, Double.NaN};
        });
        if (r[0] == null) return Double.NaN;
        if (now - (Long) r[2] >= 60000) { double m = ((Quotes) r[0]).middle(now); r[2] = now; r[3] = (Boolean) r[1] ? m : 1 / m; }
        return (Double) r[3];
    }

    double equity() { double e = balance; for (Order o : orders) if (o.state == State.FILLED) e += o.profit(o.amount, o.exit()); return e; }

    /** the margin in dollars; long and short of one market stand against each other */
    double margin() {
        Map<Quotes, double[]> net = new HashMap<>();
        for (Order o : orders) if (o.state == State.FILLED) net.computeIfAbsent(o.q, k -> new double[1])[0] += o.isLong() ? o.amount : -o.amount;
        double m = 0;
        for (var e : net.entrySet()) m += Math.abs(e.getValue()[0]) * 1e6 * value(e.getKey()) / LEVERAGE;
        return m;
    }

    private double value(Quotes q) { return q.bid * rate(q.instrument.getSecondaryJFCurrency().getCurrencyCode()); }

    void tell(IMessage.Type type, Order o, String content, IMessage.Reason... reasons) {
        Set<IMessage.Reason> r = EnumSet.noneOf(IMessage.Reason.class);
        r.addAll(List.of(reasons));
        IMessage m = new Message(type, o, content, r, now);
        if (o != null) o.last = m;
        messages.add(m);
    }

    /** does what the program asked for since the last time */
    void settle() {
        while (!asked.isEmpty()) {
            List<Order> todo = new ArrayList<>(asked);
            asked.clear();
            for (Order o : todo) {
                if (now - o.q.time() > QUIET && !(o.state == State.CREATED && o.command.isConditional())) { later.add(o); continue; }
                if (o.state == State.CREATED) accept(o);
                List<Runnable> a = new ArrayList<>(o.asked);
                o.asked.clear();
                for (Runnable r : a) if (o.live()) r.run(); else tell(IMessage.Type.ORDER_CHANGED_REJECTED, o, "order is " + o.state, IMessage.Reason.UNDEFINED);
            }
        }
    }

    private void accept(Order o) {
        if (o.command.isConditional()) {
            o.state = State.OPENED;
            tell(IMessage.Type.ORDER_SUBMIT_OK, o, null);
            pending(o, true);
            return;
        }
        double p = o.isLong() ? o.q.ask : o.q.bid, slip = Double.isNaN(o.slippage) ? Double.MAX_VALUE : (o.slippage < 0 ? 5 : o.slippage) * o.q.instrument.getPipValue();
        if (o.price > 0 && (o.isLong() ? p - o.price : o.price - p) > slip + 1e-9) { cancel(o, "price moved beyond the slippage"); return; }
        tell(IMessage.Type.ORDER_SUBMIT_OK, o, null);
        fill(o, p);
    }

    void cancel(Order o, String why) {
        boolean waiting = o.state == State.OPENED;
        o.state = State.CANCELED;
        orders.remove(o);
        if (why != null) refused.merge(why, 1, Integer::sum);
        tell(why == null ? IMessage.Type.ORDER_CLOSE_OK : waiting ? IMessage.Type.ORDER_FILL_REJECTED : IMessage.Type.ORDER_SUBMIT_REJECTED, o, why);
    }

    private void fill(Order o, double p) {
        double before = margin();
        o.state = State.FILLED;
        o.open = p;
        if (margined && margin() > Math.max(equity(), before)) { o.state = State.OPENED; o.open = 0; cancel(o, "not enough margin"); return; }
        o.filled = now;
        if (o.trail > 0 && o.stop > 0) o.distance = Math.abs(o.q.quote(o.stopSide) - o.stop);
        tell(IMessage.Type.ORDER_FILL_OK, o, null, IMessage.Reason.ORDER_FULLY_FILLED);
        if (o.partner != null) { Order x = (Order) o.partner; o.ungroupOco(); if (x.state == State.OPENED || x.state == State.CREATED) cancel(x, null); }
    }

    void close(Order o, double lots, double p, IMessage.Reason... why) {
        lots = Math.min(lots, o.amount);
        double gain = o.profit(lots, p);
        balance += gain;
        trades.add(new Object[] {o.filled, now, lots * 1e6, o.open, p, gain, Quotes.file(o.q.instrument), o.isLong() ? "long" : "short"});
        long time = now;
        double part = lots;
        o.closes.add(new ICloseOrder() {
            @Override public long getTime() { return time; }
            @Override public double getPrice() { return p; }
            @Override public double getAmount() { return part; }
        });
        o.close = p;
        if (o.amount - lots > 1e-9) {
            o.amount -= lots;
            tell(IMessage.Type.ORDER_CLOSE_OK, o, null, why);
            return;
        }
        o.state = State.CLOSED;
        o.closed = now;
        orders.remove(o);
        history.add(o);
        tell(IMessage.Type.ORDER_CLOSE_OK, o, null, why);
    }

    /** several positions of one market as one; what stands against each other is settled at the opening prices */
    Order merge(Order into, Collection<Order> parts) {
        double net = 0;
        for (Order o : parts) net += o.isLong() ? o.amount : -o.amount;
        List<Order> with = new ArrayList<>(), against = new ArrayList<>();
        for (Order o : parts) (o.isLong() == net >= 0 ? with : against).add(o);
        for (Order a : against) for (Order b : with) {
            double lots = Math.min(a.amount, b.amount);
            if (lots < 1e-9) continue;
            double gain = b.profit(lots, a.open);
            balance += gain;
            trades.add(new Object[] {b.filled, now, lots * 1e6, b.open, a.open, gain, Quotes.file(b.q.instrument), b.isLong() ? "long" : "short"});
            a.amount -= lots;
            b.amount -= lots;
        }
        double value = 0, left = 0;
        into.filled = Long.MAX_VALUE;
        for (Order b : with) { value += b.amount * b.open; left += b.amount; into.filled = Math.min(into.filled, b.filled); }
        for (Order o : parts) {
            o.state = State.CLOSED;
            o.closed = now;
            o.close = o.exit();
            o.amount = o.first;
            orders.remove(o);
            history.add(o);
            tell(IMessage.Type.ORDER_CLOSE_OK, o, null, IMessage.Reason.ORDER_CLOSED_BY_MERGE);
        }
        into.amount = into.first = left < 1e-9 ? 0 : left;
        into.open = left < 1e-9 ? parts.iterator().next().open : value / left;
        into.state = left < 1e-9 ? State.CLOSED : State.FILLED;
        if (left < 1e-9) { into.closed = now; into.close = into.open; } else orders.add(into);
        tell(IMessage.Type.ORDERS_MERGE_OK, into, null);
        return into;
    }

    /** a waiting order against the quote of the moment; `fresh`: the price may already lie beyond */
    private boolean pending(Order o, boolean fresh) {
        Quotes q = o.q;
        boolean up, ask;
        switch (o.command) {
            case BUYSTOP -> { up = true; ask = true; } case BUYSTOP_BYBID -> { up = true; ask = false; } case SELLSTOP -> { up = false; ask = false; } case SELLSTOP_BYASK -> { up = false; ask = true; }
            case SELLLIMIT, PLACE_OFFER -> { up = true; ask = false; } case SELLLIMIT_BYASK -> { up = true; ask = true; } case BUYLIMIT_BYBID -> { up = false; ask = false; } default -> { up = false; ask = true; }
        }
        double x = ask ? q.ask : q.bid;
        if (up ? x < o.price : x > o.price) return false;
        double level = fresh ? x : passed(q, ask, up, o.price);
        fill(o, o.isLong() ? level + (ask ? 0 : q.ask - q.bid) : level - (ask ? q.ask - q.bid : 0));
        return true;
    }

    /** the price of a level the market has reached: its own when the market came through it inside the minute, else the quote */
    private static double passed(Quotes q, boolean ask, boolean up, double level) {
        double before = ask ? q.askBefore : q.bidBefore, x = ask ? q.ask : q.bid;
        return q.step > 0 && (up ? before <= level : before >= level) ? level : x;
    }

    /** a new quote of a market: orders that expire, are filled, stopped, taken */
    void check(Quotes q) {
        if (!later.isEmpty()) for (Order o : later.toArray(new Order[0])) if (o.q == q) { later.remove(o); asked.add(o); }
        if (orders.isEmpty()) return;
        for (Order o : orders.toArray(new Order[0])) {
            if (o.q != q) continue;
            if (o.state == State.OPENED) {
                if (o.until > 0 && now >= o.until) { cancel(o, null); continue; }
                pending(o, false);
            }
            if (o.state != State.FILLED) continue;
            boolean buy = o.isLong();
            if (o.stop > 0) {
                boolean ask = o.stopSide == OfferSide.ASK;
                double x = ask ? q.ask : q.bid;
                if (buy ? x <= o.stop : x >= o.stop) {
                    double p = passed(q, ask, !buy, o.stop);
                    close(o, o.amount, buy == ask ? (buy ? p - (q.ask - q.bid) : p + (q.ask - q.bid)) : p, IMessage.Reason.ORDER_CLOSED_BY_SL);
                    continue;
                }
                if (o.distance > 0) {
                    double s = buy ? x - o.distance : x + o.distance;
                    if ((buy ? s - o.stop : o.stop - s) >= o.trail * q.instrument.getPipValue()) o.stop = s;
                }
            }
            if (o.target > 0) {
                double x = buy ? q.bid : q.ask;
                if (buy ? x >= o.target : x <= o.target) close(o, o.amount, passed(q, !buy, buy, o.target), IMessage.Reason.ORDER_CLOSED_BY_TP);
            }
        }
    }

    /** closes everything when the margin is used beyond the limit */
    void guard(double equity) {
        if (!margined) return;
        double m = margin();
        if (m <= 0 || equity > m * 100 / CUT) return;
        cuts++;
        for (Order o : orders.toArray(new Order[0])) if (o.state == State.FILLED) close(o, o.amount, o.exit());
    }
}

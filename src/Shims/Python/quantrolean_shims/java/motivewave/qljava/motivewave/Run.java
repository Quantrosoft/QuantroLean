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
package qljava.motivewave;

import com.motivewave.platform.sdk.common.BarSize;
import com.motivewave.platform.sdk.common.DataContext;
import com.motivewave.platform.sdk.common.DataSeries;
import com.motivewave.platform.sdk.common.Defaults;
import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.Instrument;
import com.motivewave.platform.sdk.common.Tick;
import com.motivewave.platform.sdk.order_mgmt.Execution;
import com.motivewave.platform.sdk.order_mgmt.Order;
import com.motivewave.platform.sdk.order_mgmt.OrderContext;
import com.motivewave.platform.sdk.study.Study;
import com.motivewave.platform.sdk.study.StudyHeader;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import qljava.Book;
import qljava.Candles;
import qljava.Clock;
import qljava.Job;

/** A MotiveWave study as a strategy: the bars before the start are history, then it is activated and every bar is told once it has ended.
    A study that asks for updates is told of every minute too, one that reads ticks of the four prices of every minute. */
public final class Run extends Job implements DataContext, OrderContext {
    private Study study;
    private Share share;
    private Series main;
    private Book book;
    private final Map<Long, Series> series = new HashMap<>();
    private final Deque<Runnable> events = new ArrayDeque<>();
    private final List<Execution> executions = new ArrayList<>();
    private final Map<String, Integer> signals = new LinkedHashMap<>();
    private final List<Object> signalList = new ArrayList<>();
    private final List<String> messages = new ArrayList<>();
    private int minute;
    private boolean active;
    private double booked;

    @Override public Book book() { return book; }

    static long sizeOf(BarSize b) {
        if (!b.isLinear()) throw new UnsupportedOperationException("bars of " + b.getType());
        return switch (b.getIntervalType()) { case WEEK -> -7; case MONTH -> -30; case YEAR -> -365; default -> b.getSizeMillis() < 86400000L ? Math.max(60000L, b.getSizeMillis()) : -1; };
    }

    @Override public Map<String, Object> run(Class<?> program, long size) throws Exception {
        BarSize bars = size > 0 ? BarSize.minute((int) (size / 60000)) : size == -7 ? BarSize.week(1) : BarSize.day(1);
        String[] called = settings.getProperty("symbol." + market.name, market.name + "|1").split("[|]");      // [FUTURE-NAMES]
        share = new Share(market, called[0], Double.parseDouble(called[1]));
        book = new Book(this::filled);
        main = new Series(new Candles(market, size), bars, share);
        series.put(size, main);
        Study.log = (level, text) -> { if (messages.size() < 40) messages.add(level + ": " + text); };
        Clock.set(market.t[0]);
        if (!Study.class.isAssignableFrom(program)) throw new IllegalArgumentException("not a study");
        var c = program.getDeclaredConstructor();
        c.setAccessible(true);
        study = (Study) c.newInstance();
        study.setDataContext(this);
        Defaults defaults = new Defaults();
        study.initialize(defaults);
        StudyHeader head = study.getHeader();
        if (head != null) study.getSettings().setBarUpdates(head.requiresBarUpdates() || head.barUpdatesByDefault());
        for (String k : settings.stringPropertyNames()) if (k.startsWith("set.")) study.getSettings().setValue(k.substring(4), value(settings.getProperty(k), study.getSettings().getValue(k.substring(4))));
        study.onLoad(defaults);
        boolean updates = study.getSettings().isBarUpdates(), ticks = overrides("onTick", DataContext.class, Tick.class), opens = overrides("onBarOpen", DataContext.class) || overrides("onBarOpen", OrderContext.class);
        boolean whole = overrides("calculateValues", DataContext.class) || overrides("onDataSeriesUpdated", DataContext.class);
        int history = Math.max(200, Math.min(2000, study.getMinBars(this, bars)));
        for (minute = 0; minute < market.t.length && !(active && expired()); minute++) {
            int k = minute;
            long ms = market.t[k];
            if (!active) {
                boolean end = main.candles.add(k);
                passed(k, end);
                if (!end || main.size() < history) continue;
                Study.begin(study, this);      // an error in the history stops the run: nothing would follow
                study.onDataSeriesUpdated(this);
                active = true;
                study.setState(Enums.StrategyState.ACTIVE);
                study.setEntryState(Enums.EntryState.WAITING_ENTRY);
                tell(() -> study.onActivate(this));
                continue;
            }
            boolean first = ms >= main.candles.end[main.size() - 1];
            Clock.set(ms);
            if (first && market.dayStart(ms) > market.t[k - 1]) for (Book.Ord a : new ArrayList<>(book.live)) if (((Ticket) a.tag).tif == Enums.TIF.DAY) { book.cancel(a); told(() -> study.onOrderCancelled(this, (Ticket) a.tag)); }
            double[] p = Share.path(market, k);
            share.last = p[0];
            book.jump(p[0], ms);
            drain();
            if (first && opens) {
                main.candles.touch(ms, p[0], 0);
                tell(() -> study.onBarOpen((DataContext) this));
                tell(() -> study.onBarOpen((OrderContext) this));
            }
            for (int i = 0; i < 4; i++) {
                if (i > 0) book.walk(p[i], ms);
                share.last = p[i];
                drain();
                if (ticks) {
                    main.candles.touch(ms, p[i], market.v[k] / 4);
                    Tick t = new Share.Quote((float) p[i], (float) (market.v[k] / 4), ms + 15000L * i, i > 0 && p[i] >= p[i - 1]);
                    tell(() -> study.onTick(this, t));
                }
            }
            double volume = ticks ? market.v[k] : 0;
            boolean end = main.candles.add(k);
            main.candles.x[4][main.size() - 1] -= volume;      // the ticks have counted it
            passed(k, end);
            if (end) {
                Study.calculated(study);
                tell(() -> study.onBarClose((DataContext) this));
                if (whole || !Study.calculated(study)) tell(() -> study.onDataSeriesUpdated(this));      // a study that keeps the call for itself
                tell(() -> study.onBarClose((OrderContext) this));
            } else if (updates) {
                tell(() -> study.onBarUpdate((DataContext) this));
                tell(() -> study.onBarUpdate((OrderContext) this));
            }
        }
        Map<String, Object> r = new LinkedHashMap<>();
        r.put("bars", main.size());
        r.put("until", minute == 0 ? 0 : market.t[minute - 1]);
        r.put("history", history);
        r.put("signals", signals);
        if (!signalList.isEmpty()) r.put("signal_list", signalList);
        r.put("updates", updates);
        r.put("ticks", ticks);
        r.put("messages", messages);
        return r;
    }

    private static Object value(String s, Object now) {
        return now instanceof Boolean ? (Object) Boolean.valueOf(s) : now instanceof Integer ? (Object) Integer.valueOf(s) : now instanceof Double ? (Object) Double.valueOf(s) : s;
    }

    private boolean overrides(String name, Class<?>... args) {
        for (Class<?> c = study.getClass(); c != Study.class; c = c.getSuperclass()) {
            try { c.getDeclaredMethod(name, args); return true; } catch (NoSuchMethodException e) { /* its parent may */ }
        }
        return false;
    }

    /** minute k is over: the other sizes of bars, the clock and the quote a market order would get */
    private void passed(int k, boolean end) {
        share.passed = k + 1;
        share.last = book.price = market.c[k];
        for (Series s : series.values()) if (s != main) s.candles.add(k);
        Clock.set(end ? Math.min(main.candles.end[main.size() - 1], k + 1 < market.t.length ? market.t[k + 1] : Long.MAX_VALUE) : market.t[k] + 60000);
        boolean more = k + 1 < market.t.length;
        book.quote = more ? market.o[k + 1] : Double.NaN;
        book.quoteTime = more ? market.t[k + 1] : 0;
    }

    /** a call into the study and what follows from it */
    private void tell(Runnable r) { call(r); drain(); }
    private void told(Runnable r) { events.add(r); }
    private void drain() {
        for (int n = 0; !events.isEmpty(); n++) {
            if (n > 10000) throw new IllegalStateException("10000 events at one moment");
            call(events.poll());
        }
    }

    private void filled(Book.Ord a) {
        Ticket t = (Ticket) a.tag;
        double before = book.pos - a.side * a.qty;
        executions.add(new Execution(t, book.realized - booked, (float) book.pos, book.pos == 0 ? Enums.ExecutionType.EXIT : before != 0 && before > 0 != book.pos > 0 ? Enums.ExecutionType.SAR : Enums.ExecutionType.ENTRY));
        booked = book.realized;
        boolean flat = book.pos == 0;
        study.setLong(flat ? null : (Boolean) (book.pos > 0));
        study.setEntryState(flat ? Enums.EntryState.WAITING_ENTRY : Enums.EntryState.OPEN);
        told(() -> study.onOrderFilled(this, t));
        if (flat) told(() -> study.onPositionClosed(this));
    }

    // ---- DataContext
    @Override public DataContext getDataContext() { return this; }
    @Override public Defaults getDefaults() { return new Defaults(); }
    @Override public DataSeries getDataSeries() { return main; }
    @Override public DataSeries getDataSeries(BarSize b) {
        return b == null ? main : series.computeIfAbsent(sizeOf(b), size -> {
            Series s = new Series(new Candles(market, size), b, share);
            for (int k = 0; k < share.passed; k++) s.candles.add(k);
            return s;
        });
    }
    @Override public Instrument getInstrument() { return share; }
    @Override public long getCurrentTime() { return Clock.millis(); }
    @Override public void signal(int index, Object key, String message, Object value) {
        if (main.isSignalTriggered(index, key)) return;
        main.setSignalTriggered(index, key, true);
        if (!active || index < main.size() - 2) return;
        signals.merge(String.valueOf(key), 1, Integer::sum);
        if ("1".equals(settings.getProperty("signals")) && signalList.size() < 20000) signalList.add(java.util.Arrays.asList(main.getStartTime(index) / 1000, Clock.millis() / 1000, String.valueOf(key), String.valueOf(value), message));
        told(() -> study.onSignal(this, key));
    }
    @Override public void clearSignal(int index, Object key) { main.setSignalTriggered(index, key, false); }

    // ---- OrderContext
    @Override public float getPositionAsFloat() { return (float) book.pos; }
    @Override public float getAvgEntryPrice() { return (float) book.avg; }
    @Override public double getTotalRealizedPnL() { return book.realized * share.point; }
    @Override public double getUnrealizedPnL() { return book.open() * share.point; }
    @Override public double getCashBalance() { return Double.parseDouble(settings.getProperty("deposit")) + book.realized * share.point; }
    @Override public List<Execution> getExecutions() { return executions; }
    @Override public List<Order> getActiveOrders() { List<Order> all = new ArrayList<>(); for (Book.Ord a : book.live) all.add((Ticket) a.tag); return all; }
    @Override public Order create(Object ref, Enums.OrderAction action, Enums.OrderType type, Enums.TIF tif, float qty, float price) {
        char t = type == Enums.OrderType.MARKET ? 'M' : type == Enums.OrderType.LIMIT ? 'L' : 'S';
        return new Ticket(book.order(action == Enums.OrderAction.BUY ? 1 : -1, t, qty, price), share, tif, ref);
    }
    @Override public void submitOrders(List<Order> orders) {
        for (Order o : orders) {
            if (!(o instanceof Ticket t) || t.ord.filled) continue;
            boolean known = t.ord.live;
            t.adjust();
            if (known) told(() -> study.onOrderModified(this, t));
            else if (!t.ord.cancelled && active) { t.sent = true; book.submit(t.ord); }
        }
    }
    @Override public void cancelOrders(List<Order> orders) {
        for (Order o : new ArrayList<>(orders)) if (o instanceof Ticket t && t.ord.live) { book.cancel(t.ord); told(() -> study.onOrderCancelled(this, t)); }
    }

    /** An order of the book as the interface shows it. */
    static final class Ticket implements Order {
        final Book.Ord ord;
        final Enums.TIF tif;
        boolean sent;
        private final Instrument instrument;
        private final Object ref;
        private Float limit;
        private Float stop;
        private Float quantity;

        Ticket(Book.Ord ord, Instrument i, Enums.TIF tif, Object ref) { this.ord = ord; instrument = i; this.tif = tif; this.ref = ref; ord.tag = this; }

        void adjust() {
            if (ord.type == 'L' && limit != null) ord.price = limit;
            if (ord.type == 'S' && stop != null) ord.price = stop;
            if (quantity != null) ord.qty = quantity;
            limit = stop = quantity = null;
        }
        @Override public String getOrderId() { return "o" + ord.id; }
        @Override public Instrument getInstrument() { return instrument; }
        @Override public Enums.OrderType getType() { return ord.type == 'M' ? Enums.OrderType.MARKET : ord.type == 'L' ? Enums.OrderType.LIMIT : Enums.OrderType.STOP; }
        @Override public Enums.OrderAction getAction() { return ord.side > 0 ? Enums.OrderAction.BUY : Enums.OrderAction.SELL; }
        @Override public float getQuantityAsFloat() { return (float) ord.qty; }
        @Override public float getAvgFillPrice() { return (float) ord.fillPrice; }
        @Override public float getFilledAsFloat() { return ord.filled ? (float) ord.qty : 0f; }
        @Override public long getLastFillTime() { return ord.fillTime; }
        @Override public Object getReferenceID() { return ref; }
        @Override public Float getLimitPrice() { return ord.type == 'L' ? (Float) (float) ord.price : null; }
        @Override public Float getStopPrice() { return ord.type == 'S' ? (Float) (float) ord.price : null; }
        @Override public Enums.TIF getTIF() { return tif; }
        @Override public Float getAdjLimitPrice() { return limit == null ? getLimitPrice() : limit; }
        @Override public void setAdjLimitPrice(Float p) { limit = p; }
        @Override public Float getAdjStopPrice() { return stop == null ? getStopPrice() : stop; }
        @Override public void setAdjStopPrice(Float p) { stop = p; }
        @Override public float getAdjQuantityAsFloat() { return quantity == null ? getQuantityAsFloat() : quantity; }
        @Override public void setAdjQuantity(float q) { quantity = q; }
        @Override public boolean isAdjusted() { return limit != null || stop != null || quantity != null; }
        @Override public boolean isCancelled() { return ord.cancelled; }
        @Override public boolean isFilled() { return ord.filled; }
        @Override public boolean exists() { return sent; }
        @Override public boolean isActive() { return ord.live; }
    }
}

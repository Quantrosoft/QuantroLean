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

import com.dukascopy.api.Filter;
import com.dukascopy.api.IAccount;
import com.dukascopy.api.IChart;
import com.dukascopy.api.IConsole;
import com.dukascopy.api.IContext;
import com.dukascopy.api.ICurrency;
import com.dukascopy.api.IDataService;
import com.dukascopy.api.IEngine;
import com.dukascopy.api.IHistory;
import com.dukascopy.api.IIndicators;
import com.dukascopy.api.ITick;
import com.dukascopy.api.ITimeDomain;
import com.dukascopy.api.ITimedData;
import com.dukascopy.api.IUserInterface;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFCurrency;
import com.dukascopy.api.JFException;
import com.dukascopy.api.JFUtils;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.feed.IBarFeedListener;
import com.dukascopy.api.feed.IFeedDescriptor;
import com.dukascopy.api.feed.IFeedListener;
import com.dukascopy.api.feed.IRangeBar;
import com.dukascopy.api.feed.IRangeBarFeedListener;
import com.dukascopy.api.feed.IRenkoBarFeedListener;
import com.dukascopy.api.feed.ITailoredFeedDescriptor;
import com.dukascopy.api.feed.ITailoredFeedListener;
import com.dukascopy.api.feed.ITickBarFeedListener;
import com.dukascopy.api.feed.ITickFeedListener;
import com.dukascopy.api.feed.util.RangeBarFeedDescriptor;
import com.dukascopy.api.feed.util.RenkoFeedDescriptor;
import com.dukascopy.api.feed.util.TickBarFeedDescriptor;
import com.dukascopy.api.feed.util.TimePeriodAggregationFeedDescriptor;
import com.dukascopy.api.indicators.IIndicatorContext;
import com.dukascopy.api.indicators.IIndicatorsProvider;
import java.io.File;
import java.time.DayOfWeek;
import java.time.Instant;
import java.time.ZonedDateTime;
import java.time.temporal.TemporalAdjusters;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Currency;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.Future;
import java.util.concurrent.FutureTask;
import java.util.function.IntConsumer;
import qljava.Market;

/** The platform as a program sees it. */
final class Desk implements IContext {
    final World w;
    final Quotes main;
    final Talk console = new Talk();
    final Trade trade;
    final Past past;
    final Indicators indicators = new Indicators(this);
    final IChart chart;
    boolean stopped;
    /** the program asked for bars or quotes finer than a minute */
    boolean coarse;

    /** someone who is told of the finished bars of a feed */
    static final class Sub {
        final Object who;
        final Object feed;
        final Bars b;
        final IntConsumer call;
        int seen;
        Sub(Object who, Object feed, Bars b, IntConsumer call) { this.who = who; this.feed = feed; this.b = b; this.call = call; seen = b.finished; }
    }
    final List<Sub> subs = new ArrayList<>();
    final List<Object[]> tickSubs = new ArrayList<>();

    Desk(World w, Quotes main, Period period) {
        this.w = w;
        this.main = main;
        trade = new Trade(w);
        past = new Past(this, w);
        Map<String, Object> about = new HashMap<>(Map.of("Instrument", main.instrument, "SelectedPeriod", period, "SelectedOfferSide", OfferSide.BID, "Filter", Filter.WEEKENDS, "BarsCount", 200, "All", new ArrayList<>(), "Indicators", new ArrayList<>(), "ChartType", 0));
        about.put("FeedDescriptor", new TimePeriodAggregationFeedDescriptor(main.instrument, period, OfferSide.BID, Filter.WEEKENDS));
        chart = Stand.of(IChart.class, about);
    }

    /** the size of a period's bars as qljava.Market counts it */
    long size(Period p) throws JFException {
        if (p == null) throw new JFException(JFException.Error.CALL_INCORRECT, "no period");
        if (p == Period.TICK) { coarse = true; return 60000; }
        if (p.interval <= 0) throw new JFException(JFException.Error.CALL_INCORRECT, "no bars of period " + p);
        if (p.interval < 60000) { coarse = true; return 60000; }
        if (p.interval < 86400000) return p.interval;
        if (p.numOfUnits != 1) throw new JFException("bars of " + p + " are not made");
        return switch (p.unit) { case Day -> -1; case Week -> -7; case Month -> -30; default -> -365; };
    }

    Bars bars(Instrument i, Period p) throws JFException {
        Quotes q = w.market(i);
        if (q == null) throw new JFException("no quotes of " + i);
        return q.bars(size(p));
    }

    Bars bars(IFeedDescriptor f) throws JFException {
        switch (f.getDataType()) {
            case TIME_PERIOD_AGGREGATION: return bars(f.getInstrument(), f.getPeriod());
            case RENKO: case PRICE_RANGE_AGGREGATION: case TICK_BAR: {
                Quotes q = w.market(f.getInstrument());
                if (q == null) throw new JFException("no quotes of " + f.getInstrument());
                coarse |= f.getDataType() == com.dukascopy.api.DataType.TICK_BAR;
                List<Object> key = Arrays.asList(f.getDataType(), f.getOfferSide(), f.getPriceRange(), f.getTickBarSize());
                Bricks b = q.bricks.get(key);
                if (b == null) q.bricks.put(key, b = new Bricks(q, f));
                return b;
            }
            default: throw new JFException("bars of feed " + f.getDataType() + " are not made");
        }
    }

    Bars other(Bars b, Instrument i, Period p) {
        if (i == null) i = b.instrument();
        if (p == null) { if (!(b instanceof Series s)) return null; Quotes q = w.market(i); return q == null ? null : q.bars(s.size); }
        try { return bars(i, p); } catch (JFException e) { return null; }
    }

    void follow(Set<Instrument> s) { if (s != null) for (Instrument i : s) { Quotes q = w.market(i); if (q != null) q.told = true; } }

    @Override public IEngine getEngine() { return trade; }
    @Override public IHistory getHistory() { return past; }
    @Override public IIndicators getIndicators() { return indicators; }
    @Override public IConsole getConsole() { return console; }
    @Override public IAccount getAccount() { return account; }
    @Override public JFUtils getUtils() { return utils; }
    @Override public IDataService getDataService() { return data; }
    @Override public IUserInterface getUserInterface() { return screen; }
    @Override public IChart getChart(Instrument i) { return i == main.instrument ? chart : null; }
    @Override public Set<IChart> getCharts(Instrument i) { return i == main.instrument ? getCharts() : new LinkedHashSet<>(); }
    @Override public Set<IChart> getCharts() { return new LinkedHashSet<>(List.of(chart)); }
    @Override public IChart getLastActiveChart() { return chart; }
    @Override public IChart openChart(IFeedDescriptor f) { return chart; }
    @Override public void setSubscribedInstruments(Set<Instrument> s) { follow(s); }
    @Override public void setSubscribedInstruments(Set<Instrument> s, boolean lock) { follow(s); }
    @Override public void unsubscribeInstruments(Set<Instrument> s) { for (Instrument i : s) if (w.markets.containsKey(i)) w.markets.get(i).told = false; }
    @Override public Set<Instrument> getSubscribedInstruments() { Set<Instrument> r = new LinkedHashSet<>(); for (Quotes q : w.markets.values()) if (q.told) r.add(q.instrument); return r; }
    @Override public void stop() { stopped = true; }
    @Override public boolean isStopped() { return stopped; }
    @Override public boolean isFullAccessGranted() { return false; }
    @Override public <T> Future<T> executeTask(Callable<T> c) { FutureTask<T> f = new FutureTask<>(c); f.run(); return f; }
    @Override public File getFilesDir() { return new File(System.getProperty("user.home")); }
    @Override public long getTime() { return w.now; }

    private void sub(Object who, IFeedDescriptor f, java.util.function.BiConsumer<Bars, Integer> call) {
        try { Bars b = bars(f); subs.add(new Sub(who, f, b, i -> call.accept(b, i))); } catch (JFException e) { throw new IllegalArgumentException(e.getMessage(), e); }
    }
    private static int side(OfferSide s) { return s == OfferSide.ASK ? 1 : 0; }

    @Override public void subscribeToFeed(IFeedDescriptor f, IFeedListener l) {
        if (f.getDataType() == com.dukascopy.api.DataType.TICKS) { ticks(l, f.getInstrument(), t -> l.onFeedData(f, t)); return; }
        sub(l, f, (b, i) -> l.onFeedData(f, b.bar(side(f.getOfferSide()), i)));
    }
    @SuppressWarnings("unchecked")
    @Override public <T extends ITimedData> void subscribeToFeed(ITailoredFeedDescriptor<T> f, ITailoredFeedListener<T> l) {
        if (f.getDataType() == com.dukascopy.api.DataType.TICKS) { ticks(l, f.getInstrument(), t -> l.onFeedData(f, (T) t)); return; }
        sub(l, f, (b, i) -> l.onFeedData(f, (T) b.bar(side(f.getOfferSide()), i)));
    }
    private void leave(Object who) { subs.removeIf(s -> s.who == who); tickSubs.removeIf(s -> s[0] == who); }
    @Override public void unsubscribeFromFeed(IFeedListener l) { leave(l); }
    @Override public void unsubscribeFromFeed(IFeedListener l, IFeedDescriptor f) { subs.removeIf(s -> s.who == l && s.feed.equals(f)); }
    @Override public <T extends ITimedData> void unsubscribeFromFeed(ITailoredFeedListener<T> l) { leave(l); }
    private void ticks(Object who, Instrument i, java.util.function.Consumer<ITick> call) { Quotes q = w.market(i); if (q != null) tickSubs.add(new Object[] {who, q, call}); }
    @Override public void subscribeToTicksFeed(Instrument i, ITickFeedListener l) { ticks(l, i, t -> l.onTick(i, t)); }
    @Override public void unsubscribeFromTicksFeed(ITickFeedListener l) { leave(l); }
    @Override public void subscribeToBarsFeed(Instrument i, Period p, OfferSide s, IBarFeedListener l) { sub(l, new TimePeriodAggregationFeedDescriptor(i, p, s), (b, k) -> l.onBar(i, p, s, b.bar(side(s), k))); }
    @Override public void unsubscribeFromBarsFeed(IBarFeedListener l) { leave(l); }
    @Override public void subscribeToRenkoBarFeed(Instrument i, OfferSide s, com.dukascopy.api.PriceRange r, IRenkoBarFeedListener l) { sub(l, new RenkoFeedDescriptor(i, r, s), (b, k) -> l.onBar(i, s, r, b.bar(side(s), k))); }
    @Override public void unsubscribeFromRenkoBarFeed(IRenkoBarFeedListener l) { leave(l); }
    @Override public void subscribeToRangeBarFeed(Instrument i, OfferSide s, com.dukascopy.api.PriceRange r, IRangeBarFeedListener l) { sub(l, new RangeBarFeedDescriptor(i, r, s), (b, k) -> l.onBar(i, s, r, b.bar(side(s), k))); }
    @Override public void unsubscribeFromRangeBarFeed(IRangeBarFeedListener l) { leave(l); }
    @Override public void subscribeToTickBarFeed(Instrument i, OfferSide s, com.dukascopy.api.TickBarSize r, ITickBarFeedListener l) { sub(l, new TickBarFeedDescriptor(i, r, s), (b, k) -> l.onBar(i, s, r, b.bar(side(s), k))); }
    @Override public void unsubscribeFromTickBarFeed(ITickBarFeedListener l) { leave(l); }

    final IAccount account = new IAccount() {
        @Override public Currency getCurrency() { return Currency.getInstance("USD"); }
        @Override public ICurrency getAccountCurrency() { return JFCurrency.getInstance("USD"); }
        @Override public double getEquity() { return w.equity(); }
        @Override public double getBaseEquity() { return w.balance; }
        @Override public double getBalance() { return w.balance; }
        @Override public double getLeverage() { return World.LEVERAGE; }
        @Override public double getUsedMargin() { return w.margin(); }
        @Override public double getUseOfLeverage() { double e = w.equity(); return e > 0 ? 100 * w.margin() / e : 0; }
        @Override public double getCreditLine() { return Math.max(0, w.equity() - w.margin()) * World.LEVERAGE; }
        @Override public int getMarginCutLevel() { return (int) World.CUT; }
        @Override public int getOverWeekEndLeverage() { return 30; }
        @Override public String getAccountId() { return "0"; }
        @Override public String getUserName() { return "user"; }
        @Override public AccountState getAccountState() { return AccountState.OK; }
        @Override public boolean isConnected() { return true; }
    };

    private double rate(ICurrency from, ICurrency to) { return w.rate(from.getCurrencyCode()) / w.rate(to.getCurrencyCode()); }
    private static double round(double x, int places) { return Double.isNaN(x) || Double.isInfinite(x) ? x : java.math.BigDecimal.valueOf(x).setScale(places, java.math.RoundingMode.HALF_EVEN).doubleValue(); }

    private final JFUtils utils = new JFUtils() {
        @Override public double getRate(ICurrency from, ICurrency to) { return rate(from, to); }
        @Override public double getRate(ICurrency from, ICurrency to, OfferSide s) { return rate(from, to); }
        @Override public double convert(Instrument from, Instrument to, double amount) { return amount * rate(from.getPrimaryJFCurrency(), to.getPrimaryJFCurrency()); }
        @Override public double convert(Instrument from, Instrument to, double amount, int places) { return round(convert(from, to, amount), places); }
        @Override public double convert(Instrument from, Instrument to, double amount, int places, OfferSide s) { return convert(from, to, amount, places); }
        @Override public double convertPipToCurrency(Instrument i, ICurrency c) { return i.getPipValue() * rate(i.getSecondaryJFCurrency(), c); }
        @Override public double convertPipToCurrency(Instrument i, ICurrency c, OfferSide s) { return convertPipToCurrency(i, c); }
        @Override public double convertProfitLoss(double x, ICurrency from, ICurrency to, int places) { return round(x * rate(from, to), places); }
        @Override public java.util.concurrent.Future<com.dukascopy.api.util.IEmailResponse> sendMail(String to, String subject, String text) { return java.util.concurrent.CompletableFuture.completedFuture(new com.dukascopy.api.util.IEmailResponse() { }); }
        @Override public java.text.DecimalFormat getLocalizedDecimalFormat() { return new java.text.DecimalFormat(); }
        @Override public long getTimeForNPeriodsBack(Period p, long to, int n) throws JFException { return past.getTimeForNBarsBack(p, to, n); }
        @Override public long getTimeForNPeriodsForward(Period p, long from, int n) throws JFException { return past.getTimeForNBarsForward(p, from, n); }
    };

    private record Closed(long start, long end) implements ITimeDomain {
        @Override public long getStart() { return start; }
        @Override public long getEnd() { return end; }
    }

    /** the weekend that ends after ms */
    private static ITimeDomain weekend(long ms) {
        ZonedDateTime end = Instant.ofEpochMilli(ms).atZone(Market.NEW_YORK).with(TemporalAdjusters.nextOrSame(DayOfWeek.SUNDAY)).toLocalDate().atTime(17, 0).atZone(Market.NEW_YORK);
        if (end.toInstant().toEpochMilli() <= ms) end = end.plusWeeks(1);
        return new Closed(end.minusDays(2).toInstant().toEpochMilli(), end.toInstant().toEpochMilli());
    }

    private final IDataService data = new IDataService() {
        @Override public boolean isOfflineTime(long ms) { return ms >= weekend(ms).getStart(); }
        @Override public boolean isOfflineTime(long ms, Instrument i) { return isOfflineTime(ms); }
        @Override public ITimeDomain getOfflineTimeDomain() { return weekend(w.now); }
        @Override public ITimeDomain getOfflineTimeDomain(Instrument i) { return weekend(w.now); }
        @Override public ITimeDomain getOfflineTimeDomain(int shift) { return weekend(w.now - shift * 604800000L); }
        @Override public ITimeDomain getOfflineTimeDomain(int shift, Instrument i) { return getOfflineTimeDomain(shift); }
        @Override public Set<ITimeDomain> getOfflineTimeDomains(long from, long to) { Set<ITimeDomain> r = new LinkedHashSet<>(); for (ITimeDomain d = weekend(from); d.getStart() <= to; d = weekend(d.getEnd())) r.add(d); return r; }
        @Override public Set<ITimeDomain> getOfflineTimeDomains(long from, long to, Instrument i) { return getOfflineTimeDomains(from, to); }
        private long first(Instrument i) { Quotes q = w.market(i); return q == null || q.t.length == 0 ? -1 : q.t[0]; }
        @Override public long getTimeOfFirstCandle(Instrument i, Period p) { return first(i); }
        @Override public long getTimeOfFirstCandle(IFeedDescriptor f) { return first(f.getInstrument()); }
        @Override public long getTimeOfFirstTick(Instrument i) { return first(i); }
    };

    private final IUserInterface screen = new IUserInterface() {
        private final Map<String, javax.swing.JPanel> tabs = new HashMap<>();
        private javax.swing.JPanel tab(String key) { return tabs.computeIfAbsent(key, k -> new javax.swing.JPanel()); }
        @Override public javax.swing.JPanel getBottomTab(String key) { return tab(key); }
        @Override public javax.swing.JPanel getMainTab(String key) { return tab(key); }
        @Override public javax.swing.JPanel getLeftTab(String key) { return tab(key); }
    };

    private IIndicatorContext inner;
    IIndicatorContext indicatorContext() {
        if (inner == null) inner = new IIndicatorContext() {
            private final IIndicatorsProvider provider = new IIndicatorsProvider() {
                @Override public com.dukascopy.api.indicators.IIndicator getIndicator(String name) { return indicators.getIndicator(name); }
                @Override public com.dukascopy.api.indicators.IIndicator getIndicator(String name, IIndicatorContext c) { return indicators.getIndicator(name); }
                @Override public java.util.Collection<String> getAllNames() { return indicators.getAllNames(); }
            };
            @Override public IConsole getConsole() { return console; }
            @Override public IIndicatorsProvider getIndicatorsProvider() { return provider; }
            @Override public Instrument getInstrument() { return main.instrument; }
            @Override public OfferSide getOfferSide() { return OfferSide.BID; }
            @Override public IHistory getHistory() { return past; }
            @Override public IAccount getAccount() { return account; }
            @Override public IDataService getDataService() { return data; }
            @Override public IFeedDescriptor getFeedDescriptor() { return chart.getFeedDescriptor(); }
            @Override public File getFilesDir() { return Desk.this.getFilesDir(); }
        };
        return inner;
    }
}

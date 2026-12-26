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
import com.dukascopy.api.IBar;
import com.dukascopy.api.IHistory;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.ITick;
import com.dukascopy.api.ITimedData;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.LoadingDataListener;
import com.dukascopy.api.LoadingOrdersListener;
import com.dukascopy.api.LoadingProgressListener;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import com.dukascopy.api.PriceRange;
import com.dukascopy.api.TickBarSize;
import com.dukascopy.api.feed.IFeedDescriptor;
import com.dukascopy.api.feed.IFeedListener;
import com.dukascopy.api.feed.IRangeBar;
import com.dukascopy.api.feed.IRenkoBar;
import com.dukascopy.api.feed.ITailoredFeedDescriptor;
import com.dukascopy.api.feed.ITickBar;
import com.dukascopy.api.feed.util.RangeBarFeedDescriptor;
import com.dukascopy.api.feed.util.RenkoFeedDescriptor;
import com.dukascopy.api.feed.util.TickBarFeedDescriptor;
import java.util.ArrayList;
import java.util.List;
import qljava.Market;

/** The history: bars and quotes up to now. There are no bars of a closed market, whatever the filter. */
final class Past implements IHistory {
    private static final int MOST = 2000000;
    private final Desk d;
    private final World w;

    Past(Desk d, World w) { this.d = d; this.w = w; }

    private static int side(OfferSide s) { return s == OfferSide.ASK ? 1 : 0; }
    private Quotes quotes(Instrument i) throws JFException { Quotes q = w.market(i); if (q == null || q.minute < 0) throw new JFException("no quotes of " + i); return q; }

    @Override public long getTimeOfLastTick(Instrument i) throws JFException { return quotes(i).time(); }
    @Override public ITick getLastTick(Instrument i) throws JFException { Quotes q = quotes(i); return new Quote(q.time(), q.bid, q.ask, 1); }
    @Override public long getStartTimeOfCurrentBar(Instrument i, Period p) throws JFException { Bars b = d.bars(i, p); return b.n == 0 ? -1 : b.start(b.n - 1); }
    @Override public IBar getBar(Instrument i, Period p, OfferSide s, int shift) throws JFException {
        if (shift < 0) throw new JFException(JFException.Error.CALL_INCORRECT, "shift " + shift);
        Bars b = d.bars(i, p);
        return b.n - 1 - shift < 0 ? null : b.bar(side(s), b.n - 1 - shift);
    }

    private static <T> List<T> span(Bars b, int side, int a, int z) {
        List<T> r = new ArrayList<>();
        for (int i = Math.max(0, a); i <= z; i++) { @SuppressWarnings("unchecked") T x = (T) b.bar(side, i); r.add(x); }
        return r;
    }

    private static <T> List<T> between(Bars b, int side, long from, long to) throws JFException {
        if (from > to) throw new JFException(JFException.Error.CALL_INCORRECT, "from is after to");
        int a = b.find(from);
        return span(b, side, a < 0 || b.start(a) < from && b.end(a) <= from ? a + 1 : a, b.find(to));
    }

    private static <T> List<T> near(Bars b, int side, int before, long time, int after) { int z = b.find(time); return span(b, side, before > 0 ? z - before + 1 : z + 1, Math.min(b.n - 1, z + after)); }

    @Override public List<IBar> getBars(Instrument i, Period p, OfferSide s, long from, long to) throws JFException { return between(d.bars(i, p), side(s), from, to); }
    @Override public List<IBar> getBars(Instrument i, Period p, OfferSide s, Filter f, long from, long to) throws JFException { return between(d.bars(i, p), side(s), from, to); }
    @Override public List<IBar> getBars(Instrument i, Period p, OfferSide s, Filter f, int before, long time, int after) throws JFException { return near(d.bars(i, p), side(s), before, time, after); }

    private static void tell(LoadingProgressListener p, long from, long to) { if (p != null) p.loadingFinished(true, from, to, to); }
    private static void hand(List<IBar> r, Instrument i, Period p, OfferSide s, LoadingDataListener l) { for (IBar b : r) l.newBar(i, p, s, b.getTime(), b.getOpen(), b.getClose(), b.getLow(), b.getHigh(), b.getVolume()); }
    @Override public void readBars(Instrument i, Period p, OfferSide s, long from, long to, LoadingDataListener l, LoadingProgressListener g) throws JFException { hand(getBars(i, p, s, from, to), i, p, s, l); tell(g, from, to); }
    @Override public void readBars(Instrument i, Period p, OfferSide s, Filter f, long from, long to, LoadingDataListener l, LoadingProgressListener g) throws JFException { readBars(i, p, s, from, to, l, g); }
    @Override public void readBars(Instrument i, Period p, OfferSide s, Filter f, int before, long time, int after, LoadingDataListener l, LoadingProgressListener g) throws JFException { hand(getBars(i, p, s, f, before, time, after), i, p, s, l); tell(g, time, time); }

    @Override public ITick getTick(Instrument i, int shift) throws JFException {
        Quotes q = quotes(i);
        long k = 4L * q.minute + q.step - shift;
        return k < 0 ? null : tick(q, k);
    }
    private static ITick tick(Quotes q, long k) { int m = (int) (k / 4), s = (int) (k % 4); return new Quote(q.t[m] + 15000L * s, q.path(m, s, false), q.path(m, s, true), Math.max(1e-6, q.volume(m) / 4)); }
    @Override public List<ITick> getTicks(Instrument i, long from, long to) throws JFException {
        Quotes q = quotes(i);
        List<ITick> r = new ArrayList<>();
        long last = 4L * q.minute + q.step;
        for (long k = 4L * Math.max(0, q.index(from) - 1); k <= last && r.size() < MOST; k++) { ITick t = tick(q, k); if (t.getTime() > to) break; if (t.getTime() >= from) r.add(t); }
        return r;
    }
    @Override public List<ITick> getTicks(Instrument i, int before, long time, int after) throws JFException { return getTicks(i, time - before * 1000L, time + after * 1000L); }
    @Override public void readTicks(Instrument i, long from, long to, LoadingDataListener l, LoadingProgressListener g) throws JFException { for (ITick t : getTicks(i, from, to)) l.newTick(i, t.getTime(), t.getAsk(), t.getBid(), t.getAskVolume(), t.getBidVolume()); tell(g, from, to); }
    @Override public void readTicks(Instrument i, int before, long time, int after, LoadingDataListener l, LoadingProgressListener g) throws JFException { readTicks(i, time - before * 1000L, time + after * 1000L, l, g); }

    private Market calendar() { return d.main.calendar; }
    @Override public long getBarStart(Period p, long time) throws JFException { return calendar().bar(time, d.size(p))[0]; }
    @Override public long getNextBarStart(Period p, long time) throws JFException { return calendar().bar(time, d.size(p))[1]; }
    @Override public long getPreviousBarStart(Period p, long time) throws JFException { long s = d.size(p); return calendar().bar(calendar().bar(time, s)[0] - 1, s)[0]; }
    /** bars of the program's market where there are any, so that as many are found as were asked for */
    @Override public long getTimeForNBarsBack(Period p, long to, int n) throws JFException {
        Bars b = d.main.bars(d.size(p));
        int z = b.find(to);
        if (z >= n - 1 && to < b.end(z)) return b.start(z - n + 1);
        long s = getBarStart(p, to);
        for (int i = 1; i < n; i++) s = getPreviousBarStart(p, s);
        return s;
    }
    @Override public long getTimeForNBarsForward(Period p, long from, int n) throws JFException { long s = getBarStart(p, from); for (int i = 1; i < n; i++) s = getNextBarStart(p, s); return s; }

    @Override public List<IOrder> getOrdersHistory(Instrument i, long from, long to) { List<IOrder> r = new ArrayList<>(); for (Order o : w.history) if ((i == null || o.q.instrument == i) && o.closed >= from && o.closed <= to) r.add(o); return r; }
    @Override public void readOrdersHistory(Instrument i, long from, long to, LoadingOrdersListener l, LoadingProgressListener g) { tell(g, from, to); }
    @Override public IOrder getHistoricalOrderById(String id) { for (Order o : w.history) if (o.id.equals(id)) return o; return null; }
    @Override public List<IOrder> getOpenOrders(Instrument i, long from, long to) { List<IOrder> r = new ArrayList<>(); for (Order o : w.orders) if (o.q.instrument == i) r.add(o); return r; }
    @Override public double getEquity() { return w.equity(); }

    private <T> T feed(IFeedDescriptor f, int shift) throws JFException {
        if (f.getDataType() == com.dukascopy.api.DataType.TICKS) { @SuppressWarnings("unchecked") T t = (T) getTick(f.getInstrument(), shift); return t; }
        Bars b = d.bars(f);
        if (b.n - 1 - shift < 0) return null;
        @SuppressWarnings("unchecked") T r = (T) b.bar(side(f.getOfferSide()), b.n - 1 - shift);
        return r;
    }
    @Override public ITimedData getFeedData(IFeedDescriptor f, int shift) throws JFException { return feed(f, shift); }
    @Override public <T extends ITimedData> T getFeedData(ITailoredFeedDescriptor<T> f, int shift) throws JFException { return feed(f, shift); }
    @Override public List<ITimedData> getFeedData(IFeedDescriptor f, long from, long to) throws JFException { return between(d.bars(f), side(f.getOfferSide()), from, to); }
    @Override public <T extends ITimedData> List<T> getFeedData(ITailoredFeedDescriptor<T> f, long from, long to) throws JFException { return between(d.bars(f), side(f.getOfferSide()), from, to); }
    @Override public List<ITimedData> getFeedData(IFeedDescriptor f, int before, long time, int after) throws JFException { return near(d.bars(f), side(f.getOfferSide()), before, time, after); }
    @Override public <T extends ITimedData> List<T> getFeedData(ITailoredFeedDescriptor<T> f, int before, long time, int after) throws JFException { return near(d.bars(f), side(f.getOfferSide()), before, time, after); }
    @Override public void readFeedData(IFeedDescriptor f, long from, long to, IFeedListener l, LoadingProgressListener g) throws JFException { for (ITimedData x : getFeedData(f, from, to)) l.onFeedData(f, x); tell(g, from, to); }
    @Override public void readFeedData(IFeedDescriptor f, int before, long time, int after, IFeedListener l, LoadingProgressListener g) throws JFException { for (ITimedData x : getFeedData(f, before, time, after)) l.onFeedData(f, x); tell(g, time, time); }

    @Override public IRenkoBar getRenkoBar(Instrument i, OfferSide s, PriceRange r, int shift) throws JFException { return feed(new RenkoFeedDescriptor(i, r, s), shift); }
    @Override public List<IRenkoBar> getRenkoBars(Instrument i, OfferSide s, PriceRange r, long from, long to) throws JFException { return between(d.bars(new RenkoFeedDescriptor(i, r, s)), side(s), from, to); }
    @Override public List<IRenkoBar> getRenkoBars(Instrument i, OfferSide s, PriceRange r, int before, long time, int after) throws JFException { return near(d.bars(new RenkoFeedDescriptor(i, r, s)), side(s), before, time, after); }
    @Override public IRangeBar getRangeBar(Instrument i, OfferSide s, PriceRange r, int shift) throws JFException { return feed(new RangeBarFeedDescriptor(i, r, s), shift); }
    @Override public List<IRangeBar> getRangeBars(Instrument i, OfferSide s, PriceRange r, long from, long to) throws JFException { return between(d.bars(new RangeBarFeedDescriptor(i, r, s)), side(s), from, to); }
    @Override public List<IRangeBar> getRangeBars(Instrument i, OfferSide s, PriceRange r, int before, long time, int after) throws JFException { return near(d.bars(new RangeBarFeedDescriptor(i, r, s)), side(s), before, time, after); }
    @Override public ITickBar getTickBar(Instrument i, OfferSide s, TickBarSize r, int shift) throws JFException { return feed(new TickBarFeedDescriptor(i, r, s), shift); }
    @Override public List<ITickBar> getTickBars(Instrument i, OfferSide s, TickBarSize r, long from, long to) throws JFException { return between(d.bars(new TickBarFeedDescriptor(i, r, s)), side(s), from, to); }
    @Override public List<ITickBar> getTickBars(Instrument i, OfferSide s, TickBarSize r, int before, long time, int after) throws JFException { return near(d.bars(new TickBarFeedDescriptor(i, r, s)), side(s), before, time, after); }
}

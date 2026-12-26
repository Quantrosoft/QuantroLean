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

import com.dukascopy.api.Configurable;
import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.JFException;
import com.dukascopy.api.OfferSide;
import com.dukascopy.api.Period;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.TimeZone;
import qljava.Book;
import qljava.Job;

/** One run of a strategy on the bid and ask minutes. The market OWN leaves the program as its author set it up; another market takes the place of
    the instrument in the program's fields, and a program without such a field runs only as OWN. */
public final class Run extends Job {
    private static final long HISTORY = 560L * 86400000;
    private static final Period[] TOLD = {Period.ONE_MIN, Period.FIVE_MINS, Period.TEN_MINS, Period.FIFTEEN_MINS, Period.THIRTY_MINS, Period.ONE_HOUR, Period.FOUR_HOURS, Period.DAILY, Period.WEEKLY, Period.MONTHLY};
    private World w;
    private Desk d;
    private IStrategy s;
    private boolean exited;
    /** the program was given its instrument when it was made */
    private boolean given;

    private interface Act { void go() throws JFException; }

    /** a call into the program, then what it asked for, then what it is told of that */
    private void tell(Act a) {
        one(a);
        for (int k = 0; !w.messages.isEmpty(); k++) {
            IMessage m = w.messages.poll();
            if (k < 10000) one(() -> s.onMessage(m));
        }
    }

    private void one(Act a) {
        call(() -> { try { a.go(); } catch (JFException e) { throw new IllegalStateException(e.getMessage(), e); } });
        w.settle();
    }

    @Override protected void call(Runnable r) {
        try { r.run(); } catch (StackOverflowError | RuntimeException | ExceptionInInitializerError | NoClassDefFoundError | NoSuchMethodError | AbstractMethodError e) {
            if (d != null && String.valueOf(e.getMessage()).contains("\"exitVM")) { exited = d.stopped = true; return; }      // [EXIT] the program ends the process it runs in: the run is over
            errors++;
            if (firstError == null) firstError = tell((Throwable) e);
            if (errors > 5000 && errors > 20 * w.sent) throw new IllegalStateException("more than 5000 errors, the first: " + firstError);
        }
    }

    @Override public Book book() { return null; }

    private static List<Field> fields(Class<?> c) {
        List<Field> r = new ArrayList<>();
        for (; c != null && c != Object.class; c = c.getSuperclass()) for (Field f : c.getDeclaredFields()) if (!Modifier.isFinal(f.getModifiers()) && !f.isSynthetic()) { f.setAccessible(true); r.add(f); }
        return r;
    }

    static Instrument instrument(String market) {
        return switch (market) { case "GER40" -> Instrument.DEUIDXEUR; case "US30" -> Instrument.USA30IDXUSD; case "NAS100" -> Instrument.USATECHIDXUSD; case "US500" -> Instrument.USA500IDXUSD; case "UK100" -> Instrument.GBRIDXGBP; default -> Instrument.fromString(market); };
    }

    private static Object value(Class<?> t, String v) {
        if (t == int.class || t == Integer.class) return Integer.parseInt(v);
        if (t == long.class || t == Long.class) return Long.parseLong(v);
        if (t == double.class || t == Double.class) return Double.parseDouble(v);
        if (t == boolean.class || t == Boolean.class) return Boolean.parseBoolean(v);
        if (t == String.class) return v;
        if (t == Period.class) return Period.valueOf(v);
        if (t == Instrument.class) return instrument(v);
        for (Object e : t.isEnum() ? t.getEnumConstants() : new Object[0]) if (e.toString().equals(v) || ((Enum<?>) e).name().equals(v)) return e;
        throw new IllegalArgumentException("no value " + v + " for a setting of type " + t.getSimpleName());
    }

    /** the constructor that takes the settings, else the one with the fewest arguments */
    private static int order(Constructor<?> c) {
        for (Class<?> t : c.getParameterTypes()) if (Properties.class.isAssignableFrom(t)) return c.getParameterCount() - 100;
        return c.getParameterCount();
    }

    /** [OWN-SETTINGS] a strategy whose constructor wants arguments gets the market, a period, the times of the run and settings made of the defaults in
        its code: such programs are started by a launcher with a file of their author's */
    private IStrategy make(Class<?> program, Instrument market, long start, long end) throws Exception {
        Constructor<?> best = null;
        for (Constructor<?> c : program.getDeclaredConstructors()) if (best == null || order(c) < order(best)) best = c;
        best.setAccessible(true);
        Class<?>[] t = best.getParameterTypes();
        Object[] a = new Object[t.length];
        for (int i = 0; i < t.length; i++) {
            if (t[i] == Instrument.class) { a[i] = market; given = true; }
            else if (t[i] == Period.class) a[i] = Period.ONE_HOUR;
            else if (t[i] == OfferSide.class) a[i] = OfferSide.BID;
            else if (t[i] == String.class) a[i] = "";
            else if (t[i] == boolean.class) a[i] = false;
            else if (t[i] == int.class) a[i] = 0;
            else if (t[i] == double.class) a[i] = 0.0;
            else if (t[i] == long.class) a[i] = i + 1 < t.length && t[i + 1] == long.class && (i == 0 || t[i - 1] != long.class) ? start : end;
            else if (Properties.class.isAssignableFrom(t[i])) {
                Constructor<?> p = t[i].getDeclaredConstructor();
                p.setAccessible(true);
                Properties q = (Properties) p.newInstance();
                for (String k : settings.stringPropertyNames()) if (k.startsWith("props.")) q.setProperty(k.substring(6), settings.getProperty(k));
                a[i] = q;
            }
        }
        return (IStrategy) best.newInstance(a);
    }

    @Override public Map<String, Object> run(Class<?> program, long size) throws Exception {
        Map<String, Object> out = new LinkedHashMap<>();
        if (!IStrategy.class.isAssignableFrom(program) || Modifier.isAbstract(program.getModifiers()) || program.isInterface()) { out.put("no_strategy", program.getName()); return out; }
        String hint = settings.getProperty("instrument", "EURUSD");
        boolean asIs = market.name.equals("OWN");
        s = make(program, instrument(asIs ? hint : market.name), Long.parseLong(settings.getProperty("start")), Long.parseLong(settings.getProperty("end")));
        List<Field> fields = fields(program);
        Instrument own = null;
        Period period = null;
        for (int pass = 0; pass < 2; pass++) for (Field f : fields) {
            if (pass == 0 && f.getAnnotation(Configurable.class) == null) continue;
            Object v = f.get(s);
            if (own == null && v instanceof Instrument i) own = i;
            if (period == null && v instanceof Period p && p != Period.TICK && p.interval > 0) period = p;
        }
        boolean named = own != null;
        if (own == null) own = instrument(hint);
        Instrument main = asIs ? own : instrument(market.name);
        if (!asIs && (!named || main == (given ? instrument(hint) : own))) { out.put("skipped", named ? "the author's market" : "no field for the instrument"); return out; }
        for (Field f : fields) {
            Object v = f.get(s);
            if (v == own && !asIs) f.set(s, main);
            if (v == null && f.getAnnotation(Configurable.class) != null) {
                if (f.getType() == Instrument.class) f.set(s, main);
                if (f.getType() == Period.class) f.set(s, period == null ? Period.ONE_HOUR : period);
                if (f.getType() == OfferSide.class) f.set(s, OfferSide.BID);
            }
            String asked = settings.getProperty("set." + f.getName());
            if (asked != null) f.set(s, value(f.getType(), asked));
        }
        long start = Long.parseLong(settings.getProperty("start")), end = Long.parseLong(settings.getProperty("end"));
        w = new World(Path.of(settings.getProperty("quotes")), start - HISTORY, Double.parseDouble(settings.getProperty("deposit")));
        w.margined = !"no".equals(settings.getProperty("margin"));
        w.now = start;
        qljava.Clock.set(start);
        TimeZone.setDefault(TimeZone.getTimeZone("GMT"));
        if (!named && w.market(main) == null) main = Instrument.EURUSD;
        Quotes q0 = w.market(main);
        out.put("instrument", Quotes.file(main));
        if (q0 == null) { out.put("error", "no quotes of " + main); return out; }
        q0.told = true;
        d = new Desk(w, q0, period == null ? Period.ONE_HOUR : period);
        for (String m : settings.getProperty("also", "").split(",")) if (!m.isEmpty()) d.follow(java.util.Set.of(instrument(m)));      // [ASKED-MARKETS]
        List<Period> told = new ArrayList<>(List.of(TOLD));
        for (String p : settings.getProperty("periods", "").split(",")) if (!p.isEmpty()) { Period x = Period.valueOf(p); if (!told.contains(x) && x != Period.TICK && x.interval > 0) told.add(x); }
        told.sort(null);
        List<Long> sizes = new ArrayList<>();
        for (Period p : told) sizes.add(d.size(p));
        d.coarse = false;
        tell(() -> s.onStart(d));
        String broke = errors > 0 ? firstError : null;
        double peak = w.deposit, dd = 0;
        long hour = 0, minutes = 0;
        List<Long> at = new ArrayList<>();
        List<Double> worth = new ArrayList<>();
        while (!d.stopped && !expired()) {
            long next = Long.MAX_VALUE;
            for (Quotes q : w.markets.values()) if (q.minute + 1 < q.t.length) next = Math.min(next, q.t[q.minute + 1]);
            if (next >= end) break;
            List<Quotes> here = new ArrayList<>();
            for (Quotes q : w.markets.values()) if (q.minute + 1 < q.t.length && q.t[q.minute + 1] == next) here.add(q);
            minutes++;
            for (int step = 0; step < Quotes.STEPS && !d.stopped; step++) {
                w.now = next + 15000L * step;
                qljava.Clock.set(w.now);
                for (Quotes q : here) q.go(step);
                for (Quotes q : here) w.check(q);
                if (!w.asked.isEmpty()) w.settle();
                double e = w.orders.isEmpty() ? w.balance : w.equity();
                peak = Math.max(peak, e);
                dd = Math.max(dd, peak - e);
                if (step == 0) {
                    if (w.now / 3600000 != hour) { hour = w.now / 3600000; at.add(w.now); worth.add(e); }
                    if (!w.orders.isEmpty()) w.guard(e);
                    for (Quotes q : here) if (q.told) for (int i = 0; i < told.size(); i++) {
                        Series b = q.bars(sizes.get(i));
                        if (!b.fresh || b.finished < 0) continue;
                        Period p = told.get(i);
                        int f = b.finished;
                        tell(() -> s.onBar(q.instrument, p, b.bar(1, f), b.bar(0, f)));
                    }
                    tell(() -> s.onAccount(d.account));
                }
                for (Desk.Sub x : d.subs.toArray(new Desk.Sub[0])) while (x.seen < x.b.finished) { int i = ++x.seen; tell(() -> x.call.accept(i)); }
                for (Quotes q : here) {
                    if (q.told) tell(() -> s.onTick(q.instrument, new Quote(w.now, q.bid, q.ask, Math.max(1e-6, q.volume(q.minute) / Quotes.STEPS))));
                    for (Object[] x : d.tickSubs.toArray(new Object[0][])) if (x[1] == q) {
                        @SuppressWarnings("unchecked") var c = (java.util.function.Consumer<com.dukascopy.api.ITick>) x[2];
                        tell(() -> c.accept(new Quote(w.now, q.bid, q.ask, Math.max(1e-6, q.volume(q.minute) / Quotes.STEPS))));
                    }
                }
            }
        }
        tell(() -> s.onStop());
        double e = w.equity();
        dd = Math.max(dd, Math.max(peak, e) - e);
        at.add(w.now);
        worth.add(e);
        out.put("minutes", minutes);
        out.put("until", w.now);
        out.put("orders", w.sent);
        out.put("deposit", w.deposit);
        out.put("net", w.balance - w.deposit);
        out.put("equity_dd", dd);
        List<Object> left = new ArrayList<>();
        for (Order o : w.orders) if (o.state == IOrder.State.FILLED) left.add(List.of(o.filled, o.amount * 1e6, o.open, o.exit(), o.profit(o.amount, o.exit()), Quotes.file(o.q.instrument), o.isLong() ? "long" : "short"));
        if (!left.isEmpty()) out.put("open_at_end", left);
        if (!w.refused.isEmpty()) out.put("refused", w.refused);
        if (!w.missing.isEmpty()) out.put("no_quotes", new ArrayList<>(w.missing));
        if (w.cuts > 0) out.put("margin_cuts", w.cuts);
        if (d.coarse) out.put("coarser", true);
        if (d.stopped) out.put("stopped_itself", true);
        if (exited) out.put("exited", true);
        if (broke != null) out.put("start_error", broke);
        if (d.console.lines() > 0) { out.put("lines", d.console.lines()); out.put("text", d.console.text()); }
        List<Object> rows = new ArrayList<>();
        for (Object[] t : w.trades) rows.add(java.util.Arrays.asList(t));
        out.put("trades", rows);
        out.put("times", at);
        out.put("worth", worth);
        return out;
    }
}

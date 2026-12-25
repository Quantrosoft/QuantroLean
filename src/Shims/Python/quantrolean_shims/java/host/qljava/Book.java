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
package qljava;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/** One net position and the orders that wait. A price moves from one quote to the next and fills what lies between:
    a stop and a limit at their price, both at the first quote where the market jumps over them. */
public final class Book {
    /** An order. */
    public static final class Ord {
        public final int id;
        public int side;
        public double qty;
        public char type;           // M L S
        public double price;
        public boolean live;
        public boolean filled;
        public boolean cancelled;
        public double fillPrice;
        public long fillTime;
        public Object tag;
        Ord(int id) { this.id = id; }
    }

    private static final int MOST = 200000;
    private int ids;
    public final List<Ord> live = new ArrayList<>();
    /** time (ms), signed quantity, price */
    public final List<double[]> fills = new ArrayList<>();
    public double pos;
    public double avg;
    public double realized;
    public double price;
    /** what a market order gets: the next quote */
    public double quote;
    public long time;
    public long quoteTime;
    private final Consumer<Ord> told;

    public Book(Consumer<Ord> told) { this.told = told; }

    public Ord order(int side, char type, double qty, double price) {
        Ord a = new Ord(++ids);
        a.side = side;
        a.type = type;
        a.qty = qty;
        a.price = price;
        return a;
    }

    public void submit(Ord a) {
        if (a.live || a.filled || !(a.qty > 0) || Double.isNaN(a.price) || Double.isNaN(quote)) return;
        if (a.type == 'M') { fill(a, quote, quoteTime); return; }
        a.live = true;
        live.add(a);
    }

    public void cancel(Ord a) {
        if (live.remove(a)) { a.live = false; a.cancelled = true; }
    }

    private void fill(Ord a, double at, long ms) {
        if (fills.size() >= MOST) throw new IllegalStateException("more than " + MOST + " fills");
        live.remove(a);
        a.live = false;
        a.filled = true;
        a.fillPrice = at;
        a.fillTime = ms;
        double q = a.side * a.qty;
        if (pos == 0 || pos > 0 == q > 0) avg = (avg * Math.abs(pos) + at * a.qty) / (Math.abs(pos) + a.qty);
        else {
            realized += Math.min(Math.abs(pos), a.qty) * Math.signum(pos) * (at - avg);
            if (a.qty > Math.abs(pos)) avg = at;
        }
        pos += q;
        if (Math.abs(pos) < 1e-9) { pos = 0; avg = 0; }
        fills.add(new double[] {ms, q, at});
        told.accept(a);
    }

    private double reach(Ord a, double to) {
        boolean up = a.side > 0 == (a.type == 'S');
        if (up ? price >= a.price : price <= a.price) return price;
        return (up ? to >= a.price : to <= a.price) ? a.price : Double.NaN;
    }

    /** the price walks to `to`; an order that is told may send others, which are met on the rest of the way */
    public void walk(double to, long ms) {
        time = quoteTime = ms;
        for (int guard = 0; guard < 1000; guard++) {
            Ord next = null;
            double best = Double.NaN;
            for (Ord a : live) {
                double r = reach(a, to);
                if (!Double.isNaN(r) && (next == null || Math.abs(r - price) < Math.abs(best - price))) { next = a; best = r; }
            }
            if (next == null) break;
            price = quote = best;
            fill(next, best, ms);
        }
        price = quote = to;
    }

    /** the price is at `to` without having been in between */
    public void jump(double to, long ms) { price = to; walk(to, ms); }

    public double open() { return pos * (price - avg); }
}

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

import com.dukascopy.api.Instrument;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.ByteOrder;
import java.nio.DoubleBuffer;
import java.nio.LongBuffer;
import java.nio.MappedByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.AccessController;
import java.security.PrivilegedAction;
import java.util.HashMap;
import java.util.Map;
import qljava.Market;

/** The bid and ask minutes of one market, read where they lie (numpy files: times in s, rows of bid o h l c and ask o h l c, volumes). */
final class Quotes {
    static final int STEPS = 4;
    final Instrument instrument;
    final Market calendar;
    /** start of each minute in ms */
    final long[] t;
    private final DoubleBuffer x;
    private final LongBuffer v;
    private final int skip;
    final Map<Long, Series> series = new HashMap<>();
    final Map<Object, Bricks> bricks = new HashMap<>();
    /** the minute under way and its step; -1 before the first */
    int minute = -1;
    int step;
    double bid = Double.NaN;
    double ask = Double.NaN;
    double bidBefore = Double.NaN;
    double askBefore = Double.NaN;
    /** the program is told of its quotes */
    boolean told;

    private Quotes(Instrument instrument, String kind, Path folder, String file, long from) throws IOException {
        this.instrument = instrument;
        LongBuffer all = map(folder.resolve(file + "_t.npy")).asLongBuffer();
        x = map(folder.resolve(file + "_x.npy")).asDoubleBuffer();
        v = map(folder.resolve(file + "_v.npy")).asLongBuffer();
        int a = 0, b = all.limit();
        while (a < b) { int m = (a + b) >>> 1; if (all.get(m) * 1000 < from) a = m + 1; else b = m; }
        skip = a;
        t = new long[all.limit() - a];
        for (int i = 0; i < t.length; i++) t[i] = all.get(a + i) * 1000;
        calendar = new Market(file, kind, instrument.getPipValue(), t);
    }

    private static MappedByteBuffer map(Path p) throws IOException {
        try (FileChannel c = FileChannel.open(p, StandardOpenOption.READ)) {
            MappedByteBuffer head = c.map(FileChannel.MapMode.READ_ONLY, 0, 10);
            head.order(ByteOrder.LITTLE_ENDIAN);
            int start = 10 + (head.getShort(8) & 0xffff);
            MappedByteBuffer b = c.map(FileChannel.MapMode.READ_ONLY, start, c.size() - start);
            b.order(ByteOrder.LITTLE_ENDIAN);
            return b;
        }
    }

    /** the market's file, null when there is none; the program may be the one that asks, so its rights do not count */
    @SuppressWarnings("removal")
    static Quotes open(Instrument i, Path folder, long from) {
        return AccessController.doPrivileged((PrivilegedAction<Quotes>) () -> {
            String file = file(i);
            if (file == null || !Files.exists(folder.resolve(file + "_x.npy"))) return null;
            String a = i.getPrimaryJFCurrency().getCurrencyCode();
            String kind = a.length() > 3 ? "index" : a.startsWith("XA") ? "metal" : a.equals("BTC") || a.equals("ETH") ? "coin" : "fx";
            try { return new Quotes(i, kind, folder, file, from); } catch (IOException e) { throw new UncheckedIOException(e); }
        });
    }

    static String file(Instrument i) {
        return switch (i.name()) {
            case "DEUIDXEUR" -> "GER40"; case "USA30IDXUSD" -> "US30"; case "USATECHIDXUSD" -> "NAS100"; case "USA500IDXUSD" -> "US500"; case "GBRIDXGBP" -> "UK100"; default -> i.name();
        };
    }

    /** price j of minute i: bid open high low close, ask open high low close */
    double px(int i, int j) { return x.get(8 * (i + skip) + j); }
    double volume(int i) { return v.get(i + skip); }

    int index(long ms) { int a = java.util.Arrays.binarySearch(t, ms); return a >= 0 ? a : -a - 1; }

    /** the price a minute passes at a step: its open, the nearer extreme, the other, its close */
    double path(int i, int step, boolean ask) {
        boolean low = px(i, 0) - px(i, 2) < px(i, 1) - px(i, 0);
        int k = switch (step) { case 0 -> 0; case 3 -> 3; case 1 -> low ? 2 : 1; default -> low ? 1 : 2; };
        return px(i, ask ? 4 + k : k);
    }

    long time() { return minute < 0 ? -1 : t[minute] + 15000L * step; }
    double quote(com.dukascopy.api.OfferSide side) { return side == com.dukascopy.api.OfferSide.ASK ? ask : bid; }

    /** starts with the last minute that has ended by then */
    void begin(long ms) {
        minute = index(ms) - 1;
        step = STEPS - 1;
        if (minute < 0) return;
        bid = bidBefore = px(minute, 3);
        ask = askBefore = px(minute, 7);
    }

    /** the next price */
    void go(int to) {
        if (to == 0) minute++;
        step = to;
        bidBefore = bid;
        askBefore = ask;
        bid = path(minute, to, false);
        ask = path(minute, to, true);
        double v = volume(minute) / STEPS;
        for (Series s : series.values()) s.fresh = s.touch(t[minute], bid, ask, v) && s.n > 1;
        for (Bricks b : bricks.values()) b.quote(time(), v);
    }

    /** the bars of a size, made up to now */
    Series bars(long size) {
        Series s = series.get(size);
        if (s == null) {
            s = new Series(this, size);
            for (int i = 0; i < minute; i++) s.whole(i);
            if (minute >= 0) for (int k = 0; k <= step; k++) s.touch(t[minute], path(minute, k, false), path(minute, k, true), volume(minute) / STEPS);
            series.put(size, s);
        }
        return s;
    }

    /** the middle of bid and ask at a time, also of a market nobody follows */
    double middle(long ms) {
        if (minute >= 0 && minute < t.length && t[minute] + 60000 > ms) return (bid + ask) / 2;
        int i = Math.min(index(ms + 1) - 1, t.length - 1);
        return i < 0 ? Double.NaN : (px(i, 0) + px(i, 4)) / 2;
    }
}

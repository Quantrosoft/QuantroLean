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
package qljava.ta4j;

import java.time.Duration;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import qljava.Book;
import qljava.Candles;
import qljava.Clock;
import qljava.Job;

/** One strategy on one market and size of bars. The series grows as the market does: the strategy is made when `history` bars have
    ended and is asked at the end of every bar after them; it never sees a bar that has not ended. What it asks for is a market order. */
public final class Run extends Job {
    static final ZoneId ZONE = ZoneId.of("America/New_York");
    private final Book book = new Book(a -> { });

    @Override public Book book() { return book; }

    @Override public Map<String, Object> run(Class<?> program, long size) throws Exception {
        Map<String, Object> r = new LinkedHashMap<>();
        Library library = new Made();
        Map<String, Object> makers = Maker.makers(program, library, settings.getProperty("caught", ""));
        String wanted = settings.getProperty("maker");
        if (wanted == null) {
            r.put("makers", new ArrayList<>(makers.keySet()));
            return r;
        }
        int history = Integer.parseInt(settings.getProperty("history")), errorsInARow = 0;
        boolean sells = Boolean.parseBoolean(settings.getProperty("sells"));
        settings.setProperty("market", market.name);
        Object series = library.series(market.name, "double".equals(settings.getProperty("num"))), strategy = null, record = library.record(sells);
        Caught.series = series;
        Given.clear();
        Candles bars = new Candles(market, size);
        int waits = -1;     // the bar whose order the next quote fills
        long until = 0;
        List<String> notes = new ArrayList<>();
        for (int k = 0; k < market.t.length; k++) {
            Clock.set(market.t[k]);
            book.jump(market.o[k], market.t[k]);
            if (waits >= 0) {
                boolean flat = book.pos == 0;
                book.submit(book.order(flat != sells ? 1 : -1, 'M', 1, 0));
                library.operated(record, waits, market.o[k]);
                waits = -1;
            }
            book.price = book.quote = market.c[k];
            until = market.t[k];
            if (!bars.add(k)) continue;
            int i = bars.n - 1;
            Clock.set(Math.min(bars.end[i], market.t[k] + 60000));
            library.add(series, Duration.ofMillis(bars.end[i] - bars.start[i]), bars.end[i], bars.x[0][i], bars.x[1][i], bars.x[2][i], bars.x[3][i], bars.x[4][i]);
            if (i + 1 < history) continue;
            if (strategy == null) {
                try {
                    strategy = new Maker(library, series, settings).strategy(makers.get(wanted), program);
                } catch (ReflectiveOperationException e) {
                    Throwable c = Maker.cause(e);
                    throw new IllegalStateException("the strategy is not made: " + tell(c), c);
                }
                if (strategy == null) throw new IllegalStateException("the program makes no strategy (null)");
            }
            try {
                if (library.asked(strategy, i, record)) waits = i;
                errorsInARow = 0;
            } catch (RuntimeException | LinkageError | StackOverflowError e) {
                errors++;
                if (firstError == null) firstError = tell(e);
                if (++errorsInARow > 200) break;
            }
            if (expired()) break;
        }
        r.put("bars", bars.n);
        r.put("history", history);
        r.put("until", until);
        if (!notes.isEmpty()) r.put("messages", notes);
        return r;
    }
}

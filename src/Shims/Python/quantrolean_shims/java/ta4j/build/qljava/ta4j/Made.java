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
import java.time.Instant;
import org.ta4j.core.BarSeries;
import org.ta4j.core.BaseBarSeriesBuilder;
import org.ta4j.core.BaseTradingRecord;
import org.ta4j.core.Strategy;
import org.ta4j.core.TradingRecord;
import org.ta4j.core.num.DoubleNumFactory;

/** ta4j from 0.18 on: bars come from a builder, times are instants. */
final class Made implements Library {
    private BarSeries made;

    public Object series(String name, boolean doubles) { return made = (doubles ? new BaseBarSeriesBuilder().withNumFactory(DoubleNumFactory.getInstance()) : new BaseBarSeriesBuilder()).withName(name).build(); }

    public void add(Object series, Duration length, long endMs, double open, double high, double low, double close, double volume) {
        BarSeries s = (BarSeries) series;
        s.addBar(s.barBuilder().timePeriod(length).endTime(Instant.ofEpochMilli(endMs)).openPrice(open).highPrice(high).lowPrice(low).closePrice(close).volume(volume).build());
    }

    public boolean asked(Object strategy, int i, Object record) { return ((Strategy) strategy).shouldOperate(i, (TradingRecord) record); }

    public void operated(Object record, int i, double price) { ((TradingRecord) record).operate(i, made.numFactory().numOf(price), made.numFactory().one()); }

    public Class<?> seriesType() { return BarSeries.class; }

    public Class<?> strategyType() { return Strategy.class; }

    public Object record(boolean sells) { return Library.record(BaseTradingRecord.class, sells); }
}

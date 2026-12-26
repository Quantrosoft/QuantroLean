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

import java.lang.reflect.Constructor;
import java.time.Duration;

/** What the run asks of the ta4j library; one implementation for each stretch of its versions that names these things alike. */
interface Library {
    /** a series without a bar; `doubles`: its numbers are the machine's own, where a version knows more than one kind */
    Object series(String name, boolean doubles);

    void add(Object series, Duration length, long endMs, double open, double high, double low, double close, double volume);

    /** whether the strategy wants to enter (the record is flat) or to leave at bar i */
    boolean asked(Object strategy, int i, Object record);

    /** the order of bar i was filled */
    void operated(Object record, int i, double price);

    Class<?> seriesType();

    Class<?> strategyType();

    /** a record whose entries buy or sell short; the type of its argument has had two names */
    @SuppressWarnings({"unchecked", "rawtypes"})
    static <T> T record(Class<T> type, boolean sells) {
        try {
            for (Constructor<?> c : type.getConstructors())
                if (c.getParameterCount() == 1 && c.getParameterTypes()[0].isEnum())
                    return type.cast(c.newInstance(Enum.valueOf((Class<Enum>) c.getParameterTypes()[0], sells ? "SELL" : "BUY")));
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
        throw new IllegalStateException("no trading record with a side");
    }

    Object record(boolean sells);
}

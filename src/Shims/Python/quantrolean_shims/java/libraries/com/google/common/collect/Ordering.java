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
package com.google.common.collect;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

/** A comparator with a few ways to make another of it. */
public class Ordering<T> implements Comparator<T> {
    private final Comparator<? super T> by;

    private Ordering(Comparator<? super T> by) { this.by = by; }
    @SuppressWarnings({"unchecked", "rawtypes"})
    public static <C extends Comparable> Ordering<C> natural() { return new Ordering<>((a, b) -> a.compareTo(b)); }
    public static <T> Ordering<T> from(Comparator<T> c) { return new Ordering<>(c); }
    @SuppressWarnings("unchecked") public <S extends T> Ordering<S> reverse() { return new Ordering<S>((Comparator<S>) by.reversed()); }
    public <S extends T> Ordering<S> nullsFirst() { return new Ordering<S>((a, b) -> a == null ? b == null ? 0 : -1 : b == null ? 1 : by.compare(a, b)); }
    public <S extends T> Ordering<S> nullsLast() { return new Ordering<S>((a, b) -> a == null ? b == null ? 0 : 1 : b == null ? -1 : by.compare(a, b)); }
    public <F> Ordering<F> onResultOf(com.google.common.base.Function<F, ? extends T> f) { return new Ordering<F>((a, b) -> by.compare(f.apply(a), f.apply(b))); }
    @Override public int compare(T a, T b) { return by.compare(a, b); }
    public <E extends T> List<E> sortedCopy(Iterable<E> c) { List<E> r = new ArrayList<>(); for (E e : c) r.add(e); r.sort(this); return r; }
    public <E extends T> E max(Iterable<E> c) { E m = null; boolean any = false; for (E e : c) if (!any || compare(e, m) > 0) { m = e; any = true; } return m; }
    public <E extends T> E min(Iterable<E> c) { E m = null; boolean any = false; for (E e : c) if (!any || compare(e, m) < 0) { m = e; any = true; } return m; }
}

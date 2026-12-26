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

import java.util.AbstractList;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.stream.Collector;
import java.util.stream.Collectors;

/** A list nobody can change. */
public final class ImmutableList<E> extends AbstractList<E> implements java.util.RandomAccess {
    private final List<E> held;

    private ImmutableList(List<E> held) { this.held = held; }

    @SafeVarargs public static <E> ImmutableList<E> of(E... values) { return copyOf(Arrays.asList(values)); }

    public static <E> ImmutableList<E> copyOf(Iterable<? extends E> values) {
        List<E> all = new ArrayList<>();
        for (E e : values) all.add(java.util.Objects.requireNonNull(e));
        return new ImmutableList<>(all);
    }

    public static <E> ImmutableList<E> copyOf(E[] values) { return copyOf(Arrays.asList(values)); }

    public static <E> Collector<E, ?, ImmutableList<E>> toImmutableList() { return Collectors.collectingAndThen(Collectors.<E>toList(), ImmutableList::copyOf); }

    public static <E> Builder<E> builder() { return new Builder<>(); }

    @Override public E get(int i) { return held.get(i); }

    @Override public int size() { return held.size(); }

    public static final class Builder<E> {
        private final List<E> all = new ArrayList<>();

        public Builder<E> add(E e) { all.add(e); return this; }

        public Builder<E> addAll(Iterable<? extends E> es) { es.forEach(all::add); return this; }

        public ImmutableList<E> build() { return copyOf(all); }
    }
}

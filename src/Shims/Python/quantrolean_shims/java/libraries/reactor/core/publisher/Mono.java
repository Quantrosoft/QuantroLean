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
package reactor.core.publisher;

import java.util.Optional;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.function.Supplier;

/** A value that comes later, or none. Here it is there at once: nothing runs beside the program. */
public class Mono<T> {
    private final T value;
    private Mono(T value) { this.value = value; }
    public static <T> Mono<T> just(T value) { return new Mono<>(java.util.Objects.requireNonNull(value)); }
    public static <T> Mono<T> justOrEmpty(T value) { return new Mono<>(value); }
    public static <T> Mono<T> empty() { return new Mono<>(null); }
    public static <T> Mono<T> fromSupplier(Supplier<? extends T> made) { return new Mono<>(made.get()); }
    public static <T> Mono<T> defer(Supplier<? extends Mono<? extends T>> made) { return new Mono<>(made.get().block()); }
    public <R> Mono<R> map(Function<? super T, ? extends R> to) { return new Mono<>(value == null ? null : to.apply(value)); }
    public <R> Mono<R> flatMap(Function<? super T, ? extends Mono<? extends R>> to) { return new Mono<>(value == null ? null : to.apply(value).block()); }
    public Mono<T> doOnNext(Consumer<? super T> with) { if (value != null) with.accept(value); return this; }
    public Mono<T> doOnSuccess(Consumer<? super T> with) { with.accept(value); return this; }
    public Mono<T> defaultIfEmpty(T other) { return value == null ? new Mono<>(other) : this; }
    public Mono<T> switchIfEmpty(Mono<? extends T> other) { return value == null ? new Mono<>(other.block()) : this; }
    public T block() { return value; }
    public Optional<T> blockOptional() { return Optional.ofNullable(value); }
}

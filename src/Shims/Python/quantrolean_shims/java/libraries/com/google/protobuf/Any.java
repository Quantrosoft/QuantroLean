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
package com.google.protobuf;

/** A message of any kind, handed on as it is: nothing is written to bytes here. */
public final class Any implements Message {
    private static final Any NOTHING = new Any(null);
    private final Message held;

    private Any(Message held) { this.held = held; }

    public static <T extends Message> Any pack(T message) { return new Any(message); }

    public static Any getDefaultInstance() { return NOTHING; }

    public <T extends Message> boolean is(Class<T> kind) { return kind.isInstance(held); }

    public <T extends Message> T unpack(Class<T> kind) throws InvalidProtocolBufferException {
        if (!kind.isInstance(held))
            throw new InvalidProtocolBufferException("asked for " + kind.getSimpleName() + ", held " + (held == null ? "nothing" : held.getClass().getSimpleName()));
        return kind.cast(held);
    }
}

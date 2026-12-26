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

import com.dukascopy.api.IMessage;
import com.dukascopy.api.IOrder;
import java.util.Set;

/** What the platform says of an order. */
record Message(Type type, IOrder order, String content, Set<Reason> reasons, long time) implements IMessage {
    @Override public Type getType() { return type; }
    @Override public IOrder getOrder() { return order; }
    @Override public String getContent() { return content; }
    @Override public Set<Reason> getReasons() { return reasons; }
    @Override public long getCreationTime() { return time; }
    @Override public String toString() { return type + (content == null ? "" : " " + content) + (order == null ? "" : " " + order) + (reasons.isEmpty() ? "" : " " + reasons); }
}

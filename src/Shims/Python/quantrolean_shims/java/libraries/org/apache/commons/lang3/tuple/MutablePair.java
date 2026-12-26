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
package org.apache.commons.lang3.tuple;

public class MutablePair<L, R> extends Pair<L, R> {
    public L left;
    public R right;
    public MutablePair() { }
    public MutablePair(L left, R right) { this.left = left; this.right = right; }
    public static <L, R> MutablePair<L, R> of(L left, R right) { return new MutablePair<>(left, right); }
    @Override public L getLeft() { return left; }
    @Override public R getRight() { return right; }
    public void setLeft(L value) { left = value; }
    public void setRight(R value) { right = value; }
    @Override public R setValue(R value) { R before = right; right = value; return before; }
}

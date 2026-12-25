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
package com.motivewave.platform.sdk.common;

public class SwingPoint {
    protected boolean top;
    protected int index;
    protected long time;
    protected double value;
    protected int strengthLeft;
    protected int strengthRight;
    public SwingPoint(boolean top, int index, long time, double value, int strengthLeft, int strengthRight) { this.top = top; this.index = index; this.time = time; this.value = value; this.strengthLeft = strengthLeft; this.strengthRight = strengthRight; }
    public boolean isTop() { return top; }
    public int getIndex() { return index; }
    public long getTime() { return time; }
    public double getValue() { return value; }
    public int getStrengthLeft() { return strengthLeft; }
    public int getStrengthRight() { return strengthRight; }
    public boolean isBottom() { return !top; }
    public int getStrength() { return Math.min(strengthLeft, strengthRight); }
    public double getAvgStrength() { return (strengthLeft + strengthRight) / 2.0; }
    public Coordinate getCoordinate() { return new Coordinate(time, value); }
}

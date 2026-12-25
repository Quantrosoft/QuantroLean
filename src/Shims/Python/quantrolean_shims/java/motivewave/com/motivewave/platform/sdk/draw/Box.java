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
package com.motivewave.platform.sdk.draw;

import com.motivewave.platform.sdk.common.Coordinate;
import com.motivewave.platform.sdk.common.PathInfo;
import java.awt.Color;
import java.awt.Stroke;

public class Box extends Figure {
    protected Coordinate start;
    protected Coordinate end;
    protected Stroke stroke;
    protected Color fillColor;
    protected Color lineColor;
    public Color getFillColor() { return fillColor; }
    public void setFillColor(Color c) { fillColor = c; }
    public Color getLineColor() { return lineColor; }
    public void setLineColor(Color c) { lineColor = c; }
    public Box(Coordinate start, Coordinate end) { this.start = start; this.end = end; }
    public Box(Coordinate start, Coordinate end, PathInfo info) { this(start, end); }
    public Box(long t0, double v0, long t1, double v1) { this(new Coordinate(t0, v0), new Coordinate(t1, v1)); }
    public Box(long t0, double v0, long t1, double v1, PathInfo info) { this(t0, v0, t1, v1); }
    public void setStart(long t, double v) { start = new Coordinate(t, v); }
    public void setEnd(long t, double v) { end = new Coordinate(t, v); }
    public long getStartTime() { return start.getTime(); }
    public double getStartValue() { return start.getValue(); }
    public long getEndTime() { return end.getTime(); }
    public double getEndValue() { return end.getValue(); }
    public Stroke getStroke() { return stroke; }
    public void setStroke(Stroke s) { stroke = s; }
}

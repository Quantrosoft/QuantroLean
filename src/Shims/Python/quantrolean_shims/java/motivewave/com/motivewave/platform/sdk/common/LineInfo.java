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

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Stroke;

public class LineInfo extends BaseInfo {
    protected double value;
    protected Color lineColor;
    protected float width = 1f;
    protected float[] dash;
    public LineInfo() {  }
    public LineInfo(boolean enabled) { super(enabled); }
    public LineInfo(float[] dash) { this.dash = dash; }
    public LineInfo(Color lineColor) { this.lineColor = lineColor; }
    public LineInfo(Color lineColor, boolean enabled) { super(enabled); this.lineColor = lineColor; }
    public LineInfo(Color lineColor, float width, boolean enabled) { super(enabled); this.lineColor = lineColor; this.width = width; }
    public LineInfo(double value, Color lineColor, float width, float[] dash) { this.value = value; this.lineColor = lineColor; this.width = width; this.dash = dash; }
    public LineInfo(double value, Color lineColor, float width, float[] dash, boolean enabled) { super(enabled); this.value = value; this.lineColor = lineColor; this.width = width; this.dash = dash; }
    public LineInfo(Color lineColor, float width, float[] dash, boolean enabled) { super(enabled); this.lineColor = lineColor; this.width = width; this.dash = dash; }
    public double getValue() { return value; }
    public Color getLineColor() { return lineColor; }
    public float getWidth() { return width; }
    public float[] getDash() { return dash; }
    public Color getLineColor(Defaults d) { return lineColor == null ? d.getLineColor() : lineColor; }
    public Stroke getStroke() { return new BasicStroke(Math.max(width, 0.1f)); }
    public LineInfo withValue(double v) { LineInfo i = (LineInfo) clone(); i.value = v; return i; }
}

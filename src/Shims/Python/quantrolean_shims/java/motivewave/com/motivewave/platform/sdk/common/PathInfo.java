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

public class PathInfo extends TagInfo {
    protected Color color;
    protected Color color2;
    protected Color color3;
    protected Color color4;
    protected float width = 1f;
    protected float[] dash;
    protected boolean continuous = true;
    protected int maxPoints;
    protected Enums.ColorPolicy colorPolicy = Enums.ColorPolicy.SOLID;
    protected Enums.ShadeType shadeType = Enums.ShadeType.NONE;
    public PathInfo() {  }
    public PathInfo(Color color, boolean enabled) { super(enabled); this.color = color; }
    public PathInfo(Color color, float width, float[] dash, boolean enabled) { super(enabled); this.color = color; this.width = width; this.dash = dash; }
    public PathInfo(Color color, float width, float[] dash, boolean enabled, boolean continuous, boolean bars, int barCenter, Integer fixedWidth) { super(enabled); this.color = color; this.width = width; this.dash = dash; this.continuous = continuous; }
    public PathInfo(Color color, Color color2, Enums.ColorPolicy colorPolicy, Double center, Enums.ShadeType shadeType, float width, float[] dash, int maxPoints, boolean allPoints, boolean enabled, boolean continuous, boolean bars, int barCenter, Integer fixedWidth) { super(enabled); this.color = color; this.color2 = color2; this.colorPolicy = colorPolicy; this.shadeType = shadeType; this.width = width; this.dash = dash; this.maxPoints = maxPoints; this.continuous = continuous; }
    public Color getColor() { return color; }
    public Color getColor2() { return color2; }
    public Color getColor3() { return color3; }
    public Color getColor4() { return color4; }
    public float getWidth() { return width; }
    public float[] getDash() { return dash; }
    public boolean isContinuous() { return continuous; }
    public int getMaxPoints() { return maxPoints; }
    public Enums.ColorPolicy getColorPolicy() { return colorPolicy; }
    public Enums.ShadeType getShadeType() { return shadeType; }
    public Stroke getStroke() { return new BasicStroke(Math.max(width, 0.1f)); }
    public Stroke getSelectedStroke() { return getStroke(); }
}

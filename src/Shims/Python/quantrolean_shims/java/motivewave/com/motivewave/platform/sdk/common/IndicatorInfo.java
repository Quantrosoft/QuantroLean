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

import java.awt.Color;
import java.awt.Font;

public class IndicatorInfo extends TagInfo {
    protected String id;
    protected String label;
    protected Color labelColor;
    protected Color textColor;
    protected Color lineColor;
    protected Font font;
    protected float lineWidth = 1f;
    protected float[] lineDash;
    protected boolean showLine;
    protected boolean showLabel = true;
    public IndicatorInfo(String id, String label) { this.id = id; this.label = label; }
    public IndicatorInfo(String id, String label, Color labelColor, Color textColor, boolean enabled) { super(enabled); this.id = id; this.label = label; this.labelColor = labelColor; this.textColor = textColor; }
    public IndicatorInfo(String id, Color labelColor, Color textColor, boolean showLine, boolean enabled) { super(enabled); this.id = id; this.labelColor = labelColor; this.textColor = textColor; this.showLine = showLine; }
    public String getId() { return id; }
    public String getLabel() { return label; }
    public Color getLabelColor() { return labelColor; }
    public Color getTextColor() { return textColor; }
    public Color getLineColor() { return lineColor; }
    public Font getFont() { return font; }
    public float getLineWidth() { return lineWidth; }
    public float[] getLineDash() { return lineDash; }
    public boolean isShowLine() { return showLine; }
    public boolean isShowLabel() { return showLabel; }
    public String getName() { return id; }
    public IndicatorInfo setShowLine(boolean b) { showLine = b; return this; }
    public IndicatorInfo setShowLabel(boolean b) { showLabel = b; return this; }
    public IndicatorInfo setFont(Font f) { font = f; return this; }
    public IndicatorInfo setLabelColor(Color c) { labelColor = c; return this; }
    public IndicatorInfo setTextColor(Color c) { textColor = c; return this; }
    public IndicatorInfo setLineWidth(float w) { lineWidth = w; return this; }
    public IndicatorInfo setLineDash(float[] d) { lineDash = d; return this; }
    public IndicatorInfo withEnabled(boolean b) { IndicatorInfo i = (IndicatorInfo) clone(); i.enabled = b; return i; }
}

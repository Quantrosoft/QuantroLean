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

import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.TextStyle;
import java.awt.Color;
import java.awt.Font;
import java.awt.Graphics2D;
import java.awt.geom.Rectangle2D;

public class Text {
    protected String text = "";
    protected Font font;
    public Text() { }
    public Text(String s) { text = s; }
    public Text(String s, TextStyle style) { this(s); }
    public Text(String s, Font f) { this(s); font = f; }
    public String getText() { return text; }
    public void setText(String s) { text = s; }
    public Font getFont() { return font; }
    public void setFont(Font f) { font = f; }
    public void draw(Graphics2D gc) { }
    public void layout() { }
    public void setShowOutline(boolean b) { }
    public void setShowBorder(boolean b) { }
    public void setBorderColor(Color c) { }
    public void setBackground(Color c) { }
    public void setTextColor(Color c) { }
    public void setHAlign(Enums.TextAlign a) { }
    public void setVAlign(Enums.TextAlign a) { }
    public void setInsets(int top, int left, int bottom, int right) { }
    public void setLocation(double x, double y) { }
    public void setOutline(Enums.TextOutline o) { }
    public double getWidth() { return 0; }
    public double getHeight() { return 0; }
    public Rectangle2D getBounds() { return new Rectangle2D.Double(); }
}

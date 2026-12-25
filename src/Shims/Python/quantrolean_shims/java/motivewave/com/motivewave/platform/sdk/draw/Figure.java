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

import com.motivewave.platform.sdk.common.DrawContext;
import java.awt.Graphics2D;
import java.awt.geom.Rectangle2D;

/** Something a study draws. It is kept and never shown. */
public class Figure {
    protected Rectangle2D bounds;
    protected String popup;
    public boolean isVisible(DrawContext ctx) { return true; }
    public boolean contains(double x, double y, DrawContext ctx) { return false; }
    public void setPopupMessage(String s) { popup = s; }
    public String getPopupMessage(double x, double y, DrawContext ctx) { return popup; }
    public void layout(DrawContext ctx) { }
    public void draw(Graphics2D gc, DrawContext ctx) { }
    public Rectangle2D getBounds() { return bounds; }
    protected void setBounds(Rectangle2D b) { bounds = b; }
    public boolean isUnderlay() { return false; }
    public void setUnderlay(boolean b) { }
}

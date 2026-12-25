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
import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.MarkerInfo;
import java.awt.Color;

public class Marker extends SinglePointFigure {
    protected Enums.MarkerType type;
    protected Enums.Size size;
    protected Color fillColor;
    protected Color outlineColor;
    protected Text text = new Text("");
    public Marker(Coordinate loc, Enums.MarkerType type) { location = loc; this.type = type; }
    public Marker(Coordinate loc, Enums.Position p, MarkerInfo info) { this(loc, info == null ? null : info.getType()); position = p; }
    public Marker(Coordinate loc, Enums.Position p, MarkerInfo info, String message) { this(loc, p, info); popup = message; }
    public Marker(Coordinate loc, Enums.MarkerType type, Enums.Size size, Enums.Position p, Color fill, Color outline) { this(loc, type); this.size = size; position = p; fillColor = fill; outlineColor = outline; }
    public Enums.MarkerType getType() { return type; }
    public void setType(Enums.MarkerType t) { type = t; }
    public Color getFillColor() { return fillColor; }
    public void setFillColor(Color c) { fillColor = c; }
    public Color getOutlineColor() { return outlineColor; }
    public void setOutlineColor(Color c) { outlineColor = c; }
    public Enums.Size getSize() { return size; }
    public void setSize(Enums.Size s) { size = s; }
    public void setTextValue(String s) { text.setText(s); }
    public Text getText() { return text; }
    public void setTextPosition(Enums.Position p) { }
}

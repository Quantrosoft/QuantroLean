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

public class MarkerInfo extends BaseInfo {
    protected Enums.MarkerType type;
    protected Enums.Size size;
    protected Color fillColor;
    protected Color textColor;
    protected Color outlineColor;
    public MarkerInfo(Enums.MarkerType type, Enums.Size size, Color fillColor, Color outlineColor, boolean enabled) { super(enabled); this.type = type; this.size = size; this.fillColor = fillColor; this.outlineColor = outlineColor; }
    public MarkerInfo(Enums.MarkerType type, Enums.Size size, Color fillColor, Color textColor, Color outlineColor, boolean enabled) { super(enabled); this.type = type; this.size = size; this.fillColor = fillColor; this.textColor = textColor; this.outlineColor = outlineColor; }
    public Enums.MarkerType getType() { return type; }
    public Enums.Size getSize() { return size; }
    public Color getFillColor() { return fillColor; }
    public Color getTextColor() { return textColor; }
    public Color getOutlineColor() { return outlineColor; }
}

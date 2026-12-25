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

public class ShadeInfo extends BaseInfo {
    protected String lineKey1;
    protected String lineKey2;
    protected double value;
    protected Enums.ShadeType shadeType;
    protected Color color;
    public ShadeInfo(String lineKey1, double value, Enums.ShadeType shadeType, Color color, boolean enabled) { super(enabled); this.lineKey1 = lineKey1; this.value = value; this.shadeType = shadeType; this.color = color; }
    public ShadeInfo(String lineKey1, String lineKey2, Enums.ShadeType shadeType, Color color, boolean enabled) { super(enabled); this.lineKey1 = lineKey1; this.lineKey2 = lineKey2; this.shadeType = shadeType; this.color = color; }
    public String getLineKey1() { return lineKey1; }
    public String getLineKey2() { return lineKey2; }
    public double getValue() { return value; }
    public Enums.ShadeType getShadeType() { return shadeType; }
    public Color getColor() { return color; }
}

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
import java.awt.Font;
import java.awt.Stroke;

public class Defaults {
    public Color getTextColor() { return Color.BLACK; }
    public Color getBackgroundColor() { return Color.WHITE; }
    public Color getLineColor() { return Color.BLUE; }
    public Color getBarColor() { return Color.GRAY; }
    public Color getBarUpColor() { return Color.GREEN; }
    public Color getBarDownColor() { return Color.RED; }
    public Color getBarNeutralColor() { return Color.GRAY; }
    public Color getBarInsideColor() { return Color.GRAY; }
    public Color getBarOutsideColor() { return Color.GRAY; }
    public Color getTopFillColor() { return Color.GREEN; }
    public Color getBottomFillColor() { return Color.RED; }
    public Color getFillColor() { return Color.GRAY; }
    public Color getRedLine() { return Color.RED; }
    public Color getGreenLine() { return Color.GREEN; }
    public Color getBlueLine() { return Color.BLUE; }
    public Color getYellowLine() { return Color.YELLOW; }
    public Color getRed() { return Color.RED; }
    public Color getGreen() { return Color.GREEN; }
    public Color getBlue() { return Color.BLUE; }
    public Color getYellow() { return Color.YELLOW; }
    public Color getGrey() { return Color.GRAY; }
    public Color getPurple() { return Color.MAGENTA; }
    public Color getBrown() { return Color.ORANGE; }
    public Color getOrange() { return Color.ORANGE; }
    public Font getFont() { return new Font("SansSerif", Font.PLAIN, 12); }
    public Stroke getSolidLine() { return new BasicStroke(1f); }
    public Stroke getDashedLine() { return new BasicStroke(1f); }
    public String getEmailAddress() { return ""; }
    public String getVersion() { return "0"; }
    public long getCurrentTime() { return System.currentTimeMillis(); }
    public boolean isDarkTheme() { return false; }
}

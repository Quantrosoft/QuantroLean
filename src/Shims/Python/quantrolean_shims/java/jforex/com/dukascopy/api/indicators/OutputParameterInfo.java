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
package com.dukascopy.api.indicators;

import com.dukascopy.api.Instrument;

public class OutputParameterInfo {
    public static final int LINE = 1, DOT_LINE = 2, DASH_LINE = 4, DOT = 8, HISTO = 16, PATTERN_BOOL = 32, PATTERN_BULL_BEAR = 64, PATTERN_STRENGTH = 128;
    private String name;
    private OutputParameterInfo.Type type;
    private Instrument instrument;
    private int flags;
    private OutputParameterInfo.DrawingStyle drawingStyle;
    private java.awt.Color color;
    private java.awt.Color color2;
    private char arrowSymbol;
    private boolean histogramTwoColor;
    private int shift;
    private boolean drawnByIndicator;
    private boolean gapAtNaN;
    private boolean showValueOnChart;
    private boolean showPopupInfo;
    private boolean showOutput;
    private float opacityAlpha;
    private int lineWidth;
    private int displayOrder;
    public OutputParameterInfo() {  }
    public OutputParameterInfo(String name, OutputParameterInfo.Type type, int flags) { this.name = name; this.type = type; this.flags = flags; }
    public OutputParameterInfo(String name, OutputParameterInfo.Type type, OutputParameterInfo.DrawingStyle drawingStyle) { this.name = name; this.type = type; this.drawingStyle = drawingStyle; }
    public OutputParameterInfo(String name, OutputParameterInfo.Type type, OutputParameterInfo.DrawingStyle drawingStyle, boolean lastValueOnChart) { this.name = name; this.type = type; this.drawingStyle = drawingStyle; showValueOnChart = lastValueOnChart; }
    public String getName() { return name; }
    public void setName(String name) { this.name = name; }
    public OutputParameterInfo.Type getType() { return type; }
    public void setType(OutputParameterInfo.Type type) { this.type = type; }
    public Instrument getInstrument() { return instrument; }
    public void setInstrument(Instrument instrument) { this.instrument = instrument; }
    public int getFlags() { return flags; }
    public void setFlags(int flags) { this.flags = flags; }
    public OutputParameterInfo.DrawingStyle getDrawingStyle() { return drawingStyle; }
    public void setDrawingStyle(OutputParameterInfo.DrawingStyle drawingStyle) { this.drawingStyle = drawingStyle; }
    public java.awt.Color getColor() { return color; }
    public void setColor(java.awt.Color color) { this.color = color; }
    public java.awt.Color getColor2() { return color2; }
    public void setColor2(java.awt.Color color2) { this.color2 = color2; }
    public char getArrowSymbol() { return arrowSymbol; }
    public void setArrowSymbol(char arrowSymbol) { this.arrowSymbol = arrowSymbol; }
    public boolean isHistogramTwoColor() { return histogramTwoColor; }
    public void setHistogramTwoColor(boolean histogramTwoColor) { this.histogramTwoColor = histogramTwoColor; }
    public int getShift() { return shift; }
    public void setShift(int shift) { this.shift = shift; }
    public boolean isDrawnByIndicator() { return drawnByIndicator; }
    public void setDrawnByIndicator(boolean drawnByIndicator) { this.drawnByIndicator = drawnByIndicator; }
    public boolean isGapAtNaN() { return gapAtNaN; }
    public void setGapAtNaN(boolean gapAtNaN) { this.gapAtNaN = gapAtNaN; }
    public boolean isShowValueOnChart() { return showValueOnChart; }
    public void setShowValueOnChart(boolean showValueOnChart) { this.showValueOnChart = showValueOnChart; }
    public boolean isShowPopupInfo() { return showPopupInfo; }
    public void setShowPopupInfo(boolean showPopupInfo) { this.showPopupInfo = showPopupInfo; }
    public boolean isShowOutput() { return showOutput; }
    public void setShowOutput(boolean showOutput) { this.showOutput = showOutput; }
    public float getOpacityAlpha() { return opacityAlpha; }
    public void setOpacityAlpha(float alpha) { this.opacityAlpha = alpha; }
    public int getLineWidth() { return lineWidth; }
    public void setLineWidth(int lineWidth) { this.lineWidth = lineWidth; }
    public int getDisplayOrder() { return displayOrder; }
    public void setDisplayOrder(int displayOrder) { this.displayOrder = displayOrder; }

    public enum Type {
        DOUBLE, INT, OBJECT, CANDLE
    }

    public enum DrawingStyle {
        NONE, LINE, DASH_LINE, FINE_DASHED_LINE, DOT_LINE, DASHDOT_LINE, DASHDOTDOT_LINE, LONG_AND_SHORT_DASH_LINE, LEVEL_LINE, LEVEL_DASH_LINE, LEVEL_FINE_DASHED_LINE, LEVEL_DOT_LINE, LEVEL_DASHDOT_LINE, LEVEL_DASHDOTDOT_LINE, LEVEL_LONG_AND_SHORT_DASH_LINE, DOTS, HISTOGRAM, ARROW_SYMBOL_UP, ARROW_SYMBOL_DOWN, CANDLES, PATTERN_BOOL, PATTERN_BOOL_CANDLE, PATTERN_BULL_BEAR, PATTERN_BULL_BEAR_CANDLE, PATTERN_STRENGTH, PATTERN_STRENGTH_CANDLE, LINE_STYLE
    }
}

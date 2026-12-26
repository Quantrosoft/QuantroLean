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
package com.dukascopy.api;

import com.dukascopy.api.instrument.IFinancialInstrument;

public interface IChartObject {
    String PROPERTY_FOREGROUND_COLOR = "PROPERTY_FOREGROUND_COLOR";
    String PROPERTY_FOREGROUND_ALPHA = "PROPERTY_FOREGROUND_ALPHA";
    String PROPERTY_STROKE = "PROPERTY_STROKE";
    String PROPERTY_FONT = "PROPERTY_FONT";
    String PROPERTY_STICKY = "PROPERTY_STICKY";
    String PROPERTY_POINT_TIME = "PROPERTY_POINT_TIME";
    String PROPERTY_POINT_PRICE = "PROPERTY_POINT_PRICE";
    default void setChartObjectListener(ChartObjectListener listener) { }
    default void addPropertyChangeListener(java.beans.PropertyChangeListener listener) { }
    default void removePropertyChangeListener(java.beans.PropertyChangeListener listener) { }
    default java.beans.PropertyChangeListener[] getPropertyChangeListeners() { return null; }
    default void move(long time, double price) { }
    default String getText() { return null; }
    default void setText(String text) { }
    default void setText(String text, java.awt.Font font) { }
    default void setText(String text, int horizontalAlignment) { }
    default void setText(String text, java.awt.Font font, int horizontalAlignment) { }
    default int getTextTruncation() { return 0; }
    default void setTextTruncation(int charCount) { }
    default java.awt.Color getColor() { return null; }
    default void setColor(java.awt.Color color) { }
    default float getOpacity() { return 0; }
    default void setOpacity(float alpha) { }
    default java.awt.Stroke getStroke() { return null; }
    default void setStroke(java.awt.Stroke stroke) { }
    default int getLineStyle() { return 0; }
    default void setLineStyle(int lineStyle) { }
    default float getLineWidth() { return 0; }
    default void setLineWidth(float width) { }
    default IChart.Type getType() { return null; }
    default String getKey() { return null; }
    default Instrument getInstrument() { return null; }
    default void setInstrument(Instrument instrument) { }
    default IFinancialInstrument getFinancialInstrument() { return null; }
    default void setFinancialInstrument(IFinancialInstrument financialInstrument) { }
    default long getTime(int pointIndex) { return 0; }
    default double getPrice(int pointIndex) { return 0; }
    default int getPointsCount() { return 0; }
    default void setSticky(boolean sticky) { }
    default boolean isSticky() { return false; }
    default boolean isMenuEnabled() { return false; }
    default void setMenuEnabled(boolean menuEnabled) { }
    default boolean isLabelEnabled() { return false; }
    default void setShowLabel(boolean showLabel) { }
    default boolean isLabelShown() { return false; }
    default void setTooltip(String tooltip) { }
    default boolean isVisibleInWorkspaceTree() { return false; }
    default void setVisibleInWorkspaceTree(boolean visible) { }
    default boolean isLocked() { return false; }
    default void setLocked(boolean locked) { }
    default IChartObject clone() { return null; }
}

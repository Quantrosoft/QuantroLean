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
package com.dukascopy.api.drawings;

import com.dukascopy.api.DataType;

public interface IOhlcChartObject extends IWidgetChartObject {
    String PROPERTY_OHLC_ALIGNMENT = "PROPERTY_OHLC_ALIGNMENT";
    String PROPERTY_OHLC_PARAM_VISIBILITY = "PROPERTY_OHLC_PARAM_VISIBILITY";
    String PROPERTY_OHLC_POSX = "PROPERTY_OHLC_POSX";
    String PROPERTY_OHLC_POSY = "PROPERTY_OHLC_POSY";
    String PROPERTY_OHLC_SHOW_INDICATOR_INFO = "PROPERTY_OHLC_SHOW_INDICATOR_INFO";
    default Enum<?>[] getAllInfoParamsByDataType(DataType dataType) { return null; }
    default IOhlcChartObject.OhlcAlignment getAlignment() { return null; }
    default void setAlignment(IOhlcChartObject.OhlcAlignment alignment) { }
    default <E extends Enum<E>> boolean getParamVisibility(Enum<E> param) { return false; }
    default <E extends Enum<E>> void setParamVisibility(Enum<E> param, boolean visible) { }
    default boolean getShowIndicatorInfo() { return false; }
    default void setShowIndicatorInfo(boolean showIndicatorInfo) { }
    default boolean getShowIndicatorNames() { return false; }
    default void setShowIndicatorNames(boolean showIndicatorNames) { }
    default void clearUserMessages() { }
    default void addUserMessage(String label, String value, java.awt.Color color) { }
    default void addUserMessage(String message, java.awt.Color color, int textAlignment, boolean bold) { }

    enum OhlcAlignment {
        AUTO, HORIZONTAL, VERTICAL
    }
}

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
package com.motivewave.platform.sdk.study;

import com.motivewave.platform.sdk.common.LineInfo;

/** An area of the chart; what a study declares for it is not shown. */
public class Plot {
    public static final String PRICE = "PRICE";
    public static final String DEFAULT = "DEFAULT";
    private String name = DEFAULT;
    private Double minTick;
    public String getName() { return name; }
    public void setName(String s) { name = s; }
    public Double getMinTick() { return minTick; }
    public void setMinTick(Double v) { minTick = v; }
    public void setShowLabel(boolean b) { }
    public void declareGuide(String setting) { }
    public void setFormatMK(boolean b) { }
    public void setAllowInsetModification(boolean b) { }
    public void setAllowDisable(boolean b) { }
    public void setEnabled(boolean b) { }
    public void setLabelSettings(String... s) { }
    public void setLabelPrefix(String s) { }
    public void setIDSettings(String... s) { }
    public void setTabName(String s) { }
    public void setRangeKeys(Object... keys) { }
    public void declarePath(Object key, String setting) { }
    public void declarePriceBar(Object key, String setting) { }
    public void declareIndicator(Object key, String setting) { }
    public void declareBars(Object key, String setting) { }
    public void declareBars(Object key) { }
    public void addHorizontalLine(LineInfo line) { }
    public void clearHorizontalLines() { }
    public void setTopInsetPixels(int n) { }
    public void setBottomInsetPixels(int n) { }
    public void setFixedTopValue(Integer v) { }
    public void setFixedBottomValue(Integer v) { }
    public void setMaxBottomValue(Integer v) { }
    public void setMinTopValue(Integer v) { }
}

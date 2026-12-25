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
import com.motivewave.platform.sdk.common.desc.SignalDescriptor;
import com.motivewave.platform.sdk.common.desc.ValueDescriptor;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** What a study shows and signals. The signals are kept, the look is not. */
public class RuntimeDescriptor {
    private final Map<String, Plot> plots = new LinkedHashMap<>();
    private final List<SignalDescriptor> signals = new ArrayList<>();
    private Double minTick;
    public void addPlot(String name, Plot p) { plots.put(name, p); }
    public Plot getPlot(String name) { return plots.computeIfAbsent(name, k -> new Plot()); }
    public Plot getDefaultPlot() { return getPlot(Plot.DEFAULT); }
    public Plot getPricePlot() { return getPlot(Plot.PRICE); }
    public void setPricePlotRequired(boolean b) { }
    public void exportValue(ValueDescriptor d) { }
    public void clearExportedValues() { }
    public void declareSignal(Object key, String label) { signals.add(new SignalDescriptor(key, label)); }
    public List<SignalDescriptor> getSignals() { return signals; }
    public SignalDescriptor getSignal(Object key) { return signals.stream().filter(s -> s.getKey().equals(key)).findFirst().orElse(null); }
    public void setRangeOrRenkoOnly(boolean b) { }
    public void setValueSeries(Object key, Object size) { }
    public Double getMinTick() { return minTick != null ? minTick : getDefaultPlot().getMinTick(); }
    public void setMinTick(Double v) { minTick = v; }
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

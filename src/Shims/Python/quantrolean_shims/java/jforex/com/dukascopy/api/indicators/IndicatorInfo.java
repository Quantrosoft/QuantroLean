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

import com.dukascopy.api.DataType;

public class IndicatorInfo {
    private String name;
    private String title;
    private String groupName;
    private boolean overChart;
    private boolean overVolumes;
    private boolean unstablePeriod;
    private boolean candlesticks;
    private int numberOfInputs;
    private int numberOfOptionalInputs;
    private int numberOfOutputs;
    private boolean showOnTicks;
    private boolean recalculateAll;
    private boolean sparceIndicator;
    private boolean sparseIndicator;
    private boolean recalculateOnNewCandleOnly;
    private DataType[] supportedDataTypes;
    private LevelInfo[] defaultLevelsInfo;
    public IndicatorInfo() {  }
    public IndicatorInfo(String name, String title, String groupName, boolean overChart, boolean overVolumes, boolean unstablePeriod, boolean candlesticks, int numberOfInputs, int numberOfOptionalInputs, int numberOfOutputs) { this.name = name; this.title = title; this.groupName = groupName; this.overChart = overChart; this.overVolumes = overVolumes; this.unstablePeriod = unstablePeriod; this.candlesticks = candlesticks; this.numberOfInputs = numberOfInputs; this.numberOfOptionalInputs = numberOfOptionalInputs; this.numberOfOutputs = numberOfOutputs; }
    public IndicatorInfo(String name, String title, String groupName, boolean overChart, boolean overVolumes, boolean unstablePeriod, int numberOfInputs, int numberOfOptionalInputs, int numberOfOutputs) { this.name = name; this.title = title; this.groupName = groupName; this.overChart = overChart; this.overVolumes = overVolumes; this.unstablePeriod = unstablePeriod; this.numberOfInputs = numberOfInputs; this.numberOfOptionalInputs = numberOfOptionalInputs; this.numberOfOutputs = numberOfOutputs; }
    public String getName() { return name; }
    public void setName(String name) { this.name = name; }
    public String getTitle() { return title; }
    public void setTitle(String title) { this.title = title; }
    public String getGroupName() { return groupName; }
    public void setGroupName(String groupName) { this.groupName = groupName; }
    public boolean isOverChart() { return overChart; }
    public void setOverChart(boolean overChart) { this.overChart = overChart; }
    public boolean isOverVolumes() { return overVolumes; }
    public void setOverVolumes(boolean overVolumes) { this.overVolumes = overVolumes; }
    public boolean isUnstablePeriod() { return unstablePeriod; }
    public void setUnstablePeriod(boolean unstablePeriod) { this.unstablePeriod = unstablePeriod; }
    public boolean isCandlesticks() { return candlesticks; }
    public void setCandlesticks(boolean candlesticks) { this.candlesticks = candlesticks; }
    public int getNumberOfInputs() { return numberOfInputs; }
    public void setNumberOfInputs(int numberOfInputs) { this.numberOfInputs = numberOfInputs; }
    public int getNumberOfOptionalInputs() { return numberOfOptionalInputs; }
    public void setNumberOfOptionalInputs(int numberOfOptionalInputs) { this.numberOfOptionalInputs = numberOfOptionalInputs; }
    public int getNumberOfOutputs() { return numberOfOutputs; }
    public void setNumberOfOutputs(int numberOfOutputs) { this.numberOfOutputs = numberOfOutputs; }
    public boolean isShowOnTicks() { return showOnTicks; }
    public void setShowOnTicks(boolean showOnTicks) { this.showOnTicks = showOnTicks; }
    public boolean isRecalculateAll() { return recalculateAll; }
    public void setRecalculateAll(boolean recalculateAll) { this.recalculateAll = recalculateAll; }
    public boolean isSparceIndicator() { return sparceIndicator; }
    public void setSparceIndicator(boolean sparceIndicator) { this.sparceIndicator = sparceIndicator; }
    public boolean isSparseIndicator() { return sparseIndicator; }
    public void setSparseIndicator(boolean sparseIndicator) { this.sparseIndicator = sparseIndicator; }
    public boolean isRecalculateOnNewCandleOnly() { return recalculateOnNewCandleOnly; }
    public void setRecalculateOnNewCandleOnly(boolean recalculateOnNewCandleOnly) { this.recalculateOnNewCandleOnly = recalculateOnNewCandleOnly; }
    public void setSupportedDataTypes(DataType... dataTypes) { this.supportedDataTypes = dataTypes; }
    public java.util.List<LevelInfo> getDefaultLevelsInfo() { return defaultLevelsInfo == null ? null : java.util.List.of(defaultLevelsInfo); }
    public void setDefaultLevelsInfo(LevelInfo[] levelsInfo) { this.defaultLevelsInfo = levelsInfo; }
}

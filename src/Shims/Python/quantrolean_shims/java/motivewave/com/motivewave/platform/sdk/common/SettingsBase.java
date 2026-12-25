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

import com.motivewave.platform.sdk.common.desc.SettingsDescriptor;
import java.awt.Color;
import java.io.File;
import java.util.HashMap;
import java.util.Map;

/** The values of a study's settings by name: what was set, else what the descriptor starts with. */
public class SettingsBase implements Cloneable {
    protected Map<String, Object> values = new HashMap<>();
    protected SettingsDescriptor descriptor;
    public SettingsBase() { }
    public SettingsBase(SettingsDescriptor d) { descriptor = d; }
    public void setDescriptor(SettingsDescriptor d) { descriptor = d; }
    public SettingsDescriptor getDescriptor() { return descriptor; }
    public boolean has(String id) { return getValue(id) != null; }
    public Object getValue(String id) {
        if (values.containsKey(id)) return values.get(id);
        Object v = descriptor == null ? null : descriptor.getDefaultValue(id);
        if (v != null) values.put(id, v);
        return v;
    }
    public void setValue(String id, Object v) { values.put(id, v); }
    public void set(String id, Object v) { values.put(id, v); }
    private Number number(String id) {
        Object v = getValue(id);
        return v instanceof Number n ? n : v instanceof String s && !s.isBlank() ? Double.valueOf(s) : null;
    }
    public Double getDouble(String id) { Number n = number(id); return n == null ? null : (Double) n.doubleValue(); }
    public double getDouble(String id, double def) { Number n = number(id); return n == null ? def : n.doubleValue(); }
    public void setDouble(String id, Double v) { values.put(id, v); }
    public Integer getInteger(String id) { Number n = number(id); return n == null ? null : (Integer) n.intValue(); }
    public int getInteger(String id, int def) { Number n = number(id); return n == null ? def : n.intValue(); }
    public int getInt(String id) { return getInteger(id, 0); }
    public int getInt(String id, int def) { return getInteger(id, def); }
    public void setInteger(String id, Integer v) { values.put(id, v); }
    public Long getLong(String id) { Number n = number(id); return n == null ? null : (Long) n.longValue(); }
    public void setLong(String id, Long v) { values.put(id, v); }
    public boolean is(String id) { return is(id, false); }
    public boolean is(String id, boolean def) { return getValue(id) instanceof Boolean b ? b : def; }
    public Boolean getBoolean(String id) { return getValue(id) instanceof Boolean b ? b : null; }
    public boolean getBoolean(String id, boolean def) { return is(id, def); }
    public void setBoolean(String id, Boolean v) { values.put(id, v); }
    public String getString(String id) { Object v = getValue(id); return v == null ? null : v.toString(); }
    public String getString(String id, String def) { String v = getString(id); return v == null ? def : v; }
    public void setString(String id, String v) { values.put(id, v); }
    public Object getInput(String id) { return getValue(id) instanceof InputInfo i ? i.getValue() : getValue(id); }
    public Object getInput(String id, Object def) { Object v = getInput(id); return v == null ? def : v; }
    public void setInput(String id, Object v) { values.put(id, v); }
    public Enums.MAMethod getMAMethod(String id) { return getMAMethod(id, null); }
    public Enums.MAMethod getMAMethod(String id, Enums.MAMethod def) { return getValue(id) instanceof Enums.MAMethod m ? m : def; }
    public void setMAMethod(String id, Enums.MAMethod m) { values.put(id, m); }
    public BarSize getBarSize(String id) { Object v = getValue(id); return v instanceof BarSizeInfo i ? i.getValue() : (BarSize) v; }
    public void setBarSize(String id, BarSize b) { values.put(id, b); }
    public Instrument getInstrument(String id) { return (Instrument) getValue(id); }
    public void setInstrument(String id, Instrument i) { values.put(id, i); }
    public Color getColor(String id) { return getColor(id, null); }
    public Color getColor(String id, Color def) { Object v = getValue(id); return v instanceof ColorInfo c ? c.getColor() : v instanceof Color c ? c : def; }
    public ColorInfo getColorInfo(String id) { Object v = getValue(id); return v instanceof Color c ? new ColorInfo(c) : (ColorInfo) v; }
    public void setColor(String id, Color c) { values.put(id, new ColorInfo(c)); }
    public void setColor(String id, ColorInfo c) { values.put(id, c); }
    public File getFile(String id) { return (File) getValue(id); }
    public PathInfo getPath(String id) { return (PathInfo) getValue(id); }
    public void setPath(String id, PathInfo v) { values.put(id, v); }
    public MarkerInfo getMarker(String id) { return (MarkerInfo) getValue(id); }
    public void setMarker(String id, MarkerInfo v) { values.put(id, v); }
    public IndicatorInfo getIndicator(String id) { return (IndicatorInfo) getValue(id); }
    public void setIndicator(String id, IndicatorInfo v) { values.put(id, v); }
    public BarInfo getBars(String id) { return (BarInfo) getValue(id); }
    public void setBars(String id, BarInfo v) { values.put(id, v); }
    public PriceBarInfo getPriceBar(String id) { return (PriceBarInfo) getValue(id); }
    public void setPriceBar(String id, PriceBarInfo v) { values.put(id, v); }
    public ShadeInfo getShade(String id) { return (ShadeInfo) getValue(id); }
    public void setShade(String id, ShadeInfo v) { values.put(id, v); }
    public GuideInfo getGuide(String id) { return (GuideInfo) getValue(id); }
    public void setGuide(String id, GuideInfo v) { values.put(id, v); }
    public FontInfo getFont(String id) { return (FontInfo) getValue(id); }
    public void setFont(String id, FontInfo v) { values.put(id, v); }
    public ExitPoint getExitPoint(String id) { return (ExitPoint) getValue(id); }
    public void setExitPoint(String id, ExitPoint v) { values.put(id, v); }
    public TimeFrame getTimeFrame(String id) { return (TimeFrame) getValue(id); }
    public void setTimeFrame(String id, TimeFrame v) { values.put(id, v); }
    @SuppressWarnings("unchecked") public <T> T get(String id) { return (T) getValue(id); }
    @SuppressWarnings("unchecked") public <T> T get(String id, T def) { Object v = getValue(id); return v == null ? def : (T) v; }
    @Override public SettingsBase clone() {
        try {
            SettingsBase s = (SettingsBase) super.clone();
            s.values = new HashMap<>(values);
            return s;
        } catch (CloneNotSupportedException e) { throw new IllegalStateException(e); }
    }
}

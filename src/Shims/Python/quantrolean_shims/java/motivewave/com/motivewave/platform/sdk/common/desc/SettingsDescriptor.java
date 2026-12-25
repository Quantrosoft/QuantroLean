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
package com.motivewave.platform.sdk.common.desc;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Every setting of a study, in the order it declares them. */
public class SettingsDescriptor {
    private final List<SettingTab> tabs = new ArrayList<>();
    private final List<SettingDescriptor> hidden = new ArrayList<>();
    private final List<InputDependency> dependencies = new ArrayList<>();
    public List<SettingTab> getTabs() { return tabs; }
    public void addTab(SettingTab t) { tabs.add(t); }
    public SettingTab addTab(String name) { SettingTab t = new SettingTab(name); tabs.add(t); return t; }
    public SettingTab addTab(String name, String header) { return addTab(name); }
    public void clear() { tabs.clear(); hidden.clear(); dependencies.clear(); }
    public void addDependency(InputDependency d) { dependencies.add(d); }
    public List<InputDependency> getDependencies() { return dependencies; }
    public void addInvisibleSetting(SettingDescriptor d) { hidden.add(d); }
    public void addInvisible(SettingDescriptor... d) { hidden.addAll(List.of(d)); }
    public void addStrategySetting(SettingDescriptor d) { hidden.add(d); }
    public void addQuickSettings(String... names) { }
    public void addQuickSettings(SettingDescriptor... d) { hidden.addAll(List.of(d)); }
    public void addDisplaySettings(String... names) { }
    public void rowAlign(String... names) { }
    public List<SettingDescriptor> getSettings() {
        List<SettingDescriptor> all = new ArrayList<>();
        for (SettingTab t : tabs) for (SettingGroup g : t.getGroups()) for (SettingDescriptor[] row : g.getRows()) all.addAll(Arrays.asList(row));
        all.addAll(hidden);
        all.removeIf(d -> d == null || d.getName() == null);
        return all;
    }
    public SettingDescriptor getSetting(String name) {
        for (SettingDescriptor d : getSettings()) if (d.getName().equals(name)) return d;
        return null;
    }
    public Object getDefaultValue(String name) { SettingDescriptor d = getSetting(name); return d == null ? null : d.getDefaultValue(); }
}

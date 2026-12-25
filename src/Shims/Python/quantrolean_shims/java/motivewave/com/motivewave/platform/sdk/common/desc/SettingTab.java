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
import java.util.List;

public class SettingTab {
    private final String name;
    private final List<SettingGroup> groups = new ArrayList<>();
    public SettingTab(String name) { this.name = name; }
    public SettingTab(String name, String header) { this(name); }
    public String getName() { return name; }
    public void addGroup(SettingGroup g) { groups.add(g); }
    public SettingGroup addGroup(String s) { SettingGroup g = new SettingGroup(s); groups.add(g); return g; }
    public SettingGroup addGroup(String s, boolean grid) { return addGroup(s); }
    public SettingGroup addGroup(String s, SettingDescriptor... settings) { SettingGroup g = addGroup(s); g.addRows(settings); return g; }
    public SettingTab add(String s, SettingDescriptor... settings) { addGroup(s, settings); return this; }
    public List<SettingGroup> getGroups() { return groups; }
    public void addColumnBreak() { }
    public void setColumnSpacing(int n) { }
}

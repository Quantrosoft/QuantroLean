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

/** One setting of a study: its name and the value it starts with. The look of its control is not kept. */
public abstract class SettingDescriptor<T> {
    protected final String name;
    protected final String label;
    protected T value;
    protected boolean enabled = true;
    protected SettingDescriptor(String name, String label, T value) { this.name = name; this.label = label; this.value = value; }
    protected SettingDescriptor(String name, String label, T value, boolean enabled) { this(name, label, value); this.enabled = enabled; }
    public String getName() { return name; }
    public String getId() { return name; }
    public String getLabel() { return label; }
    public T getDefaultValue() { return value; }
    public boolean isEnabled() { return enabled; }
    public boolean isShowLabel() { return true; }
    public void setDefaultValue(T v) { value = v; }
    protected void setEnabled(boolean b) { enabled = b; }
    public void setShowLabel(boolean b) { }
    public void setSupportsDisable(boolean b) { }
    public void setGridWidth(int n) { }
    public void setAllowUserDefaults(boolean b) { }
    public SettingDescriptor<T> setPostLabel(String s) { return this; }
    public SettingDescriptor<T> setDescription(String s) { return this; }
    public SettingDescriptor<T> setHelpLink(String s) { return this; }
    public SettingDescriptor<T> setReadOnly(boolean b) { return this; }
    public SettingDescriptor<T> setIconFactory(IconFactory f) { return this; }
}

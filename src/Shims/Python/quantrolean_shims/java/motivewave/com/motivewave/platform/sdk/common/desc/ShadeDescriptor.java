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

import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.ShadeInfo;
import java.awt.Color;

public class ShadeDescriptor extends SettingDescriptor<ShadeInfo> {
    public ShadeDescriptor(String name, String label, String key1, String key2, Enums.ShadeType type, Color c) { super(name, label, new ShadeInfo(key1, key2, type, c, true)); }
    public ShadeDescriptor(String name, String label, String key1, double v, Enums.ShadeType type, Color c) { super(name, label, new ShadeInfo(key1, v, type, c, true)); }
    public ShadeDescriptor(String name, String label, String key1, String key2, Enums.ShadeType type, Color c, boolean enabled, boolean canDisable) { super(name, label, new ShadeInfo(key1, key2, type, c, enabled), enabled); }
    public ShadeDescriptor(String name, String label, String key1, double v, Enums.ShadeType type, Color c, boolean enabled, boolean canDisable) { super(name, label, new ShadeInfo(key1, v, type, c, enabled), enabled); }
}

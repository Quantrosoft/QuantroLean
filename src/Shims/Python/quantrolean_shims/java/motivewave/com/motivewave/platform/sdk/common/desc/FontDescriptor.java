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

import com.motivewave.platform.sdk.common.FontInfo;
import java.awt.Color;
import java.awt.Font;

public class FontDescriptor extends SettingDescriptor<FontInfo> {
    public FontDescriptor(String name, String label, Font f) { super(name, label, new FontInfo(f, null)); }
    public FontDescriptor(String name, String label, Font f, Color c, boolean colors) { super(name, label, new FontInfo(f, c)); }
    public FontDescriptor(String name, String label, Font f, Color c, boolean colors, boolean enabled, boolean canDisable) { super(name, label, new FontInfo(f, c, enabled), enabled); }
    public FontDescriptor(String name, String label, Font f, Color c, boolean colors, Color bg, boolean bgColors, boolean enabled, boolean canDisable) { super(name, label, new FontInfo(f, c, bg, enabled), enabled); }
}

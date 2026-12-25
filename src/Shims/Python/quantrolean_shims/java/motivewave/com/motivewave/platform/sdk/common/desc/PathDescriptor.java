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
import com.motivewave.platform.sdk.common.PathInfo;
import java.awt.Color;

public class PathDescriptor extends SettingDescriptor<PathInfo> {
    public PathDescriptor(String name, String label, Color c, float width, float[] dash) { super(name, label, new PathInfo(c, width, dash, true)); }
    public PathDescriptor(String name, String label, Color c, float width, float[] dash, boolean enabled, boolean maxPoints, boolean canDisable) { super(name, label, new PathInfo(c, width, dash, enabled), enabled); }
    public PathDescriptor(String name, String label, Color c, float width, float[] dash, boolean enabled, boolean color2, boolean maxPoints, boolean canDisable) { super(name, label, new PathInfo(c, width, dash, enabled), enabled); }
    public PathDescriptor(String name, String label, Color c, Enums.PointType type, Enums.Size size) { super(name, label, new PathInfo(c, true)); }
    public PathDescriptor(String name, String label, Color c, Enums.PointType type, Enums.Size size, boolean enabled, boolean maxPoints, boolean canDisable) { super(name, label, new PathInfo(c, enabled), enabled); }
    public PathDescriptor(String name, String label, PathInfo info) { super(name, label, info); }
    public PathDescriptor(String name, String label, PathInfo info, boolean canDisable) { super(name, label, info, info.isEnabled()); }
    public PathDescriptor(String name, String label, PathInfo info, boolean enabled, boolean tag, boolean canDisable) { super(name, label, info, enabled); }
    public void setSupportsTag(boolean b) { }
    public void setWidth(float w) { }
    public void setDash(float[] d) { }
    public void setShowPoints(boolean b) { }
    public void setShowPath(boolean b) { }
    public void setPointSize(Enums.Size s) { }
    public void setPointType(Enums.PointType t) { }
    public void setColor(Color c) { }
    public void setColor2(Color c) { }
    public void setColor3(Color c) { }
    public void setColor4(Color c) { }
    public void setSupportsColor2(boolean b) { }
    public void setColorPolicy(Enums.ColorPolicy p) { }
    public void setColorPolicies(Enums.ColorPolicy[] p) { }
    public void setShadeType(Enums.ShadeType t) { }
    public void setShadeTypes(Enums.ShadeType[] t) { }
    public void setShowAllPoints(boolean b) { }
    public void setShowAsBars(boolean b) { }
    public void setBarCenter(int c) { }
    public void setFixedWidth(Integer w) { }
    public void setMaxPoints(int n) { }
    public void setSupportsMaxPoints(boolean b) { }
    public void setSupportsColor(boolean b) { }
    public void setSupportsColorPolicy(boolean b) { }
    public void setSupportsShadeType(boolean b) { }
    public void setSupportsShowPoints(boolean b) { }
    public void setSupportsShowAsBars(boolean b) { }
    public void setSupportsAdvancedPanel(boolean b) { }
    public void setSupportsBoth(boolean b) { }
    public void setContinuous(boolean b) { }
    public void setGradient(boolean b) { }
    public void setGradientCenter(Double d) { }
    public void setOverrideTagDisplay(boolean b) { }
}

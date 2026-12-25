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

/** A setting that can be switched off. */
public abstract class BaseInfo implements Cloneable {
    protected boolean enabled = true;
    protected BaseInfo() { }
    protected BaseInfo(boolean enabled) { this.enabled = enabled; }
    public boolean isEnabled() { return enabled; }
    public BaseInfo enabled(boolean b) { enabled = b; return this; }
    protected void setEnabled(boolean b) { enabled = b; }
    protected void updateKey() { }
    @Override public BaseInfo clone() {
        try { return (BaseInfo) super.clone(); } catch (CloneNotSupportedException e) { throw new IllegalStateException(e); }
    }
}

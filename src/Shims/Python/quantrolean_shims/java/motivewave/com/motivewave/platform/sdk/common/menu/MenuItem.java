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
package com.motivewave.platform.sdk.common.menu;

public class MenuItem {
    protected String text;
    protected Runnable action;
    protected boolean checked;
    protected boolean disabled;
    public MenuItem(String text) { this.text = text; }
    public MenuItem(String text, Runnable action) { this.text = text; this.action = action; }
    public MenuItem(String text, boolean checked, Runnable action) { this.text = text; this.checked = checked; this.action = action; }
    public String getText() { return text; }
    public Runnable getAction() { return action; }
    public boolean isChecked() { return checked; }
    public boolean isDisabled() { return disabled; }
    public void setText(String s) { text = s; }
    public void setChecked(boolean b) { checked = b; }
    public void setDisabled(boolean b) { disabled = b; }
    public void setAction(Runnable r) { action = r; }
}

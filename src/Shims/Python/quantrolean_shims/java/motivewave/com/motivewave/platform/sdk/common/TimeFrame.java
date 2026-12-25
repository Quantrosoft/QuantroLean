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

/** A part of the day, both ends in milliseconds since midnight. */
public class TimeFrame extends BaseInfo {
    protected int startTime;
    protected int endTime;
    public TimeFrame() {  }
    public TimeFrame(int startTime, int endTime, boolean enabled) { super(enabled); this.startTime = startTime; this.endTime = endTime; }
    public int getStartTime() { return startTime; }
    public int getEndTime() { return endTime; }
    @Override public void setEnabled(boolean b) { enabled = b; }
    public void setStartTime(int ms) { startTime = ms; }
    public void setEndTime(int ms) { endTime = ms; }
}

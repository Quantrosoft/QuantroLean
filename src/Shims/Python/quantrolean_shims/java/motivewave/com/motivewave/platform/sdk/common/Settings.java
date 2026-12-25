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
import java.util.ArrayList;
import java.util.List;
import java.util.TimeZone;

/** The settings of a strategy: those of its study and the ones every strategy has. */
public class Settings extends SettingsBase {
    private Enums.PositionType positionType = Enums.PositionType.BOTH;
    private Enums.TIF timeInForce = Enums.TIF.DAY;
    private int tradeLots = 1;
    private List<TimeFrame> sessions = new ArrayList<>();
    private TimeZone timeZone = TimeZone.getTimeZone("America/New_York");
    private boolean onBarUpdates;
    private boolean onUseAccountPosition;
    private boolean onAutoEntry;
    private boolean onEnterOnActivate;
    private boolean onCloseOnDeactivate;
    private boolean onEnterOnSessionStart;
    private boolean onCloseOnSessionEnd;
    private boolean onTriggerOTH;
    public Settings() { }
    public Settings(SettingsDescriptor d) { super(d); }
    public boolean isBarUpdates() { return onBarUpdates; }
    public void setBarUpdates(boolean b) { onBarUpdates = b; }
    public boolean isUseAccountPosition() { return onUseAccountPosition; }
    public void setUseAccountPosition(boolean b) { onUseAccountPosition = b; }
    public boolean isAutoEntry() { return onAutoEntry; }
    public void setAutoEntry(boolean b) { onAutoEntry = b; }
    public boolean isEnterOnActivate() { return onEnterOnActivate; }
    public void setEnterOnActivate(boolean b) { onEnterOnActivate = b; }
    public boolean isCloseOnDeactivate() { return onCloseOnDeactivate; }
    public void setCloseOnDeactivate(boolean b) { onCloseOnDeactivate = b; }
    public boolean isEnterOnSessionStart() { return onEnterOnSessionStart; }
    public void setEnterOnSessionStart(boolean b) { onEnterOnSessionStart = b; }
    public boolean isCloseOnSessionEnd() { return onCloseOnSessionEnd; }
    public void setCloseOnSessionEnd(boolean b) { onCloseOnSessionEnd = b; }
    public boolean isTriggerOTH() { return onTriggerOTH; }
    public void setTriggerOTH(boolean b) { onTriggerOTH = b; }
    public Enums.PositionType getPositionType() { return positionType; }
    public void setPositionType(Enums.PositionType p) { positionType = p; }
    public Enums.TIF getTimeInForce() { return timeInForce; }
    public void setTimeInForce(Enums.TIF t) { timeInForce = t; }
    public Enums.TIF getTIF(String id) { return (Enums.TIF) getValue(id); }
    public void setTIF(String id, Enums.TIF t) { values.put(id, t); }
    public Enums.OrderType getOrderType(String id) { return (Enums.OrderType) getValue(id); }
    public void setOrderType(String id, Enums.OrderType t) { values.put(id, t); }
    public int getTradeLots() { return tradeLots; }
    public void setTradeLots(int n) { tradeLots = n; }
    public List<TimeFrame> getSessions() { return sessions; }
    public void addSession(TimeFrame t) { sessions.add(t); }
    public void clearSessions() { sessions.clear(); }
    public TimeZone getTimeZone() { return timeZone; }
    public void setTimeZone(TimeZone z) { timeZone = z; }
    public Object getSetting(String id) { return getValue(id); }
    @Override public Settings clone() { Settings s = (Settings) super.clone(); s.sessions = new ArrayList<>(sessions); return s; }
}

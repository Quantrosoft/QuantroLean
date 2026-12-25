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
package com.motivewave.platform.sdk.study;

import com.motivewave.platform.sdk.common.BarSize;
import com.motivewave.platform.sdk.common.DataContext;
import com.motivewave.platform.sdk.common.DataSeries;
import com.motivewave.platform.sdk.common.Defaults;
import com.motivewave.platform.sdk.common.DrawContext;
import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.Instrument;
import com.motivewave.platform.sdk.common.Settings;
import com.motivewave.platform.sdk.common.Tick;
import com.motivewave.platform.sdk.common.TimeFrame;
import com.motivewave.platform.sdk.common.desc.SettingsDescriptor;
import com.motivewave.platform.sdk.common.menu.MenuDescriptor;
import com.motivewave.platform.sdk.draw.Figure;
import com.motivewave.platform.sdk.draw.ResizePoint;
import com.motivewave.platform.sdk.order_mgmt.Order;
import com.motivewave.platform.sdk.order_mgmt.OrderContext;
import java.awt.Point;
import java.awt.geom.Point2D;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiConsumer;

/** The base of every study and strategy. Without a chart the figures are kept in lists and the messages go to the log of the run. */
public class Study implements Cloneable {
    public static final int SHIFT_DOWN = 1;
    public static final int CTRL_DOWN = 2;
    public static final int META_DOWN = 4;
    public static final int ALT_DOWN = 8;
    /** where the messages of the studies go */
    public static BiConsumer<String, String> log = (level, text) -> { };
    private static final int MOST = 2000;
    private RuntimeDescriptor runtime = new RuntimeDescriptor();
    private SettingsDescriptor descriptor = new SettingsDescriptor();
    private Settings settings = new Settings();
    private DataContext context;
    private Enums.StrategyState state = Enums.StrategyState.INACTIVE;
    private Enums.EntryState entryState = Enums.EntryState.NONE;
    private Boolean isLong;
    private boolean cancelling;
    private Float stopPrice;
    private Float targetPrice;
    private int minBars = 200;
    private Long minStartTime;
    private DataSeries done;
    private int upto;

    @Override public Object clone() {
        try { return super.clone(); } catch (CloneNotSupportedException e) { throw new IllegalStateException(e); }
    }

    private boolean calculated;
    private final Map<String, List<Figure>> figures = new HashMap<>();

    public void initialize(Defaults defaults) { }
    public void onLoad(Defaults defaults) { }
    protected void precalculate(DataContext ctx) { }
    protected void postcalculate(DataContext ctx) { }
    protected void calculate(int index, DataContext ctx) { }
    /** every bar whose values are not complete; the bars of an earlier call keep theirs */
    protected void calculateValues(DataContext ctx) {
        DataSeries s = ctx.getDataSeries();
        int from = s == done && upto <= s.size() ? Math.max(0, upto - 1) : 0;
        done = s;
        upto = s.size();
        for (int i = from; i < s.size(); i++) if (!s.isComplete(i)) calculate(i, ctx);
    }
    public void onBarOpen(DataContext ctx) { onBarUpdate(ctx); }
    public void onBarUpdate(DataContext ctx) { calculated = true; calculate(ctx.getDataSeries().size() - 1, ctx); }
    public void onBarClose(DataContext ctx) { onBarUpdate(ctx); }
    public void onTick(DataContext ctx, Tick tick) { }
    public void onDataSeriesMoved(DataContext ctx) { }
    public void onDataSeriesUpdated(DataContext ctx) { calculateValues(ctx); }
    public void onNewDataSeries(DataContext ctx) { calculateValues(ctx); }
    public void onSettingsUpdated(DataContext ctx) { recalculate(ctx); }
    public void recalculate(DataContext ctx) { done = null; calculateValues(ctx); }
    public void clearState() { done = null; }
    public MenuDescriptor onMenu(String plot, Point loc, DrawContext ctx) { return null; }
    public void onBeginResize(ResizePoint p, DrawContext ctx) { }
    public void onResize(ResizePoint p, DrawContext ctx) { }
    public void onEndResize(ResizePoint p, DrawContext ctx) { }
    public void onHover(Point2D loc, int flags, DrawContext ctx) { }
    public boolean onClick(Point p, int flags) { return true; }
    public boolean onDoubleClick(Point p, int flags) { return true; }
    public boolean isRepaintAllOnUpdate() { return false; }
    public boolean hasFooter() { return false; }
    public String getPopupMessage(double x, double y, DrawContext ctx) { return null; }

    public void onActivate(OrderContext ctx) { }
    public void onDeactivate(OrderContext ctx) { }
    public void onReset(OrderContext ctx) { }
    public void onSessionStarted(OrderContext ctx, TimeFrame session) { }
    public void onSessionEnded(OrderContext ctx, TimeFrame session) { }
    public void onBarOpen(OrderContext ctx) { onBarUpdate(ctx); }
    public void onBarUpdate(OrderContext ctx) { }
    public void onBarClose(OrderContext ctx) { onBarUpdate(ctx); }
    public void onSignal(OrderContext ctx, Object key) { }
    public void onPositionClosed(OrderContext ctx) { }
    public void onEnterNow(OrderContext ctx) { }
    public void onOrderFilled(OrderContext ctx, Order order) { }
    public void onOrderCancelled(OrderContext ctx, Order order) { }
    public void onOrderRejected(OrderContext ctx, Order order) { }
    public void onOrderModified(OrderContext ctx, Order order) { }
    public void setVetoCloseOnDeactivate(boolean b) { }

    public final RuntimeDescriptor createRD() { runtime = new RuntimeDescriptor(); return runtime; }
    public final RuntimeDescriptor getRuntimeDescriptor() { return runtime; }
    public final void setRuntimeDescriptor(RuntimeDescriptor d) { runtime = d; }
    public final SettingsDescriptor createSD() { setSettingsDescriptor(new SettingsDescriptor()); return descriptor; }
    public final SettingsDescriptor getSettingsDescriptor() { return descriptor; }
    public final void setSettingsDescriptor(SettingsDescriptor d) { descriptor = d; settings.setDescriptor(d); }
    public final Settings getSettings() { return settings; }
    public final void setSettings(Settings s) { settings = s; }
    public final StudyHeader getHeader() { return getClass().getAnnotation(StudyHeader.class); }
    public String getLabel() { StudyHeader h = getHeader(); return h == null ? getClass().getSimpleName() : h.label().isEmpty() ? h.name() : h.label(); }
    public String getLabel(String plot) { return getLabel(); }
    public final void setDataContext(DataContext ctx) { context = ctx; }
    public DataContext getDataContext() { return context; }
    public int getMinBars() { return minBars; }
    public int getMinBars(DataContext ctx) { return getMinBars(); }
    public int getMinBars(DataContext ctx, BarSize size) { return getMinBars(); }
    public void setMinBars(int n) { minBars = n; }
    public void setMinBars(int n, BarSize size) { minBars = n; }
    public Long getMinStartTime() { return minStartTime; }
    public void setMinStartTime(Long t) { minStartTime = t; }
    public List<BarSize> getBarSizes() { return new ArrayList<>(); }
    public List<Instrument> getInstruments() { return new ArrayList<>(); }

    public final Enums.StrategyState getState() { return state; }
    public final void setState(Enums.StrategyState s) { state = s; }
    public final Enums.EntryState getEntryState() { return entryState; }
    public final void setEntryState(Enums.EntryState s) { entryState = s; }
    public final boolean isLong() { return Boolean.TRUE.equals(isLong); }
    public final boolean isShort() { return Boolean.FALSE.equals(isLong); }
    public final void setLong(Boolean b) { isLong = b; }
    public final boolean isCancelInProgress() { return cancelling; }
    public final void setCancelInProgress(boolean b) { cancelling = b; }
    public final Float getStopPrice() { return stopPrice; }
    public final void setStopPrice(Float p) { stopPrice = p; }
    public final Float getTargetPrice() { return targetPrice; }
    public final void setTargetPrice(Float p) { targetPrice = p; }

    private void add(String plot, Figure f) {
        List<Figure> all = getFigures(plot);
        if (all.size() >= MOST) all.subList(0, MOST / 2).clear();
        all.add(f);
    }
    public final List<Figure> getFigures() { return getFigures(Plot.DEFAULT); }
    public final List<Figure> getFigures(String plot) { return figures.computeIfAbsent(plot, k -> new ArrayList<>()); }
    protected final void clearFigures() { figures.clear(); }
    protected final void clearFigures(String plot) { getFigures(plot).clear(); }
    public void beginFigureUpdate() { }
    public void endFigureUpdate() { }
    protected final void addFigure(Figure f) { add(Plot.DEFAULT, f); }
    protected final void addFigure(String plot, Figure f) { add(plot, f); }
    protected final void addFigureFront(Figure f) { add(Plot.DEFAULT, f); }
    protected final void addFigureFront(String plot, Figure f) { add(plot, f); }
    protected final void addFigure(int index, Figure f) { add(Plot.DEFAULT, f); }
    protected final void addFigure(String plot, int index, Figure f) { add(plot, f); }
    protected final void setFigures(List<? extends Figure> f) { figures.put(Plot.DEFAULT, new ArrayList<>(f)); }
    protected final void setFigures(String plot, List<? extends Figure> f) { figures.put(plot, new ArrayList<>(f)); }
    protected final void addFigures(Collection<? extends Figure> f) { f.forEach(x -> add(Plot.DEFAULT, x)); }
    protected final void addFigures(String plot, Collection<? extends Figure> f) { f.forEach(x -> add(plot, x)); }
    protected final void removeFigure(Figure f) { getFigures(Plot.DEFAULT).remove(f); }
    protected final void removeFigure(String plot, Figure f) { getFigures(plot).remove(f); }
    protected final void removeFigures(Collection<? extends Figure> f) { getFigures(Plot.DEFAULT).removeAll(f); }
    protected final void removeFigures(String plot, Collection<? extends Figure> f) { getFigures(plot).removeAll(f); }

    public final String get(String id, Object... params) { return params.length == 0 ? id : id + " " + Arrays.toString(params); }
    public final double round(double d) {
        StudyHeader h = getHeader();
        Double tick = runtime == null ? null : runtime.getMinTick();
        if (h != null && !h.overlay()) return tick == null ? d : Math.rint(d / tick) * tick;
        return context == null ? d : context.getInstrument().round(d);
    }
    public final String format(double d) { return context == null ? String.valueOf(d) : context.getInstrument().format(d); }
    /** the line a passes b (or v) with this bar: beyond it now, not beyond it one bar before; both rounded as round() does */
    private boolean cross(DataSeries s, int index, Object a, Object b, Double v, int sign) {
        if (index < 1) return false;
        Double a1 = s.getDouble(index, a), a0 = s.getDouble(index - 1, a), b1 = b == null ? v : s.getDouble(index, b), b0 = b == null ? v : s.getDouble(index - 1, b);
        return a1 != null && a0 != null && b1 != null && b0 != null && sign * round(a1) > sign * round(b1) && sign * round(a0) <= sign * round(b0);
    }
    public final boolean crossedAbove(DataSeries s, int index, Object a, Object b) { return cross(s, index, a, b, null, 1); }
    public final boolean crossedAbove(DataSeries s, int index, Object a, double v) { return cross(s, index, a, null, v, 1); }
    public final boolean crossedAbove(Object a, Object b) { DataSeries s = context.getDataSeries(); return crossedAbove(s, s.size() - 1, a, b); }
    public final boolean crossedAbove(Object a, double v) { DataSeries s = context.getDataSeries(); return crossedAbove(s, s.size() - 1, a, v); }
    public final boolean crossedBelow(DataSeries s, int index, Object a, Object b) { return cross(s, index, a, b, null, -1); }
    public final boolean crossedBelow(DataSeries s, int index, Object a, double v) { return cross(s, index, a, null, v, -1); }
    public final boolean crossedBelow(Object a, Object b) { DataSeries s = context.getDataSeries(); return crossedBelow(s, s.size() - 1, a, b); }
    public final boolean crossedBelow(Object a, double v) { DataSeries s = context.getDataSeries(); return crossedBelow(s, s.size() - 1, a, v); }
    public final void debug(String s) { log.accept("debug", s); }
    public final void info(String s) { log.accept("info", s); }
    public final void warning(String s) { log.accept("warning", s); }
    public final void error(String s) { log.accept("error", s); }
    public void destroy() { }
    protected void notifyRangeUpdated() { }
    protected void notifyValuesUpdated() { }
    protected void notifyRedraw() { }

    /** the steps only the platform takes */
    public static void begin(Study s, DataContext ctx) { s.precalculate(ctx); s.calculateValues(ctx); s.postcalculate(ctx); }
    /** whether calculate() has been told of a bar since the last time this was asked */
    public static boolean calculated(Study s) { boolean b = s.calculated; s.calculated = false; return b; }
}

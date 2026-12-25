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

import java.awt.Rectangle;
import java.awt.geom.Point2D;

/** The chart a study draws on; no run has one. */
public interface DrawContext {
    Point2D translate(long time, double value);
    Point2D translate(Coordinate c);
    int translateTime(long time);
    int translateValue(double value);
    double translateTimeD(long time);
    double translateValueD(double value);
    default long getGeomGen() { return 0; }
    default double getBarWidthAsDouble() { return getBarWidth(); }
    default double getBarWidthAt(long time) { return getBarWidth(); }
    long translate2Time(double x);
    double translate2Value(double y);
    Rectangle getBounds();
    int getBarWidth();
    boolean isSelected();
    DataContext getDataContext();
    Settings getSettings();
    Defaults getDefaults();
    double getTickHeight();
    String format(double value);
}

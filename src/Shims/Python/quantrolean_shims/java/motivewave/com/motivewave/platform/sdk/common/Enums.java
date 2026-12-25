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

public class Enums {
    public enum BarData { PRICE, BID, ASK, MIDPOINT }
    public enum BarInput { OPEN, CLOSE, MIDPOINT, HIGH, LOW, TP, WP, TR, WAP, VOLUME, OPEN_INTEREST, SETTLEMENT }
    public enum BarSizeType { LINEAR, BID_ASK, TICK, CONSTANT_VOLUME, RANGE, RENKO, HYBRID_RENKO, NT_RENKO, POINT_AND_FIGURE, REVERSAL, OFA, OFA_LINEAR, LINE_BREAK, KAGI }
    public enum ColorPolicy { SOLID, HIGHER_LOWER, GRADIENT, POSITIVE_NEGATIVE, PRICE_BAR }
    public enum EntryState { NONE, PRE_ENTRY, WAITING_ENTRY, OPEN }
    public enum ExecutionType { ENTRY, EXIT, SAR }
    public enum Icon { SINE_WAVE, SHIFT, BRIGHTNESS_CONTRAST, ENLARGE_CIRCLE, CONTRAST, OPACITY, ARROW_RIGHT, ARROW_LEFT, ARROW_UP, ARROW_DOWN; public Object get() { return null; } }
    public enum InstrumentType { STOCK, INDEX, FOREX, FUTURE, CFD, OPTION, INDICATOR, FUTURE_OPTION, INDEX_OPTION, CURRENCY_OPTION, MUTUAL_FUND, COMMODITY, BOND, WARRANT, SPOT, FORWARD, SWAP, CRYPTO_CURRENCY, CRYPTO_SCFUT, CRYPTO_MCFUT, UNKNOWN }
    public enum IntervalType { YEAR, MONTH, WEEK, DAY, HOUR, MINUTE, SECOND, MILLISECOND, POINT, VOLUME, TICK }
    public enum MAMethod { SMA, EMA, SMMA, MEMA, WMA, KAMA, DEMA, TEMA, TMA, VWMA }
    public enum MarkerType { ARROW, LINE_ARROW, CIRCLE, DIAMOND, OCTOGON, SQUARE, TRIANGLE, PRICE_LABEL, ZERO, ONE, TWO, THREE, FOUR, FIVE, SIX, SEVEN, EIGHT, NINE, A, B, C, D, E, F, G, H, I, J, K, L, M, N, O, P, Q, R, S, T, U, V, W, X, Y, Z, QM }
    public enum OrderAction { BUY, SELL }
    public enum OrderType { MARKET, STOP, LIMIT, TRAIL }
    public enum PointType { X, DOT, CIRCLE, SQUARE, TRIANGLE_UP, TRIANGLE_DOWN, DASH }
    public enum Position { LEFT, RIGHT, TOP, TOP_LEFT, TOP_RIGHT, BOTTOM, BOTTOM_LEFT, BOTTOM_RIGHT, CENTER }
    public enum PositionType { LONG, SHORT, BOTH }
    public enum PriceBarType { OHLC, CANDLESTICK, TRENDSTICK, HOLLOWSTICK, FLATSTICK, HLC, HL, THREED_STICK, LINE, LINE_FILL, LINE_GRADIENT, SQUARE_LINE, SQUARE_LINE_FILL, SQUARE_LINE_GRADIENT, BAR, BAR_FLAT, BAR_3D }
    public enum Priority { URGENT, HIGH, NORMAL, LOW }
    public enum ResizeType { HORIZONTAL, VERTICAL, ALL }
    public enum Service { SIMULATED, UNKNOWN }
    public enum ShadeType { NONE, ABOVE, BELOW, BOTH }
    public enum Size { VERY_SMALL, SMALL, MEDIUM, LARGE, VERY_LARGE }
    public enum StackPolicy { ABOVE, BELOW, LEFT, RIGHT, VCENTER, HCENTER }
    public enum StrategyState { INACTIVE, DORMANT, ACTIVE }
    public enum TextAlign { LEFT, RIGHT, TOP, BOTTOM, HCENTER, VCENTER, FULL }
    public enum TextOutline { NONE, RECTANGLE, ROUNDED, CIRCLE, BALLOON, BALLOON_ROUNDED }
    public enum TIF { DAY, GTC }
    public enum ValueType { DOUBLE, INTEGER, BOOLEAN, CHOICE, UNKNOWN }
}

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
package com.motivewave.platform.sdk.order_mgmt;

import com.motivewave.platform.sdk.common.DataContext;
import com.motivewave.platform.sdk.common.Defaults;
import com.motivewave.platform.sdk.common.Enums;
import com.motivewave.platform.sdk.common.Instrument;
import java.util.Arrays;
import java.util.List;

/** What a strategy trades with: one net position of one instrument; the account holds nothing else. */
public interface OrderContext {
    DataContext getDataContext();
    Instrument getInstrument();
    long getCurrentTime();
    float getPositionAsFloat();
    float getAvgEntryPrice();
    double getTotalRealizedPnL();
    double getUnrealizedPnL();
    double getCashBalance();
    List<Execution> getExecutions();
    List<Order> getActiveOrders();
    void submitOrders(List<Order> orders);
    void cancelOrders(List<Order> orders);
    /** an order that is not yet submitted */
    Order create(Object ref, Enums.OrderAction action, Enums.OrderType type, Enums.TIF tif, float qty, float price);
    default Defaults getDefaults() { return new Defaults(); }
    default int getPosition() { return Math.round(getPositionAsFloat()); }
    default int getPosition(Instrument i) { return getPosition(); }
    default float getPositionAsFloat(Instrument i) { return getPositionAsFloat(); }
    default float getAvgEntryPrice(Instrument i) { return getAvgEntryPrice(); }
    default double getRealizedPnL() { return getTotalRealizedPnL(); }
    default int getAccountPosition() { return getPosition(); }
    default int getAccountPosition(Instrument i) { return getPosition(); }
    default float getAccountPositionAsFloat() { return getPositionAsFloat(); }
    default float getAccountPositionAsFloat(Instrument i) { return getPositionAsFloat(); }
    default float getAccountAvgEntryPrice() { return getAvgEntryPrice(); }
    default float getAccountAvgEntryPrice(Instrument i) { return getAvgEntryPrice(); }
    default float getAccountUnrealizedPnL() { return (float) getUnrealizedPnL(); }
    default String getBaseCurrency() { return "USD"; }
    default double convertToBaseCurrency(double v) { return v; }
    default double convertToBaseCurrency(Instrument i, double v) { return v; }
    default boolean supportsHedging() { return false; }
    default void submitOrders(Order... orders) { submitOrders(Arrays.asList(orders)); }
    default void cancelOrders(Order... orders) { cancelOrders(Arrays.asList(orders)); }
    default void cancelOrders() { cancelOrders(getActiveOrders()); }
    default void closeAtMarket() {
        float p = getPositionAsFloat();
        if (p != 0) submitOrders(createMarketOrder(p > 0 ? Enums.OrderAction.SELL : Enums.OrderAction.BUY, Math.abs(p)));
    }
    default void closeAccountAtMarket() { closeAtMarket(); }
    default Order createMarketOrder(Enums.OrderAction a, int qty) { return create(null, a, Enums.OrderType.MARKET, Enums.TIF.DAY, qty, 0f); }
    default Order createLimitOrder(Enums.OrderAction a, Enums.TIF t, int qty, float price) { return create(null, a, Enums.OrderType.LIMIT, t, qty, price); }
    default Order createStopOrder(Enums.OrderAction a, Enums.TIF t, int qty, float price) { return create(null, a, Enums.OrderType.STOP, t, qty, price); }
    default Order createMarketOrder(Instrument i, Enums.OrderAction a, int qty) { return create(null, a, Enums.OrderType.MARKET, Enums.TIF.DAY, qty, 0f); }
    default Order createLimitOrder(Instrument i, Enums.OrderAction a, Enums.TIF t, int qty, float price) { return create(null, a, Enums.OrderType.LIMIT, t, qty, price); }
    default Order createStopOrder(Instrument i, Enums.OrderAction a, Enums.TIF t, int qty, float price) { return create(null, a, Enums.OrderType.STOP, t, qty, price); }
    default Order createMarketOrder(Object ref, Enums.OrderAction a, int qty) { return create(ref, a, Enums.OrderType.MARKET, Enums.TIF.DAY, qty, 0f); }
    default Order createLimitOrder(Object ref, Enums.OrderAction a, Enums.TIF t, int qty, float price) { return create(ref, a, Enums.OrderType.LIMIT, t, qty, price); }
    default Order createStopOrder(Object ref, Enums.OrderAction a, Enums.TIF t, int qty, float price) { return create(ref, a, Enums.OrderType.STOP, t, qty, price); }
    default Order createMarketOrder(Instrument i, Object ref, Enums.OrderAction a, int qty) { return create(ref, a, Enums.OrderType.MARKET, Enums.TIF.DAY, qty, 0f); }
    default Order createLimitOrder(Instrument i, Object ref, Enums.OrderAction a, Enums.TIF t, int qty, float price) { return create(ref, a, Enums.OrderType.LIMIT, t, qty, price); }
    default Order createStopOrder(Instrument i, Object ref, Enums.OrderAction a, Enums.TIF t, int qty, float price) { return create(ref, a, Enums.OrderType.STOP, t, qty, price); }
    default void buy(int qty) { submitOrders(createMarketOrder(Enums.OrderAction.BUY, qty)); }
    default void buy(Instrument i, int qty) { submitOrders(createMarketOrder(Enums.OrderAction.BUY, qty)); }
    default void sell(int qty) { submitOrders(createMarketOrder(Enums.OrderAction.SELL, qty)); }
    default void sell(Instrument i, int qty) { submitOrders(createMarketOrder(Enums.OrderAction.SELL, qty)); }
    default double calcPnl(float entry, float exit, int qty) { return (exit - entry) * qty; }
    default double calcPnl(Instrument i, float entry, float exit, int qty) { return (exit - entry) * qty; }
    default double calcPnl(float entry, int qty) { return calcPnl(entry, getInstrument().getLastPrice(), qty); }
    default double calcPnl(Instrument i, float entry, int qty) { return calcPnl(entry, getInstrument().getLastPrice(), qty); }
    default Order createMarketOrder(Enums.OrderAction a, float qty) { return create(null, a, Enums.OrderType.MARKET, Enums.TIF.DAY, qty, 0f); }
    default Order createLimitOrder(Enums.OrderAction a, Enums.TIF t, float qty, float price) { return create(null, a, Enums.OrderType.LIMIT, t, qty, price); }
    default Order createStopOrder(Enums.OrderAction a, Enums.TIF t, float qty, float price) { return create(null, a, Enums.OrderType.STOP, t, qty, price); }
    default Order createMarketOrder(Instrument i, Enums.OrderAction a, float qty) { return create(null, a, Enums.OrderType.MARKET, Enums.TIF.DAY, qty, 0f); }
    default Order createLimitOrder(Instrument i, Enums.OrderAction a, Enums.TIF t, float qty, float price) { return create(null, a, Enums.OrderType.LIMIT, t, qty, price); }
    default Order createStopOrder(Instrument i, Enums.OrderAction a, Enums.TIF t, float qty, float price) { return create(null, a, Enums.OrderType.STOP, t, qty, price); }
    default Order createMarketOrder(Object ref, Enums.OrderAction a, float qty) { return create(ref, a, Enums.OrderType.MARKET, Enums.TIF.DAY, qty, 0f); }
    default Order createLimitOrder(Object ref, Enums.OrderAction a, Enums.TIF t, float qty, float price) { return create(ref, a, Enums.OrderType.LIMIT, t, qty, price); }
    default Order createStopOrder(Object ref, Enums.OrderAction a, Enums.TIF t, float qty, float price) { return create(ref, a, Enums.OrderType.STOP, t, qty, price); }
    default Order createMarketOrder(Instrument i, Object ref, Enums.OrderAction a, float qty) { return create(ref, a, Enums.OrderType.MARKET, Enums.TIF.DAY, qty, 0f); }
    default Order createLimitOrder(Instrument i, Object ref, Enums.OrderAction a, Enums.TIF t, float qty, float price) { return create(ref, a, Enums.OrderType.LIMIT, t, qty, price); }
    default Order createStopOrder(Instrument i, Object ref, Enums.OrderAction a, Enums.TIF t, float qty, float price) { return create(ref, a, Enums.OrderType.STOP, t, qty, price); }
    default void buy(float qty) { submitOrders(createMarketOrder(Enums.OrderAction.BUY, qty)); }
    default void buy(Instrument i, float qty) { submitOrders(createMarketOrder(Enums.OrderAction.BUY, qty)); }
    default void sell(float qty) { submitOrders(createMarketOrder(Enums.OrderAction.SELL, qty)); }
    default void sell(Instrument i, float qty) { submitOrders(createMarketOrder(Enums.OrderAction.SELL, qty)); }
    default double calcPnl(float entry, float exit, float qty) { return (exit - entry) * qty; }
    default double calcPnl(Instrument i, float entry, float exit, float qty) { return (exit - entry) * qty; }
    default double calcPnl(float entry, float qty) { return calcPnl(entry, getInstrument().getLastPrice(), qty); }
    default double calcPnl(Instrument i, float entry, float qty) { return calcPnl(entry, getInstrument().getLastPrice(), qty); }
}

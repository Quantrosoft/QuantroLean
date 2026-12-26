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
package com.dukascopy.api;

public interface IAccount {
    default java.util.Currency getCurrency() { return null; }
    default ICurrency getAccountCurrency() { return null; }
    default double getEquity() { return 0; }
    default double getBaseEquity() { return 0; }
    default double getBalance() { return 0; }
    default double getLeverage() { return 0; }
    default double getUseOfLeverage() { return 0; }
    default double getCreditLine() { return 0; }
    default int getMarginCutLevel() { return 0; }
    default int getOverWeekEndLeverage() { return 0; }
    default boolean isGlobal() { return false; }
    default String getAccountId() { return null; }
    default java.util.Set<String> getClientIds() { return java.util.Set.of(); }
    default java.util.Set<IClientInfo> getClients() { return java.util.Set.of(); }
    default IAccount.AccountState getAccountState() { return null; }
    default double getStopLossLevel() { return 0; }
    default boolean isConnected() { return false; }
    default String getUserName() { return null; }
    default double getUsedMargin() { return 0; }

    enum AccountState {
        OK, MARGIN_CLOSING, MARGIN_CALL, OK_NO_MARGIN_CALL, DISABLED, BLOCKED
    }
}

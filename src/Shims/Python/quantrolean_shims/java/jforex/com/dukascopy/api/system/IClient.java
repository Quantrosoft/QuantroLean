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
package com.dukascopy.api.system;

import com.dukascopy.api.IChart;
import com.dukascopy.api.INewsFilter;
import com.dukascopy.api.IStrategy;
import com.dukascopy.api.Instrument;
import com.dukascopy.api.feed.IFeedDescriptor;
import com.dukascopy.api.instrument.IFinancialInstrument;

public interface IClient {
    default void connect(String jnlp, String username, String password) throws JFAuthenticationException, JFVersionException, Exception { }
    default void connect(String jnlp, String username, String password, String pin) throws JFAuthenticationException, JFVersionException, Exception { }
    default java.awt.image.BufferedImage getCaptchaImage(String jnlp) throws Exception { return null; }
    default void reconnect() { }
    default boolean isReconnectAllowed() { return false; }
    default void disconnect() { }
    default boolean isConnected() { return false; }
    default long startStrategy(IStrategy strategy) throws IllegalStateException, NullPointerException { return 0; }
    default long startStrategy(IStrategy strategy, IStrategyExceptionHandler exceptionHandler) throws IllegalStateException, NullPointerException { return 0; }
    default void stopPlugin(java.util.UUID processId) { }
    default IStrategy loadStrategy(java.io.File strategyBinaryFile) throws Exception { return null; }
    default void stopStrategy(long processId) { }
    default java.util.Map<Long,IStrategy> getStartedStrategies() { return java.util.Map.of(); }
    default void setSystemListener(ISystemListener systemListener) { }
    default void addNewsFilter(INewsFilter newsFilter) { }
    default void setSubscribedInstruments(java.util.Set<Instrument> instruments) { }
    default void unsubscribeInstruments(java.util.Set<Instrument> instruments) { }
    default void setSubscribedFinancialInstruments(java.util.Set<IFinancialInstrument> financialInstruments) { }
    default java.util.Set<Instrument> getSubscribedInstruments() { return java.util.Set.of(); }
    default java.util.Set<IFinancialInstrument> getSubscribedFinancialInstruments() { return java.util.Set.of(); }
    default void setOut(java.io.PrintStream out) { }
    default void setErr(java.io.PrintStream err) { }
    default void setCacheDirectory(java.io.File cacheDirectory) { }
    default void compileStrategy(String srcJavaFile, boolean obfuscate) { }
    default java.io.File packPluginToJfx(java.io.File file) { return null; }
    default java.io.File packToJfx(java.io.File file) { return null; }
    default IChart openChart(IFeedDescriptor feedDescriptor) { return null; }
    default IChart openChart(java.io.File template) { return null; }
    default void saveChart(IChart chart, java.io.File template) { }
    default void closeChart(IChart chart) { }
    default java.util.Set<Instrument> getAvailableInstruments() { return java.util.Set.of(); }
    default java.util.Set<IFinancialInstrument> getAvailableFinancialInstruments() { return java.util.Set.of(); }
}

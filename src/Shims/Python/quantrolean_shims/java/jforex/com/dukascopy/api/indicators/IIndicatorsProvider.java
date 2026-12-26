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
package com.dukascopy.api.indicators;

import com.dukascopy.api.JFException;

public interface IIndicatorsProvider {
    default java.util.Collection<String> getGroups() { return java.util.List.of(); }
    default java.util.Collection<String> getNames(String groupName) { return java.util.List.of(); }
    default java.util.Collection<String> getAllNames() { return java.util.List.of(); }
    default IIndicator getIndicator(String name, IIndicatorContext context) { return null; }
    default IIndicator getIndicator(String name) { return null; }
    default boolean isEnabledOnCharts(String indicatorName) { return false; }
    default String getTitle(String name) { return null; }
    default String registerUserIndicator(java.io.File compiledCustomIndicatorFile) throws JFException { return null; }
}

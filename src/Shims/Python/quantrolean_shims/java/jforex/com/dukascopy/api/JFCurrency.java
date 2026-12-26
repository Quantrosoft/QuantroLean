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

import java.util.Currency;

/** A currency by its code. */
public class JFCurrency implements ICurrency {
    private final String code;

    private JFCurrency(String code) { this.code = code; }

    public static ICurrency getInstance(String code) { return new JFCurrency(code); }
    @Override public String getCurrencyCode() { return code; }
    @Override public String getSymbol() { return code; }
    @Override public Currency getJavaCurrency() { try { return Currency.getInstance(code); } catch (IllegalArgumentException e) { return Currency.getInstance("XXX"); } }
    @Override public String toString() { return code; }
    @Override public int hashCode() { return code.hashCode(); }
    @Override public boolean equals(Object o) { return o instanceof ICurrency c && c.getCurrencyCode().equals(code); }
}

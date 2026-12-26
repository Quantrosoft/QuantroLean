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

/** What a refused call throws. */
public class JFException extends Exception {
    public enum Error {
        LABEL_INCONSISTENT, LABEL_NOT_UNIQUE, ORDER_INCORRECT, INVALID_AMOUNT, CALL_INCORRECT, QUEUE_OVERLOADED, THREAD_INCORRECT, COMMAND_IS_NULL, ZERO_PRICE_NOT_ALLOWED, ORDERS_UNAVAILABLE, ORDER_STATE_IMMUTABLE,
        INVALID_GTT, ORDER_CANCEL_INCORRECT, NO_ACCOUNT_SETTINGS_RECEIVED
    }

    public JFException(Error code) { super(String.valueOf(code)); }
    public JFException(Error code, String message) { super(code + ": " + message); }
    public JFException(String message, Throwable cause) { super(message, cause); }
    public JFException(String message) { super(message); }
    public JFException(Throwable cause) { super(cause); }
}

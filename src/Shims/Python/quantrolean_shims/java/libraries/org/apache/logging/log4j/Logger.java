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
package org.apache.logging.log4j;

/** A log nobody reads. */
public class Logger {
    static final Logger NONE = new Logger();

    public static Logger getLogger(Class<?> c) { return NONE; }
    public static Logger getLogger(String s) { return NONE; }
    public static Logger getRootLogger() { return NONE; }
    public void trace(Object s, Object... a) { }
    public void debug(Object s, Object... a) { }
    public void info(Object s, Object... a) { }
    public void warn(Object s, Object... a) { }
    public void error(Object s, Object... a) { }
    public void fatal(Object s, Object... a) { }
    public boolean isDebugEnabled() { return false; }
    public boolean isInfoEnabled() { return false; }
}

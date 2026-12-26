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
package qljava.jforex;

import com.dukascopy.api.IConsole;
import java.io.OutputStream;
import java.io.PrintStream;

/** What a program prints: the first lines are kept, the others counted. */
final class Talk extends PrintStream implements IConsole {
    private static final int KEEP = 1500;
    private static final class Sink extends OutputStream {
        final StringBuilder text = new StringBuilder();
        long lines;
        @Override public void write(int b) { if (b == 10) lines++; if (text.length() < KEEP && b != 13) text.append((char) (b & 0xff)); }
        @Override public void write(byte[] b, int off, int len) { for (int i = off; i < off + len; i++) write(b[i]); }
    }

    private final Sink sink;

    Talk() { this(new Sink()); }
    private Talk(Sink s) { super(s, false); sink = s; }

    long lines() { flush(); return sink.lines; }
    String text() { flush(); return sink.text.toString(); }
    @Override public PrintStream getOut() { return this; }
    @Override public PrintStream getErr() { return this; }
    @Override public PrintStream getWarn() { return this; }
    @Override public PrintStream getInfo() { return this; }
    @Override public PrintStream getNotif() { return this; }
}

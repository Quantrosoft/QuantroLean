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
package qljava.ta4j;

import java.util.List;

/** [CAUGHT] The strategies a method makes and keeps to itself: the library's own strategy class reports each new one here. */
public final class Caught {
    /** the wanted one was made: the method that made it goes no further */
    static final class Enough extends Error {
        Enough() { super("the strategy is there", null, false, false); }
    }

    /** the run's series, for the methods that would load one */
    public static Object series;
    static Object strategy;
    private static int wanted;

    private Caught() { }

    static void wait(int number) { strategy = null; wanted = number; }

    /** called at the end of the constructor of a strategy; one the library makes itself (of two others) does not count */
    public static void add(Object made) {
        if (wanted <= 0) return;
        List<StackWalker.StackFrame> above = StackWalker.getInstance().walk(s -> s.dropWhile(f -> f.getMethodName().equals("<init>") || f.getClassName().startsWith("qljava.")).limit(1).toList());
        if (!above.isEmpty() && above.get(0).getClassName().startsWith("org.ta4j.core.")) return;
        if (--wanted > 0) return;
        strategy = made;
        throw new Enough();
    }
}

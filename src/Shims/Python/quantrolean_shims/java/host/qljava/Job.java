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
package qljava;

import java.lang.management.ManagementFactory;
import java.lang.management.ThreadMXBean;
import java.util.Map;
import java.util.Properties;

/** One run of a program: a market, a size of bars, and where the time and the errors are counted. */
public abstract class Job {
    public Market market;
    public Properties settings;
    public long deadline;
    public int errors;
    public String firstError;
    public boolean late;

    /** what the result says of the run beside its fills */
    public abstract Map<String, Object> run(Class<?> program, long size) throws Exception;

    /** the fills of the run, also of one that broke off */
    public abstract Book book();

    /** a call into the program: its error is counted and the run goes on, as the platform would */
    protected void call(Runnable r) {
        try {
            r.run();
        } catch (StackOverflowError | RuntimeException | ExceptionInInitializerError | NoClassDefFoundError e) {
            errors++;
            if (firstError == null) firstError = tell(e);
            if (errors > 5000 && errors > 20 * book().fills.size()) throw new IllegalStateException("more than 5000 errors, the first: " + firstError);
        }
    }

    public static String tell(Throwable e) {
        Throwable c = e;
        while (c.getCause() != null && c.getCause() != c) c = c.getCause();
        String at = "";
        for (StackTraceElement f : c.getStackTrace()) if (!f.getClassName().startsWith("java.") && !f.getClassName().startsWith("jdk.")) { at = " at " + f.getFileName() + ":" + f.getLineNumber(); break; }
        return c.getClass().getSimpleName() + ": " + c.getMessage() + at;
    }

    private static final ThreadMXBean THREADS = ManagementFactory.getThreadMXBean();
    private int asked;

    /** nanoseconds of processor time this thread has used: the limit of a run counts these, not the time on the wall, for which the machine may have held it */
    public static long used() { return THREADS.getCurrentThreadCpuTime(); }

    protected boolean expired() {
        if (late) return true;
        if ((asked++ & 63) != 0 || used() < deadline) return false;
        late = true;
        return true;
    }
}

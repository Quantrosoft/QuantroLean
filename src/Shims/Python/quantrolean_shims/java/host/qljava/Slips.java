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

import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.FileWriter;
import java.io.IOException;
import java.io.OutputStream;
import java.io.PrintWriter;
import java.io.UnsupportedEncodingException;
import java.io.Writer;
import java.nio.file.Path;

/** What the runner puts in the place of calls that would stop a program for no reason of its rules. */
public final class Slips {
    private Slips() { }

    /** a message box: there is nobody to close it */
    public static void show(Object... message) { }

    /** the cause of an error, the error itself when it has none */
    public static Throwable cause(Throwable e) { return e.getCause() == null ? e : e.getCause(); }

    /** [OWN-DISK] a path of the author's machine lies in the folder of the run, the only one a program may use */
    static String own(String s) {
        if (s == null) return null;
        String disk = System.getProperty("user.home").replace('\\', '/'), p = s.replace('\\', '/');
        if (p.startsWith(disk) || !p.startsWith("/") && !p.matches("[A-Za-z]:.*")) return s;
        return disk + "/" + p.replaceFirst("^[A-Za-z]:", "").replaceFirst("^/+", "").replace(':', '_');
    }

    /** the folder of a file about to be written was there on the author's machine */
    private static File ready(File f) {
        File d = f.getAbsoluteFile().getParentFile();
        if (d != null) d.mkdirs();
        return f;
    }

    private static File ready(String s) { return ready(new File(own(s))); }

    public static File newFile(String s) { return new File(own(s)); }
    public static File newFile(String folder, String s) { return new File(own(folder), s); }
    public static File newFile(File folder, String s) { return new File(folder, s); }
    public static File newFile(java.net.URI u) { return new File(u); }
    /** whether a file could be started: nothing is, so the answer costs no permission */
    public static boolean startable(File f) { return f.exists(); }
    public static Path path(String s, String... more) { return Path.of(own(s), more); }
    public static FileWriter newFileWriter(String s) throws IOException { return new FileWriter(ready(s)); }
    public static FileWriter newFileWriter(String s, boolean add) throws IOException { return new FileWriter(ready(s), add); }
    public static FileWriter newFileWriter(File f) throws IOException { return new FileWriter(ready(f)); }
    public static FileWriter newFileWriter(File f, boolean add) throws IOException { return new FileWriter(ready(f), add); }
    public static FileOutputStream newFileOutputStream(String s) throws FileNotFoundException { return new FileOutputStream(ready(s)); }
    public static FileOutputStream newFileOutputStream(String s, boolean add) throws FileNotFoundException { return new FileOutputStream(ready(s), add); }
    public static FileOutputStream newFileOutputStream(File f) throws FileNotFoundException { return new FileOutputStream(ready(f)); }
    public static FileOutputStream newFileOutputStream(File f, boolean add) throws FileNotFoundException { return new FileOutputStream(ready(f), add); }
    public static FileInputStream newFileInputStream(String s) throws FileNotFoundException { return new FileInputStream(own(s)); }
    public static FileInputStream newFileInputStream(File f) throws FileNotFoundException { return new FileInputStream(f); }
    public static FileReader newFileReader(String s) throws FileNotFoundException { return new FileReader(own(s)); }
    public static FileReader newFileReader(File f) throws FileNotFoundException { return new FileReader(f); }
    public static PrintWriter newPrintWriter(String s) throws FileNotFoundException { return new PrintWriter(ready(s)); }
    public static PrintWriter newPrintWriter(String s, String charset) throws FileNotFoundException, UnsupportedEncodingException { return new PrintWriter(ready(s), charset); }
    public static PrintWriter newPrintWriter(File f) throws FileNotFoundException { return new PrintWriter(ready(f)); }
    public static PrintWriter newPrintWriter(File f, String charset) throws FileNotFoundException, UnsupportedEncodingException { return new PrintWriter(ready(f), charset); }
    public static PrintWriter newPrintWriter(Writer w) { return new PrintWriter(w); }
    public static PrintWriter newPrintWriter(Writer w, boolean flush) { return new PrintWriter(w, flush); }
    public static PrintWriter newPrintWriter(OutputStream o) { return new PrintWriter(o); }
    public static PrintWriter newPrintWriter(OutputStream o, boolean flush) { return new PrintWriter(o, flush); }
}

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
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;

/** Runs one program on every market and size of bars the job file names, each time in a class loader of its own, and writes the fills.
    The policy of the process gives the program its own folder and nothing else: no network, no process, no other file. */
public final class Host {
    private Host() { }

    public static void main(String[] args) throws Exception {
        Properties p = new Properties();
        try (var in = Files.newBufferedReader(Path.of(args[0]))) { p.load(in); }
        if (System.getSecurityManager() == null) throw new IllegalStateException("started without a policy");
        List<Object> results = new ArrayList<>();
        long end = System.nanoTime() + (long) (1e9 * Double.parseDouble(p.getProperty("seconds")));
        String[] markets = p.getProperty("markets").split(","), sizes = p.getProperty("sizes").split(",");
        int left = markets.length * sizes.length;
        for (String name : markets) {
            String[] about = p.getProperty("market." + name).split("[|]");
            Market market = about.length < 3 ? new Market(name, about[0], Double.parseDouble(about[1]), new long[0]) : new Market(name, about[0], Double.parseDouble(about[1]), Path.of(about[2]));
            for (String size : sizes) {
                Map<String, Object> r = new LinkedHashMap<>();
                r.put("market", name);
                r.put("size", Long.parseLong(size));
                Job job = (Job) Class.forName(p.getProperty("job")).getDeclaredConstructor().newInstance();
                job.market = market;
                job.settings = p;
                job.deadline = System.nanoTime() + (end - System.nanoTime()) / left--;
                try (URLClassLoader loader = new URLClassLoader(new URL[] {new File(p.getProperty("program")).toURI().toURL()}, Host.class.getClassLoader())) {
                    r.putAll(job.run(Class.forName(p.getProperty("class"), true, loader), Long.parseLong(size)));
                } catch (Exception | LinkageError | StackOverflowError e) {
                    r.put("error", Job.tell(e));
                }
                if (job.late) r.put("time_limit", true);
                if (job.errors > 0) { r.put("errors", job.errors); r.put("first_error", job.firstError); }
                r.put("fills", job.book() == null ? List.of() : job.book().fills);
                results.add(r);
            }
        }
        Path out = Path.of(p.getProperty("out")), part = Path.of(p.getProperty("out") + ".part");
        Files.writeString(part, Json.of(Map.of("results", results)));
        Files.move(part, out);
        System.exit(0);
    }
}

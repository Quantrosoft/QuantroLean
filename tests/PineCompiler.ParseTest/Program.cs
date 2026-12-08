/* MIT License
Copyright (c) 2025 Quantrosoft Pte. Ltd.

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

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Tests.PineCompilerParseTest
{
    /// <summary>
    /// Parses every .pine file under the given files and directories with the Pine front end and reports each failure
    /// as <c>file(line,column): error: detail</c>. The last line is
    /// <c>[PARSETEST][END] files=N parsed=N failed=N ms=N</c>; exit code 0 when every file parsed (and there was one).
    /// Options: <c>--dump</c> prints the syntax tree of every parsed file, <c>--quiet</c> prints failures only,
    /// <c>--skip &lt;file name&gt;</c> leaves a file out (for documentation extracts that are not Pine code).
    /// Test inputs that are not ours (the pineforge corpus, TradingView's documentation examples) are passed by path
    /// and never copied into the repository.
    /// </summary>
    internal static class Program
    {
        private static int Main(string[] args)
        {
            bool dump = false;
            bool quiet = false;
            var paths = new List<string>();
            var skipNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < args.Length; i++)
            {
                string arg = args[i];
                if (arg == "--dump")
                    dump = true;
                else if (arg == "--quiet")
                    quiet = true;
                else if (arg == "--skip" && i + 1 < args.Length)
                    skipNames.Add(args[++i]);
                else
                    paths.Add(arg);
            }
            if (paths.Count == 0)
            {
                Console.Error.WriteLine("usage: PineCompiler.ParseTest [--dump] [--quiet] [--skip <file name>]... <file-or-directory>...");
                return 2;
            }

            var files = new List<string>();
            foreach (var path in paths)
            {
                if (Directory.Exists(path))
                    files.AddRange(Directory.EnumerateFiles(path, "*.pine", SearchOption.AllDirectories));
                else if (File.Exists(path))
                    files.Add(path);
                else
                {
                    Console.Error.WriteLine($"not found: {path}");
                    return 2;
                }
            }
            int skipped = files.RemoveAll(f => skipNames.Contains(Path.GetFileName(f)));
            files.Sort(StringComparer.Ordinal);

            int parsed = 0;
            int failed = 0;
            var failuresByDetail = new Dictionary<string, int>(StringComparer.Ordinal);
            var stopwatch = Stopwatch.StartNew();
            foreach (var file in files)
            {
                string text = File.ReadAllText(file, Encoding.UTF8);
                try
                {
                    var script = Parser.Parse(text, file);
                    parsed++;
                    if (dump)
                        Console.Write(SyntaxPrinter.Print(script));
                    else if (!quiet)
                        Console.WriteLine($"ok   {file} (version {script.Version?.ToString() ?? "none"}, {script.Statements.Count} statements)");
                }
                catch (PineSyntaxException e)
                {
                    failed++;
                    Console.WriteLine(e.Message);
                    failuresByDetail[e.Detail] = failuresByDetail.GetValueOrDefault(e.Detail) + 1;
                }
                catch (Exception e)
                {
                    failed++;
                    Console.WriteLine($"{file}: INTERNAL {e.GetType().Name}: {e.Message}");
                    failuresByDetail["INTERNAL " + e.GetType().Name] = failuresByDetail.GetValueOrDefault("INTERNAL " + e.GetType().Name) + 1;
                }
            }

            if (failuresByDetail.Count > 0)
            {
                Console.WriteLine("failures by detail:");
                foreach (var pair in failuresByDetail.OrderByDescending(p => p.Value).ThenBy(p => p.Key, StringComparer.Ordinal))
                    Console.WriteLine($"  {pair.Value,5}  {pair.Key}");
            }
            Console.WriteLine($"[PARSETEST][END] files={files.Count} parsed={parsed} failed={failed} skipped={skipped} ms={stopwatch.ElapsedMilliseconds}");
            return failed == 0 && files.Count > 0 ? 0 : 1;
        }
    }
}

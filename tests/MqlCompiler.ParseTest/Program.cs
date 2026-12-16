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
using System.IO;
using QuantroLean.Mql.Syntax;

namespace QuantroLean.Mql.Tests
{
    /// <summary>
    /// Parse test for the MQL front end: parses every <c>.mq4</c>, <c>.mq5</c> and <c>.mqh</c> under the given files or
    /// directories and reports how many parsed. Exit code 0 means every file parsed; a syntax error prints its file,
    /// line and column. Usage: <c>MqlCompiler.ParseTest [--quiet] &lt;file-or-directory&gt;...</c>.
    /// </summary>
    internal static class Program
    {
        private static int Main(string[] args)
        {
            bool quiet = false;
            var inputs = new List<string>();
            foreach (var a in args)
            {
                if (a == "--quiet") quiet = true;
                else inputs.Add(a);
            }
            if (inputs.Count == 0)
            {
                Console.Error.WriteLine("usage: MqlCompiler.ParseTest [--quiet] <file-or-directory>...");
                return 2;
            }

            var files = new List<string>();
            foreach (var input in inputs)
            {
                if (Directory.Exists(input))
                {
                    foreach (var pattern in new[] { "*.mq4", "*.mq5", "*.mqh" })
                        files.AddRange(Directory.EnumerateFiles(input, pattern, SearchOption.AllDirectories));
                }
                else if (File.Exists(input))
                {
                    files.Add(input);
                }
                else
                {
                    Console.Error.WriteLine($"not found: {input}");
                    return 2;
                }
            }
            files.Sort(StringComparer.OrdinalIgnoreCase);

            int ok = 0, failed = 0;
            foreach (var file in files)
            {
                string text;
                try { text = File.ReadAllText(file); }
                catch (Exception ex) { Console.Error.WriteLine($"{file}: cannot read: {ex.Message}"); failed++; continue; }

                try
                {
                    var tree = Parser.Parse(text, file);
                    ok++;
                    if (!quiet)
                        Console.WriteLine($"OK   {Path.GetFileName(file)}  ({tree.Declarations.Count} declarations)");
                }
                catch (MqlSyntaxException ex)
                {
                    failed++;
                    Console.Error.WriteLine($"FAIL {ex.Message}");
                }
                catch (Exception ex)
                {
                    failed++;
                    Console.Error.WriteLine($"FAIL {file}: {ex.GetType().Name}: {ex.Message}");
                }
            }

            Console.WriteLine($"\nparsed {ok}/{ok + failed} file(s), {failed} failed");
            return failed == 0 ? 0 : 1;
        }
    }
}

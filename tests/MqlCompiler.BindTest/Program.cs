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
using QuantroLean.Mql.Binding;
using QuantroLean.Mql.Syntax;

namespace QuantroLean.Mql.BindTest
{
    /// <summary>
    /// Bind test for the MQL front end: parses and then binds every <c>.mq4</c>, <c>.mq5</c> and <c>.mqh</c> under the
    /// given files or directories, and reports what the binder found (globals, inputs, functions, types, event
    /// handlers). A file that does not parse is skipped (counted separately), because binding is a later stage. Exit
    /// code 0 means no bound file reported an error. Usage:
    /// <c>MqlCompiler.BindTest [--quiet] &lt;file-or-directory&gt;...</c>.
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
                Console.Error.WriteLine("usage: MqlCompiler.BindTest [--quiet] <file-or-directory>...");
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

            int bound = 0, withErrors = 0, parseFailed = 0;
            foreach (var file in files)
            {
                string text;
                try { text = File.ReadAllText(file); }
                catch (Exception ex) { Console.Error.WriteLine($"{file}: cannot read: {ex.Message}"); parseFailed++; continue; }

                MqlFile tree;
                try { tree = Parser.Parse(text, file); }
                catch (Exception) { parseFailed++; continue; }   // not a bind failure; the parse test tracks these

                BoundProgram program;
                try
                {
                    program = Binder.Bind(tree);
                }
                catch (Exception ex)
                {
                    withErrors++;
                    Console.Error.WriteLine($"CRASH {Path.GetFileName(file)}: {ex.GetType().Name}: {ex.Message}");
                    continue;
                }

                if (program.HasErrors)
                {
                    withErrors++;
                    foreach (var d in program.Diagnostics) Console.Error.WriteLine($"BIND {d}");
                }
                else
                {
                    bound++;
                    if (!quiet)
                    {
                        var handlers = program.EventHandlers.Count > 0 ? string.Join(",", program.EventHandlers.Keys) : "-";
                        Console.WriteLine($"OK   {Path.GetFileName(file),-28} globals={program.Globals.Count,-3} " +
                            $"inputs={program.Inputs.Count,-3} funcs={program.Functions.Count,-3} " +
                            $"types={program.Types.Count,-3} handlers={handlers}");
                    }
                }
            }

            Console.WriteLine($"\nbound {bound}/{bound + withErrors} parsed file(s), {withErrors} with errors; " +
                $"{parseFailed} did not parse (skipped)");
            return withErrors == 0 ? 0 : 1;
        }
    }
}

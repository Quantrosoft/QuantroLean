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
using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using QuantroLean.AflShim;

namespace QuantroLean.Tools.AflCorpus
{
    /// <summary>
    /// <c>AflCorpus read --file &lt;formula&gt; [--include &lt;folder&gt;]</c>: reads a formula and prints what it is as JSON
    /// (whether it has trading rules, the platform functions it calls, the symbols and settings it uses are the run's
    /// business). <c>AflCorpus run --config &lt;lean config&gt; [--corpus &lt;run settings.json&gt;]</c>: LeanCorpus's
    /// backtest (same job queue and corpus data provider) of QuantroLean.AflHost.AflAlgorithm in this very assembly: a
    /// formula is interpreted, nothing is compiled per file.
    /// </summary>
    public static class Program
    {
        public static int Main(string[] args)
        {
            if (args.Length > 0 && args[0] == "read")
                return Read(args.Skip(1).ToArray());
            if (args.Length > 0 && args[0] == "run")
                return LeanCorpus.Program.RunBacktest(args.Skip(1).ToArray());
            Console.Error.WriteLine("usage: AflCorpus read --file <formula.afl> [--include <folder>]");
            Console.Error.WriteLine("       AflCorpus run --config <lean config.json> [--corpus <run settings.json>] [--<key> <value> ...]");
            return 2;
        }

        private static int Read(string[] args)
        {
            string file = null, folder = null;
            for (var i = 0; i + 1 < args.Length; i += 2)
                if (args[i] == "--file") file = args[i + 1];
                else if (args[i] == "--include") folder = args[i + 1];
            object result;
            try
            {
                var program = AflProgram.Parse(AflProgram.ReadText(file), name =>
                {
                    var path = folder == null ? null : Path.Combine(folder, name.Replace('\\', '/').Split('/').Last());
                    return path != null && File.Exists(path) ? AflProgram.ReadText(path) : null;
                });
                var entries = new[] { "buy", "short" }.Where(program.Assigned.Contains).ToArray();
                result = new
                {
                    kind = entries.Length > 0 ? "ok" : "no_strategy",
                    message = entries.Length > 0 ? "" : "the formula sets neither Buy nor Short",
                    entries, calls = program.Calls.OrderBy(c => c).ToArray(), unknown = program.Calls.Where(c => !AflProgram.Knows(program, c)).OrderBy(c => c).ToArray(),
                };
            }
            catch (AflException e)
            {
                result = new { kind = e.Kind, message = e.Message };
            }
            Console.Out.WriteLine(JsonSerializer.Serialize(result));
            return 0;
        }
    }
}

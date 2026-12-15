/*
MIT License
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
using System.Linq;
using System.Text;

namespace QuantroLean.Lean.WfoHost
{
    /// <summary>
    /// LeanWfoHost: `backtest` runs one backtest of a C# or Python Lean algorithm through QuantroLeanLauncher and
    /// leaves Quantrosoft's backtest report, built from Lean's own result JSON (<see cref="BacktestCommand"/>); `wfo`
    /// runs Quantrosoft's walk-forward engine (WfoCore) with this tool as its host (<see cref="LeanWfoHost"/>), every
    /// pass a `backtest` child of this tool. The sibling of tools/PineLeanHost for Lean's own algorithms.
    /// Exit codes: 0 done, 1 a run failed, 2 a usage error, 3 the walk-forward stopped (WfoCore).
    /// </summary>
    public static class Program
    {
        public const string Usage =
            "LeanWfoHost backtest --algorithm-type-name=<Class> --algorithm-language=CSharp|Python --algorithm-location=<dll-or-py>\n" +
            "            --report-json=<report.json> [--start=<day>] [--end=<day>] [--data-folder=<folder>]\n" +
            "            [--sizes-proportional=true|false] [--launcher=<QuantroLeanLauncher executable>] [--keep-run=true] [--<param>=<value> ...]\n" +
            "  <day> = DD/MM/YYYY or YYYY-MM-DD; --start/--end are passed to the algorithm as the parameters wfo-start / wfo-end\n" +
            "  (yyyy-MM-dd), which a walk-forward-ready algorithm reads to set its backtest period. --<param>=<value> are Lean\n" +
            "  parameters (QCAlgorithm.GetParameter); paths are relative to this tool's folder.\n" +
            "LeanWfoHost wfo --algorithm-type-name=<Class> --algorithm-language=CSharp|Python --algorithm-location=<dll-or-py>\n" +
            "            --opt=<param>:<min>:<max>:<step>[,...] --start=DD/MM/YYYY --end=DD/MM/YYYY --wfo-out=<folder> <window options>\n" +
            "            [--criteria=goal|net|calmar|...] [--optimizer=grid|genetic] [--parallel=P] <every backtest option but --report-json, --start and --end>\n" +
            "  Quantrosoft's walk-forward engine (WfoCore); every pass is a `backtest` child of this tool (--opt-engine=backtest).";

        public static int Main(string[] args)
        {
            Console.OutputEncoding = new UTF8Encoding(false);
            if (args.Length == 0 || args[0] is "help" or "--help" or "-h")
            {
                Console.WriteLine(Usage);
                return args.Length == 0 ? 2 : 0;
            }
            try
            {
                switch (args[0])
                {
                    case "backtest":
                        return BacktestCommand.Run(args.Skip(1).ToArray());
                    case "wfo":
                        return Wfo(args);
                    default:
                        throw new UsageException($"unknown command '{args[0]}' (backtest | wfo)");
                }
            }
            catch (UsageException e)
            {
                Console.Error.WriteLine("[LEANWFOHOST] usage error: " + e.Message);
                Console.Error.WriteLine(Usage);
                return 2;
            }
            catch (Exception e)
            {
                Console.Error.WriteLine("[LEANWFOHOST] " + e.GetType().Name + ": " + e.Message);
                return 1;
            }
        }

        private static int Wfo(string[] args)
        {
#if WFOCORE
            // Every pass is a backtest child: this tool has no optimize command of its own, so WfoCore's own optimizer
            // (ParamOptimizer) searches the --opt space with `backtest` children.
            var engine = args.FirstOrDefault(a => a.StartsWith("--opt-engine=", StringComparison.OrdinalIgnoreCase));
            if (engine is null)
                args = args.Append("--opt-engine=backtest").ToArray();
            else if (!string.Equals(engine.Substring("--opt-engine=".Length).Trim(), "backtest", StringComparison.OrdinalIgnoreCase))
                throw new UsageException(engine + ": LeanWfoHost runs every pass as a backtest child, --opt-engine=backtest");
            return WfoCore.WfoEngine.Run(args, new LeanWfoHost(args));
#else
            Console.Error.WriteLine("[LEANWFOHOST] wfo is not available: this build has no WfoCore (Quantrosoft's walk-forward engine, "
                + "referenced at build time from WfoCoreDir, see tools/LeanWfoHost/README.md)");
            return 2;
#endif
        }
    }

    /// <summary>A command line the tool cannot run: exit code 2 with the usage.</summary>
    public sealed class UsageException : Exception
    {
        public UsageException(string message) : base(message) { }
    }
}

/*
MIT License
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
using System.Linq;
using System.Text;

namespace QuantroLean.Pine.LeanHost
{
    /// <summary>
    /// PineLeanHost: `backtest` runs one backtest of a Pine Script strategy through the Pine launcher and leaves
    /// Quantrosoft's backtest report (<see cref="BacktestCommand"/>); `wfo` runs Quantrosoft's walk-forward engine
    /// (WfoCore) with this tool as its host (<see cref="PineWfoHost"/>), every pass a `backtest` child of this tool.
    /// Exit codes: 0 done, 1 a run failed, 2 a usage error, 3 the walk-forward stopped (WfoCore).
    /// </summary>
    public static class Program
    {
        public const string Usage =
            "PineLeanHost backtest --script=<file.pine> --bars=<chart.csv> --report-json=<report.json> [--start=<day>] [--end=<day>]\n" +
            "             [--ticker=T] [--prefix=P] [--feeds=<csv>;...] [--libraries=<folder>;...] [--any-library-version=true]\n" +
            "             [--sizes-proportional=true|false] [--time-limit=<seconds>] [--input-<N>=<value> ...]\n" +
            "             [--launcher=<QuantroLeanLauncher.Pine executable>] [--keep-run=true]\n" +
            "  <day> = DD/MM/YYYY or YYYY-MM-DD; the chart keeps the bars that open from <start> 00:00 UTC to the end of <end>.\n" +
            "PineLeanHost wfo --script=<file.pine> --bars=<chart.csv> --opt=input-<N>:<min>:<max>:<step>[,...] --start=DD/MM/YYYY --end=DD/MM/YYYY\n" +
            "             --wfo-out=<folder> <window options> [--criteria=goal|net|calmar|...] [--optimizer=grid|genetic] [--parallel=P]\n" +
            "             <every backtest option above but --report-json, --start and --end>\n" +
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
                Console.Error.WriteLine("[PINELEANHOST] usage error: " + e.Message);
                Console.Error.WriteLine(Usage);
                return 2;
            }
            catch (Exception e)
            {
                Console.Error.WriteLine("[PINELEANHOST] " + e.GetType().Name + ": " + e.Message);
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
                throw new UsageException(engine + ": PineLeanHost runs every pass as a backtest child, --opt-engine=backtest");
            return WfoCore.WfoEngine.Run(args, new PineWfoHost(args));
#else
            Console.Error.WriteLine("[PINELEANHOST] wfo is not available: this build has no WfoCore (Quantrosoft's walk-forward engine, "
                + "referenced at build time from WfoCoreDir, see tools/PineLeanHost/README.md)");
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

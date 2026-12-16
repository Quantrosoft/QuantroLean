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
using System.Linq;
using QuantroLean.Mql.CodeGen;
using QuantroLean.Mql.Runtime;
using static QuantroLean.Mql.Runtime.MqlEnums;

namespace QuantroLean.Mql.RunTest
{
    /// <summary>
    /// End-to-end run test of the MQL compiler: compile an EA (parse, bind, emit C#, Roslyn), then drive it through a
    /// small in-memory environment - OnInit, a stream of synthetic ticks, OnDeinit - and check it behaved. Exit code 0
    /// means the EA compiled and ran as expected. <c>--dump</c> prints the generated C#. Usage:
    /// <c>MqlCompiler.RunTest [--dump] [--ticks N] &lt;file.mq5&gt;</c>.
    /// </summary>
    internal static class Program
    {
        private static int Main(string[] args)
        {
            bool dump = false;
            bool expectTicks = false;   // the mini.mq5 log check: one "tick " line per 100 ticks plus init/deinit
            bool batch = false;         // --batch <dir>: compile every EA under the dir and tally the blockers
            bool compileOnly = false;   // --compile-only: compile one file and print its diagnostics, never run it
            int ticks = 250;
            int sample = 0;             // --sample K: take every K-th file (0 = all)
            int limit = 0;              // --limit N: stop after N files (0 = no limit)
            string? filter = null;      // --filter S: only files whose full path contains S (e.g. Experts)
            string? file = null;
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--dump") dump = true;
                else if (args[i] == "--expect-ticks") expectTicks = true;
                else if (args[i] == "--batch") batch = true;
                else if (args[i] == "--compile-only") compileOnly = true;
                else if (args[i] == "--sample" && i + 1 < args.Length) sample = int.Parse(args[++i]);
                else if (args[i] == "--limit" && i + 1 < args.Length) limit = int.Parse(args[++i]);
                else if (args[i] == "--filter" && i + 1 < args.Length) filter = args[++i];
                else if (args[i] == "--ticks" && i + 1 < args.Length) ticks = int.Parse(args[++i]);
                else file = args[i];
            }
            if (file == null)
            {
                Console.Error.WriteLine("usage: MqlCompiler.RunTest [--dump] [--compile-only] [--ticks N] <file.mq5>");
                Console.Error.WriteLine("       MqlCompiler.RunTest --batch [--sample K] [--limit N] <dir>");
                return 2;
            }
            if (batch) return RunBatch(file, sample, limit, filter);
            if (!File.Exists(file)) { Console.Error.WriteLine($"not found: {file}"); return 2; }

            string text = File.ReadAllText(file);
            var compiled = MqlProgramCompiler.Compile(text, file);

            if (dump && compiled.CSharp != null)
            {
                Console.WriteLine("---- generated C# ----");
                Console.WriteLine(compiled.CSharp);
                Console.WriteLine("---- end ----");
            }

            if (!compiled.Success)
            {
                Console.Error.WriteLine($"FAIL {Path.GetFileName(file)} did not compile:");
                foreach (var d in compiled.Diagnostics) Console.Error.WriteLine("  " + d);
                return 1;
            }

            // --compile-only stops here: the assembly built, but running it would execute the EA (an indicator EA
            // loops over rates_total on the synthetic ticks and never returns), which the near-miss scan must avoid.
            if (compileOnly) { Console.WriteLine($"OK   {Path.GetFileName(file)} compiled"); return 0; }

            var ea = compiled.Factory!();
            var env = new TestEnvironment();
            int init;
            try
            {
                ea.Attach(env);

                init = ea.DispatchInit();
                Console.WriteLine($"OnInit returned {init}");
                if (init != MqlConstants.INIT_SUCCEEDED)
                {
                    Console.Error.WriteLine($"FAIL OnInit did not return INIT_SUCCEEDED ({init})");
                    return 1;
                }

                for (int t = 1; t <= ticks; t++)
                {
                    env.Bid = 1.10000 + t * 0.00001;
                    env.Ask = env.Bid + 0.00002;
                    env.ServerTime += 1;
                    ea.DispatchTick();
                }

                ea.DispatchDeinit(0);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"FAIL {Path.GetFileName(file)} threw at run time: {ex.GetType().Name}: {ex.Message}");
                Console.Error.WriteLine(ex.StackTrace);
                return 1;
            }
            finally
            {
                compiled.Unload();
            }

            Console.WriteLine($"\n{env.Log.Count} log line(s):");
            foreach (var l in env.Log) Console.WriteLine("  " + l);

            if (expectTicks)
            {
                // mini.mq5: init + deinit printed, and one "tick " line per 100 ticks.
                bool sawInit = env.Log.Exists(l => l.Contains("init"));
                bool sawDeinit = env.Log.Exists(l => l.Contains("deinit"));
                int tickLines = env.Log.FindAll(l => l.StartsWith("tick ")).Count;
                int expectedTickLines = ticks / 100;
                bool ok = sawInit && sawDeinit && tickLines == expectedTickLines;
                Console.WriteLine($"\ninit={sawInit} deinit={sawDeinit} tickLines={tickLines} (expected {expectedTickLines})");
                if (!ok) { Console.Error.WriteLine("FAIL run did not behave as expected"); return 1; }
            }

            // Smoke result: it compiled, OnInit succeeded and the tick stream ran without throwing.
            Console.WriteLine($"OK   {Path.GetFileName(file)} compiled and ran");
            return 0;
        }

        // --batch: compile (not run) every .mq4/.mq5 under a directory and tally the compile blockers, so the corpus
        // tells us which parser feature / missing built-in is worth building next. Run, not smoke, is skipped on
        // purpose - the blocker we care about is whether the pipeline produces an assembly at all.
        private static int RunBatch(string dir, int sample, int limit, string? filter = null)
        {
            if (!Directory.Exists(dir)) { Console.Error.WriteLine($"not a directory: {dir}"); return 2; }
            var all = new List<string>();
            foreach (var f in Directory.EnumerateFiles(dir, "*.*", SearchOption.AllDirectories))
                if (f.EndsWith(".mq5", StringComparison.OrdinalIgnoreCase) || f.EndsWith(".mq4", StringComparison.OrdinalIgnoreCase))
                    if (filter == null || f.Contains(filter, StringComparison.OrdinalIgnoreCase))
                        all.Add(f);
            all.Sort(StringComparer.OrdinalIgnoreCase);
            var picked = new List<string>();
            int step = sample > 0 ? sample : 1;
            for (int k = 0; k < all.Count; k += step) { picked.Add(all[k]); if (limit > 0 && picked.Count >= limit) break; }

            int ok = 0, fail = 0, crash = 0;
            var tally = new Dictionary<string, int>(StringComparer.Ordinal);
            var example = new Dictionary<string, string>(StringComparer.Ordinal);  // one sample file + full diagnostic per blocker
            void Bump(string key) => tally[key] = tally.TryGetValue(key, out var n) ? n + 1 : 1;
            void Keep(string key, string f, string diag) { if (!example.ContainsKey(key)) example[key] = f + "  ||  " + diag; }
            var sw = System.Diagnostics.Stopwatch.StartNew();
            foreach (var f in picked)
            {
                string text;
                try { text = File.ReadAllText(f); } catch { continue; }
                try
                {
                    var c = MqlProgramCompiler.Compile(text, f);
                    bool success = c.Success;
                    string d0 = (!success && c.Diagnostics.Count > 0) ? c.Diagnostics[0].ToString() : "";
                    try { c.Unload(); } catch { }
                    if (success) { ok++; continue; }
                    fail++;
                    string key = Categorize(d0);
                    Bump(key); Keep(key, f, d0);
                }
                catch (Exception ex) { crash++; var k = "CRASH: " + ex.GetType().Name + ": " + Clip(ex.Message, 40); Bump(k); Keep(k, f, ex.Message); }
            }
            sw.Stop();
            Console.WriteLine($"TOTAL={picked.Count} OK={ok} FAIL={fail} CRASH={crash}  ({sw.Elapsed.TotalSeconds:F0}s)");
            Console.WriteLine("---- blockers (most frequent first) ----");
            foreach (var kv in tally.OrderByDescending(k => k.Value).ThenBy(k => k.Key, StringComparer.Ordinal))
                Console.WriteLine($"{kv.Value,6}  {kv.Key}");
            Console.WriteLine("---- one example per blocker (file || full diagnostic) ----");
            foreach (var kv in tally.OrderByDescending(k => k.Value).ThenBy(k => k.Key, StringComparer.Ordinal))
                if (example.TryGetValue(kv.Key, out var ex)) Console.WriteLine($"[{kv.Key}] {ex}");
            return 0;
        }

        // Reduce one diagnostic to a stable bucket key: the parser limit, the C# error code with the offending name,
        // or the trimmed parse message.
        private static string Categorize(string d)
        {
            if (string.IsNullOrEmpty(d)) return "(no diagnostic)";
            if (d.Contains("templates are not supported")) return "PARSE: templates";
            if (d.Contains("typedef")) return "PARSE: typedef function pointer";
            int cs = d.IndexOf("C# CS", StringComparison.Ordinal);
            if (cs >= 0)
            {
                int s = cs + 3;              // start of "CS"
                int e = s + 2;              // past "CS"
                while (e < d.Length && char.IsDigit(d[e])) e++;
                string code = d.Substring(s, e - s);
                string nm = Quoted(d);
                return nm != null ? $"CODEGEN: {code} {nm}" : $"CODEGEN: {code}";
            }
            int er = d.IndexOf("error: ", StringComparison.Ordinal);
            string msg = (er >= 0 ? d.Substring(er + 7) : d).Trim();
            return "PARSE: " + Clip(msg, 60);
        }

        private static string Quoted(string d)
        {
            int q1 = d.IndexOf('"');
            if (q1 < 0) return null;
            int q2 = d.IndexOf('"', q1 + 1);
            return q2 > q1 ? d.Substring(q1 + 1, q2 - q1 - 1) : null;
        }

        private static string Clip(string s, int n) => s.Length <= n ? s : s.Substring(0, n);
    }

    /// <summary>A minimal in-memory world: one symbol, a settable quote, a captured log.</summary>
    internal sealed class TestEnvironment : IMqlEnvironment
    {
        public string Symbol => "EURUSD";
        public int Period => PERIOD_M1;
        public double Bid { get; set; } = 1.10000;
        public double Ask { get; set; } = 1.10002;
        public long ServerTime { get; set; } = 1704067200;   // 2024-01-01 00:00:00 UTC
        public List<string> Log { get; } = new List<string>();

        public long TimeCurrent() => ServerTime;

        public double SymbolInfoDouble(string symbol, int property) => property switch
        {
            SYMBOL_BID => Bid,
            SYMBOL_ASK => Ask,
            SYMBOL_LAST => Bid,
            SYMBOL_POINT => 0.00001,
            SYMBOL_VOLUME_MIN => 0.01,
            SYMBOL_VOLUME_MAX => 100.0,
            SYMBOL_VOLUME_STEP => 0.01,
            SYMBOL_TRADE_TICK_VALUE => 1.0,
            SYMBOL_TRADE_TICK_SIZE => 0.00001,
            _ => 0.0,
        };

        public long SymbolInfoInteger(string symbol, int property) => property switch
        {
            SYMBOL_DIGITS => 5,
            _ => 0,
        };

        public void Print(string message) => Log.Add(message);
        public void Comment(string message) { /* a chart comment; ignored in the test */ }

        // ---- Bars and indicators: synthetic bars built from the current quote ------------------------------------
        public int Bars(string symbol, int period) => 10000;
        public int BarsCalculated(int handle) => 10000;

        public int CopyRates(string symbol, int period, int start, int count, ref MqlRates[] destination)
        {
            if (destination == null || destination.Length != count) destination = new MqlRates[count];
            for (int i = 0; i < count; i++)
            {
                double c = Bid - i * 0.00001;
                destination[i] = new MqlRates
                {
                    time = ServerTime - (start + i) * 60,
                    open = c, high = c + 0.00003, low = c - 0.00003, close = c,
                    tick_volume = 100, spread = 2, real_volume = 0,
                };
            }
            return count;
        }

        public int CopyRates(string symbol, int period, long startTime, long stopTime, ref MqlRates[] destination)
        {
            const int n = 2;   // synthetic: two bars for the [startTime, stopTime] window
            if (destination == null || destination.Length != n) destination = new MqlRates[n];
            for (int i = 0; i < n; i++)
            {
                double c = Bid - i * 0.00001;
                destination[i] = new MqlRates
                {
                    time = ServerTime - i * 60, open = c, high = c + 0.00003, low = c - 0.00003, close = c,
                    tick_volume = 100, spread = 2, real_volume = 0,
                };
            }
            return n;
        }

        public int CopyBuffer(int handle, int bufferNum, int start, int count, ref double[] destination)
        {
            if (destination == null || destination.Length != count) destination = new double[count];
            for (int i = 0; i < count; i++) destination[i] = Bid;   // a flat indicator at the current price
            return count;
        }

        public int MovingAverageHandle(string symbol, int period, int maPeriod, int maShift,
            int method, int appliedPrice) => 1;   // a valid handle (not INVALID_HANDLE)
        public int MacdHandle(string symbol, int period, int fastEma, int slowEma, int signalPeriod,
            int appliedPrice) => 2;   // a valid handle
        public int RsiHandle(string symbol, int period, int maPeriod, int appliedPrice) => 3;
        public int CciHandle(string symbol, int period, int maPeriod, int appliedPrice) => 4;
        public int MfiHandle(string symbol, int period, int maPeriod, int volumeType) => 5;
        public int StochasticHandle(string symbol, int period, int kPeriod, int dPeriod, int slowing,
            int method, int priceField) => 6;
        public double SeriesDouble(string symbol, int period, int field, int shift) => Bid - shift * 0.00001;
        public long SeriesTime(string symbol, int period, int shift) => ServerTime - shift * 60;
        public bool SeriesInfoInteger(string symbol, int period, int propId, ref long value)
        {
            // A backtest runs with its history already loaded and synchronized, so report a ready series (matching
            // Bars() = 10000) rather than an empty, never-synchronized one. Otherwise a history-aware EA's wait loop
            // - while (!SeriesInfoInteger(sym, tf, SERIES_SYNCHRONIZED) && !IsStopped()) - spins forever, because the
            // stub used to answer 0 for every property and IsStopped() is always false.
            value = propId switch
            {
                SERIES_BARS_COUNT => 10000,
                SERIES_FIRSTDATE => ServerTime - 10000L * 60,
                SERIES_SERVER_FIRSTDATE => ServerTime - 10000L * 60,
                SERIES_TERMINAL_FIRSTDATE => ServerTime - 10000L * 60,
                SERIES_LASTBAR_DATE => ServerTime,
                SERIES_SYNCHRONIZED => 1,
                _ => 0,
            };
            return true;
        }
        public int PeriodSeconds(int period) => period <= 1 ? 60 : period * 60;
        public int GetLastError() => 0;

        // ---- Account and terminal --------------------------------------------------------------------------------
        public double AccountInfoDouble(int property) => property switch
        {
            ACCOUNT_BALANCE => 10000.0,
            ACCOUNT_EQUITY => 10000.0,
            ACCOUNT_MARGIN_FREE => 10000.0,
            _ => 0.0,
        };

        public long AccountInfoInteger(int property) => property switch
        {
            ACCOUNT_MARGIN_MODE => ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,
            _ => 0,
        };

        public long TerminalInfoInteger(int property) => property switch
        {
            TERMINAL_TRADE_ALLOWED => 1,
            _ => 0,
        };

        public string TerminalInfoString(int property) => "";
        public long MqlInfoInteger(int propId) => 0;
        public string MqlInfoString(int propId) => "";
        public bool SymbolInfoString(string symbol, int propId, ref string value) { value = symbol; return true; }

        public double OrderCalcMargin(int orderType, string symbol, double volume, double price) => 100.0;

        // ---- Trade history (empty) -------------------------------------------------------------------------------
        public bool HistorySelect(long from, long to) => true;
        public int HistoryDealsTotal() => 0;
        public long HistoryDealGetTicket(int index) => 0;
        public string HistoryDealGetString(long ticket, int property) => string.Empty;
        public long HistoryDealGetInteger(long ticket, int property) => 0;
        public double HistoryDealGetDouble(long ticket, int property) => 0.0;

        // ---- Positions (flat) ------------------------------------------------------------------------------------
        public int PositionsTotal() => 0;
        public bool PositionSelect(string symbol) => false;
        public string PositionGetSymbol(int index) => string.Empty;
        public long PositionGetInteger(int property) => 0;
        public double PositionGetDouble(int property) => 0.0;
        public string PositionGetString(int property) => string.Empty;
        public long PositionGetTicket(int index) => 0;

        // ---- Trade operations: recorded, reported as accepted (no emulator yet) -----------------------------------
        public bool PositionOpen(string symbol, int orderType, double volume, double price,
            double sl, double tp, long magic, string comment)
        {
            Log.Add($"OPEN {orderType} {symbol} {volume}");
            return true;
        }

        public bool PositionClose(string symbol, long deviation, long magic)
        {
            Log.Add($"CLOSE {symbol}");
            return true;
        }

        public bool PositionCloseByTicket(long ticket, long deviation)
        {
            Log.Add($"CLOSE #{ticket}");
            return true;
        }

        public bool PositionModify(string symbol, double sl, double tp, long magic)
        {
            Log.Add($"MODIFY {symbol} sl={sl} tp={tp}");
            return true;
        }

        public bool PositionModifyByTicket(long ticket, double sl, double tp)
        {
            Log.Add($"MODIFY #{ticket} sl={sl} tp={tp}");
            return true;
        }
    }
}

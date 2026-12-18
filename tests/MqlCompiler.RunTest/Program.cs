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
using System.Globalization;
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
            bool backtest = false;      // --backtest --bars <csv>: compile the EA and run it on real bars (trade list)
            int ticks = 250;
            int sample = 0;             // --sample K: take every K-th file (0 = all)
            int limit = 0;              // --limit N: stop after N files (0 = no limit)
            string? filter = null;      // --filter S: only files whose full path contains S (e.g. Experts)
            string? file = null;
            // backtest spec (CFD/forex defaults, start balance 10000 per the house rule)
            string? barsCsv = null, outTrades = null, mqlSymbol = "EURUSD";
            int mqlPeriod = 1, digits = 5, spreadPts = 10, warmup = 0;
            double contract = 100000.0, balance = 10000.0;
            string? fromStr = null, toStr = null; bool closeAtEnd = false; string? maProbe = null, dealsOut = null, macdDump = null, stochDump = null, bandsDump = null, cciatrDump = null;
            var inputs = new List<(string Name, string Value)>();
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--dump") dump = true;
                else if (args[i] == "--expect-ticks") expectTicks = true;
                else if (args[i] == "--batch") batch = true;
                else if (args[i] == "--compile-only") compileOnly = true;
                else if (args[i] == "--backtest") backtest = true;
                else if (args[i] == "--bars" && i + 1 < args.Length) barsCsv = args[++i];
                else if (args[i] == "--out" && i + 1 < args.Length) outTrades = args[++i];
                else if (args[i] == "--mql-symbol" && i + 1 < args.Length) mqlSymbol = args[++i];
                else if (args[i] == "--mql-period" && i + 1 < args.Length) mqlPeriod = int.Parse(args[++i]);
                else if (args[i] == "--digits" && i + 1 < args.Length) digits = int.Parse(args[++i]);
                else if (args[i] == "--spread" && i + 1 < args.Length) spreadPts = int.Parse(args[++i]);
                else if (args[i] == "--contract" && i + 1 < args.Length) contract = double.Parse(args[++i], CultureInfo.InvariantCulture);
                else if (args[i] == "--balance" && i + 1 < args.Length) balance = double.Parse(args[++i], CultureInfo.InvariantCulture);
                else if (args[i] == "--warmup" && i + 1 < args.Length) warmup = int.Parse(args[++i]);
                else if (args[i] == "--from" && i + 1 < args.Length) fromStr = args[++i];
                else if (args[i] == "--to" && i + 1 < args.Length) toStr = args[++i];
                else if (args[i] == "--close-at-end") closeAtEnd = true;
                else if (args[i] == "--ma-probe" && i + 1 < args.Length) maProbe = args[++i];
                else if (args[i] == "--macd-dump" && i + 1 < args.Length) macdDump = args[++i];
                else if (args[i] == "--stoch-dump" && i + 1 < args.Length) stochDump = args[++i];
                else if (args[i] == "--bands-dump" && i + 1 < args.Length) bandsDump = args[++i];
                else if (args[i] == "--cciatr-dump" && i + 1 < args.Length) cciatrDump = args[++i];
                else if (args[i] == "--input" && i + 1 < args.Length)
                {
                    string kv = args[++i]; int eq = kv.IndexOf('=');
                    if (eq > 0) inputs.Add((kv.Substring(0, eq), kv.Substring(eq + 1)));
                }
                else if (args[i] == "--deals" && i + 1 < args.Length) dealsOut = args[++i];
                else if (args[i] == "--sample" && i + 1 < args.Length) sample = int.Parse(args[++i]);
                else if (args[i] == "--limit" && i + 1 < args.Length) limit = int.Parse(args[++i]);
                else if (args[i] == "--filter" && i + 1 < args.Length) filter = args[++i];
                else if (args[i] == "--ticks" && i + 1 < args.Length) ticks = int.Parse(args[++i]);
                else file = args[i];
            }
            if (maProbe != null)
            {
                if (barsCsv == null) { Console.Error.WriteLine("--ma-probe needs --bars"); return 2; }
                MqlRates[] pbars;
                try { pbars = LoadBars(barsCsv, mqlPeriod, out _); } catch (Exception ex) { Console.Error.WriteLine(ex.Message); return 2; }
                long tt = ParseTime(maProbe);
                int ci = Array.FindIndex(pbars, b => b.time == tt);
                if (ci < 0) { Console.Error.WriteLine($"bar {maProbe} not found"); return 2; }
                var penv = new MqlBacktestEnvironment(mqlSymbol, mqlPeriod, pbars, digits, spreadPts, contract, balance);
                int h = penv.MovingAverageHandle(mqlSymbol, mqlPeriod, 12, 6, 0, 1); // SMA, PRICE_CLOSE
                int hr = penv.RsiHandle(mqlSymbol, mqlPeriod, 14, 1);                 // RSI(14) PRICE_CLOSE
                int hm = penv.MacdHandle(mqlSymbol, mqlPeriod, 12, 26, 9, 1);         // MACD(12,26,9) PRICE_CLOSE
                Console.WriteLine("time              ma(R)                 rsi14(R)             macdMain(R)           macdSig(R)");
                for (int idx = ci - 4; idx <= ci + 2 && idx < pbars.Length; idx++)
                {
                    if (idx < 0) continue;
                    penv.SetBarOpen(idx);
                    double[] ma = null, rsi = null, mm = null, ms = null;
                    penv.CopyBuffer(h, 0, 0, 1, ref ma);
                    penv.CopyBuffer(hr, 0, 0, 1, ref rsi);
                    penv.CopyBuffer(hm, 0, 0, 1, ref mm);
                    penv.CopyBuffer(hm, 1, 0, 1, ref ms);
                    Console.WriteLine($"{UnixToText(pbars[idx].time)}  {ma[0].ToString("R", CultureInfo.InvariantCulture),-20}  {rsi[0].ToString("R", CultureInfo.InvariantCulture),-19}  {mm[0].ToString("R", CultureInfo.InvariantCulture),-20}  {ms[0].ToString("R", CultureInfo.InvariantCulture)}");
                }
                return 0;
            }
            if (macdDump != null)
            {
                // Dump iMACD(12,26,9,PRICE_CLOSE) main/signal and iMA(26,0,EMA,PRICE_CLOSE) at series 0 (forming) and 1
                // (previous), one row per bar in [from,to), to diff bit for bit against MT5's macddump_ticks.csv.
                if (barsCsv == null) { Console.Error.WriteLine("--macd-dump needs --bars"); return 2; }
                MqlRates[] pbars;
                try { pbars = LoadBars(barsCsv, mqlPeriod, out _); } catch (Exception ex) { Console.Error.WriteLine(ex.Message); return 2; }
                int s = 0, e = pbars.Length;
                if (fromStr != null) { long f = ParseTime(fromStr); s = Array.FindIndex(pbars, b => b.time >= f); if (s < 0) s = pbars.Length; }
                if (toStr != null) { long t = ParseTime(toStr); int ee = Array.FindIndex(pbars, b => b.time >= t); e = ee < 0 ? pbars.Length : ee; }
                var penv = new MqlBacktestEnvironment(mqlSymbol, mqlPeriod, pbars, digits, spreadPts, contract, balance);
                int hm = penv.MacdHandle(mqlSymbol, mqlPeriod, 12, 26, 9, 1);
                int he = penv.MovingAverageHandle(mqlSymbol, mqlPeriod, 26, 0, 1, 1); // EMA(26), PRICE_CLOSE
                using var w = new StreamWriter(macdDump);
                w.WriteLine("barOpen,main0,main1,signal0,signal1,ema0,ema1");
                string G17(double v) => v.ToString("G17", CultureInfo.InvariantCulture);
                for (int idx = s; idx < e; idx++)
                {
                    penv.SetBarOpen(idx);
                    double[] m0 = null, m1 = null, s0 = null, s1 = null, e0 = null, e1 = null;
                    penv.CopyBuffer(hm, 0, 0, 2, ref m0); penv.CopyBuffer(hm, 1, 0, 2, ref s0);
                    penv.CopyBuffer(he, 0, 0, 2, ref e0);
                    // CopyBuffer with count 2 and ArraySetAsSeries not set fills [oldest..newest]; read [1]=forming,[0]=prev
                    w.WriteLine($"{UnixToText(pbars[idx].time)},{G17(m0[1])},{G17(m0[0])},{G17(s0[1])},{G17(s0[0])},{G17(e0[1])},{G17(e0[0])}");
                }
                Console.WriteLine($"macd-dump: {e - s} rows -> {macdDump}");
                return 0;
            }
            if (stochDump != null)
            {
                // Dump iStochastic(5,3,3,MODE_SMA,STO_LOWHIGH) main/signal at series 0 (forming) and 1 (previous), one
                // row per bar in [from,to), to diff against MT5's stochdump_ticks.csv (columns main0,main1,signal0,signal1).
                if (barsCsv == null) { Console.Error.WriteLine("--stoch-dump needs --bars"); return 2; }
                MqlRates[] pbars;
                try { pbars = LoadBars(barsCsv, mqlPeriod, out _); } catch (Exception ex) { Console.Error.WriteLine(ex.Message); return 2; }
                int s = 0, e = pbars.Length;
                if (fromStr != null) { long f = ParseTime(fromStr); s = Array.FindIndex(pbars, b => b.time >= f); if (s < 0) s = pbars.Length; }
                if (toStr != null) { long t = ParseTime(toStr); int ee = Array.FindIndex(pbars, b => b.time >= t); e = ee < 0 ? pbars.Length : ee; }
                var penv = new MqlBacktestEnvironment(mqlSymbol, mqlPeriod, pbars, digits, spreadPts, contract, balance);
                int hs = penv.StochasticHandle(mqlSymbol, mqlPeriod, 5, 3, 3, 0, 0); // K5 D3 slowing3 SMA LOWHIGH
                using var w = new StreamWriter(stochDump);
                w.WriteLine("barOpen,main0,main1,signal0,signal1");
                string G17(double v) => v.ToString("G17", CultureInfo.InvariantCulture);
                for (int idx = s; idx < e; idx++)
                {
                    penv.SetBarOpen(idx);
                    double[] m0 = null, s0 = null;
                    penv.CopyBuffer(hs, 0, 0, 2, ref m0); penv.CopyBuffer(hs, 1, 0, 2, ref s0);
                    w.WriteLine($"{UnixToText(pbars[idx].time)},{G17(m0[1])},{G17(m0[0])},{G17(s0[1])},{G17(s0[0])}");
                }
                Console.WriteLine($"stoch-dump: {e - s} rows -> {stochDump}");
                return 0;
            }
            if (bandsDump != null)
            {
                // Dump iBands(20,0,2.0,PRICE_CLOSE) base/upper/lower at series 0 (forming) and 1 (previous) + close[1],
                // one row per bar in [from,to), to diff against MT5's bandsdump_ticks.csv.
                if (barsCsv == null) { Console.Error.WriteLine("--bands-dump needs --bars"); return 2; }
                MqlRates[] pbars;
                try { pbars = LoadBars(barsCsv, mqlPeriod, out _); } catch (Exception ex) { Console.Error.WriteLine(ex.Message); return 2; }
                int s = 0, e = pbars.Length;
                if (fromStr != null) { long f = ParseTime(fromStr); s = Array.FindIndex(pbars, b => b.time >= f); if (s < 0) s = pbars.Length; }
                if (toStr != null) { long t = ParseTime(toStr); int ee = Array.FindIndex(pbars, b => b.time >= t); e = ee < 0 ? pbars.Length : ee; }
                var penv = new MqlBacktestEnvironment(mqlSymbol, mqlPeriod, pbars, digits, spreadPts, contract, balance);
                int hb = penv.BandsHandle(mqlSymbol, mqlPeriod, 20, 0, 2.0, 1); // period 20, dev 2.0, PRICE_CLOSE
                using var w = new StreamWriter(bandsDump);
                w.WriteLine("barOpen,close1,base0,base1,upper0,upper1,lower0,lower1");
                string G17(double v) => v.ToString("G17", CultureInfo.InvariantCulture);
                for (int idx = s; idx < e; idx++)
                {
                    penv.SetBarOpen(idx);
                    double[] bb = null, uu = null, ll = null;
                    penv.CopyBuffer(hb, 0, 0, 2, ref bb); penv.CopyBuffer(hb, 1, 0, 2, ref uu); penv.CopyBuffer(hb, 2, 0, 2, ref ll);
                    double c1 = penv.SeriesDouble(mqlSymbol, mqlPeriod, 3, 1);
                    w.WriteLine($"{UnixToText(pbars[idx].time)},{G17(c1)},{G17(bb[1])},{G17(bb[0])},{G17(uu[1])},{G17(uu[0])},{G17(ll[1])},{G17(ll[0])}");
                }
                Console.WriteLine($"bands-dump: {e - s} rows -> {bandsDump}");
                return 0;
            }
            if (cciatrDump != null)
            {
                // Dump iCCI(14,PRICE_TYPICAL) and iATR(14) at series 0 (forming) and 1 (previous), one row per bar in
                // [from,to), to diff against MT5's cciatrdump_ticks.csv (columns cci0,cci1,atr0,atr1).
                if (barsCsv == null) { Console.Error.WriteLine("--cciatr-dump needs --bars"); return 2; }
                MqlRates[] pbars;
                try { pbars = LoadBars(barsCsv, mqlPeriod, out _); } catch (Exception ex) { Console.Error.WriteLine(ex.Message); return 2; }
                int s = 0, e = pbars.Length;
                if (fromStr != null) { long f = ParseTime(fromStr); s = Array.FindIndex(pbars, b => b.time >= f); if (s < 0) s = pbars.Length; }
                if (toStr != null) { long t = ParseTime(toStr); int ee = Array.FindIndex(pbars, b => b.time >= t); e = ee < 0 ? pbars.Length : ee; }
                var penv = new MqlBacktestEnvironment(mqlSymbol, mqlPeriod, pbars, digits, spreadPts, contract, balance);
                int hc = penv.CciHandle(mqlSymbol, mqlPeriod, 14, 6); // CCI(14), PRICE_TYPICAL
                int ha = penv.AtrHandle(mqlSymbol, mqlPeriod, 14);    // ATR(14)
                using var w = new StreamWriter(cciatrDump);
                w.WriteLine("barOpen,cci0,cci1,atr0,atr1");
                string G17(double v) => v.ToString("G17", CultureInfo.InvariantCulture);
                for (int idx = s; idx < e; idx++)
                {
                    penv.SetBarOpen(idx);
                    double[] cc = null, aa = null;
                    penv.CopyBuffer(hc, 0, 0, 2, ref cc); penv.CopyBuffer(ha, 0, 0, 2, ref aa);
                    w.WriteLine($"{UnixToText(pbars[idx].time)},{G17(cc[1])},{G17(cc[0])},{G17(aa[1])},{G17(aa[0])}");
                }
                Console.WriteLine($"cciatr-dump: {e - s} rows -> {cciatrDump}");
                return 0;
            }
            if (file == null)
            {
                Console.Error.WriteLine("usage: MqlCompiler.RunTest [--dump] [--compile-only] [--ticks N] <file.mq5>");
                Console.Error.WriteLine("       MqlCompiler.RunTest --batch [--sample K] [--limit N] <dir>");
                Console.Error.WriteLine("       MqlCompiler.RunTest --backtest --bars <csv> [--out trades.csv]");
                Console.Error.WriteLine("           [--mql-symbol S] [--mql-period M] [--digits D] [--spread PTS] [--contract C] [--balance B] [--warmup N] <file.mq5>");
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

            if (backtest)
            {
                if (barsCsv == null) { Console.Error.WriteLine("--backtest needs --bars <csv>"); compiled.Unload(); return 2; }
                return RunBacktest(compiled, file, barsCsv, mqlSymbol, mqlPeriod, digits, spreadPts, contract, balance, warmup, outTrades, fromStr, toStr, closeAtEnd, dealsOut, inputs);
            }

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

        // --backtest: compile the EA, then drive it over real bars with the broker emulator and print the trade list.
        // MT5 "open prices only": per bar the quote is the open, OnTick fires once, then the bar's O->H->L->C path is
        // played for SL/TP. This is the EA side of the differential test against MetaTrader 5 (same EA, same bars).
        private static int RunBacktest(CompiledExpert compiled, string file, string barsCsv, string symbol, int period,
            int digits, int spreadPts, double contract, double balance, int warmup, string? outTrades,
            string? fromStr = null, string? toStr = null, bool closeAtEnd = false, string? dealsOut = null,
            List<(string Name, string Value)>? inputs = null)
        {
            MqlRates[] bars;
            long[] tickTimes;
            try { bars = LoadBars(barsCsv, period, out tickTimes); }
            catch (Exception ex) { Console.Error.WriteLine($"bars: {ex.Message}"); compiled.Unload(); return 2; }
            if (bars.Length < 2) { Console.Error.WriteLine($"bars: only {bars.Length} loaded from {barsCsv}"); compiled.Unload(); return 2; }

            // OnTick fires only over [from, to) (bar open time); bars before `from` stay loaded as indicator warm-up,
            // exactly as the MT5 tester loads history before FromDate. Without --from/--to the whole series is in range
            // (minus the plain --warmup skip).
            int startIdx = Math.Min(Math.Max(0, warmup), bars.Length - 1);
            int endIdx = bars.Length;
            if (fromStr != null) { long f = ParseTime(fromStr); startIdx = Array.FindIndex(bars, b => b.time >= f); if (startIdx < 0) startIdx = bars.Length; }
            if (toStr != null) { long t = ParseTime(toStr); int e = Array.FindIndex(bars, b => b.time >= t); endIdx = e < 0 ? bars.Length : e; }
            if (startIdx >= endIdx) { Console.Error.WriteLine($"bars: no bar in range [{fromStr},{toStr}) (startIdx={startIdx} endIdx={endIdx})"); compiled.Unload(); return 2; }

            var env = new MqlBacktestEnvironment(symbol, period, bars, digits, spreadPts, contract, balance, tickTimes);
            var ea = compiled.Factory!();
            // Override EA inputs (--input Name=Value): the inputs are static fields of the generated holder "G". Set
            // them after the static cctor has run (TryGetField triggers it) and before OnInit reads them.
            if (inputs != null && inputs.Count > 0)
            {
                var gType = Array.Find(ea.GetType().Assembly.GetTypes(), t => t.Name == "G");
                if (gType == null) { Console.Error.WriteLine("inputs: holder type G not found"); compiled.Unload(); return 2; }
                System.Runtime.CompilerServices.RuntimeHelpers.RunClassConstructor(gType.TypeHandle);
                foreach (var (name, value) in inputs)
                {
                    var f = gType.GetField(name, System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
                    if (f == null) { Console.Error.WriteLine($"inputs: no field {name} in G"); compiled.Unload(); return 2; }
                    object conv = f.FieldType.IsEnum ? Enum.Parse(f.FieldType, value, true)
                        : f.FieldType == typeof(bool) ? (value == "1" || value.Equals("true", StringComparison.OrdinalIgnoreCase))
                        : f.FieldType == typeof(string) ? value
                        : Convert.ChangeType(value, f.FieldType, CultureInfo.InvariantCulture);
                    f.SetValue(null, conv);
                    Console.WriteLine($"input {name} = {conv}");
                }
            }
            int init;
            try
            {
                ea.Attach(env);
                env.SetBarOpen(startIdx);
                init = ea.DispatchInit();
                Console.WriteLine($"OnInit returned {init}");
                if (init != MqlConstants.INIT_SUCCEEDED)
                { Console.Error.WriteLine($"FAIL OnInit did not return INIT_SUCCEEDED ({init})"); return 1; }

                for (int i = startIdx; i < endIdx; i++)
                {
                    env.SetBarOpen(i);        // quote = bar open
                    ea.DispatchTick();         // the EA acts at the open
                    env.PlayBarExtremes(i);    // then the bar's high/low/close fill any SL/TP
                }
                // MT5 closes any open position at the end of the test, at 23:59:59 of the last bar, at its Close.
                if (closeAtEnd) env.CloseAllAtEnd(bars[endIdx - 1].close, bars[endIdx - 1].time + ((period <= 0 ? 1 : period) * 60L - 1));
                ea.DispatchDeinit(0);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"FAIL {Path.GetFileName(file)} threw at run time: {ex.GetType().Name}: {ex.Message}");
                Console.Error.WriteLine(ex.StackTrace);
                return 1;
            }
            finally { compiled.Unload(); }

            // Pair each entry deal with its exit (same position id) into a round-trip trade row.
            var entries = new Dictionary<long, MqlBacktestEnvironment.Deal>();
            var rows = new List<string> { "open_time,type,volume,open_price,close_time,close_price,profit" };
            int closed = 0, wins = 0; double gross = 0, loss = 0;
            string fmtP = "F" + digits;
            foreach (var d in env.Deals)
            {
                if (d.Entry == DEAL_ENTRY_IN) { entries[d.PositionId] = d; continue; }
                if (!entries.TryGetValue(d.PositionId, out var e)) continue;
                entries.Remove(d.PositionId);
                closed++;
                if (d.Profit >= 0) { wins++; gross += d.Profit; } else loss += -d.Profit;
                string type = e.Type == DEAL_TYPE_BUY ? "BUY" : "SELL";
                rows.Add(string.Join(",",
                    UnixToText(e.Time), type, e.Volume.ToString(CultureInfo.InvariantCulture),
                    e.Price.ToString(fmtP, CultureInfo.InvariantCulture), UnixToText(d.Time),
                    d.Price.ToString(fmtP, CultureInfo.InvariantCulture), d.Profit.ToString("F2", CultureInfo.InvariantCulture)));
            }

            double net = env.Balance - balance;
            // Equity including any still-open positions valued at the last in-range bar's close.
            double floating = 0;
            foreach (var p in env.OpenPositions)
            {
                int dir = p.Type == POSITION_TYPE_BUY ? 1 : -1;
                double cur = bars[endIdx - 1].close;
                floating += (cur - p.OpenPrice) * dir * p.Volume * contract;
            }
            double equity = env.Balance + floating;

            Console.WriteLine($"bars={bars.Length} range [{UnixToText(bars[startIdx].time)} .. {UnixToText(bars[endIdx - 1].time)}]  symbol={symbol} period=M{period}");
            Console.WriteLine($"closed trades={closed}  wins={wins}  losses={closed - wins}  open at end={env.OpenPositions.Count}");
            Console.WriteLine($"gross profit={gross.ToString("F2", CultureInfo.InvariantCulture)}  gross loss={loss.ToString("F2", CultureInfo.InvariantCulture)}  profit factor={(loss > 0 ? (gross / loss).ToString("F2", CultureInfo.InvariantCulture) : "inf")}");
            Console.WriteLine($"start balance={balance.ToString("F2", CultureInfo.InvariantCulture)}  final balance={env.Balance.ToString("F2", CultureInfo.InvariantCulture)}  net={net.ToString("F2", CultureInfo.InvariantCulture)}  equity={equity.ToString("F2", CultureInfo.InvariantCulture)}");

            if (dealsOut != null)
            {
                var drows = new List<string> { "time,type,direction,volume,price,profit,position_id" };
                foreach (var d in env.Deals)
                    drows.Add(string.Join(",",
                        new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddSeconds(d.Time).ToString("yyyy.MM.dd HH:mm:ss", CultureInfo.InvariantCulture),
                        d.Type == DEAL_TYPE_BUY ? "buy" : "sell",
                        d.Entry == DEAL_ENTRY_IN ? "in" : "out",
                        d.Volume.ToString(CultureInfo.InvariantCulture),
                        d.Price.ToString(fmtP, CultureInfo.InvariantCulture),
                        d.Profit.ToString("F2", CultureInfo.InvariantCulture),
                        d.PositionId.ToString(CultureInfo.InvariantCulture)));
                File.WriteAllLines(dealsOut, drows);
                Console.WriteLine($"deals -> {dealsOut} ({drows.Count - 1} rows)");
            }

            if (outTrades != null)
            {
                File.WriteAllLines(outTrades, rows);
                Console.WriteLine($"trade list -> {outTrades} ({rows.Count - 1} rows)");
            }
            else
            {
                Console.WriteLine("---- trades ----");
                foreach (var r in rows) Console.WriteLine(r);
            }
            Console.WriteLine($"OK   {Path.GetFileName(file)} backtested");
            return 0;
        }

        // Load OHLC bars from a CSV. Three shapes are recognised, so a file is fed in whichever form it came:
        //   - a header line maps the columns by name (open/high/low/close/volume, and for time: endUtc, or a combined
        //     time/datetime, or separate date + time columns; MetaTrader's "<DATE> <TIME> <OPEN> ..." export angle
        //     brackets are stripped). NsHost's "idx,endUtc,open,high,low,close,volume" is this case; endUtc is the bar
        //     END time, so the bar open time is endUtc - period, which is why the period is needed here.
        //   - no header, a MetaTrader export "Date Time Open High Low Close ..." (date then time of day).
        //   - no header, a simple "time,open,high,low,close[,volume]" with unix seconds or "yyyy.MM.dd[ HH:mm[:ss]]".
        // Stored time is always the bar OPEN time (MqlRates.time, MT5 convention). Bars come back ascending by time.
        private static MqlRates[] LoadBars(string path, int periodMinutes, out long[] tickTimes)
        {
            if (!File.Exists(path)) throw new FileNotFoundException(path);
            var sep = new[] { '\t', ',', ';' };
            var lines = File.ReadAllLines(path);
            int first = 0;
            // header? tki = optional tickutc column (MT5's exact open-tick time, absolute, no bar-end shift)
            int di = -1, ti = -1, tod = -1, oi = -1, hi = -1, li = -1, ci = -1, vi = -1, spi = -1, rvi = -1, tki = -1; bool endTime = false, haveHeader = false;
            if (lines.Length > 0)
            {
                var h = lines[0].Split(sep, StringSplitOptions.RemoveEmptyEntries);
                for (int j = 0; j < h.Length; j++)
                {
                    string x = h[j].Trim().Trim('<', '>').ToLowerInvariant();
                    switch (x)
                    {
                        case "open": oi = j; haveHeader = true; break;
                        case "high": hi = j; haveHeader = true; break;
                        case "low": li = j; haveHeader = true; break;
                        case "close": ci = j; haveHeader = true; break;
                        case "volume": case "tickvol": case "tick_volume": case "vol": if (vi < 0) vi = j; haveHeader = true; break;
                        case "spread": spi = j; haveHeader = true; break;
                        case "real_volume": case "realvol": case "real_vol": rvi = j; haveHeader = true; break;
                        case "date": di = j; haveHeader = true; break;
                        case "time": if (di >= 0) tod = j; else ti = j; haveHeader = true; break;
                        case "datetime": ti = j; haveHeader = true; break;
                        case "endutc": ti = j; endTime = true; haveHeader = true; break;
                        case "tickutc": case "ticktime": case "tick_time": tki = j; haveHeader = true; break;
                    }
                }
                if (haveHeader) first = 1;
            }
            long shift = endTime ? (long)(periodMinutes <= 0 ? 1 : periodMinutes) * 60 : 0;
            var list = new List<(MqlRates bar, long tick)>();
            for (int k = first; k < lines.Length; k++)
            {
                string line = lines[k].Trim();
                if (line.Length == 0) continue;
                var tok = line.Split(sep, StringSplitOptions.RemoveEmptyEntries);
                long time; int o;
                if (haveHeader && oi >= 0 && ci >= 0 && hi >= 0 && li >= 0)
                {
                    int need = Math.Max(Math.Max(oi, ci), Math.Max(hi, li));
                    if (di >= 0 && tod >= 0) { if (Math.Max(need, Math.Max(di, tod)) >= tok.Length) continue; time = ParseTime(tok[di] + " " + tok[tod]); }
                    else if (ti >= 0) { if (Math.Max(need, ti) >= tok.Length) continue; if (!TryParseTime(tok[ti], out time)) continue; }
                    else if (di >= 0) { if (Math.Max(need, di) >= tok.Length) continue; time = ParseTime(tok[di]); }
                    else continue;
                    if (!double.TryParse(tok[oi], NumberStyles.Any, CultureInfo.InvariantCulture, out double hop)) continue;
                    double hhi = double.Parse(tok[hi], CultureInfo.InvariantCulture);
                    double hlo = double.Parse(tok[li], CultureInfo.InvariantCulture);
                    double hcl = double.Parse(tok[ci], CultureInfo.InvariantCulture);
                    long hvol = (vi >= 0 && vi < tok.Length && long.TryParse(tok[vi], NumberStyles.Any, CultureInfo.InvariantCulture, out var hv)) ? hv : 0;
                    int hsp = (spi >= 0 && spi < tok.Length && int.TryParse(tok[spi], NumberStyles.Any, CultureInfo.InvariantCulture, out var hs)) ? hs : 0;
                    long hrv = (rvi >= 0 && rvi < tok.Length && long.TryParse(tok[rvi], NumberStyles.Any, CultureInfo.InvariantCulture, out var hr)) ? hr : 0;
                    long hopen = time - shift;
                    long htick = (tki >= 0 && tki < tok.Length && TryParseTime(tok[tki], out var ht)) ? ht : hopen;
                    list.Add((new MqlRates { time = hopen, open = hop, high = hhi, low = hlo, close = hcl, tick_volume = hvol, spread = hsp, real_volume = hrv }, htick));
                    continue;
                }
                if (tok.Length < 5) continue;
                bool dateThenTime = LooksLikeDate(tok[0]) && tok.Length >= 6 && LooksLikeTime(tok[1]);
                if (dateThenTime) { time = ParseTime(tok[0] + " " + tok[1]); o = 2; }
                else { if (!TryParseTime(tok[0], out time)) continue; o = 1; }
                if (o + 3 >= tok.Length) continue;   // need open, high, low, close
                if (!double.TryParse(tok[o], NumberStyles.Any, CultureInfo.InvariantCulture, out double op)) continue;
                double lhi = double.Parse(tok[o + 1], CultureInfo.InvariantCulture);
                double llo = double.Parse(tok[o + 2], CultureInfo.InvariantCulture);
                double lcl = double.Parse(tok[o + 3], CultureInfo.InvariantCulture);
                long lvol = (o + 4 < tok.Length && long.TryParse(tok[o + 4], NumberStyles.Any, CultureInfo.InvariantCulture, out var v)) ? v : 0;
                list.Add((new MqlRates { time = time, open = op, high = lhi, low = llo, close = lcl, tick_volume = lvol }, time));
            }
            list.Sort((a, b) => a.bar.time.CompareTo(b.bar.time));
            tickTimes = new long[list.Count];
            var bars = new MqlRates[list.Count];
            for (int i = 0; i < list.Count; i++) { bars[i] = list[i].bar; tickTimes[i] = list[i].tick; }
            return bars;
        }

        private static bool LooksLikeDate(string s) => s.Length >= 8 && (s.IndexOf('.') >= 0 || s.IndexOf('-') >= 0) && char.IsDigit(s[0]);
        private static bool LooksLikeTime(string s) => s.IndexOf(':') >= 0 && char.IsDigit(s[0]);

        private static bool TryParseTime(string s, out long unix)
        {
            if (long.TryParse(s, NumberStyles.Any, CultureInfo.InvariantCulture, out unix) && s.IndexOf('.') < 0 && s.IndexOf('-') < 0 && s.IndexOf(':') < 0)
                return true;
            try { unix = ParseTime(s); return true; } catch { unix = 0; return false; }
        }

        // Parse "yyyy.MM.dd[ HH:mm[:ss]]" (or '-' separators) as UTC and return MetaTrader datetime (unix seconds).
        private static long ParseTime(string s)
        {
            s = s.Trim();
            int c = s.LastIndexOf(':');
            int dot = s.LastIndexOf('.');
            if (c >= 0 && dot > c) s = s.Substring(0, dot);   // strip ".fff" fractional seconds (e.g. 00:01:00.000)
            s = s.Replace('.', '-');   // 2024-01-02[ 00:00]
            var dt = DateTime.Parse(s, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);
            return (long)(dt - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds;
        }

        private static string UnixToText(long unix) =>
            new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddSeconds(unix).ToString("yyyy.MM.dd HH:mm", CultureInfo.InvariantCulture);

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
        public int BandsHandle(string symbol, int period, int maPeriod, int bandsShift, double deviation,
            int appliedPrice) => 7;
        public int AtrHandle(string symbol, int period, int maPeriod) => 8;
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
